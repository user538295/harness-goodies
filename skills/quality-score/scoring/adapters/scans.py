"""Signal scans for the AI slop item (contract C1): counts of unresolvable imports and of stub markers. They are evidence for the judge, not
scores. They read source text only (Python through `ast`, other languages through line patterns) and run no project code. A count is a
signal, never a verdict: an import is unresolvable only when it is not standard library, not in the project, not installed where this skill
runs and not declared in a manifest, and an import guarded by try/except ImportError is optional by design and left out. Imports are checked
in Python and in JavaScript/TypeScript; other languages have no import check."""
import ast
import importlib.util
import json
import os
import posixpath
import re
import sys
from dataclasses import dataclass
from typing import Callable, Iterable, List, Optional, Set, Tuple

from scoring.detector import LANGUAGES, walk_text_files

UNRESOLVABLE_IMPORTS = "unresolvable imports"
STUB_MARKERS = "stub markers"
MAX_EVIDENCE = 5  # file:line entries kept per signal
PYTHON_EXTENSION = ".py"
SCRIPT_EXTENSIONS = frozenset({".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"})
# what an import of a script module may leave out, and the source extensions a built name (`./x.js`) may stand for
RESOLVE_EXTENSIONS = tuple(sorted(SCRIPT_EXTENSIONS)) + (".json", ".d.ts")
BUILT_TO_SOURCE = {".js": (".ts", ".tsx"), ".jsx": (".tsx",), ".mjs": (".mts",), ".cjs": (".cts",)}
INDEX = "index"
PYTHON_MANIFESTS = frozenset({"pyproject.toml", "setup.py", "setup.cfg", "pipfile"})
PYTHON_MANIFEST_PREFIX = "requirements"
PACKAGE_MANIFEST = "package.json"
DEPENDENCY_SECTIONS = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")
CONFIG_FILES = frozenset({"tsconfig.json", "jsconfig.json"})
NODE_BUILTINS = frozenset(
    "assert async_hooks buffer child_process cluster console constants crypto dgram diagnostics_channel dns domain events fs http http2 https "
    "inspector module net os path perf_hooks process punycode querystring readline repl stream string_decoder sys timers tls trace_events tty "
    "url util v8 vm wasi worker_threads zlib test".split())
SCHEME_MARK = ":"  # node:fs, bun:test, data:, https: and the like name no installable package
ALIAS_PREFIXES = ("@/", "~/", "#", "$")  # conventional path-alias starts that no manifest declares
NODE_MODULES = "node_modules"
SCOPE_MARK = "@"
PARENT = ".."
IMPORT_ERRORS = frozenset({"ImportError", "ModuleNotFoundError", "Exception", "BaseException"})
STUB_DECORATORS = frozenset({"abstractmethod", "overload"})
STUB_CLASS_BASES = frozenset({"Protocol"})
# `sys.stdlib_module_names` exists from Python 3.10; before it the standard library is found by `_installed` like any installed module
STDLIB_MODULES = getattr(sys, "stdlib_module_names", frozenset())
SCRIPT_IMPORT = re.compile(r"""(?:\bfrom\s+|\bimport\s+|\brequire\s*\(\s*|\bimport\s*\(\s*)(['"])([^'"\n]+)\1""")
SCRIPT_COMMENT_STARTS = ("//", "*", "/*")
CONFIG_BASE_URL = re.compile(r'"baseUrl"\s*:\s*"([^"]+)"')
CONFIG_PATHS_BLOCK = re.compile(r'"paths"\s*:\s*\{(.*?)\}', re.DOTALL)
CONFIG_PATH_KEY = re.compile(r'"([^"]+)"\s*:')
WILDCARD = "*"
NAME_SEPARATORS = re.compile(r"[-_.]+")
STUB_LINE = re.compile(
    r"\b(?:TODO|FIXME)\b"
    r"|\braise\s+NotImplementedError\b"
    r"|\b(?:todo|unimplemented)!\s*[(\[{]"
    r"|(?i:\bnot\s+(?:yet\s+)?implemented\b|\bimplement\s+me\b|\byour\s+code\s+here\b)")


@dataclass(frozen=True)
class SignalCount:
    name: str
    count: int
    evidence: Tuple[str, ...]


def _texts(project_path, wanted: Callable[[str], bool]) -> Iterable[Tuple[str, str]]:
    """(relative '/'-path, text) of every readable text file whose name `wanted` accepts, in the walker's order."""
    for folder, name, _ in walk_text_files(project_path):
        if wanted(name):
            path = os.path.join(folder, name)
            try:
                with open(path, encoding="utf-8", errors="replace") as handle:
                    yield os.path.relpath(path, project_path).replace(os.sep, "/"), handle.read()
            except OSError:
                continue


def _extension(name):
    return os.path.splitext(name)[1].lower()


def _signal(name, hits: List[str]) -> SignalCount:
    return SignalCount(name, len(hits), tuple(hits[:MAX_EVIDENCE]))


