"""The complexity, duplication and dependency-cycle adapters (C3) and the unresolvable-import and stub-marker scans (S5)."""
import json
import os
import shutil
import stat
import tempfile
import unittest
from unittest import mock

from scoring import rubric as rubric_module
from scoring.adapters import measuring_adapters, scans
from scoring.adapters.base import UNAVAILABLE, measure_items
from scoring.adapters.complexity import ComplexityAdapter
from scoring.adapters.cycles import CycleAdapter
from scoring.adapters.duplication import DuplicationAdapter
from scoring.adapters.scans import STUB_MARKERS, UNRESOLVABLE_IMPORTS, scan_stub_markers, scan_unresolvable_imports
from scoring.aggregate import TYPE_JUDGED_TOOL_UNAVAILABLE, build_rows
from scoring.environment import Environment, ProcessResult, run_process
from scoring.validator import MergeResult
from tests import test_cli
from tests.support import RUBRIC_PATH, RubricFileTestCase, make_files

# lizard --csv prints no header: NLOC,CCN,token,PARAM,length,location,file,function,long_name,start,end (checked on lizard 1.26.1)
LIZARD_CSV = ('1,4,50,1,1,"f@2-2@./src/a.js","./src/a.js","f","f ( x )",2,2\n'
              '4,2,12,1,4,"one@1-4@./src/c.py","./src/c.py","one","one( x )",1,4\n'
              '5,6,21,1,5,"two@5-9@./src/c.py","./src/c.py","two","two( x )",5,9\n')
MADGE_CYCLES = json.dumps([["src/a.js", "src/b.js"], ["src/c.js", "src/d.js", "src/e.js"]])
JSCPD_REPORT = {"statistics": {"total": {"lines": 29, "duplicatedLines": 14, "percentage": 48.275862068965516, "sources": 4}},
                "duplicates": [{"lines": 3, "firstFile": {"name": "src/x.py", "start": 1, "end": 3}, "secondFile": {"name": "src/y.py", "start": 5, "end": 7}},
                               {"lines": 9, "firstFile": {"name": "src/c.py", "start": 1, "end": 9}, "secondFile": {"name": "src/d.py", "start": 1, "end": 9}}]}


def finder(*present):
    return lambda name: "/bin/" + name if name in present else None


def fake_run(output, code=0, version="1.2.3\n", writes=None, calls=None, folders=None):
    """A `run` whose version probe prints `version` and whose analysis call prints `output`; `writes` is `{file name: text}` put in the
    folder after the analysis call's `--output` argument (a file reporter); `calls` collects the argv and `folders` the cwd of every call."""
    def run(argv, cwd):
        if calls is not None:
            calls.append(argv)
        if folders is not None:
            folders.append(cwd)
        if argv[1:] == ["--version"]:
            return ProcessResult(0, version, "")
        if writes and "--output" in argv:
            for name, text in writes.items():
                with open(os.path.join(argv[argv.index("--output") + 1], name), "w", encoding="utf-8") as handle:
                    handle.write(text)
        return ProcessResult(code, output, "")
    return run


class ComplexityAdapterTest(unittest.TestCase):
    def test_complexity_adapter_parses_tool_output(self):
        adapter = ComplexityAdapter(finder("lizard"), fake_run(LIZARD_CSV, version="1.26.1\n"))
        measurement = adapter.measure("/p", "code-structure-01")
        self.assertEqual((measurement.status, measurement.value, measurement.tool, measurement.toolVersion), ("ok", 4.0, "complexity", "1.26.1"))
        self.assertEqual(measurement.evidence, "src/c.py:5 two (CCN 6)")

    def test_no_functions_or_failed_tool_is_unavailable(self):
        for run in (fake_run(""), fake_run(LIZARD_CSV, code=2), fake_run("not,csv\n")):
            self.assertEqual(ComplexityAdapter(finder("lizard"), run).measure("/p", "i").status, UNAVAILABLE)
        self.assertEqual(ComplexityAdapter(finder(), fake_run(LIZARD_CSV)).measure("/p", "i").status, UNAVAILABLE)

    def test_vendored_folders_are_excluded(self):
        calls = []
        ComplexityAdapter(finder("lizard"), fake_run(LIZARD_CSV, calls=calls)).measure("/p", "i")
        analysis = next(argv for argv in calls if "--csv" in argv)
        self.assertIn("*/node_modules/*", analysis)


