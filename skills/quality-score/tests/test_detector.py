import os
import subprocess
import tempfile
import unittest
from unittest import mock

from scoring.detector import detect
from scoring.errors import ProjectError
from scoring.environment import Environment, ProcessResult
from tests.support import make_files


GIT_IDENTITY = ("-c", "user.name=Detector Test", "-c", "user.email=detector@example.invalid")


def git(repo, *arguments):
    return subprocess.run(["git", *GIT_IDENTITY, *arguments], cwd=repo, check=True, capture_output=True, text=True).stdout


def failing_git(argv, cwd):
    return ProcessResult(128, "", "fatal: not a git repository")


class DetectorTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.sandbox = folder.name
        self.root = os.path.join(folder.name, "my-shop")
        os.mkdir(self.root)
        self.env = Environment(run=failing_git)


class DetectTests(DetectorTestCase):
    def test_detect_names_project_from_folder(self):
        self.assertEqual("my-shop", detect(self.root, self.env).name)
        self.assertEqual("my-shop", detect(self.root + os.sep, self.env).name)

    def test_detect_languages_and_layers_from_file_tree(self):
        make_files(self.root, {
            "src/app.py": "print(1)\n", "web/index.tsx": "x\n", "web/style.css": "a{}\n", "db/001_init.sql": "select 1;\n",
            "src/routes/users.py": "x\n", "tests/test_app.py": "x\n", "node_modules/lib/index.js": "x\n"})
        profile = detect(self.root, self.env)
        self.assertEqual(("Python", "SQL", "TypeScript"), profile.languages)
        self.assertTrue(all([profile.layers.ui, profile.layers.database, profile.layers.api, profile.layers.tests]))
        self.assertTrue(profile.layers.personal_data)  # routes/users.py

    def test_detect_plain_library_has_no_layers(self):
        make_files(self.root, {"lib/core.py": "x = 1\n"})
        layers = detect(self.root, self.env).layers
        self.assertFalse(any([layers.ui, layers.database, layers.api, layers.tests, layers.personal_data]))

    def test_detect_size_counts_files_lines_and_tokens(self):
        make_files(self.root, {"a.py": "one\ntwo\n", "b.py": "x" * 40 + "\n", "logo.png": "\x00\x01binary", ".git/HEAD": "ref\n"})
        size = detect(self.root, self.env).size
        self.assertEqual(2, size.files)  # the binary is not counted
        self.assertEqual(3, size.lines)
        self.assertEqual((8 + 41) // 4, size.estimated_tokens)

    def test_detect_git_and_non_git_project(self):
        make_files(self.root, {"a.py": "x\n"})
        self.assertIsNone(detect(self.root, self.env).commit)
        git = Environment(run=lambda argv, cwd: ProcessResult(0, "abc123\n", ""))
        self.assertEqual("abc123", detect(self.root, git).commit)
        missing = Environment(run=lambda argv, cwd: ProcessResult(127, "", "no git"))
        self.assertIsNone(detect(self.root, missing).commit)

    def test_detect_real_git_and_plain_folder(self):
        make_files(self.root, {"a.py": "x\n"})
        with mock.patch.dict(os.environ, {"GIT_CEILING_DIRECTORIES": self.sandbox}):
            self.assertIsNone(detect(self.root, Environment()).commit)
            git(self.root, "init", "-q", "-b", "main")
            git(self.root, "add", "-A")
            git(self.root, "commit", "-q", "-m", "first")
            head = git(self.root, "rev-parse", "HEAD").strip()
            self.assertEqual(head, detect(self.root, Environment()).commit)

    def test_detect_line_without_trailing_newline_counts(self):
        make_files(self.root, {"a.py": "one\ntwo", "b.py": "", "c.py": "x\n"})
        self.assertEqual(3, detect(self.root, self.env).size.lines)

    def test_detect_counts_across_chunk_boundaries(self):
        make_files(self.root, {"a.py": "é" * 70000 + "\nz"})
        size = detect(self.root, self.env).size
        self.assertEqual(2, size.lines)
        self.assertEqual(70002 // 4, size.estimated_tokens)

    def test_detect_personal_data_flag(self):
        make_files(self.root, {"src/math.py": "x\n", "src/Parser.java": "x\n"})
        self.assertFalse(detect(self.root, self.env).layers.personal_data)
        for relative in ("src/customers.py", "models/UserProfile.java", "legal/gdpr/notes.txt", "db/patient_records.sql", "app/signup/form.ts"):
            with self.subTest(relative=relative):
                other = os.path.join(self.sandbox, "pd-" + relative.replace("/", "-"))
                make_files(other, {relative: "x\n"})
                self.assertTrue(detect(other, self.env).layers.personal_data)

    def test_detect_personal_data_matches_whole_words_only(self):
        make_files(self.root, {"src/username_parser.py": "x\n", "src/emailer.py": "x\n", "src/superuserless.py": "x\n"})
        self.assertFalse(detect(self.root, self.env).layers.personal_data)

    def test_detect_monorepo_is_one_project_with_every_language_and_layer(self):
        make_files(self.root, {"services/api/main.go": "x\n", "services/api/routes/a.go": "x\n", "web/app/App.tsx": "x\n",
                               "tools/build.py": "x\n", "db/migrations/001.sql": "x\n", "web/app/App.test.tsx": "x\n"})
        profile = detect(self.root, self.env)
        self.assertEqual("my-shop", profile.name)
        self.assertEqual(("Go", "Python", "SQL", "TypeScript"), profile.languages)
        self.assertTrue(all([profile.layers.ui, profile.layers.database, profile.layers.api, profile.layers.tests]))

    def test_detect_matches_folder_names_case_insensitively(self):
        make_files(self.root, {"App.Tests/Case.cs": "x\n", "Db/Migrations/001.cs": "x\n", "Web/Controllers/Home.cs": "x\n",
                               "Node_Modules/lib/a.py": "x\n", "Target/gen.py": "x\n"})
        profile = detect(self.root, self.env)
        self.assertTrue(all([profile.layers.tests, profile.layers.database, profile.layers.api]))
        self.assertEqual(3, profile.size.files)

    def test_detect_tests_by_name_not_substring(self):
        make_files(self.root, {"src/contest_runner.py": "x\n", "src/latest.py": "x\n", "src/attestation.py": "x\n"})
        self.assertFalse(detect(self.root, self.env).layers.tests)
        for name in ("test_a.py", "a_test.go", "a.spec.ts", "FooTests.swift"):
            with self.subTest(name=name):
                other = os.path.join(self.sandbox, "other-" + name)
                make_files(other, {"src/" + name: "x\n"})
                self.assertTrue(detect(other, self.env).layers.tests)

    def test_detect_ui_ignores_report_folders_and_api_needs_server_side_signs(self):
        make_files(self.root, {"docs/index.html": "x\n", "htmlcov/a.css": "x\n", "src/api/client.py": "x\n"})
        layers = detect(self.root, self.env).layers
        self.assertFalse(layers.ui or layers.api)
        make_files(self.root, {"res/layout/main.xml": "x\n", "schema/api.proto": "x\n"})
        layers = detect(self.root, self.env).layers
        self.assertTrue(layers.ui and layers.api)

    def test_detect_does_not_follow_links(self):
        outside = os.path.join(self.sandbox, "outside")
        make_files(outside, {"secret.py": "a\nb\nc\n"})
        make_files(self.root, {"a.py": "x\n"})
        os.symlink(os.path.join(outside, "secret.py"), os.path.join(self.root, "link.py"))
        os.symlink("/dev/zero", os.path.join(self.root, "zero.py"))
        os.symlink(outside, os.path.join(self.root, "linked-folder"))
        size = detect(self.root, self.env).size
        self.assertEqual((1, 1), (size.files, size.lines))

    def test_detect_skips_unreadable_broken_and_special_files(self):
        make_files(self.root, {"a.py": "x\n", "locked.py": "x\n"})
        os.symlink(os.path.join(self.root, "missing"), os.path.join(self.root, "broken.py"))
        os.mkfifo(os.path.join(self.root, "pipe.py"))
        locked = os.path.join(self.root, "locked.py")
        os.chmod(locked, 0)
        self.addCleanup(os.chmod, locked, 0o600)
        self.assertEqual(1 + os.access(locked, os.R_OK), detect(self.root, self.env).size.files)

    def test_detect_rejects_missing_path_and_file_path(self):
        make_files(self.root, {"a.py": "x\n"})
        for path in (os.path.join(self.root, "nope"), os.path.join(self.root, "a.py")):
            with self.subTest(path=path), self.assertRaises(ProjectError):
                detect(path, self.env)


if __name__ == "__main__":
    unittest.main()