def _name_of(node) -> Optional[str]:
    """The last name of a decorator, base class or exception reference: `a.b` -> b, `f(x)` -> f, `P[T]` -> P."""
    if isinstance(node, ast.Call):
        return _name_of(node.func)
    if isinstance(node, ast.Subscript):
        return _name_of(node.value)
    return node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else None


# ---------------------------------------------------------------------------------------------------- stub markers

def _is_stub_body(body) -> bool:
    statements = body[1:] if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
        and isinstance(body[0].value.value, str) else body
    if len(statements) != 1:
        return False
    only = statements[0]
    return isinstance(only, ast.Pass) or (isinstance(only, ast.Expr) and isinstance(only.value, ast.Constant) and only.value.value is Ellipsis)


def _stub_function_lines(tree) -> List[int]:
    """Lines of functions whose whole body is `pass` or `...`; abstract methods, overloads and protocol members are meant to be bodyless."""
    lines: List[int] = []

    def visit(node, in_protocol):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                visit(child, any(_name_of(base) in STUB_CLASS_BASES for base in child.bases))
                continue
            if (isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and not in_protocol and _is_stub_body(child.body)
                    and not any(_name_of(decorator) in STUB_DECORATORS for decorator in child.decorator_list)):
                lines.append(child.lineno)
            visit(child, in_protocol)

    visit(tree, False)
    return lines


def _parse(text):
    try:
        return ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return None


def scan_stub_markers(project_path: str) -> SignalCount:
    """Counts stub markers in the project's source files: TODO/FIXME, `raise NotImplementedError`, "not implemented", `todo!()`, and Python
    functions whose whole body is `pass` or `...`."""
    hits: List[str] = []
    for relative, text in _texts(project_path, lambda name: _extension(name) in LANGUAGES):
        lines = {number for number, line in enumerate(text.splitlines(), 1) if STUB_LINE.search(line)}
        if _extension(relative) == PYTHON_EXTENSION:
            tree = _parse(text)
            lines.update([] if tree is None else _stub_function_lines(tree))
        hits.extend("%s:%d" % (relative, number) for number in sorted(lines))
    return _signal(STUB_MARKERS, hits)


# ------------------------------------------------------------------------------------------- unresolvable imports

class _Manifests:
    """What the project declares, gathered once: Python manifests' text, local Python module names, package.json dependency names and
    the path aliases and base folders of tsconfig/jsconfig."""

    def __init__(self, project_path):
        self.root = project_path
        self.local_modules: Set[str] = set()
        self.packages: Set[str] = set()
        self.alias_keys: List[str] = []
        self.base_folders: List[str] = []
        parts = []
        for relative, text in _texts(project_path, self._relevant):
            name = posixpath.basename(relative).lower()
            if name == PACKAGE_MANIFEST:
                self._add_package_manifest(text)
            elif name in CONFIG_FILES:
                self._add_config(relative, text)
            elif _extension(name) == PYTHON_EXTENSION:
                self.local_modules.update(relative[:-len(PYTHON_EXTENSION)].split("/"))
                if name in PYTHON_MANIFESTS:
                    parts.append(text)
            else:
                parts.append(text)
        self.python_text = _normalize("\n".join(parts))

    @staticmethod
    def _relevant(name):
        lowered = name.lower()
        return (_extension(name) == PYTHON_EXTENSION or lowered in PYTHON_MANIFESTS or lowered.startswith(PYTHON_MANIFEST_PREFIX)
                or lowered == PACKAGE_MANIFEST or lowered in CONFIG_FILES)

    def _add_package_manifest(self, text):
        try:
            document = json.loads(text)
        except ValueError:
            return
        if not isinstance(document, dict):
            return
        if isinstance(document.get("name"), str):
            self.packages.add(document["name"])
        for section in DEPENDENCY_SECTIONS:
            if isinstance(document.get(section), dict):
                self.packages.update(document[section])

    def _add_config(self, relative, text):
        folder = posixpath.dirname(relative)
        found = CONFIG_BASE_URL.search(text)
        if found:
            self.base_folders.append(posixpath.normpath(posixpath.join(folder, found.group(1))))
        block = CONFIG_PATHS_BLOCK.search(text)
        if block:
            self.alias_keys.extend(CONFIG_PATH_KEY.findall(block.group(1)))

    def declares_python(self, top):
        return re.search(r"(?<![a-z0-9_])%s(?![a-z0-9_])" % re.escape(_normalize(top)), self.python_text) is not None

    def aliased(self, spec):
        return any(spec.startswith(key.split(WILDCARD)[0]) if WILDCARD in key else spec == key for key in self.alias_keys)


def _normalize(text):
    return NAME_SEPARATORS.sub("_", text.lower())


def _installed(top):
    try:
        return importlib.util.find_spec(top) is not None
    except (ImportError, ValueError, AttributeError):
        return False


