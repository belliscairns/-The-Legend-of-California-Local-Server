"""Which tests touch a module. The net under the rule "only the quick tests of what was changed". Read-only.

    python tools/tests_for.py ds/world/health.py [more files] [--depth N] [--why] [--json] [--join]
    python tools/tests_for.py --since ../base            every file that differs from that other tree
    python tools/tests_for.py --tree PATH ...            another tree (a worker's copy, the real server)

A file is said as ds/world/health.py, ds.world.health, health.py or a whole path; a test file, a tool and a data
file (data/trade.json: the tests of the files that name it, one step further) can be asked for too. The tree is
the one given with --tree, else the one the file is in, else the folder it was started in, else the tool's own.

What comes out (stdout, one test path a line, the most direct first, so it can be piped):
  1. the test files that import the module themselves (and the test file itself, when a test file was asked for);
  2. those that reach it in two steps of imports, three ... up to --depth (2 when nothing is said). Within one
     distance: the test named after the module first, then the tests with the most different ways to it;
  3. those that only NAME it, without any chain of imports (see "By a name" below);
  4. with --join, or when ds/server.py itself was asked for: the tests that start the whole server.
Only tests/test_*.py are listed; the helpers beside them (tests/support.py, ds_test.py, ...) are walked through.
The headings and notes go to stderr, each with a "#" in front. --why adds the distance and one chain of imports to
every line (tab between the three). --json is the full answer, for a program. Nothing is imported or run, nothing
is written: every file is only read with ast, so it is safe beside a running server. Standard library only.
Exit code 0; 2 when a file that was asked for is not there (the others are still answered).

How it reads (MEASURED 24 December 2026: this server, 442 files, 2 to 4 seconds; 8 on a busy machine):
  - every .py under ds/, tests/, tools/ (and scripts/, gateway/, altaproto/ when they are there);
  - imports at the top of a file AND inside functions, "from . import x", "from .x import y", "import ds.world.x as y",
    "from tests import test_x as T", the tests' bare "import test_combat" (they put their own folder on the path);
  - importlib.import_module("...") and __import__("...") with a fixed text; with a text that is put together from
    a name that runs over a fixed list (`for name in ("company", ...)`, the server's join does this) or that is a
    fixed argument of a function of the same file (`module("events")`);
  - a file under tests/ is a shelf of helpers: what it imports only inside one of its functions is reached only by
    the tests that take that function from it (by name, also through other helpers; `import *` takes all). A test
    that takes with_env from tests/support.py is not a test of what shape() of that file imports, and a test that
    takes Clock from test_rejoin.py is not one of what a test function in there imports. In ds/ an import anywhere
    in a file counts for the whole file: there the parts call each other without naming each other.

By a name (a text search, weaker than an import, so these come after the imports):
  - the test file is named after the module (test_world_save.py for world_save.py), or has the file's name
    somewhere in its text, explanations too ("ds/world/outpost_defence.py" at the top of a test);
  - a switch: a text "ALTA_X" in the code of the module (not in its explanations) that at most 4 modules read.
    A test that has that word in a text or as a named argument (`Started(ALTA_X="1")`) is listed;
  - a command: a method `cmd_word` in the module, or one elsewhere whose body uses the module (by its import name,
    by a text that is the module's name as in `self._part("loot", ...)`, or by one of its switches). A test with a
    text that begins "/word" or "!word", or that names `cmd_word` or `.run("word")`, is listed;
  - a name that more than --common tests use (12) says little and is left out; stderr says which.

WHAT IT CANNOT SEE. ds/server.py imports nearly every part of the world when a game joins, each behind its switch.
So every test that starts the whole server may run the module, and no import says so. Chains THROUGH ds/server.py
are therefore not followed for the lists 1 and 2 (they would name the same hundred tests for every module); those
tests are the separate list 4: "always worth running after a change to the join". It is found by reading: a test is
on it when it makes a DSProtocol itself or uses something that does (new_server, Started, ...; followed by name
through the helpers). First on it are the tests that name a switch of the module, then those that take every
switch of a .bat file (test_everything and who uses its switches()), then those that also hand the server packets,
then those that the most other tests lean on.
Also not seen: a module reached only through an attribute of the server or of the world (server.trade.buy(...)),
imports by a name that is worked out while running (they are counted, --json lists them), and which switch is
really on in a test. An import is not proof of a good test. "take care" on stderr names the listed tests that
open a socket or start a program themselves (read from their code, not tried).
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
import time

JOIN = "ds/server.py"                                    # the join: what is imported from here is run when a game joins
TOPS = ("ds", "tests", "tools", "scripts", "gateway", "altaproto")
OWN_TEST = "tests/test_tests_for.py"                     # it names modules as its examples: never listed "by a name"
NOT_FEATURES = (JOIN, "ds/normal_start.py")              # they name most switches without being what the switch is for
SWITCH = re.compile(r"ALTA_[A-Z0-9_]+")
SAID = re.compile(r"\s*[/!]([a-z_]+)(?![A-Za-z0-9_/.\\])")
FILE_NAME = re.compile(r"[A-Za-z0-9_\-]+\.[A-Za-z0-9]{2,5}")
PY_NAME = re.compile(r"(?<![A-Za-z0-9_])([A-Za-z0-9_]+\.py)\b")
BAT_SET = re.compile(r'^\s*set\s+"?(ALTA_\w+)=', re.I | re.M)
OWN_SWITCH_AT_MOST = 4                                   # a switch that more modules than this read is nobody's own
SOCKETS = ("create_datagram_endpoint", "create_server", "bind")
PROGRAMS = ("Popen", "run", "call", "check_call", "check_output")


class Info:
    """What one file says, read once."""

    def __init__(self, rel: str) -> None:
        self.rel = rel
        self.edges: list[tuple] = []                     # (file it imports, line, the function it is inside or "", how)
        self.alias: dict[str, tuple] = {}                # local name -> ("mod", file) or ("name", file, its name there)
        self.computed: list[tuple] = []                  # (line, pattern): an import by a name that is worked out later
        self.switches: dict[str, int] = {}               # "ALTA_X" as a whole text in the code -> first line
        self.switch_words: dict[str, int] = {}           # "ALTA_X" anywhere in a text or as a named argument -> first line
        self.said: dict[str, int] = {}                   # "/word ..." texts, cmd_word, .run("word") -> first line
        self.commands: dict[str, dict] = {}              # declared here: word -> {"line", "usage", "names", "texts"}
        self.file_names: dict[str, int] = {}             # "trade.json", "run_server.bat" in a text -> first line
        self.defs: dict[str, dict] = {}                  # top-level name -> {"refs", "calls", "local", "flags"}
        self.py_names: dict[str, int] = {}               # a test's whole text, explanations too: "world_save.py" -> first line
        self.marks: list[str] = []
        self.fault = ""

    @property
    def is_test(self) -> bool:
        return self.rel.startswith("tests/test_") and self.rel.count("/") == 1


class Reader:
    """One walk over one file: imports, names, texts. (Its own short walk: ast.NodeVisitor took twice as long.)"""
    _handlers: dict[type, str] = {}
    _SKIP = (ast.expr_context, ast.operator, ast.unaryop, ast.boolop, ast.cmpop)

    def visit(self, node: ast.AST) -> None:
        kind = type(node)
        name = self._handlers.get(kind)
        if name is None:
            name = self._handlers[kind] = "" if issubclass(kind, self._SKIP) else \
                "visit_" + kind.__name__ if hasattr(self, "visit_" + kind.__name__) else "generic_visit"
        if name:
            getattr(self, name)(node)

    def generic_visit(self, node: ast.AST) -> None:
        visit = self.visit
        for field in node._fields:
            value = getattr(node, field, None)
            if type(value) is list:
                for item in value:
                    if isinstance(item, ast.AST):
                        visit(item)
            elif isinstance(value, ast.AST):
                visit(value)

    def __init__(self, web: "Web", info: Info) -> None:
        self.web, self.info = web, info
        self.inside: list[str] = []                      # the functions and classes we are in
        self.loops: dict[str, list[str]] = {}            # loop variable -> the fixed texts it runs over
        self.params: list[tuple] = []                    # (function name, its argument names) of the functions we are in
        self._enter("<top>")
        self.pending: list[tuple] = []                   # imports by a name that is an argument of a function here
        self.calls: dict[str, list] = {}                 # function name -> its calls in this file
        self.command: dict | None = None                 # the cmd_ method we are in
        self.later_part = False                          # in an f-string, behind its beginning: no command starts there
        self.packages: set[str] = set()

    # -- where we are --
    def _enter(self, top: str) -> None:
        self.top = top
        self.cur = self.info.defs.get(top)               # what the top-level name we are in uses
        if self.cur is None:
            self.cur = self.info.defs[top] = {"refs": set(), "calls": set(), "local": set(), "flags": set()}

    def read(self, tree: ast.Module) -> None:
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                self._enter(node.name)
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                self._enter(targets[0].id if len(targets) == 1 and isinstance(targets[0], ast.Name) else "<top>")
            else:
                self._enter("<top>")
            self.visit(node)
        self._enter("<top>")
        for func, param, parts, line, inside in self.pending:
            self._from_calls(func, param, parts, line, inside)

    def _where(self) -> str:
        return ".".join(self.inside)

    # -- imports --
    def _edge(self, target: str, line: int, how: str = "") -> None:
        if target != self.info.rel:
            self.info.edges.append((target, line, self._where(), how))
        for parent in self.web.packages_of(target):
            if parent != self.info.rel and parent not in self.packages:
                self.packages.add(parent)                # once for a file is enough
                self.info.edges.append((parent, line, self._where(), "its package"))

    def visit_Import(self, node: ast.Import) -> None:
        for a in node.names:
            target, rest = self.web.resolve(a.name, self.info.rel)
            if target:
                self._edge(target, node.lineno)
                if a.asname and not rest:
                    self.info.alias[a.asname] = ("mod", target)
                elif not a.asname and "." not in a.name:
                    self.info.alias[a.name] = ("mod", target)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        base = self.web.absolute(node.module or "", node.level, self.info.rel)
        if base is None:
            return
        for a in node.names:
            local = a.asname or a.name
            whole, rest = self.web.resolve(f"{base}.{a.name}" if base else a.name, self.info.rel) if a.name != "*" else (None, [])
            if whole and not rest:                       # from ds.world import health
                self._edge(whole, node.lineno)
                self.info.alias[local] = ("mod", whole)
                continue
            target, rest = self.web.resolve(base, self.info.rel) if base else (None, [])
            if target and not rest:                      # from ds.world.health import Health
                self._edge(target, node.lineno)
                if a.name != "*":
                    self.info.alias[local] = ("name", target, a.name)

    def _texts_of(self, node: ast.AST) -> tuple[list[str] | None, list | None]:
        """The names an expression can stand for, or the parts of it when a name in it is not known here."""
        def split(n: ast.AST) -> list:
            if isinstance(n, ast.Constant) and isinstance(n.value, str):
                return [n.value]
            if isinstance(n, ast.Name):
                return [("v", n.id)]
            if isinstance(n, ast.JoinedStr):
                return [x for v in n.values for x in split(v)]
            if isinstance(n, ast.FormattedValue) and n.format_spec is None:
                return split(n.value) if isinstance(n.value, ast.Name) else [("v", None)]
            if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
                return split(n.left) + split(n.right)    # "ds.world." + stem
            return [("v", None)]

        parts = split(node)
        if not any(isinstance(p, str) for p in parts) and not isinstance(node, ast.Name):
            return None, None
        out = [""]
        for p in parts:
            if isinstance(p, str):
                values = [p]
            elif p[1] == "__package__":
                values = [self.web.package_of(self.info.rel)]
            elif p[1] in self.loops:
                values = self.loops[p[1]]
            else:
                return None, parts
            out = [a + b for a in out for b in values]
        return out, None

    def _by_name(self, node: ast.Call) -> None:
        if not node.args:
            return
        names, parts = self._texts_of(node.args[0])
        if names is not None:
            for name in names:
                self._import_text(name, node.lineno, self._where())
            return
        if parts is None:
            self.info.computed.append((node.lineno, "?"))
            return
        unknown = [p[1] for p in parts if not isinstance(p, str) and p[1] != "__package__" and p[1] not in self.loops]
        if len(unknown) == 1 and unknown[0] and self.params and unknown[0] in self.params[-1][1]:
            self.pending.append((self.params[-1], unknown[0], parts, node.lineno, self._where()))
        else:
            self.info.computed.append((node.lineno, self._pattern(parts)))

    def _pattern(self, parts: list) -> str:
        return "".join(p if isinstance(p, str) else (self.web.package_of(self.info.rel) if p[1] == "__package__" else "*") for p in parts)

    def _import_text(self, name: str, line: int, where: str) -> None:
        if name.startswith("."):
            level = len(name) - len(name.lstrip("."))
            name = self.web.absolute(name.lstrip("."), level, self.info.rel) or ""
        target, rest = self.web.resolve(name, self.info.rel) if name else (None, [])
        if target and not rest:
            if target != self.info.rel:
                self.info.edges.append((target, line, where, "by its name"))
                for parent in self.web.packages_of(target):
                    if parent != self.info.rel and parent not in self.packages:
                        self.packages.add(parent)
                        self.info.edges.append((parent, line, where, "its package"))
        elif name.split(".")[0] in TOPS:
            self.info.computed.append((line, name + " (no such file)"))

    def _from_calls(self, func: tuple, param: str, parts: list, line: int, inside: str) -> None:
        """`module(name)` imports f"ds.world.{name}": the names are the fixed texts the file calls it with."""
        name, args = func
        found = False
        for call in self.calls.get(name, ()):
            value = None
            if param in args and args.index(param) < len(call.args):
                value = call.args[args.index(param)]
            for k in call.keywords:
                if k.arg == param:
                    value = k.value
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                found = True
                text = "".join(p if isinstance(p, str) else (self.web.package_of(self.info.rel) if p[1] == "__package__" else value.value) for p in parts)
                self._import_text(text, call.lineno, inside)
        if not found:
            self.info.computed.append((line, self._pattern(parts)))

    # -- functions, loops --
    def _function(self, node) -> None:
        args = [a.arg for a in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs)]
        self.cur["local"].update(args)
        for a in (node.args.vararg, node.args.kwarg):
            if a is not None:
                self.cur["local"].add(a.arg)
        was = self.command
        if node.name.startswith("cmd_") and len(node.name) > 4 and self.info.rel.startswith("ds/"):
            usage = ""
            for d in node.decorator_list:
                if isinstance(d, ast.Call) and d.args and isinstance(d.args[0], ast.Constant):
                    usage = str(d.args[0].value)
            self.command = self.info.commands.setdefault(node.name[4:], {"line": node.lineno, "usage": usage, "names": set(), "texts": set()})
        self.inside.append(node.name)
        self.params.append((node.name, args))
        self.generic_visit(node)
        self.params.pop()
        self.inside.pop()
        self.command = was

    visit_FunctionDef = visit_AsyncFunctionDef = _function

    def visit_Lambda(self, node: ast.Lambda) -> None:
        self.cur["local"].update(a.arg for a in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs))
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        for base in node.bases:
            ref = self._ref(base)
            if ref:
                self.cur["calls"].add(ref)            # a class that grows out of DSProtocol makes one too
        self.inside.append(node.name)
        self.generic_visit(node)
        self.inside.pop()

    def visit_For(self, node: ast.For) -> None:
        fixed = None
        if isinstance(node.target, ast.Name) and isinstance(node.iter, (ast.Tuple, ast.List, ast.Set)) and node.iter.elts \
                and all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in node.iter.elts):
            fixed = [e.value for e in node.iter.elts]
        if fixed is None:
            self.generic_visit(node)
            return
        was = self.loops.get(node.target.id)
        self.loops[node.target.id] = fixed
        self.generic_visit(node)
        if was is None:
            del self.loops[node.target.id]
        else:
            self.loops[node.target.id] = was

    # -- names and texts --
    @staticmethod
    def _ref(node: ast.AST) -> tuple | None:
        if isinstance(node, ast.Name):
            return ("n", node.id)
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            return ("a", node.value.id, node.attr)
        return None

    def visit_Call(self, node: ast.Call) -> None:
        f = node.func
        word = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
        if word in ("import_module", "__import__"):
            self._by_name(node)
        if isinstance(f, ast.Name):
            self.calls.setdefault(f.id, []).append(node)
        ref = self._ref(f)
        if ref:
            self.cur["calls"].add(ref)
        if isinstance(f, ast.Attribute):
            if word in SOCKETS and "socket" not in self.info.marks:
                self.info.marks.append("socket")
            if word in PROGRAMS and isinstance(f.value, ast.Name) and f.value.id == "subprocess" and "program" not in self.info.marks:
                self.info.marks.append("program")
            if word == "run" and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str) \
                    and re.fullmatch(r"[a-z_]+", node.args[0].value):
                self.info.said.setdefault(node.args[0].value, node.lineno)
        for k in node.keywords:
            if k.arg and SWITCH.fullmatch(k.arg):
                self.info.switch_words.setdefault(k.arg, node.lineno)
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:
        d = self.cur
        if isinstance(node.ctx, ast.Load):
            d["refs"].add(("n", node.id))
            if self.command is not None:
                self.command["names"].add(node.id)
            if node.id.startswith("cmd_"):
                self.info.said.setdefault(node.id[4:], node.lineno)
        elif self.top != "<top>" and self.inside:
            d["local"].add(node.id)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        d = self.cur
        if isinstance(node.value, ast.Name):
            d["refs"].add(("a", node.value.id, node.attr))
        if node.attr == "datagram_received":
            d["flags"].add("packets")
        if node.attr.startswith("cmd_"):
            self.info.said.setdefault(node.attr[4:], node.lineno)
        self.generic_visit(node)

    def visit_Expr(self, node: ast.Expr) -> None:
        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            return                                       # an explanation, not code
        self.generic_visit(node)

    def visit_JoinedStr(self, node: ast.JoinedStr) -> None:
        for i, v in enumerate(node.values):
            self.later_part = i > 0
            self.visit(v)
        self.later_part = False

    def visit_Constant(self, node: ast.Constant) -> None:
        text = node.value
        if not isinstance(text, str) or not text:
            return
        info, line = self.info, node.lineno
        if "ALTA_" in text:
            if SWITCH.fullmatch(text):
                info.switches.setdefault(text, line)
            for name in SWITCH.findall(text):
                info.switch_words.setdefault(name, line)
                if self.command is not None:
                    self.command["texts"].add(name)
        if text[0] in "/! \t" and not self.later_part:
            m = SAID.match(text)
            if m:
                info.said.setdefault(m[1], line)
        if "." in text:
            for name in FILE_NAME.findall(text):
                info.file_names.setdefault(name, line)
                if name.lower().endswith(".bat"):
                    self.cur["flags"].add("bat:" + name)
        elif self.command is not None and len(text) < 40 and text.isidentifier():
            self.command["texts"].add(text)              # self._part("loot", ...): the name of a module, perhaps


class Web:
    """Who imports whom in one tree."""

    def __init__(self, tree: str) -> None:
        self.tree = os.path.abspath(tree)
        self.files: dict[str, Info] = {}
        for top in TOPS:
            for folder, dirs, names in os.walk(os.path.join(self.tree, top)):
                dirs[:] = sorted(d for d in dirs if d != "__pycache__" and not d.startswith("."))
                for name in sorted(names):
                    if name.endswith(".py"):
                        rel = os.path.relpath(os.path.join(folder, name), self.tree).replace("\\", "/")
                        self.files[rel] = Info(rel)
        self.folders = set()
        for rel in self.files:
            while "/" in rel:
                rel = rel.rsplit("/", 1)[0]
                self.folders.add(rel)
        self.stdlib = getattr(sys, "stdlib_module_names", frozenset())
        for info in self.files.values():
            try:
                with open(os.path.join(self.tree, info.rel), encoding="utf-8-sig", errors="replace") as f:
                    text = f.read()
                if info.is_test:
                    for number, line in enumerate(text.split("\n"), 1):
                        if ".py" in line:
                            for name in PY_NAME.findall(line):
                                info.py_names.setdefault(name, number)
                Reader(self, info).read(ast.parse(text))
            except (SyntaxError, ValueError, RecursionError, OSError) as ex:
                info.fault = f"{type(ex).__name__}: {ex}"
        self.back: dict[str, list[tuple]] = {}           # file -> [(who imports it, line, inside, how)]
        for info in self.files.values():
            for target, line, inside, how in info.edges:
                self.back.setdefault(target, []).append((info.rel, line, inside, how))
        self._flagged: dict[str, set] = {}
        self._spread: dict[frozenset, set] = {}
        self._refs_done = False

    # -- names of modules --
    @staticmethod
    def package_of(rel: str) -> str:
        return os.path.dirname(rel).replace("/", ".")

    def packages_of(self, rel: str) -> list[str]:
        """The __init__.py files that are run before this file is."""
        out, folder = [], os.path.dirname(rel)
        if rel.endswith("/__init__.py"):
            folder = os.path.dirname(folder)
        while folder:
            if folder + "/__init__.py" in self.files:
                out.append(folder + "/__init__.py")
            folder = os.path.dirname(folder)
        return out

    def absolute(self, module: str, level: int, rel: str) -> str | None:
        """`from ..x import y` in the file `rel`: the whole name of x."""
        if not level:
            return module
        parts = self.package_of(rel).split(".") if self.package_of(rel) else []
        if level - 1 > len(parts):
            return None
        parts = parts[: len(parts) - (level - 1)]
        return ".".join(parts + ([module] if module else []))

    def resolve(self, name: str, rel: str) -> tuple[str | None, list[str]]:
        """The file a dotted name means for the file `rel`, and the rest of the name that is something inside it."""
        parts = [p for p in name.split(".") if p]
        if not parts:
            return None, []
        bases = [""]
        if not rel.startswith("ds/") and parts[0] not in self.stdlib:
            bases += [os.path.dirname(rel), "tests", "tools"]    # the tests put their own folder and tools/ on the path
        for base in bases:
            for k in range(len(parts), 0, -1):
                stem = "/".join(([base] if base else []) + parts[:k])
                if stem + ".py" in self.files:
                    return stem + ".py", parts[k:]
                if stem + "/__init__.py" in self.files:
                    return stem + "/__init__.py", parts[k:]
                if k == len(parts) and stem in self.folders:
                    return None, []                      # a folder without __init__.py: `from tests import test_x` asks again
        return None, parts

    # -- what a name in a file is --
    def follow(self, rel: str, name: str, depth: int = 0) -> tuple[str, str]:
        info = self.files.get(rel)
        if info is None or name in info.defs or depth > 6:
            return rel, name
        a = info.alias.get(name)
        if a and a[0] == "name":
            return self.follow(a[1], a[2], depth + 1)
        return rel, name

    def meant(self, info: Info, ref: tuple, local: set = frozenset()) -> tuple[str, str] | None:
        if ref[0] == "n":
            if ref[1] in local:
                return None
            a = info.alias.get(ref[1])
            if a:
                return self.follow(a[1], a[2]) if a[0] == "name" else None
            return (info.rel, ref[1]) if ref[1] in info.defs else None
        a = info.alias.get(ref[1])
        return self.follow(a[1], ref[2]) if a and a[0] == "mod" else None

    def _resolve_refs(self) -> None:
        if self._refs_done:
            return
        self._refs_done = True
        self.uses: dict[tuple, set] = {}                 # (file, name) -> the (file, top-level name)s that use it
        self.makes: set[tuple] = set()                   # the (file, top-level name)s that make a DSProtocol themselves
        for info in self.files.values():
            for top, d in info.defs.items():
                local = d["local"] if top != "<top>" else frozenset()
                for ref in d["refs"]:
                    m = self.meant(info, ref, local)
                    if m and m != (info.rel, top):
                        self.uses.setdefault(m, set()).add((info.rel, top))
                for ref in d["calls"]:
                    if self.meant(info, ref, local) == (JOIN, "DSProtocol"):
                        self.makes.add((info.rel, top))

    def spread(self, seeds: set) -> set:
        """The seeds and everything that uses one of them, by name, through any number of helpers."""
        self._resolve_refs()
        done, todo = set(seeds), list(seeds)
        while todo:
            for user in self.uses.get(todo.pop(), ()):
                if user not in done:
                    done.add(user)
                    todo.append(user)
        return done

    def flagged(self, flag: str) -> set:
        """The (file, name)s that carry a flag themselves or use something that does. "bat": any .bat file."""
        if flag not in self._flagged:
            if flag == "server":
                self._resolve_refs()
                seeds = set(self.makes)
            else:
                seeds = {(i.rel, top) for i in self.files.values() if i.rel.startswith("tests/") for top, d in i.defs.items()
                         if any(f == flag or f.split(":")[0] == flag for f in d["flags"])}     # what the tests do, not the server
            self._flagged[flag] = self.spread(seeds)
        return self._flagged[flag]

    # -- the tests that start the whole server --
    def join_tests(self) -> list[dict]:
        if hasattr(self, "_join_tests"):
            return self._join_tests
        makers, feeders, bats = self.flagged("server"), self.flagged("packets"), self.flagged("bat")
        by_file: dict[str, set] = {}
        for rel, top in makers:
            by_file.setdefault(rel, set()).add(top)
        out = []
        for rel in sorted(by_file):
            info = self.files[rel]
            if not info.is_test:
                continue
            starters = set()
            for top, d in info.defs.items():
                local = d["local"] if top != "<top>" else frozenset()
                for ref in d["refs"] | d["calls"]:
                    m = self.meant(info, ref, local)
                    if m == (JOIN, "DSProtocol"):
                        starters.add("DSProtocol")
                    elif m and m in makers and m[0] != rel:
                        starters.add(f"{m[1]} ({m[0]})")
            leaned = {src for src, _l, _i, _h in self.back.get(rel, ()) if src.startswith("tests/")}
            out.append({"test": rel, "starts_with": sorted(starters) or ["its own helper"],
                        "plays": any(f == rel for f, _ in feeders), "all_switches": any(f == rel for f, _ in bats),
                        "leaned_on_by": len(leaned), "marks": list(info.marks)})
        out.sort(key=lambda r: (not r["all_switches"], not r["plays"], -r["leaned_on_by"], r["test"]))
        self._join_tests = out
        return out

    def from_join(self) -> dict[str, tuple]:
        """Every file the join reaches by imports -> (steps, the first import of ds/server.py on the way)."""
        if not hasattr(self, "_from_join"):
            seen: dict[str, tuple] = {}
            todo = []
            for target, line, inside, how in self.files[JOIN].edges if JOIN in self.files else ():
                if target not in seen:
                    seen[target] = (1, (target, line, inside, how))
                    todo.append(target)
            while todo:
                nxt = []
                for x in todo:
                    for target, _l, _i, _h in self.files[x].edges:
                        if target not in seen and target != JOIN:
                            seen[target] = (seen[x][0] + 1, seen[x][1])
                            nxt.append(target)
                todo = nxt
            self._from_join = seen
        return self._from_join

    # -- switches and commands --
    def switch_readers(self) -> dict[str, list[str]]:
        if not hasattr(self, "_readers"):
            self._readers: dict[str, list[str]] = {}
            for info in self.files.values():
                if info.rel.startswith("ds/") and info.rel not in NOT_FEATURES:
                    for name in info.switches:
                        self._readers.setdefault(name, []).append(info.rel)
        return self._readers

    def own_switches(self, rel: str) -> tuple[list[str], list[str]]:
        """(the switches that are this module's own, those it reads that too many others read as well)."""
        info, readers = self.files[rel], self.switch_readers()
        if not rel.startswith("ds/"):
            return [], []
        if rel in NOT_FEATURES:
            return [], sorted(info.switches)
        own = sorted(s for s in info.switches if len(readers.get(s, ())) <= OWN_SWITCH_AT_MOST)
        return own, sorted(s for s in info.switches if s not in own)

    def commands_of(self, rel: str) -> dict[str, str]:
        """word -> why it belongs to this module."""
        info, out = self.files[rel], {}
        for word, c in info.commands.items():
            out[word] = f"declared at {rel}:{c['line']}"
        if not rel.startswith("ds/"):
            return out
        stem, own = os.path.basename(rel)[:-3], set(self.own_switches(rel)[0])
        for other in self.files.values():
            for word, c in other.commands.items():
                if word in out:
                    continue
                by = ""
                if any(other.alias.get(n) == ("mod", rel) for n in c["names"]):
                    by = "uses the module"
                elif stem in c["texts"] and stem != "__init__":
                    by = f'names "{stem}"'
                elif own & c["texts"]:
                    by = "names " + sorted(own & c["texts"])[0]
                if by:
                    out[word] = f"{other.rel}:{c['line']} {by}"
        return out

    def bat_switches(self) -> set[str]:
        if not hasattr(self, "_bat"):
            self._bat: set[str] = set()
            names = {f.split(":", 1)[1] for i in self.files.values() if i.rel.startswith("tests/")
                     for d in i.defs.values() for f in d["flags"] if f.startswith("bat:")}
            for name in names:
                inner = os.path.join(self.tree, "switches", name)     # the settings of the start file
                try:
                    with open(inner if os.path.isfile(inner) else os.path.join(self.tree, name), encoding="utf-8", errors="replace") as f:
                        self._bat |= set(BAT_SET.findall(f.read()))
                except OSError:
                    pass
        return self._bat

    # -- the answer for one file --
    def reach(self, target: str, depth: int) -> dict[str, dict]:
        """Every file that reaches the target in at most `depth` imports -> {"distance", "next", "ways", "needs"}.

        A file under tests/ is a shelf of helpers: when it imports the next file only inside one of its functions,
        the files that import IT count only if they use that function (by name, through any number of helpers).
        "needs" are those functions; None: importing the file is enough. A test that takes with_env from
        tests/support.py is not a test of what shape() of the same file imports."""
        found = {target: {"distance": 0, "next": None, "ways": set(), "needs": None}}
        todo = [target]
        for step in range(1, depth + 1):
            nxt = []
            for x in todo:
                if x == JOIN and x != target:
                    continue                             # not on through the join: see WHAT IT CANNOT SEE
                for src, line, inside, how in self.back.get(x, ()):
                    if src in found and found[src]["distance"] < step:
                        continue
                    needs, used = self._needs(src, x, inside, found[x]["needs"])
                    if needs is False:
                        continue                         # it imports the shelf and takes something else from it
                    if src not in found:
                        found[src] = {"distance": step, "next": (x, line, inside, ", ".join(w for w in (how, used) if w)),
                                      "ways": set(), "needs": needs}
                        nxt.append(src)
                    elif found[src]["needs"] is not None:
                        found[src]["needs"] = None if needs is None else found[src]["needs"] | needs
                    found[src]["ways"].add(x)
            todo = nxt
        return found

    def _needs(self, src: str, x: str, inside: str, needs_of_x) -> tuple:
        """What of `src` has to be used so that its import of `x` counts: (None: nothing, False: it does not count,
        or the (file, name)s), and a word for the chain."""
        shelf = src.startswith("tests/")
        mine = {(src, inside.split(".")[0])} if shelf and inside else None
        if needs_of_x is None:
            return mine, ""
        if not any(a[1] == x for a in self.files[src].alias.values()):
            return mine, ""                              # import *, import a.b.c: what it takes cannot be followed, so all of it
        key = frozenset(needs_of_x)
        if key not in self._spread:
            self._spread[key] = self.spread(set(key))
        users = {u for u in self._spread[key] if u[0] == src}
        if any(a[0] == "name" and self.follow(a[1], a[2]) in self._spread[key] for a in self.files[src].alias.values()):
            users |= needs_of_x                          # it takes the helper by its name: who takes it from here has it too
        if not users:
            return False, ""
        used = "uses " + ", ".join(sorted({name for _f, name in needs_of_x})[:2])
        return (None if not shelf or (src, "<top>") in users else users), used

    def chain(self, found: dict, rel: str) -> str:
        out, at = [], rel
        while found[at]["next"] is not None:
            nxt, line, inside, how = found[at]["next"]
            note = ", ".join(x for x in (f"in {inside}" if inside else "", how) if x)
            out.append(f"{at}:{line}" + (f" ({note})" if note else ""))
            at = nxt
        return " -> ".join(out + [at])

    def answer(self, target: str, depth: int, common: int, shift: int = 0, because: str = "") -> dict:
        """The tests for one file of the tree. shift: so many steps are already behind it (a data file's reader)."""
        info = self.files[target]
        stem = os.path.basename(target)[:-3]
        stem = stem[5:] if stem.startswith("test_") else stem
        found = self.reach(target, max(0, depth - shift))
        rows = []
        for rel, f in found.items():
            if not self.files[rel].is_test:
                continue
            name = os.path.basename(rel)[:-3]
            rows.append({"test": rel, "how": "import", "distance": f["distance"] + shift, "for": target, "ways": len(f["ways"]),
                         "named_after": name == "test_" + stem or name.startswith(f"test_{stem}_"),
                         "why": (because + " " if because else "") + (self.chain(found, rel) if f["distance"] else "it is the file itself"),
                         "marks": list(self.files[rel].marks)})
        rows.sort(key=lambda r: (r["distance"], not r["named_after"], -r["ways"], r["test"]))
        have = {r["test"] for r in rows}
        notes, left_out, named = [], [], []
        own, shared = self.own_switches(target)
        commands = self.commands_of(target)
        tests = [i for i in self.files.values() if i.is_test and i.rel != OWN_TEST]
        base = os.path.basename(target)
        for t in tests:
            name = os.path.basename(t.rel)[:-3]
            if t.rel not in have and not info.is_test and (name == "test_" + stem or name.startswith(f"test_{stem}_")):
                named.append({"test": t.rel, "how": "name", "for": target, "by": "its own name",
                              "why": f"{t.rel} is named after it", "marks": list(t.marks)})
        files = [] if base.startswith("__") else [base]  # __init__.py, __main__.py: whose, nobody can tell
        for kind, names in (("file", files), ("switch", own), ("command", sorted(commands))):
            for name in names:
                where = {"file": "py_names", "switch": "switch_words", "command": "said"}[kind]
                users = [(t.rel, getattr(t, where)[name]) for t in tests if name in getattr(t, where) and t.rel != target]
                if len(users) > common:
                    left_out.append(f"{kind} {'/' + name if kind == 'command' else name}: {len(users)} tests name it")
                    continue
                for rel, line in users:
                    if rel not in have:
                        what = f"/{name} ({commands[name]})" if kind == "command" else name
                        named.append({"test": rel, "how": "name", "for": target, "by": f"{kind} {name}",
                                      "why": f"{rel}:{line} names the {kind} {what}", "marks": list(self.files[rel].marks)})
        seen: dict[str, dict] = {}
        for r in named:                                  # one line for a test, all its names in it
            if r["test"] in seen:
                seen[r["test"]]["why"] += "; " + r["why"].split(" ", 1)[1]
            else:
                seen[r["test"]] = r
        named = sorted(seen.values(), key=lambda r: r["test"])
        have |= set(seen)
        via = self.from_join().get(target)
        join = {"reached": target == JOIN or via is not None, "how": "", "tests": []}
        if target == JOIN:
            join["how"] = "it is the join"
        elif via is not None:
            first, line, inside, how = via[1]
            join["how"] = f"{JOIN}:{line}" + (f" (in {inside})" if inside else "") + f" imports {first}" \
                + ("" if via[0] == 1 else f", which reaches it in {via[0] - 1} more")
        if join["reached"]:
            bat = set(own) & self.bat_switches()
            for t in self.join_tests():
                if t["test"] in have:
                    continue
                words = sorted(set(own) & set(self.files[t["test"]].switch_words))
                why = "starts the whole server with " + ", ".join(t["starts_with"][:3])
                if words:
                    why += "; names " + ", ".join(words[:3])
                elif t["all_switches"] and bat:
                    why += "; takes every switch of a .bat, " + sorted(bat)[0] + " is in it"
                if t["plays"]:
                    why += "; hands it packets"
                join["tests"].append({"test": t["test"], "how": "join", "for": target, "why": why, "marks": t["marks"],
                                      "rank": (not words, not (t["all_switches"] and bat))})
            join["tests"].sort(key=lambda r: r["rank"])   # stable: the order of join_tests() stays inside one rank
            for r in join["tests"]:
                del r["rank"]
        maybe = []
        for src in self.files.values():
            for line, pattern in src.computed:
                head = pattern.split("*")[0].rstrip(".")
                if "*" in pattern and head and target[:-3].replace("/", ".").startswith(head) and src.rel != target:
                    maybe.append(f"{src.rel}:{line}")
        if maybe:
            notes.append("imported by a name worked out while running, perhaps this file too: " + ", ".join(maybe))
        if not rows and not named:
            notes.append("NO TEST FOUND: none imports it within the distance asked for, none names it, a switch or a command of it"
                         + ("; only the whole-server tests can reach it (--join)" if join["reached"] else ""))
        return {"file": target, "tests": rows, "by_name": named, "join": join, "switches": own, "shared_switches": shared,
                "commands": commands, "left_out": left_out, "notes": notes}


# -- the command line --
def find_tree(given: str | None, files: list[str]) -> str | None:
    if given:
        return os.path.abspath(given)
    starts = [os.path.dirname(os.path.abspath(f)) for f in files if os.path.isabs(f) or os.path.exists(f)]
    starts += [os.getcwd(), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
    for start in starts:
        at = start
        for _ in range(8):
            if os.path.isdir(os.path.join(at, "ds")) and os.path.isdir(os.path.join(at, "tests")):
                return at
            if os.path.dirname(at) == at:
                break
            at = os.path.dirname(at)
    return None


def rel_of(web: Web, given: str) -> tuple[str | None, str]:
    """The file of the tree a word on the command line means, or (None, why not)."""
    text = given.replace("\\", "/")
    if os.path.isabs(given) or os.path.exists(given):    # a whole path, or one from the folder we were started in
        inside = os.path.relpath(os.path.abspath(given), web.tree).replace("\\", "/")
        if not inside.startswith(".."):
            text = inside
        else:
            parts = text.split("/")
            cut = max((i for i, p in enumerate(parts) if p in TOPS or p == "data"), default=None)
            text = "/".join(parts[cut:]) if cut is not None else text
    text = text[2:] if text.startswith("./") else text
    if text in web.files or os.path.isfile(os.path.join(web.tree, text)):
        return text, ""
    if "/" not in text and not text.endswith(".py") and text.replace(".", "/") + ".py" in web.files:
        return text.replace(".", "/") + ".py", ""        # ds.world.health
    base = os.path.basename(text if text.endswith(".py") else text + ".py")
    same = sorted(f for f in web.files if os.path.basename(f) == base) if "/" not in text else []
    if len(same) == 1:
        return same[0], ""
    return None, (f"{given}: {len(same)} files have that name: " + ", ".join(same)) if same else f"{given}: no such file in {web.tree}"


def differing(tree: str, other: str) -> tuple[list[tuple[str, str]], list[str]]:
    """(file, "changed" | "new" | "gone") for ds, tests, tools, data and the files beside them; and the folders that
    only one of the two trees has at all (a worker's copy has no gateway/): those are not compared."""
    tops = [top for top in (*TOPS, "data", "switches") if os.path.isdir(os.path.join(tree, top)) and os.path.isdir(os.path.join(other, top))]
    alone = [top + "/" for top in (*TOPS, "data", "switches") if top not in tops
             and (os.path.isdir(os.path.join(tree, top)) or os.path.isdir(os.path.join(other, top)))]

    def listing(root: str) -> dict[str, str]:
        out = {}
        for top in tops:
            for folder, dirs, names in os.walk(os.path.join(root, top)):
                dirs[:] = [d for d in dirs if d != "__pycache__" and not d.startswith(".")]
                for name in names:
                    if not name.endswith((".pyc", ".pyo")) and not private(name):
                        full = os.path.join(folder, name)
                        out[os.path.relpath(full, root).replace("\\", "/")] = full
        return out

    def private(name: str) -> bool:
        return name.startswith("saved_game") or ".private." in name      # the owner's save: never opened, never named

    def same(a: str, b: str) -> bool:
        if os.path.getsize(a) != os.path.getsize(b):
            return False
        with open(a, "rb") as fa, open(b, "rb") as fb:
            while True:
                x, y = fa.read(1 << 20), fb.read(1 << 20)
                if x != y:
                    return False
                if not x:
                    return True

    mine, theirs = listing(tree), listing(other)
    for name in os.listdir(tree):                        # beside the folders: only what both have (run_server.bat)
        if name.endswith((".bat", ".py")) and os.path.isfile(os.path.join(tree, name)) and os.path.isfile(os.path.join(other, name)):
            mine[name], theirs[name] = os.path.join(tree, name), os.path.join(other, name)
    out = [(rel, "new") for rel in mine if rel not in theirs]
    out += [(rel, "gone") for rel in theirs if rel not in mine]
    out += [(rel, "changed") for rel in mine if rel in theirs and not same(mine[rel], theirs[rel])]
    return sorted(out), alone


def readers_of(web: Web, rel: str) -> list[tuple[str, int]]:
    """The files that have the name of a data file (or a .bat) in a text of their code."""
    base = os.path.basename(rel)
    return sorted((i.rel, i.file_names[base]) for i in web.files.values() if base in i.file_names)


RANK = {"import": 0, "name": 1, "join": 2}


def best_of(answers: list[dict], with_join: bool) -> list[dict]:
    """One line for a test: its best place in any of the answers. The most direct first."""
    best: dict[str, dict] = {}
    for got in answers:
        for r in got["tests"] + got["by_name"] + (got["join"]["tests"] if with_join else []):
            was = best.get(r["test"])
            if was is None or (RANK[r["how"]], r.get("distance", 0)) < (RANK[was["how"]], was.get("distance", 0)):
                best[r["test"]] = r
    return sorted(best.values(), key=lambda r: (RANK[r["how"]], r.get("distance", 0), not r.get("named_after", False), -r.get("ways", 0),
                                                r["test"] if r["how"] != "join" else ""))      # the join list keeps its own order


def counted(answers: list[dict], with_join: bool) -> str:
    rows, n = best_of(answers, True), {}
    for r in rows:
        if r["how"] == "import":
            n[r["distance"]] = n.get(r["distance"], 0) + 1
    parts = [f"{n[d]} {'itself' if d == 0 else 'direct' if d == 1 else f'at distance {d}'}" for d in sorted(n)]
    parts.append(f"{sum(r['how'] == 'name' for r in rows)} by a name only")
    if any(got["join"]["reached"] for got in answers):
        parts.append(f"{sum(r['how'] == 'join' for r in rows)} more start the whole server" + ("" if with_join else " (--join lists them)"))
    return ", ".join(parts)


def main(argv: list[str] | None = None, web: Web | None = None) -> int:
    """The command line. `web`: a tree that was read already (a test asks many times), used when it is the tree meant."""
    p = argparse.ArgumentParser(description="Which tests touch a module: by imports, by a name, and through the join. Read-only.",
                                epilog="Example: python tools/tests_for.py ds/world/health.py --depth 1 --why")
    p.add_argument("files", nargs="*", help="ds/world/health.py, ds.world.health, health.py, a test file, a data file")
    p.add_argument("--depth", type=int, default=2, help="how many imports away at most (2)")
    p.add_argument("--why", action="store_true", help="add the distance and one chain of imports to every line")
    p.add_argument("--json", action="store_true", help="the full answer as JSON")
    p.add_argument("--since", metavar="FOLDER", help="answer for every file that differs from this other tree")
    p.add_argument("--tree", metavar="PATH", help="the server folder to read (the folder with ds/ and tests/)")
    p.add_argument("--join", action="store_true", help="also print the tests that start the whole server")
    p.add_argument("--common", type=int, default=12, help="a name that more tests than this use is left out (12)")
    a = p.parse_args(argv)
    began = time.perf_counter()
    tree = find_tree(a.tree, a.files)
    if tree is None or not os.path.isdir(os.path.join(tree, "ds")):
        print(f"tests_for: no folder with ds/ and tests/ found ({a.tree or os.getcwd()}); say --tree PATH", file=sys.stderr)
        return 2
    if not a.files and not a.since:
        p.print_usage(sys.stderr)
        return 2
    if a.since and not os.path.isdir(a.since):
        print(f"tests_for: --since {a.since}: no such folder", file=sys.stderr)
        return 2
    if web is None or os.path.normcase(web.tree) != os.path.normcase(os.path.abspath(tree)):
        web = Web(tree)
    say = [f"# tree {web.tree}: {len(web.files)} files read"]
    groups: list[tuple[str, list[dict]]] = []            # (what was asked, the answers that belong to it)
    answers: dict[str, dict] = {}
    wrong, differs = [], []

    def ask(rel: str, what: str = "") -> None:
        if rel in web.files:
            if rel not in answers:
                answers[rel] = web.answer(rel, a.depth, a.common)
                groups.append(((what + ": " if what else "") + rel, [answers[rel]]))
            return
        readers = readers_of(web, rel) if not rel.endswith(".py") else []
        got = []
        for reader, line in readers:                     # a data file: the tests of the files that name it, one step further
            key = f"{reader} (for {rel})"
            answers[key] = web.answer(reader, a.depth, a.common, 1, f"{reader}:{line} names {os.path.basename(rel)};")
            got.append(answers[key])
        names = ", ".join(r for r, _ in readers[:6]) + (", ..." if len(readers) > 6 else "")
        groups.append((f"{what + ': ' if what else ''}{rel} (not a module; named in the code of {len(readers)} file"
                       + ("" if len(readers) == 1 else "s") + (": " + names if names else "") + ")", got))

    for given in a.files:
        rel, why_not = rel_of(web, given)
        if rel is None:
            wrong.append(why_not)
        else:
            ask(rel)
    if a.since:
        differs, alone = differing(web.tree, a.since)
        say.append(f"# {len(differs)} files differ from {os.path.abspath(a.since)}"
                   + (f" (not compared, only one of the two has it: {', '.join(alone)})" if alone else ""))
        for rel, what in differs:
            if what == "gone":
                say.append(f"# gone: {rel} (not in this tree any more: look at who imported it there)")
            else:
                ask(rel, what)
    with_join = a.join or JOIN in answers
    lines = best_of(list(answers.values()), with_join)
    for title, got in groups:
        say.append(f"# {title}: " + (counted(got, with_join) if got else "nothing to go by"))
        if len(got) != 1 or got[0]["file"] != title.split(": ")[-1]:
            continue                                     # a data file: the details of its readers are in --json
        one = got[0]
        if one["join"]["how"] and one["file"] != JOIN:
            say.append(f"#   the join: {one['join']['how']}")
        if one["switches"] or one["commands"]:
            say.append("#   its switches: " + (", ".join(one["switches"]) or "none of its own")
                       + "; its commands: " + (", ".join("/" + c for c in sorted(one["commands"])) or "none"))
        say += [f"#   left out, too common: {x}" for x in one["left_out"]] + [f"#   note: {x}" for x in one["notes"]]
    marked = [f"{r['test']} ({', '.join(r['marks'])})" for r in lines if r["marks"]]
    if marked:
        say.append("# take care (socket: opens one itself; program: starts one itself): " + ", ".join(marked))
    unread = [f"{i.rel}: {i.fault}" for i in web.files.values() if i.fault]
    say += [f"# could not be read, so its imports are missing: {x}" for x in unread]
    computed = [{"file": i.rel, "line": line, "pattern": pattern} for i in web.files.values() for line, pattern in i.computed]
    say.append(f"# not seen: chains through {JOIN} ({len(web.join_tests())} tests start the whole server: --join); {len(computed)} imports "
               "by a name worked out while running; what a test reaches through server.x or world.x")
    say += [f"# NOT FOUND: {x}" for x in wrong]
    say.append(f"# {time.perf_counter() - began:.1f} s")
    if a.json:
        json.dump({"tree": web.tree, "depth": a.depth, "files_read": len(web.files), "asked": [title for title, _ in groups],
                   "differs": [{"file": rel, "what": what} for rel, what in differs],
                   "tests": [{k: v for k, v in r.items() if k != "named_after"} for r in lines],
                   "answers": answers, "join_tests": web.join_tests(), "computed_imports": computed, "unread": unread,
                   "not_found": wrong,
                   "cannot_see": [f"chains of imports through {JOIN}: see join_tests, always worth running after a change to the join",
                                  "a module reached only through an attribute of the server or the world",
                                  "imports by a name that is worked out while running: computed_imports",
                                  "which switch is really on in a test"],
                   "seconds": round(time.perf_counter() - began, 2)}, sys.stdout, indent=1, default=sorted)
        print()
    else:
        sys.stderr.write("\n".join(say) + "\n")
        sys.stderr.flush()
        for r in lines:
            print(f"{r['test']}\t{r.get('distance', r['how'])}\t{r['why']}" if a.why else r["test"])
    return 2 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
