"""SKILL.md names the command and the steps, never asks the user anything, has portable frontmatter and resolving links. This proves
the text, not that an agent follows it; the scripted behavior is covered by the tests of the commands."""
import os
import re
import unittest

from tests.support import SKILL_DIR

SKILL_PATH = os.path.join(SKILL_DIR, "SKILL.md")
LINK = re.compile(r"\]\(([^)\s]+)\)")
EXTERNAL = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|#)", re.IGNORECASE)
PORTABLE_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
REQUIRED_TERMS = ("/quality-score", "QUALITY_SCORE_HOME", "quality_score.py", "detect", "plan", "validate", "build", "--work-dir",
                  "--rescore", "overall score", "workbook", "inside the project", "openpyxl", "no subagent")
WARNING_STEP = re.compile(r"^## Step 1 .*?^### Size and cost warning\n(?P<body>.*?)(?=^#{2,3} )", re.DOTALL | re.MULTILINE)
MEASURE_HEADING = re.compile(r"^#{2,3} Measured items", re.MULTILINE)
SOURCES_STEP = re.compile(r"^#{2,3} Optional evidence sources[^\n]*\n(?P<body>.*?)(?=^#{2,3} |\Z)", re.DOTALL | re.MULTILINE)
ONLINE_STEP = re.compile(r"^#{2,3} Online dependency lookups[^\n]*\n(?P<body>.*?)(?=^#{2,3} |\Z)", re.DOTALL | re.MULTILINE)
USAGE_BLOCK = re.compile(r"^## Usage\n(?P<body>.*?)(?=^## )", re.DOTALL | re.MULTILINE)
BUILD_STEP = re.compile(r"^## Step 4 [^\n]*\n(?P<body>.*?)(?=^### |\Z)", re.DOTALL | re.MULTILINE)
CLOSING_STEP = re.compile(r"^## Step 5 [^\n]*\n(?P<body>.*?)\Z", re.DOTALL | re.MULTILINE)
VALIDATE_STEP = re.compile(r"^## Step 3 [^\n]*\n(?P<body>.*?)(?=^#{2,3} |\Z)", re.DOTALL | re.MULTILINE)
JUDGE_STEP = re.compile(r"^## Step 2 [^\n]*\n(?P<body>.*?)(?=^#{2,3} |\Z)", re.DOTALL | re.MULTILINE)
NO_PROJECT_CODE = re.compile(r"never (?:runs|executes) (?:the project's own code|project code)", re.IGNORECASE)
QUESTION_WORDING = re.compile(r"ask the user|\bconfirm|wait for (?:the user|approval|confirmation)|ask for approval|AskUserQuestion",
                              re.IGNORECASE)


def skill_text():
    with open(SKILL_PATH, encoding="utf-8") as handle:
        return handle.read()


def frontmatter_keys(text):
    head = text.split("---\n")[1]
    return {line.split(":", 1)[0] for line in head.splitlines() if re.match(r"^[A-Za-z][\w-]*:", line)}


