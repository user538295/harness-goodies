"""Project detector (contract C2): what a run knows about the project before scoring. It reads the folder tree without
following links, in chunks, and `personal_data` is always False."""
import codecs
import os
import stat
from dataclasses import dataclass
from typing import Optional, Tuple

from scoring.errors import ProjectError

SKIPPED_FOLDERS = frozenset({
    ".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".idea", ".tox", "target", "vendor", "bin", "obj",
    ".next", "coverage", "htmlcov", "pods", ".gradle"})
LANGUAGES = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".mts": "TypeScript", ".cts": "TypeScript", ".java": "Java", ".kt": "Kotlin",
    ".kts": "Kotlin", ".go": "Go", ".rs": "Rust", ".rb": "Ruby", ".php": "PHP", ".cs": "C#", ".c": "C", ".h": "C",
    ".cc": "C++", ".cpp": "C++", ".cxx": "C++", ".hpp": "C++", ".hh": "C++", ".swift": "Swift", ".sh": "Shell",
    ".sql": "SQL", ".scala": "Scala", ".dart": "Dart", ".ex": "Elixir", ".exs": "Elixir", ".lua": "Lua",
    ".m": "Objective-C", ".mm": "Objective-C", ".fs": "F#", ".fsx": "F#", ".hs": "Haskell", ".groovy": "Groovy",
    ".r": "R", ".jl": "Julia", ".clj": "Clojure", ".erl": "Erlang", ".pl": "Perl", ".vb": "Visual Basic",
}
WEB_UI_EXTENSIONS = frozenset({".html", ".css", ".scss"})
NATIVE_UI_EXTENSIONS = frozenset({".xaml", ".storyboard", ".xib", ".razor", ".erb", ".jsx", ".tsx", ".vue", ".svelte"})
REPORT_FOLDERS = frozenset({"docs", "doc", "_static", "htmlcov", "coverage", "site"})
ANDROID_RESOURCES_FOLDER = "res"
ANDROID_LAYOUT_PREFIX = "layout"
ANDROID_LAYOUT_EXTENSION = ".xml"
DATABASE_EXTENSIONS = frozenset({".sql", ".prisma"})
DATABASE_FOLDERS = frozenset({"migrations", "db", "database"})
API_FOLDERS = frozenset({"routes", "controllers", "endpoints"})
API_EXTENSIONS = frozenset({".proto", ".graphql", ".gql"})
API_SPEC_PREFIXES = ("openapi", "swagger")
API_SPEC_EXTENSIONS = frozenset({".json", ".yaml", ".yml"})
TEST_FOLDERS = frozenset({"test", "tests", "__tests__", "spec"})
TEST_FOLDER_SUFFIX = "tests"  # FooTests, Foo.Tests
TEST_FILE_PREFIX = "test_"
TEST_NAME_SUFFIXES = ("_test", "_tests")
TEST_CASE_SUFFIXES = ("Test", "Tests")  # FooTest.java, FooTests.swift
TEST_INFIXES = (".test.", ".spec.")
CHARS_PER_TOKEN = 4  # the usual rough estimate for source text
CHUNK_BYTES = 64 * 1024
NULL_BYTE = b"\x00"
NEWLINE_BYTE = b"\n"
GIT_HEAD_COMMAND = ["git", "rev-parse", "HEAD"]


@dataclass(frozen=True)
class Layers:
    ui: bool
    database: bool
    api: bool
    tests: bool
    personal_data: bool


@dataclass(frozen=True)
class Size:
    files: int
    lines: int
    estimated_tokens: int


@dataclass(frozen=True)
class ProjectProfile:
    name: str
    commit: Optional[str]
    languages: Tuple[str, ...]
    layers: Layers
    size: Size


def detect(project_path, environment):
    """Reads the folder tree and, through `environment.run`, the git commit; a folder outside git has no commit.
    Links, special files and unreadable files are skipped. Raises ProjectError when the path is not a folder."""
    root = os.path.abspath(project_path)
    if not os.path.isdir(root):
        raise ProjectError("project path %s is not a folder" % project_path)
    languages, found = set(), set()
    files = lines = characters = 0
    for folder, subfolders, names in os.walk(root):
        subfolders[:] = [name for name in subfolders if _walkable(folder, name)]
        parts = {part.lower() for part in os.path.relpath(folder, root).split(os.sep)}
        for name in names:
            counted = _count(os.path.join(folder, name))
            if counted is None:
                continue
            files += 1
            lines += counted[0]
            characters += counted[1]
            extension = os.path.splitext(name)[1].lower()
            if extension in LANGUAGES:
                languages.add(LANGUAGES[extension])
            found.update(_layers_of(name, extension, parts))
    layers = Layers(ui="ui" in found, database="database" in found, api="api" in found, tests="tests" in found,
                    personal_data=False)
    return ProjectProfile(os.path.basename(root), _commit(root, environment), tuple(sorted(languages)), layers,
                          Size(files, lines, characters // CHARS_PER_TOKEN))


def _walkable(folder, name):
    return name.lower() not in SKIPPED_FOLDERS and not os.path.islink(os.path.join(folder, name))


def _count(path):
    """(lines, characters) of a readable regular text file; None for a link, special, unreadable or binary file."""
    try:
        if not stat.S_ISREG(os.lstat(path).st_mode):
            return None
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        newlines = characters = 0
        last = NEWLINE_BYTE
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(CHUNK_BYTES), b""):
                if NULL_BYTE in chunk:
                    return None
                newlines += chunk.count(NEWLINE_BYTE)
                characters += len(decoder.decode(chunk))
                last = chunk[-1:]
        characters += len(decoder.decode(b"", final=True))
    except OSError:
        return None
    return newlines + (last != NEWLINE_BYTE), characters


def _layers_of(name, extension, folders):
    lowered = name.lower()
    stem = os.path.splitext(name)[0]
    if extension in NATIVE_UI_EXTENSIONS or (extension in WEB_UI_EXTENSIONS and not folders & REPORT_FOLDERS) or (
            extension == ANDROID_LAYOUT_EXTENSION and ANDROID_RESOURCES_FOLDER in folders
            and any(part.startswith(ANDROID_LAYOUT_PREFIX) for part in folders)):
        yield "ui"
    if extension in DATABASE_EXTENSIONS or folders & DATABASE_FOLDERS:
        yield "database"
    if (extension in API_EXTENSIONS or folders & API_FOLDERS or (
            lowered.startswith(API_SPEC_PREFIXES) and extension in API_SPEC_EXTENSIONS)):
        yield "api"
    if (folders & TEST_FOLDERS or any(part.endswith(TEST_FOLDER_SUFFIX) for part in folders)
            or lowered.startswith(TEST_FILE_PREFIX) or stem.lower().endswith(TEST_NAME_SUFFIXES)
            or stem.endswith(TEST_CASE_SUFFIXES) or any(infix in lowered for infix in TEST_INFIXES)):
        yield "tests"


def _commit(root, environment):
    result = environment.run(GIT_HEAD_COMMAND, root)
    commit = result.stdout.strip()
    return commit if result.code == 0 and commit else None