def _guarded_import_ids(tree) -> Set[int]:
    """ids of the import statements inside a `try` whose handlers catch ImportError (or something wider), including a bare `except`."""
    guarded: Set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Try) and any(handler.type is None or _catches_import_error(handler.type) for handler in node.handlers):
            guarded.update(id(inner) for statement in node.body for inner in ast.walk(statement))
    return guarded


def _catches_import_error(handler_type):
    members = handler_type.elts if isinstance(handler_type, ast.Tuple) else [handler_type]
    return any(_name_of(member) in IMPORT_ERRORS for member in members)


def _python_import_hits(relative, tree, manifests) -> List[str]:
    guarded = _guarded_import_ids(tree)
    hits = []
    for node in ast.walk(tree):
        if id(node) in guarded:
            continue
        if isinstance(node, ast.Import):
            unresolved = [alias for alias in node.names if not _python_top_resolves(alias.name.split(".")[0], manifests)]
            hits.extend("%s:%d" % (relative, node.lineno) for _ in unresolved)
        elif isinstance(node, ast.ImportFrom):
            resolved = _relative_python_resolves(relative, node, manifests) if node.level else _python_top_resolves(node.module.split(".")[0], manifests)
            if not resolved:
                hits.append("%s:%d" % (relative, node.lineno))
    return sorted(hits, key=lambda hit: int(hit.rsplit(":", 1)[1]))


def _python_top_resolves(top, manifests):
    return top in STDLIB_MODULES or top in manifests.local_modules or _installed(top) or manifests.declares_python(top)


def _relative_python_resolves(relative, node, manifests):
    base = posixpath.dirname(relative)
    for _ in range(node.level - 1):
        base = posixpath.dirname(base)
    folder = os.path.join(manifests.root, *base.split("/")) if base else manifests.root
    if node.module is None:
        return os.path.isdir(folder)
    target = os.path.join(folder, *node.module.split("."))
    return os.path.isfile(target + PYTHON_EXTENSION) or os.path.isdir(target)


def _script_imports(text) -> Iterable[Tuple[int, str]]:
    for number, line in enumerate(text.splitlines(), 1):
        if not line.lstrip().startswith(SCRIPT_COMMENT_STARTS):
            for found in SCRIPT_IMPORT.finditer(line):
                yield number, found.group(2)


def _script_target_exists(root, relative_target) -> bool:
    """Whether the project-relative `relative_target` is a file, a file with an extension left out, or a folder with an index file."""
    if relative_target == PARENT or relative_target.startswith(PARENT + "/"):
        return False
    base = os.path.join(root, *relative_target.split("/"))
    stem, extension = os.path.splitext(base)
    candidates = [base] + [base + ending for ending in RESOLVE_EXTENSIONS] + [os.path.join(base, INDEX + ending) for ending in RESOLVE_EXTENSIONS]
    candidates += [stem + ending for ending in BUILT_TO_SOURCE.get(extension, ())]
    return any(os.path.isfile(candidate) for candidate in candidates)


def _package_name(spec):
    segments = spec.split("/")
    return "/".join(segments[:2]) if spec.startswith(SCOPE_MARK) else segments[0]


def _script_spec_resolves(relative, spec, manifests) -> bool:
    if spec.startswith("."):
        return _script_target_exists(manifests.root, posixpath.normpath(posixpath.join(posixpath.dirname(relative), spec)))
    if SCHEME_MARK in spec or spec.startswith(ALIAS_PREFIXES) or manifests.aliased(spec):
        return True
    name = _package_name(spec)
    if name in NODE_BUILTINS or name in manifests.packages:
        return True
    if any(_script_target_exists(manifests.root, posixpath.normpath(posixpath.join(base, spec))) for base in manifests.base_folders):
        return True
    folder = posixpath.dirname(relative)
    while True:  # an installed package sits in a node_modules folder of the file's folder or of one above it
        if os.path.isdir(os.path.join(manifests.root, *filter(None, [*folder.split("/"), NODE_MODULES, *name.split("/")]))):
            return True
        if not folder:
            return False
        folder = posixpath.dirname(folder)


def scan_unresolvable_imports(project_path: str) -> SignalCount:
    """Counts the imports in the project's Python and JavaScript/TypeScript files that point at nothing: no standard library, project file,
    installed or declared package, and no alias or base folder of a tsconfig/jsconfig."""
    manifests = _Manifests(project_path)
    hits: List[str] = []
    for relative, text in _texts(project_path, lambda name: _extension(name) == PYTHON_EXTENSION or _extension(name) in SCRIPT_EXTENSIONS):
        if _extension(relative) == PYTHON_EXTENSION:
            tree = _parse(text)
            hits.extend([] if tree is None else _python_import_hits(relative, tree, manifests))
        else:
            hits.extend("%s:%d" % (relative, number) for number, spec in _script_imports(text) if not _script_spec_resolves(relative, spec, manifests))
    return _signal(UNRESOLVABLE_IMPORTS, hits)
