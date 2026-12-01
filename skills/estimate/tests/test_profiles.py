"""Profiles: the data that describes one planning toolkit's documents (C-profile), their loader and the user config.

`load_profiles` never raises: a bad profile is skipped with a warning that names the profile and the field."""
import dataclasses
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

from estimation.adapters.globs import GLOB_MAX_LENGTH
from estimation.adapters.profiles import (PATTERN_MAX_LENGTH, DoneRuleKind, GroupBy, UnitKind, load_profiles)
from estimation.adapters.regex_check import has_nested_quantifier
from estimation.store import EstimationStore
from tests.support import DEFAULT_SCALE, EXIT_OK, SCALE_PATH, SCALE_SCHEMA_PATH, ProjectTestCase, document, new_feature

SUPERPOWERS = {
    "name": "superpowers",
    "docs": [{"kind": "brief", "glob": "docs/superpowers/specs/*.md"}, {"kind": "plan", "glob": "docs/superpowers/plans/*.md"}],
    "group": {"by": "header-link", "pattern": r"^\*\*Spec:\*\*\s*(.+)$"},
    "units": {"kind": "headings", "doc": "plan", "pattern": r"^### Task (\S+?):\s*(.*)$"},
    "done": {"rule": "ledger", "ledger": {"glob": ".superpowers/sdd/*/progress.md", "owner": "plan-path",
                                          "pattern": r"^\s*Task (\S+): complete \(commits ([0-9a-f]{7,64})\.\.([0-9a-f]{7,64})"}},
    "files": {"pattern": r"^- (?:Create|Modify|Test): `([^`:]+)"},
}
MATTPOCOCK = {
    "name": "mattpocock",
    "docs": [{"kind": "brief", "glob": ".scratch/*/spec.md"}, {"kind": "plan", "glob": ".scratch/*/issues/*.md"}],
    "group": {"by": "path", "pattern": r"^(\.scratch/[^/]+)/"},
    "units": {"kind": "files", "doc": "plan", "exclude_status": ["wontfix"], "exclude_pattern": r"^\s*Type:\s*(research|task)\b"},
    "done": {"rule": "status", "statuses": ["resolved", "closed", "done"]},
}


def _copy(profile, **changes):
    result = json.loads(json.dumps(profile))
    result.update(changes)
    return result


class LoadProfilesTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)

    def preset(self, profile, file=None):
        with open(os.path.join(self.folder, file or profile["name"] + ".json"), "w", encoding="utf-8") as handle:
            json.dump(profile, handle)

    def names(self, loaded):
        return [profile.name for profile in loaded.profiles]

    def only_warning(self, user):
        loaded = load_profiles(self.folder, user)
        self.assertEqual((), loaded.profiles)
        self.assertEqual(1, len(loaded.warnings), loaded.warnings)
        return loaded.warnings[0]

    def test_missing_adapters_key_means_presets_only(self):
        self.preset(SUPERPOWERS)
        self.preset(MATTPOCOCK)
        for user in (None, []):
            loaded = load_profiles(self.folder, user)
            self.assertEqual(["mattpocock", "superpowers"], self.names(loaded))
            self.assertEqual((), loaded.warnings)

    def test_a_missing_preset_folder_means_no_presets(self):
        loaded = load_profiles(os.path.join(self.folder, "nope"), [SUPERPOWERS])
        self.assertEqual(["superpowers"], self.names(loaded))

    def test_the_parts_are_read_into_enums(self):
        self.preset(SUPERPOWERS)
        self.preset(MATTPOCOCK)
        loaded = {profile.name: profile for profile in load_profiles(self.folder, None).profiles}
        sp, mp = loaded["superpowers"], loaded["mattpocock"]
        self.assertEqual(GroupBy.HEADER_LINK, sp.group.by)
        self.assertEqual(UnitKind.HEADINGS, sp.units.kind)
        self.assertEqual(DoneRuleKind.LEDGER, sp.done.rule)
        self.assertEqual("plan-path", sp.done.ledger.owner)
        self.assertEqual((("brief", "docs/superpowers/specs/*.md"), ("plan", "docs/superpowers/plans/*.md")),
                         tuple((doc.kind, doc.glob) for doc in sp.docs))
        self.assertEqual(GroupBy.PATH, mp.group.by)
        self.assertEqual(UnitKind.FILES, mp.units.kind)
        self.assertEqual(("resolved", "closed", "done"), mp.done.statuses)
        self.assertEqual(("wontfix",), mp.units.exclude_status)

    def test_exclude_status_defaults_to_wontfix(self):
        units = {"kind": "files", "doc": "plan"}
        loaded = load_profiles(self.folder, [_copy(MATTPOCOCK, units=units)])
        self.assertEqual(("wontfix",), loaded.profiles[0].units.exclude_status)
        self.assertIsNone(loaded.profiles[0].units.exclude_pattern)

    def test_exclude_status_and_exclude_pattern_are_accepted(self):
        loaded = load_profiles(self.folder, [MATTPOCOCK])
        self.assertEqual((), loaded.warnings)
        self.assertIn("research", loaded.profiles[0].units.exclude_pattern)

    def test_user_profile_replaces_preset_of_same_name_in_place(self):
        self.preset(_copy(SUPERPOWERS, name="alpha"))
        self.preset(SUPERPOWERS)
        self.preset(MATTPOCOCK)
        mine = _copy(SUPERPOWERS, name="mattpocock", docs=[{"kind": "plan", "glob": "plans/*.md"}])
        loaded = load_profiles(self.folder, [mine, _copy(SUPERPOWERS, name="zeta")])
        self.assertEqual(["alpha", "mattpocock", "superpowers", "zeta"], self.names(loaded))
        self.assertEqual("plans/*.md", loaded.profiles[1].docs[0].glob)

    def test_bad_regex_skips_the_profile_with_a_warning_naming_profile_and_field(self):
        warning = self.only_warning([_copy(SUPERPOWERS, units={"kind": "headings", "doc": "plan", "pattern": "(["})])
        self.assertTrue(warning.startswith("adapters[superpowers]: "), warning)
        self.assertIn("units.pattern", warning)

    def test_a_bad_regex_does_not_hide_the_other_profiles(self):
        bad = _copy(SUPERPOWERS, group={"by": "path", "pattern": "(["})
        loaded = load_profiles(self.folder, [bad, MATTPOCOCK])
        self.assertEqual(["mattpocock"], self.names(loaded))
        self.assertIn("group.pattern", loaded.warnings[0])

    def test_a_regex_that_overflows_the_engine_skips_the_profile_instead_of_aborting(self):
        warning = self.only_warning([_copy(SUPERPOWERS, units={"kind": "headings", "doc": "plan", "pattern": "a{99999999999}"})])
        self.assertIn("units.pattern", warning)

    def test_a_regex_that_can_backtrack_without_end_is_refused_naming_profile_and_field(self):
        for pattern in ("(a+)+$", "(a*)*", "(?:a|aa)+", "^(\\w+\\s?)*$"):
            with self.subTest(pattern=pattern):
                warning = self.only_warning([_copy(SUPERPOWERS, group={"by": "header-link", "pattern": "(" + pattern + ")"})])
                self.assertTrue(warning.startswith("adapters[superpowers]: group.pattern: "), warning)

    def test_a_glob_longer_than_the_cap_is_refused(self):
        docs = [{"kind": "plan", "glob": "docs/" + "*a" * GLOB_MAX_LENGTH + ".md"}]
        self.assertIn("docs[0].glob", self.only_warning([_copy(SUPERPOWERS, docs=docs)]))

    def test_the_name_of_the_built_in_adapter_is_reserved(self):
        warning = self.only_warning([_copy(SUPERPOWERS, name="harness-goodies")])
        self.assertTrue(warning.startswith("adapters[harness-goodies]: name: "), warning)

    def test_unknown_key_skips_the_profile(self):
        warning = self.only_warning([_copy(SUPERPOWERS, colour="red")])
        self.assertIn("colour", warning)
        nested = _copy(SUPERPOWERS, group={"by": "path", "pattern": "^(a)", "extra": 1})
        self.assertIn("group.extra", self.only_warning([nested]))

    def test_unknown_kind_by_or_rule_is_skipped(self):
        cases = {
            "units.kind": _copy(SUPERPOWERS, units={"kind": "lines", "doc": "plan", "pattern": "x"}),
            "group.by": _copy(SUPERPOWERS, group={"by": "folder", "pattern": "x"}),
            "done.rule": _copy(SUPERPOWERS, done={"rule": "magic"}),
            "docs[0].kind": _copy(SUPERPOWERS, docs=[{"kind": "epic", "glob": "a/*.md"}]),
        }
        for field, profile in cases.items():
            with self.subTest(field=field):
                self.assertIn(field, self.only_warning([profile]))

    def test_pattern_longer_than_the_cap_is_skipped(self):
        long = "a" * (PATTERN_MAX_LENGTH + 1)
        for profile in (_copy(SUPERPOWERS, group={"by": "path", "pattern": long}),
                        _copy(SUPERPOWERS, files={"pattern": long})):
            with self.subTest(profile=profile["group"]["by"]):
                self.assertIn("longer than %d" % PATTERN_MAX_LENGTH, self.only_warning([profile]))
        edge = "(a)" + "a" * (PATTERN_MAX_LENGTH - 3)
        self.assertEqual((), load_profiles(self.folder, [_copy(SUPERPOWERS, files={"pattern": edge})]).warnings)

    def test_glob_with_dotdot_or_absolute_path_is_skipped(self):
        for glob in ("../x/*.md", "a/../../x/*.md", "/etc/*.md", "C:/x/*.md", "a\\b/*.md", ""):
            with self.subTest(glob=glob):
                self.assertIn("docs[0].glob", self.only_warning([_copy(SUPERPOWERS, docs=[{"kind": "plan", "glob": glob}])]))
        ledger = _copy(SUPERPOWERS)
        ledger["done"]["ledger"]["glob"] = "../progress.md"
        self.assertIn("done.ledger.glob", self.only_warning([ledger]))

    def test_hours_key_is_refused(self):
        warning = self.only_warning([_copy(SUPERPOWERS, hours={"pattern": "(\\d+)h"})])
        self.assertIn("hours", warning)
        self.assertIn("estimator", warning)

    def test_ledger_allowed_only_with_the_ledger_rule(self):
        ledger = SUPERPOWERS["done"]["ledger"]
        self.assertIn("done.ledger", self.only_warning([_copy(SUPERPOWERS, done={"rule": "boxes", "ledger": ledger})]))
        self.assertIn("done.ledger", self.only_warning([_copy(SUPERPOWERS, done={"rule": "ledger"})]))
        self.assertIn("done.statuses", self.only_warning([_copy(SUPERPOWERS, done={"rule": "boxes", "statuses": ["x"]})]))

    def test_the_shape_of_the_parts_is_checked(self):
        cases = [_copy(SUPERPOWERS, docs=[]), _copy(SUPERPOWERS, docs=[{"kind": "brief", "glob": "a/*.md"}]),
                 _copy(SUPERPOWERS, docs="x"), _copy(SUPERPOWERS, group=None),
                 _copy(SUPERPOWERS, units={"kind": "headings", "doc": "plan"}),
                 _copy(MATTPOCOCK, units={"kind": "files", "doc": "plan", "pattern": "x"}),
                 _copy(SUPERPOWERS, units={"kind": "headings", "doc": "plan", "pattern": "x", "exclude_status": []}),
                 _copy(MATTPOCOCK, done={"rule": "status", "statuses": "done"}),
                 _copy(SUPERPOWERS, group={"by": "path", "pattern": "^a$"}),
                 _copy(SUPERPOWERS, name=""), _copy(SUPERPOWERS, name=None)]
        for profile in cases:
            with self.subTest(profile=profile):
                loaded = load_profiles(self.folder, [profile])
                self.assertEqual((), loaded.profiles)
                self.assertEqual(1, len(loaded.warnings))
        self.assertEqual(["adapters[0]: not an object"], list(load_profiles(self.folder, ["x"]).warnings))

    def test_profile_is_a_frozen_dataclass(self):
        profile = load_profiles(self.folder, [SUPERPOWERS]).profiles[0]
        for part in (profile, profile.group, profile.units, profile.done, profile.done.ledger, profile.docs[0]):
            self.assertTrue(dataclasses.is_dataclass(part))
            with self.assertRaises(dataclasses.FrozenInstanceError):
                setattr(part, "anything", None)


class StoreAdaptersTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        os.makedirs(os.path.join(self.root, ".harness-goodies"))

    def write(self, document):
        with open(os.path.join(self.root, ".harness-goodies", "estimation.json"), "w", encoding="utf-8") as handle:
            json.dump(document, handle)

    def test_store_load_returns_the_raw_adapters_without_validating_them(self):
        raw = [{"name": 3, "nonsense": True}, "text"]
        self.write({"version": 1, "scale": [1, 2], "adapters": raw})
        self.assertEqual(raw, EstimationStore(self.root, None).load()["adapters"])

    def test_store_load_has_no_adapters_by_default(self):
        self.assertIsNone(EstimationStore(self.root, None).load().get("adapters"))
        self.write({"version": 1, "scale": [1, 2]})
        self.assertIsNone(EstimationStore(self.root, None).load().get("adapters"))


@unittest.skipUnless(shutil.which("check-jsonschema"), "check-jsonschema is not installed")
class AdaptersSchemaTest(unittest.TestCase):
    def check(self, document):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        path = os.path.join(folder, "estimation.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(document, handle)
        return subprocess.run(["check-jsonschema", "--schemafile", SCALE_SCHEMA_PATH, path], capture_output=True, text=True)

    def test_estimation_json_with_adapters_passes_the_schema(self):
        result = self.check({"version": 1, "scale": [1, 2], "adapters": [SUPERPOWERS, MATTPOCOCK]})
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_the_schema_refuses_hours_and_unknown_keys(self):
        for profile in (_copy(SUPERPOWERS, hours={"pattern": "x"}), _copy(SUPERPOWERS, group={"by": "folder", "pattern": "x"}),
                        _copy(SUPERPOWERS, units={"kind": "headings", "extra": 1})):
            with self.subTest(profile=profile):
                self.assertNotEqual(0, self.check({"version": 1, "scale": [1], "adapters": [profile]}).returncode)

    def test_the_schema_refuses_what_the_loader_refuses(self):
        broken = (_copy(SUPERPOWERS, name="harness-goodies"),
                  _copy(SUPERPOWERS, docs=[{"kind": "brief", "glob": "docs/*.md"}]),
                  _copy(SUPERPOWERS, docs=[{"kind": "plan", "glob": "a" * (GLOB_MAX_LENGTH + 1)}]),
                  _copy(SUPERPOWERS, units={"kind": "headings", "doc": "plan"}),
                  _copy(MATTPOCOCK, units={"kind": "files", "doc": "plan", "pattern": "x"}),
                  _copy(SUPERPOWERS, done={"rule": "ledger"}),
                  _copy(SUPERPOWERS, done={"rule": "boxes", "statuses": ["done"]}),
                  _copy(SUPERPOWERS, done={"rule": "boxes", "ledger": SUPERPOWERS["done"]["ledger"]}))
        for profile in broken:
            with self.subTest(profile=profile):
                self.assertNotEqual(0, self.check({"version": 1, "scale": [1], "adapters": [profile]}).returncode)


OWN = {
    "name": "own-tickets",
    "docs": [{"kind": "plan", "glob": "work/*.md"}],
    "group": {"by": "path", "pattern": r"^(work)/"},
    "units": {"kind": "files", "doc": "plan"},
    "done": {"rule": "status", "statuses": ["done"]},
}


class NestedQuantifierTest(unittest.TestCase):
    def test_a_repeated_group_that_holds_a_quantifier_or_an_alternative_is_found(self):
        for pattern in ("(a+)+", "(a*)*", "(a?)+", "((a+)b)+", "(a|b)*", "(?:ab|a)+", "(a{2,})+", "(?P<x>a+)*", "(a{1,3}b)+"):
            self.assertTrue(has_nested_quantifier(pattern), pattern)

    def test_the_patterns_of_the_presets_and_everyday_groups_are_accepted(self):
        for pattern in (SUPERPOWERS["group"]["pattern"], SUPERPOWERS["done"]["ledger"]["pattern"], SUPERPOWERS["files"]["pattern"],
                        MATTPOCOCK["units"]["exclude_pattern"], r"^(\.scratch/[^/]+)/", r"^\*\*Spec:\*\*(?:\s*(.+))?$", r"((a)b)+",
                        r"[(+]+(a)", r"(\()+", r"\(a+\)+", r"(a)(b+)"):
            self.assertFalse(has_nested_quantifier(pattern), pattern)

    def test_a_quantifier_inside_a_character_class_or_after_an_escape_does_not_count(self):
        self.assertFalse(has_nested_quantifier(r"([+*?])+"))
        self.assertFalse(has_nested_quantifier(r"(a\+)+"))
        self.assertFalse(has_nested_quantifier(r"([a\]+])+"))


class UserProfileCommandsTest(ProjectTestCase):
    def settings(self, adapters):
        self.write(SCALE_PATH, json.dumps({"version": 1, "scale": DEFAULT_SCALE, "adapters": adapters}))

    def find_sets(self):
        result = self.run_estimate("find-sets")
        self.assertEqual(EXIT_OK, result.code, result.err)
        return result

    def test_user_profile_in_estimation_json_changes_find_sets(self):
        self.settings([OWN])
        self.commit("work", {"work/01-first.md": "# 01 First\n\nStatus: done\n", "work/02-second.md": "# 02 Second\n"})
        sets = self.find_sets().json["sets"]
        self.assertEqual([("own-tickets", 2, False)],
                         [(found["adapter"], len(found["unitKeys"]), found["delivered"]) for found in sets])

    def test_user_profile_wins_over_the_harness_goodies_pattern(self):
        self.settings([OWN])
        self.commit("work", {"work/export-tasks.md": "## Tasks\n- [x] a\n"})
        self.assertEqual(["own-tickets"], [found["adapter"] for found in self.find_sets().json["sets"]])
        self.assertEqual("own-tickets", self.run_estimate("doc-stats", "work/export-tasks.md").json["adapter"])

    def test_bad_user_profile_warns_and_presets_still_work(self):
        self.settings([{"name": "broken", "docs": "nope"}])
        self.install("mattpocock")
        self.commit("docs")
        result = self.find_sets()
        self.assertEqual(1, result.err.count("estimate: adapters[broken]"), result.err)
        self.assertEqual(["mattpocock"] * 3, [found["adapter"] for found in result.json["sets"]])
        stats = self.run_estimate("doc-stats", ".scratch/parser/spec.md")
        self.assertEqual(EXIT_OK, stats.code, stats.err)
        self.assertIn("adapters[broken]", stats.err)

    def test_read_save_of_a_plain_feature_and_report_work_with_a_bad_profile(self):
        done = self.commit("feat(EX-1): export", {"src/export.py": "x = 1\n"})
        self.seed(document(new_feature("Shipped", id="EX-1", status="delivered", updatedStoryPoints=2,
                                       git={"commits": 1, "linesAdded": 1, "linesRemoved": 0},
                                       sources={"docs": [], "files": [], "commits": [done], "sessions": []})))
        self.settings([{"name": "broken", "docs": "nope"}])
        for argv in (("read",), ("report", "--out", self.path("out.html"))):
            result = self.run_estimate(*argv)
            self.assertEqual(EXIT_OK, result.code, (argv, result.err))
            self.assertNotIn("adapters[broken]", result.err)
        saved = self.run_estimate("save", json.dumps({"name": "Export", "description": "PDF export", "effort": "x"}))
        self.assertEqual(EXIT_OK, saved.code, saved.err)

    def test_no_command_writes_a_foreign_document(self):
        paths = self.install("superpowers") + self.install("mattpocock")
        self.commit("docs")

        def snapshot():
            return {path: pathlib.Path(self.path(path)).read_bytes() for path in paths}

        before = snapshot()
        self.run_estimate("find-sets")
        for path in paths:
            self.run_estimate("doc-stats", path)
        self.assertEqual(before, snapshot())
