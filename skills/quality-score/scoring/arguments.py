"""The command line of `quality_score.py`: `detect [PATH]`, `plan [PATH]`, `validate --work-dir DIR RESULT...` and
`build --work-dir DIR RESULT... [--rescore RESULT...] [--online]`; `--online` is the opt-in for online dependency lookups."""
from dataclasses import dataclass
from typing import Tuple

CURRENT_FOLDER = "."
WORK_DIR_OPTION = "--work-dir"
RESCORE_OPTION = "--rescore"
ONLINE_OPTION = "--online"
PATH_COMMANDS = ("detect", "plan")
RESULT_COMMANDS = ("validate", "build")
USAGE = ("usage: quality_score.py detect [PATH] | plan [PATH] | validate --work-dir DIR RESULT.json... | "
         "build --work-dir DIR RESULT.json... [--rescore RESULT.json...] [--online]")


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


def parse(argv) -> Invocation:
    if not argv or argv[0] not in PATH_COMMANDS + RESULT_COMMANDS:
        raise ArgumentError(USAGE)
    command, rest = argv[0], list(argv[1:])
    if command in PATH_COMMANDS:
        if len(rest) > 1 or (rest and rest[0].startswith("--")):
            raise ArgumentError(USAGE)
        return Invocation(command, rest[0] if rest else CURRENT_FOLDER)
    return _parse_results(command, rest)


def _parse_results(command, rest):
    work_dir, results, rescores, target, online = "", [], [], None, False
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
        elif word.startswith("--"):
            raise ArgumentError("unknown option %s" % word)
        else:
            (results if target is None else target).append(word)
        index += 1
    if not work_dir:
        raise ArgumentError("%s is required" % WORK_DIR_OPTION)
    if not results:
        raise ArgumentError("give at least one result file")
    return Invocation(command, work_dir=work_dir, results=tuple(results), rescores=tuple(rescores), online=online)