class DuplicationAdapterTest(unittest.TestCase):
    def test_duplication_adapter_parses_tool_output(self):
        run = fake_run("", writes={"jscpd-report.json": json.dumps(JSCPD_REPORT)}, version="jscpd 5.4.3\n")
        measurement = DuplicationAdapter(finder("jscpd"), run).measure("/p", "dup-01")
        self.assertEqual((measurement.status, measurement.tool, measurement.toolVersion), ("ok", "duplication", "5.4.3"))
        self.assertAlmostEqual(measurement.value, 48.2758, places=3)
        self.assertEqual(measurement.evidence, "src/c.py:1-9 duplicates src/d.py:1-9")

    def test_report_goes_outside_the_project(self):
        calls = []
        DuplicationAdapter(finder("jscpd"), fake_run("", writes={"jscpd-report.json": json.dumps(JSCPD_REPORT)}, calls=calls)).measure("/p", "i")
        analysis = next(argv for argv in calls if "--output" in argv)
        self.assertFalse(analysis[analysis.index("--output") + 1].startswith("/p"))

    def test_the_project_config_is_replaced_by_an_empty_one_outside_the_project(self):
        """jscpd reads `.jscpd.json` and the `jscpd` key of package.json from the project: a `threshold` there makes it exit 1, a `minLines` or
        `mode` changes the number. Its `--config` names one file instead, and that file is empty."""
        seen = []

        def run(argv, cwd):
            if "--config" in argv:
                with open(argv[argv.index("--config") + 1], encoding="utf-8") as handle:
                    seen.append((argv[argv.index("--config") + 1], json.load(handle)))
            return fake_run("", writes={"jscpd-report.json": json.dumps(JSCPD_REPORT)})(argv, cwd)

        DuplicationAdapter(finder("jscpd"), run).measure("/p", "i")
        [(path, document)] = seen
        self.assertEqual({}, document)
        self.assertFalse(path.startswith("/p/"))

    @unittest.skipUnless(shutil.which("jscpd"), "jscpd is not installed")
    def test_a_project_threshold_does_not_make_the_real_tool_fail(self):
        with tempfile.TemporaryDirectory() as folder:
            function = "def f%d(x):\n    y = x + 1\n    z = y * 2\n    w = z - 3\n    for i in range(10):\n        print(i, w, z, y)\n    return w + z + y + x\n"
            body = function % 1 + function % 2  # 94 tokens: jscpd reports a clone from 50
            make_files(folder, {"a.py": body, "b.py": body, ".jscpd.json": '{"threshold": 0.1, "minLines": 50}'})
            measurement = DuplicationAdapter(shutil.which, run_process).measure(folder, "i")
        self.assertEqual("ok", measurement.status)
        self.assertGreater(measurement.value, 0)

    def test_empty_missing_or_unreadable_report_is_unavailable(self):
        empty = json.dumps({"statistics": {"total": {"lines": 0, "percentage": 0}}, "duplicates": []})
        for run in (fake_run("", writes={"jscpd-report.json": empty}), fake_run(""), fake_run("", writes={"jscpd-report.json": "{"}),
                    fake_run("", code=1, writes={"jscpd-report.json": json.dumps(JSCPD_REPORT)})):
            self.assertEqual(DuplicationAdapter(finder("jscpd"), run).measure("/p", "i").status, UNAVAILABLE)

    def test_no_clones_is_zero_percent_without_evidence(self):
        report = json.dumps({"statistics": {"total": {"lines": 15, "percentage": 0.0}}, "duplicates": []})
        measurement = DuplicationAdapter(finder("jscpd"), fake_run("", writes={"jscpd-report.json": report})).measure("/p", "i")
        self.assertEqual((measurement.value, measurement.evidence), (0.0, None))


