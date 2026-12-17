"""Project detector (contract C2): what a run knows about the project before scoring. It reads the folder tree without
following links, in chunks. `personal_data` is set when a folder or file name carries a personal-data word
(see PERSONAL_DATA_WORDS)."""
import codecs
import os
import re
import stat
from dataclasses import dataclass
from typing import Optional, Tuple

from scoring.errors import ProjectError

SKIPPED_FOLDERS = frozenset({
    ".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".idea", ".tox", "target", "vendor", "bin", "obj",
    ".next", "coverage", "htmlcov", "pods", ".gradle"})
# Files a tool wrote and nobody reads: lockfiles, minified bundles and source maps. They can run to megabytes, no judge can read them as code, and
# a lockfile is already measured by the dependency adapters, so judging leaves them out and the plan lists them.
GENERATED_NAMES = frozenset({"package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "go.sum", "package.resolved", "packages.lock.json",
                             "gradle.lockfile"})
GENERATED_SUFFIXES = (".lock", ".min.js", ".min.css", ".js.map", ".css.map")
# The HTML report a run writes beside its workbook (`quality-score-<project>-<date>.html`, see `html_report`): a run inside the project leaves it
# there, and the next run must neither judge it as the project's page nor take the project for a UI project because of it. Like the workbook,
# which is binary and so never read, it is passed over without a note.
# Only a file this tool wrote counts: its name is `quality-score-<project>-<date>[-HHMMSS][-N].html` and the page carries REPORT_MARKER near the top
# (the template emits it), so a user's own `quality-score-*.html` is still read.
REPORT_NAME = re.compile(r"^quality-score-.+-\d{4}-\d{2}-\d{2}(?:-\d{6})?(?:-\d+)?\.html$", re.IGNORECASE)
REPORT_MARKER = b'<meta name="generator" content="quality-score">'
REPORT_MARKER_SCAN_BYTES = 1024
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
PERSONAL_DATA_WORDS = frozenset({
    "user", "users", "customer", "customers", "patient", "patients", "profile", "profiles", "signup", "login", "email",
    "gdpr", "pii", "privacy", "consent", "personal"})
WORD_BOUNDARY = re.compile(r"[^A-Za-z0-9]+|(?<=[a-z0-9])(?=[A-Z])")  # separators and camelCase humps split a name into words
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
    for folder, name, counted in walk_text_files(root):
        parts = {part.lower() for part in os.path.relpath(folder, root).split(os.sep)}
        files += 1
        lines += counted[0]
        characters += counted[1]
        extension = os.path.splitext(name)[1].lower()
        if extension in LANGUAGES:
            languages.add(LANGUAGES[extension])
        found.update(_layers_of(name, extension, parts))
        if _names_personal_data(os.path.relpath(folder, root), os.path.splitext(name)[0]):
            found.add("personal_data")
    layers = Layers(ui="ui" in found, database="database" in found, api="api" in found, tests="tests" in found,
                    personal_data="personal_data" in found)
    return ProjectProfile(os.path.basename(root), _commit(root, environment), tuple(sorted(languages)), layers,
                          Size(files, lines, characters // CHARS_PER_TOKEN))


def is_generated(name):
    """Whether a file name is a lockfile, minified bundle or source map (see GENERATED_NAMES)."""
    lowered = name.lower()
    return lowered in GENERATED_NAMES or lowered.endswith(GENERATED_SUFFIXES)


def is_own_report(path):
    """Whether the file at `path` is the HTML report of an earlier run: a regular file (never a link, pipe or device, which are not opened)
    named like one (see REPORT_NAME) and carrying REPORT_MARKER."""
    if not REPORT_NAME.match(os.path.basename(path)) or not _is_regular_file(path):
        return False
    try:
        with open(path, "rb") as handle:
            return REPORT_MARKER in handle.read(REPORT_MARKER_SCAN_BYTES)
    except OSError:
        return False


def walk_text_files(root, skipped=None, generated=None, skipped_folders=None):
    """Yields (folder, name, (lines, characters)) of every readable text file under `root`, skipping SKIPPED_FOLDERS, links, generated
    files (is_generated) and the reports of earlier runs (is_own_report). The order is deterministic whatever the file system returns: folder
    by folder (a folder before its subfolders, folders compared part by part), names sorted inside a folder. When `skipped` is a list, the
    paths (relative to `root`, '/'-separated) of files and folders that exist but could not be read are appended to it, in the same order;
    `generated` collects the generated files the same way and `skipped_folders` the SKIPPED_FOLDERS found (the outermost of nested ones)."""
    found, unreadable, left_out, left_folders = [], [], [], []
    for folder, subfolders, names in os.walk(root, onerror=lambda error: unreadable.append(error.filename)):
        left_folders.extend(os.path.join(folder, name) for name in subfolders if _skipped_folder(folder, name))
        subfolders[:] = [name for name in subfolders if _walkable(folder, name)]
        for name in names:
            path = os.path.join(folder, name)
            if is_own_report(path):
                continue
            if is_generated(name):
                if _is_regular_file(path):
                    left_out.append(path)
                continue
            try:
                counted = _count(path)
            except OSError:
                unreadable.append(path)
                continue
            if counted is not None:
                found.append((_parts(root, folder), name, folder, counted))
    for _, name, folder, counted in sorted(found, key=lambda entry: entry[:2]):
        yield folder, name, counted
    if skipped is not None:
        skipped.extend(sorted(_relative(root, path) for path in unreadable))
    if generated is not None:
        generated.extend(sorted(_relative(root, path) for path in left_out))
    if skipped_folders is not None:
        skipped_folders.extend(sorted(_relative(root, path) for path in left_folders))


def _is_regular_file(path):
    """Whether `path` is a regular file: a link or special file is never listed, whatever its name."""
    try:
        return stat.S_ISREG(os.lstat(path).st_mode)
    except OSError:
        return False


def _parts(root, folder):
    relative = os.path.relpath(folder, root)
    return () if relative == os.curdir else tuple(relative.split(os.sep))


def _relative(root, path):
    return os.path.relpath(path, root).replace(os.sep, "/")


def _skipped_folder(folder, name):
    return name.lower() in SKIPPED_FOLDERS and not os.path.islink(os.path.join(folder, name))


def _walkable(folder, name):
    return name.lower() not in SKIPPED_FOLDERS and not os.path.islink(os.path.join(folder, name))


def _count(path):
    """(lines, characters) of a readable regular text file; None for a link, special or binary file. Raises OSError when
    the file cannot be read."""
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


def _names_personal_data(folder, stem):
    words = {word.lower() for word in WORD_BOUNDARY.split(os.path.join(folder, stem)) if word}
    return not words.isdisjoint(PERSONAL_DATA_WORDS)


def _commit(root, environment):
    result = environment.run(GIT_HEAD_COMMAND, root)
    commit = result.stdout.strip()
    return commit if result.code == 0 and commit else None