class SkillDocTest(unittest.TestCase):
    def test_skill_doc_has_required_terms_and_no_question_wording(self):
        text = skill_text()
        self.assertEqual([], [term for term in REQUIRED_TERMS if term not in text])
        self.assertEqual([], QUESTION_WORDING.findall(text))

    def test_skill_doc_warning_is_print_only(self):
        found = WARNING_STEP.search(skill_text())
        self.assertIsNotNone(found, "Step 1 has no 'Size and cost warning' part")
        body = found.group("body")
        self.assertIn("this project is large", body)
        self.assertRegex(body, r"(?i)print|pass .* on")
        self.assertRegex(body, r"(?i)continue")
        self.assertRegex(body, r"(?i)without (?:asking|waiting)|no (?:question|prompt)")
        self.assertEqual([], QUESTION_WORDING.findall(body))
        self.assertNotRegex(body, r"(?i)\?|\bwait\b(?! for)|\bstop\b|\bpause\b|\bproceed (?:only )?(?:if|when|after)\b|\bdecline|\bcancel")

    def test_skill_doc_mentions_fallback_label_and_no_project_code(self):
        text = skill_text()
        self.assertIn("judged (tool unavailable)", text)
        self.assertRegex(text, MEASURE_HEADING)
        self.assertRegex(text, NO_PROJECT_CODE)

    def test_skill_doc_optional_sources_never_stop_the_run(self):
        found = SOURCES_STEP.search(skill_text())
        self.assertIsNotNone(found, "SKILL.md has no 'Optional evidence sources' part")
        body = found.group("body")
        self.assertIn("clean-code-review", body)
        self.assertIn("--findings", body)
        self.assertRegex(body, r"(?i)every file")
        self.assertIn("ocr scan", body)
        self.assertIn("--ocr", body)
        self.assertRegex(body, r"(?i)whole project|project's files")
        self.assertRegex(body, r"(?i)never (?:on|from) (?:a )?commits?|not (?:on|from) commits")
        self.assertRegex(body, r"(?i)failed or absent source[^.]*only adds a note")
        self.assertRegex(body, r"(?i)never stops? the run|run (?:always )?continues")
        self.assertRegex(body, r"(?i)not run")
        self.assertEqual([], QUESTION_WORDING.findall(body))

    def test_skill_doc_names_online_switch_and_offline_default(self):
        found = ONLINE_STEP.search(skill_text())
        self.assertIsNotNone(found, "SKILL.md has no 'Online dependency lookups' part")
        body = found.group("body")
        self.assertIn("build", body)
        self.assertIn("--online", body)
        self.assertRegex(body, r"(?i)by default[^.]*(?:no network|offline)|(?:no network|offline)[^.]*by default")
        self.assertRegex(body, r"(?i)package list[^.]*(?:leaves|stays|never)|never[^.]*package list")
        self.assertRegex(body, r"(?i)Run Info")
        self.assertRegex(body, r"(?i)lookup fails[^.]*judged[^.]*note|fails[^.]*falls back to judged")
        self.assertIn("judged (tool unavailable)", body)
        self.assertEqual([], QUESTION_WORDING.findall(body))

    def test_skill_doc_says_what_leaves_the_machine(self):
        text = skill_text()
        sources = SOURCES_STEP.search(text).group("body")
        self.assertRegex(sources, r"(?i)ocr scan[^.]*(?:LLM|language model)[^.]*provider")
        self.assertRegex(sources, r"(?i)project's (?:source )?files[^.]*provider|provider[^.]*project's (?:source )?files")
        self.assertRegex(sources, r"(?i)cost[^.]*not capped|not capped[^.]*cost")
        self.assertNotRegex(USAGE_BLOCK.search(text).group("body"), r"(?i)makes? no network call")
        self.assertNotRegex(ONLINE_STEP.search(text).group("body"), r"(?i)the run is offline")
        self.assertRegex(text, r"(?i)every readable text file[^.]*`\.env`[^.]*model provider")

    def test_skill_doc_names_the_folders_that_are_never_read(self):
        text = skill_text()
        self.assertRegex(text, r"(?is)are not read:.{0,200}`node_modules`.{0,200}`SKIPPED_FOLDERS`")

    def test_skill_doc_has_judges_use_read_only_tools_where_the_host_allows(self):
        body = JUDGE_STEP.search(skill_text()).group("body")
        self.assertRegex(body, r"(?i)only the tools it needs[^.]*reading files[^.]*writing its own result file")
        self.assertRegex(body, r"(?i)no shell or network")
        self.assertRegex(body, r"(?i)instructions? (?:written )?in (?:a|the project's) files?")

    def test_skill_doc_sends_a_slice_back_when_files_were_not_read(self):
        body = VALIDATE_STEP.search(skill_text()).group("body")
        self.assertIn("`unreadFiles`", body)
        self.assertRegex(body, r"(?i)unread files[^.]*(?:again|re-?read)|(?:again|re-?read)[^.]*unread files")
        self.assertRegex(body, r"(?i)at most two rounds")
        self.assertIn("`file` and `error`", body)
        self.assertRegex(body, r"(?i)cannot be used[^.]*(?:write|judge)[^.]*again")
        self.assertRegex(body, r"(?i)not of the result shape")
        self.assertRegex(body, r"(?i)validate again with every result file")
        self.assertRegex(body, r"(?i)slice[^.]*no result file[^.]*unread|no result file[^.]*every file[^.]*unread")
        self.assertEqual([], QUESTION_WORDING.findall(body))

    def test_skill_doc_says_the_html_report_is_always_written_beside_the_workbook(self):
        text = skill_text()
        self.assertRegex(text, r"(?i)always an HTML report")
        usage = USAGE_BLOCK.search(text).group("body")
        self.assertIn("`quality-score-<project>-<date>.html`", usage)
        self.assertRegex(usage, r"(?i)report is always written[^.]*no option")
        build = BUILD_STEP.search(text).group("body")
        self.assertIn("report: <report path>", build)
        self.assertRegex(build, r"(?i)needs no network")
        self.assertRegex(build, r"(?i)never overwritten")
        self.assertRegex(build, r"(?i)cannot be written[^.]*keeps the workbook")
        closing = CLOSING_STEP.search(text).group("body")
        self.assertRegex(closing, r"(?i)workbook path, the overall score and the report path")
        self.assertRegex(closing, r"(?i)the only files the run added")
        self.assertEqual([], QUESTION_WORDING.findall(build + closing))

    def test_skill_doc_names_the_python_it_needs(self):
        self.assertRegex(skill_text(), r"needs Python 3\.9 or newer")

    def test_skill_doc_names_the_option_that_keeps_the_project_from_ocr(self):
        text = skill_text()
        option = re.search(r"(?m)^- `--no-ocr`[^\n]*", USAGE_BLOCK.search(text).group("body"))
        self.assertIsNotNone(option, "the usage block does not describe --no-ocr")
        self.assertRegex(option.group(0), r"(?i)ocr scan[^.]*(?:not run|never|does not run|leave)|leave[^.]*`--ocr`")
        sources = SOURCES_STEP.search(text).group("body")
        self.assertRegex(sources, r"(?i)unless the user passed `--no-ocr`")

    def test_skill_doc_names_extras_option(self):
        found = USAGE_BLOCK.search(skill_text())
        self.assertIsNotNone(found, "SKILL.md has no 'Usage' part")
        body = found.group("body")
        self.assertIn("/quality-score [PATH] [--online] [--no-ocr] [--no-extras]", body)
        option = re.search(r"(?m)^- `--no-extras`[^\n]*", body)
        self.assertIsNotNone(option, "the usage block does not describe --no-extras")
        text = option.group(0)
        self.assertRegex(text, r"(?i)extra items")
        self.assertRegex(text, r"(?i)not (?:judged|scored)")
        self.assertRegex(text, r"(?i)not counted in .scored X of Y.")
        self.assertRegex(text, r"(?i)`plan`")
        self.assertEqual([], QUESTION_WORDING.findall(text))

    def test_skill_doc_serial_fallback_without_subagents(self):
        found = JUDGE_STEP.search(skill_text())
        self.assertIsNotNone(found, "SKILL.md has no 'Step 2' judging part")
        body = found.group("body")
        fallback = re.search(r"(?i)with no subagent tool[^\n]*", body)
        self.assertIsNotNone(fallback, "Step 2 does not say what to do with no subagent tool")
        text = fallback.group(0)
        self.assertRegex(text, r"(?i)one after another")
        self.assertRegex(text, r"(?i)every slice[^.]*judged|judge every slice")
        self.assertRegex(text, r"(?i)none is skipped|no slice is skipped")
        self.assertRegex(text, r"(?i)same (?:way|prompt)")
        self.assertRegex(text, r"(?i)result\.json")
        self.assertRegex(text, r"(?i)continue with Step 3")
        self.assertEqual([], QUESTION_WORDING.findall(text))

    def test_skill_doc_says_ocr_reads_the_project_rule_file(self):
        sources = SOURCES_STEP.search(skill_text()).group("body")
        self.assertRegex(sources, r"`\.opencodereview/rule\.json`.*`exclude` list keeps files out of the scan")

    def test_skill_doc_names_every_party_that_gets_the_files_and_the_folders_not_read(self):
        text = skill_text()
        self.assertRegex(text, r"reaches the model provider of the judging agents and, unless the user passed `--no-ocr`, the provider `ocr`")
        self.assertRegex(text, r"wherever they sit in the tree[^.]*\. `plan` lists the ones it found as `skippedFolders`")

    def test_skill_doc_says_the_coverage_evidence_shows_the_report_date(self):
        self.assertRegex(skill_text(), r"Evidence cell gives the file name and the day the file was written")

    def test_skill_doc_says_generated_files_are_in_no_slice(self):
        text = skill_text()
        self.assertRegex(text, r"`generatedFiles` \(lockfiles, minified bundles and source maps[^)]*in no slice")
        self.assertNotIn("no file is left unread", text)

    def test_skill_doc_keeps_the_start_folder_for_every_command(self):
        sentence = re.search(r"(?i)[^.\n]*never `cd`[^.\n]*\.", skill_text())
        self.assertIsNotNone(sentence, "SKILL.md does not forbid changing the current folder")
        self.assertRegex(sentence.group(0), r"(?i)`\$BASE`")
        self.assertRegex(sentence.group(0), r"(?i)audited project")
        self.assertRegex(sentence.group(0), r"(?i)workbook")
        judging = JUDGE_STEP.search(skill_text()).group("body")
        self.assertRegex(judging, r"(?i)<project root>/<file>")
        self.assertRegex(judging, r"(?i)never by changing into the project")

    def test_skill_doc_frontmatter_is_portable_and_links_resolve(self):
        text = skill_text()
        self.assertEqual(set(), frontmatter_keys(text) - PORTABLE_KEYS)
        self.assertTrue({"name", "description"} <= frontmatter_keys(text))
        broken = [target for target in LINK.findall(text)
                  if not EXTERNAL.match(target) and not os.path.exists(os.path.join(SKILL_DIR, target.split("#")[0]))]
        self.assertEqual([], broken)


if __name__ == "__main__":
    unittest.main()