class CycleAdapterTest(RubricFileTestCase):
    def project(self, files):
        make_files(self.folder, files)
        return self.folder

    def test_cycle_adapter_parses_tool_output(self):
        project = self.project({"src/a.js": "", "src/b.ts": ""})
        calls = []
        measurement = CycleAdapter(finder("madge"), fake_run(MADGE_CYCLES, code=1, version="8.0.0\n", calls=calls)).measure(project, "arch-01")
        self.assertEqual((measurement.status, measurement.value, measurement.tool, measurement.toolVersion), ("ok", 2.0, "dependency-cycles", "8.0.0"))
        self.assertEqual(measurement.evidence, "src/a.js > src/b.js > src/a.js")
        analysis = next(argv for argv in calls if "--circular" in argv)
        self.assertEqual(analysis[analysis.index("--extensions") + 1], "js,ts")

    def test_no_cycles_is_zero(self):
        project = self.project({"a.js": ""})
        measurement = CycleAdapter(finder("madge"), fake_run("[]\n")).measure(project, "i")
        self.assertEqual((measurement.status, measurement.value, measurement.evidence), ("ok", 0.0, None))

    def test_project_without_script_files_is_unavailable(self):
        project = self.project({"a.py": "import b\n"})
        self.assertEqual(CycleAdapter(finder("madge"), fake_run("[]")).measure(project, "i").status, UNAVAILABLE)

    def test_tool_error_is_unavailable(self):
        project = self.project({"a.js": ""})
        for run in (fake_run("", code=1), fake_run("garbage", code=1), fake_run('{"a": 1}')):
            self.assertEqual(CycleAdapter(finder("madge"), run).measure(project, "i").status, UNAVAILABLE)

    def test_ts_config_is_passed_so_path_aliases_resolve(self):
        project = self.project({"a.ts": "", "tsconfig.json": "{}"})
        calls = []
        CycleAdapter(finder("madge"), fake_run("[]", calls=calls)).measure(project, "i")
        analysis = next(argv for argv in calls if "--circular" in argv)
        self.assertEqual(analysis[analysis.index("--ts-config") + 1], os.path.join(project, "tsconfig.json"))

    def test_madge_runs_outside_the_project_so_its_config_files_never_load(self):
        # madge reads `.madgerc` and the `madge` key of package.json from its working folder, and loads a configured `webpackConfig` as code
        project = self.project({"src/a.js": "", ".madgerc": '{"webpackConfig": "webpack.config.js"}', "webpack.config.js": ""})
        calls, folders = [], []
        CycleAdapter(finder("madge"), fake_run("[]", calls=calls, folders=folders)).measure(project, "i")
        index = next(number for number, argv in enumerate(calls) if "--circular" in argv)
        analysis, folder = calls[index], os.path.realpath(folders[index])
        self.assertNotEqual(os.path.commonpath([folder, os.path.realpath(project)]), os.path.realpath(project))
        self.assertEqual((analysis[-1], analysis[analysis.index("--basedir") + 1]), (project, project))


