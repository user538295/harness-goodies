"""The command line of `quality_score.py`: `detect [PATH]`, `plan [PATH]`, `validate --work-dir DIR RESULT...` and
`build --work-dir DIR RESULT... [--rescore RESULT...] [--online] [--findings REPORT] [--ocr]`; `--online` is the opt-in for online
dependency lookups, `--findings` names a saved clean-code-review report and `--ocr` runs `ocr scan` on the project: the two optional evidence
sources, neither of which is touched unless asked for. `plan [PATH] [--no-extras]` switches the extra items off for the whole run: the work
folder remembers it, so `validate` and `build` follow without being told again."""
from dataclasses import dataclass
from typing import Tuple

CURRENT_FOLDER = "."
WORK_DIR_OPTION = "--work-dir"
RESCORE_OPTION = "--rescore"
ONLINE_OPTION = "--online"
FINDINGS_OPTION = "--findings"
OCR_OPTION = "--ocr"
NO_EXTRAS_OPTION = "--no-extras"
PATH_COMMANDS = ("detect", "plan")
RESULT_COMMANDS = ("validate", "build")
USAGE = ("usage: quality_score.py detect [PATH] | plan [PATH] [--no-extras] | validate --work-dir DIR RESULT.json... | "
         "build --work-dir DIR RESULT.json... [--rescore RESULT.json...] [--online] [--findings REPORT.txt] [--ocr]")


class ArgumentError(Exception):
    """The command line is wrong."""


@dataclass(frozen=True)
class Invocation:
    command: str
    path: str = CURRENT_FOLDER
    work_dir: str = ""
    results: Tuple[str, ...] = ()
    rescores: Tuple[str, ...] = ()
    online: bool = False
    findings: str = ""
    ocr: bool = False
    no_extras: bool = False


def parse(argv) -> Invocation:
    if not argv or argv[0] not in PATH_COMMANDS + RESULT_COMMANDS:
        raise ArgumentError(USAGE)
    command, rest = argv[0], list(argv[1:])
    if command == "plan":
        no_extras = NO_EXTRAS_OPTION in rest
        paths = [word for word in rest if word != NO_EXTRAS_OPTION]
        if len(paths) > 1 or (paths and paths[0].startswith("--")):
            raise ArgumentError(USAGE)
        return Invocation(command, paths[0] if paths else CURRENT_FOLDER, no_extras=no_extras)
    if command in PATH_COMMANDS:
        if len(rest) > 1 or (rest and rest[0].startswith("--")):
            raise ArgumentError(USAGE)
        return Invocation(command, rest[0] if rest else CURRENT_FOLDER)
    return _parse_results(command, rest)


def _parse_results(command, rest):
    work_dir, results, rescores, target, online, findings, ocr = "", [], [], None, False, "", False
    index = 0
    while index < len(rest):
        word = rest[index]
        if word == WORK_DIR_OPTION:
            index += 1
            if index >= len(rest):
                raise ArgumentError("%s needs a folder" % WORK_DIR_OPTION)
            work_dir = rest[index]
        elif word == RESCORE_OPTION:
            if command != "build":
                raise ArgumentError("%s only belongs to build" % RESCORE_OPTION)
            target = rescores
        elif word == ONLINE_OPTION:
            if command != "build":
                raise ArgumentError("%s only belongs to build" % ONLINE_OPTION)
            online = True
        elif word == FINDINGS_OPTION:
            if command != "build":
                raise ArgumentError("%s only belongs to build" % FINDINGS_OPTION)
            index += 1
            if index >= len(rest):
                raise ArgumentError("%s needs a file" % FINDINGS_OPTION)
            findings = rest[index]
        elif word == OCR_OPTION:
            if command != "build":
                raise ArgumentError("%s only belongs to build" % OCR_OPTION)
            ocr = True
        elif word.startswith("--"):
            raise ArgumentError("unknown option %s" % word)
        else:
            (results if target is None else target).append(word)
        index += 1
    if not work_dir:
        raise ArgumentError("%s is required" % WORK_DIR_OPTION)
    if not results:
        raise ArgumentError("give at least one result file")
    return Invocation(command, work_dir=work_dir, results=tuple(results), rescores=tuple(rescores), online=online,
                      findings=findings, ocr=ocr)