class ScanTest(RubricFileTestCase):
    def scan(self, scanner, files):
        make_files(self.folder, files)
        return scanner(self.folder)

    def test_import_and_stub_scans_count_signals(self):
        files = {
            "app/__init__.py": "",
            "app/util.py": "X = 1\n",
            "app/main.py": ("import os\nimport json\nimport app.util\nfrom . import util\nfrom .util import X\nfrom .ghost import Y\n"
                            "import totally_made_up_pkg\nfrom fake_sdk.client import Client\n"),
            "web/package.json": json.dumps({"dependencies": {"react": "1", "@scope/ui": "1"}}),
            "web/src/b.ts": "export const b = 1;\n",
            "web/src/a.ts": ("import React from 'react';\nimport { x } from '@scope/ui/button';\nimport fs from 'node:fs';\nimport path from 'path';\n"
                             "import { b } from './b';\nimport { c } from './missing';\nimport hallucinated from 'hallucinated-lib';\n"
                             "const q = require('another-ghost');\n"),
        }
        found = self.scan(scan_unresolvable_imports, files)
        self.assertEqual(found.name, UNRESOLVABLE_IMPORTS)
        self.assertEqual(found.count, 6)
        self.assertEqual(list(found.evidence), ["app/main.py:6", "app/main.py:7", "app/main.py:8", "web/src/a.ts:6", "web/src/a.ts:7"])  # capped

    def test_import_scan_finds_the_standard_library_where_python_lists_no_stdlib_names(self):
        # `sys.stdlib_module_names` is Python 3.10+; the stock macOS python3 is 3.9, where the scan must not fail on it
        files = {"m.py": "import os\nimport json\nimport totally_made_up_pkg\n"}
        with mock.patch.object(scans, "STDLIB_MODULES", frozenset()):
            found = self.scan(scan_unresolvable_imports, files)
        self.assertEqual((found.count, list(found.evidence)), (1, ["m.py:3"]))

    def test_import_scan_ignores_guarded_optional_and_declared_imports(self):
        files = {"setup.cfg": "[options]\ninstall_requires =\n    requests>=2\n    some-dist\n",
                 "m.py": ("try:\n    import maybe_there\nexcept ImportError:\n    maybe_there = None\n"
                          "import requests\nimport some_dist\nfrom __future__ import annotations\n")}
        self.assertEqual(self.scan(scan_unresolvable_imports, files).count, 0)

    def test_import_scan_skips_ts_path_aliases(self):
        files = {"tsconfig.json": '{ "compilerOptions": { "baseUrl": ".", "paths": { "@app/*": ["src/*"], "~lib": ["lib/index.ts"] } } }',
                 "src/z.ts": "export const z = 1;\n",
                 "src/a.ts": "import { z } from '@app/z';\nimport l from '~lib';\nimport z2 from 'src/z';\nimport q from 'nope';\n"}
        found = self.scan(scan_unresolvable_imports, files)
        self.assertEqual((found.count, found.evidence), (1, ("src/a.ts:4",)))

    def test_stub_scan_counts_markers_and_bodyless_functions(self):
        files = {
            "a.py": ("def real():\n    return 1\n\ndef todo_body():\n    pass\n\ndef dots():\n    \"\"\"Doc.\"\"\"\n    ...\n\n"
                     "def nope():\n    raise NotImplementedError\n\n# TODO: wire this up\nx = 1  # FIXME later\n"),
            "b.ts": "function f() { throw new Error('Not implemented'); }\n// TODO fill in\nconst placeholder = 'ok';\n",
            "c.rs": "fn f() { todo!() }\nfn g() { unimplemented!(\"later\") }\n",
            "d.py": ("import abc\nfrom typing import overload\n\nclass A(abc.ABC):\n    @abc.abstractmethod\n    def m(self):\n        pass\n\n"
                     "@overload\ndef o(x: int) -> int: ...\n"),
        }
        found = self.scan(scan_stub_markers, files)
        self.assertEqual(found.name, STUB_MARKERS)
        self.assertEqual(found.count, 9)
        self.assertIn("a.py:4", found.evidence)

    def test_scans_report_zero_for_clean_code_and_cap_evidence(self):
        self.assertEqual(self.scan(scan_stub_markers, {"a.py": "def f():\n    return 1\n"}).count, 0)
        many = {"a.py": "".join("# TODO %d\n" % number for number in range(50))}
        found = self.scan(scan_stub_markers, many)
        self.assertEqual(found.count, 50)
        self.assertLess(len(found.evidence), 50)

    def test_scans_skip_vendored_folders_and_broken_files(self):
        files = {"node_modules/x/index.js": "require('ghost');\n// TODO\n", "ok.py": "x = 1\n", "bad.py": "def (:\n"}
        self.assertEqual(self.scan(scan_unresolvable_imports, files).count, 0)
        self.assertEqual(scan_stub_markers(self.folder).count, 0)


class MissingToolsTest(test_cli.CliCase):
    def test_missing_tools_every_item_falls_back_to_judged(self):
        environment = Environment(which=lambda name: None)
        rubric = rubric_module.load(RUBRIC_PATH)
        outcome = measure_items(rubric, measuring_adapters(environment), self.project)
        self.assertEqual((outcome.results, outcome.toolsRan), ((), ()))
        rows = build_rows(rubric, MergeResult((), ()), outcome.results, ())
        measured = [row for row in rows if row.itemId in {item.id for item in rubric.items if item.type == rubric_module.MEASURED}]
        self.assertTrue(measured)
        self.assertEqual({row.type for row in measured}, {TYPE_JUDGED_TOOL_UNAVAILABLE})

    def test_missing_tools_run_still_completes(self):
        plan = self.plan()
        results = self.write_results(plan, self.cwd)
        code, out, err = self.invoke(["build", "--work-dir", plan["workDir"]] + results, which=lambda name: None)
        self.assertEqual((0, ""), (code, err))
        self.assertIn("overall score:", out)

    def test_fake_lizard_on_path_scores_complexity_item_as_measured(self):
        bin_dir = os.path.join(self.root, "bin")
        os.mkdir(bin_dir)
        script = os.path.join(bin_dir, "lizard")
        with open(script, "w") as handle:
            handle.write("#!/bin/sh\nif [ \"$1\" = \"--version\" ]; then echo 1.26.1; else cat <<'EOF'\n%sEOF\nfi\n" % LIZARD_CSV)
        os.chmod(script, os.stat(script).st_mode | stat.S_IXUSR)
        environment = Environment(which=lambda name: script if name == "lizard" else None)
        rubric = rubric_module.load(RUBRIC_PATH)
        outcome = measure_items(rubric, measuring_adapters(environment), self.project)
        self.assertEqual([(result.itemId, result.score) for result in outcome.results if result.itemId == "code-structure-01"],
                         [("code-structure-01", 5)])
        self.assertIn("complexity 1.26.1", outcome.toolsRan)
