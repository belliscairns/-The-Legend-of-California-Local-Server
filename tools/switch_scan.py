#!/usr/bin/env python
"""Every place where the server reads an ALTA_ setting, found from the code's syntax tree (24 December 2026).

    python tools/switch_scan.py                       a short count
    python tools/switch_scan.py --json F --md F       every read: file, line, name, default, meaning, when
    python tools/switch_scan.py --table               writes the SWITCHES table at the end of ds/switches.py anew
    python tools/switch_scan.py --check               says whether that table is what --table would write (exit 1 if not)
    python tools/switch_scan.py --people F            the table for people (name, default, on in switches/base_switches.bat, what, owner)
    python tools/switch_scan.py --tree PATH ...       another copy of the server than the one this file is in

It reads the files only: nothing is imported and nothing is started. A read is `os.environ.get(...)`, `os.getenv(...)`,
`os.environ[...]`, `... in os.environ`, or a call of ds/switches.py (`switches.on`, `.text`, `.number`). A name is
followed through constants (SWITCH = "ALTA_X", SWITCH + "_BITS", another module's SWITCH) and through helper functions that
take the name as an argument (`_on("ALTA_X")`, also one helper calling another, and a name that is a parameter's default).
What it cannot follow it says so: those rows have no name.

`plan()` is what the codemod (apply_switches.py, kept with swarm 11's worker 3) does with one read; it lives here so that the
list of reads and the rewriting can never disagree about what a piece of code means."""
from __future__ import annotations

import ast
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ON = frozenset(("1", "on", "yes", "true"))               # the words of the most common helper (60 of 104 on/off tests)
OFF = frozenset(("0", "off", "no", "false"))             # with "" these are the words of the second one
READERS = ("on", "text", "number")              # the functions of ds/switches.py that read a setting
REPAIRED = ("ALTA_SAVE_WORLD",)                          # the review's fault (note 5): tested as exactly "1"
BEGIN = "# --- the table: written by tools/switch_scan.py --table, not by hand ---"
END = "# --- end of the table ---"
SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
COMPS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


class Unresolved(Exception):
    pass


def table_tree(root) -> "Tree":
    """The files the table is made from: the server, and the tools and tests that read settings of their own
    (tools/hidden_run.py hands ALTA_QA_KEYS to tests/hidden_keys.py): those names are known too."""
    return Tree(root, tuple(f for f in ("ds", "tools", "tests") if (Path(root) / f).is_dir()))


def _walk_same_scope(node):
    """The nodes of one statement that belong to the scope it stands in."""
    todo = [node]
    while todo:
        n = todo.pop()
        yield n
        for c in ast.iter_child_nodes(n):
            if not isinstance(c, SCOPES + COMPS + (ast.ClassDef,)):
                todo.append(c)


class Mod:
    """One file, parsed."""

    def __init__(self, root: Path, path: Path, world: "Tree"):
        raw = path.read_bytes()
        self.world, self.path = world, path
        self.bom = raw.startswith(b"\xef\xbb\xbf")
        self.text = (raw[3:] if self.bom else raw).decode("utf-8")
        self.rel = path.relative_to(root).as_posix()
        dotted = self.rel[:-3].replace("/", ".")
        self.package = dotted.rsplit(".", 1)[0] if "." in dotted else ""
        self.name = self.package if dotted.endswith(".__init__") else dotted
        self.tree = ast.parse(self.text)
        self.lines = self.text.split("\n")
        self.starts, at = [], 0
        for line in self.lines:
            self.starts.append(at)
            at += len(line) + 1
        self.parent, self.nodes = {}, []                 # every node once, in the order of the text
        todo = [self.tree]
        while todo:
            n = todo.pop()
            self.nodes.append(n)
            children = list(ast.iter_child_nodes(n))
            for c in children:
                self.parent[c] = n
            todo.extend(reversed(children))
        self._locals, self._said = {}, None
        self._imports()
        self._consts()
        self._defs()

    # -- where a node is in the text --
    def offset(self, line: int, col: int) -> int:
        text = self.lines[line - 1]
        if not text.isascii():
            col = len(text.encode("utf-8")[:col].decode("utf-8"))
        return self.starts[line - 1] + col

    def span(self, node) -> tuple:
        return self.offset(node.lineno, node.col_offset), self.offset(node.end_lineno, node.end_col_offset)

    def seg(self, node) -> str:
        a, b = self.span(node)
        return self.text[a:b]

    # -- names --
    def _imports(self) -> None:
        self.alias = {}                                  # local name -> (module, None) or (module, name in it)
        for n in self.nodes:
            if isinstance(n, ast.Import):
                for a in n.names:
                    if a.asname:
                        self.alias[a.asname] = (a.name, None)
                    else:
                        self.alias[a.name.split(".")[0]] = (a.name.split(".")[0], None)
            elif isinstance(n, ast.ImportFrom):
                if n.level:
                    parts = self.package.split(".") if self.package else []
                    parts = parts[:len(parts) - (n.level - 1)]
                    dotted = ".".join(parts + ([n.module] if n.module else []))
                else:
                    dotted = n.module or ""
                for a in n.names:
                    self.alias[a.asname or a.name] = (dotted, a.name)

    def _consts(self) -> None:
        count, value = Counter(), {}
        for n in self.nodes:
            if isinstance(n, ast.Global):
                for name in n.names:
                    count[name] += 5
        todo = list(self.tree.body)
        for s in todo:
            if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                count[s.name] += 1
                continue
            for n in _walk_same_scope(s):
                if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
                    count[n.id] += 1
                elif isinstance(n, (ast.Import, ast.ImportFrom)):
                    for a in n.names:
                        count[(a.asname or a.name).split(".")[0]] += 1
            if isinstance(s, ast.Assign):
                for target in s.targets:
                    if isinstance(target, ast.Name):
                        value[target.id] = s.value
                    elif isinstance(target, ast.Tuple) and isinstance(s.value, ast.Tuple) and len(target.elts) == len(s.value.elts):
                        for t, v in zip(target.elts, s.value.elts):      # SWITCH, FORM = "ALTA_A", "ALTA_B"
                            if isinstance(t, ast.Name) and not isinstance(v, ast.Starred):
                                value[t.id] = v
            elif isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Name) and s.value is not None:
                value[s.target.id] = s.value
        self.consts = {k: v for k, v in value.items() if count[k] == 1}

    def _defs(self) -> None:
        self.top, self.methods, self.nested = {}, {}, defaultdict(dict)
        for n in self.nodes:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                p = self.parent.get(n)
                if isinstance(p, ast.Module):
                    self.top[n.name] = n
                elif isinstance(p, ast.ClassDef):
                    self.methods[(p.name, n.name)] = n
                else:
                    owner = self.function_of(n)
                    if owner is not None:
                        self.nested[owner][n.name] = n

    def said(self) -> dict:
        """What the file says in words: its docstring, the docstrings in it, its comments. Read once."""
        if self._said is None:
            inner = []
            for n in self.nodes:
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    doc = ast.get_docstring(n, clean=True)
                    if doc and "ALTA_" in doc:
                        inner.append((n.name, doc))
            notes = [(i, line.split("#", 1)[1]) for i, line in enumerate(self.lines) if "#" in line and "ALTA_" in line.split("#", 1)[1]]
            self._said = {"doc": ast.get_docstring(self.tree, clean=True) or "", "inner": inner, "notes": notes}
        return self._said

    def chain(self, node) -> list:
        """The functions round a node, the nearest first. A default value or a decorator is outside its function."""
        out, cur = [], node
        while cur in self.parent:
            p = self.parent[cur]
            if isinstance(p, SCOPES):
                inside = not isinstance(cur, ast.arguments) and (isinstance(p, ast.Lambda) or cur in p.body)
                if inside:
                    out.append(p)
            cur = p
        return out

    def function_of(self, node):
        c = self.chain(node)
        return c[0] if c else None

    def class_of(self, node):
        cur = node
        while cur in self.parent:
            cur = self.parent[cur]
            if isinstance(cur, ast.ClassDef):
                return cur
        return None

    def qualname(self, node) -> str:
        names, cur = [], node
        while cur in self.parent:
            cur = self.parent[cur]
            if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.append(cur.name)
            elif isinstance(cur, ast.Lambda):
                names.append("<lambda>")
        return ".".join(reversed(names))

    @staticmethod
    def params(func) -> list:
        a = func.args
        return [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs] + [x.arg for x in (a.vararg, a.kwarg) if x]

    def locals_of(self, func) -> frozenset:
        if func not in self._locals:
            names = set(self.params(func))
            for n in ast.walk(func):
                if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
                    names.add(n.id)
                elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n is not func:
                    names.add(n.name)
                elif isinstance(n, (ast.Import, ast.ImportFrom)):
                    names.update((a.asname or a.name).split(".")[0] for a in n.names)
            self._locals[func] = frozenset(names)
        return self._locals[func]

    def shadow(self, node) -> frozenset:
        """The names that mean something local where this node stands (so not the module's constant)."""
        names, cur = set(), node
        while cur in self.parent:
            cur = self.parent[cur]
            if isinstance(cur, SCOPES):
                names |= self.locals_of(cur)
            elif isinstance(cur, COMPS):
                for g in cur.generators:
                    names.update(n.id for n in ast.walk(g.target) if isinstance(n, ast.Name))
        return frozenset(names)

    def module_of(self, name: str):
        hit = self.alias.get(name)
        if hit is None:
            return None
        dotted, inner = hit
        mods = self.world.mods
        if inner is None:
            return mods.get(dotted)
        return mods.get(f"{dotted}.{inner}" if dotted else inner)

    def const(self, name: str, seen=()):
        key = (self.name, name)
        if key in seen:
            raise Unresolved(name)
        if name in self.consts:
            return self.resolve(self.consts[name], None, frozenset(), seen + (key,))
        hit = self.alias.get(name)
        if hit and hit[1] is not None and hit[0] in self.world.mods and self.module_of(name) is None:
            return self.world.mods[hit[0]].const(hit[1], seen + (key,))
        raise Unresolved(name)

    def resolve(self, node, binds=None, shadow=None, seen=()):
        """The value of an expression made of constants only. Unresolved if it is not."""
        binds = binds or {}
        shadow = self.shadow(node) if shadow is None else shadow
        go = lambda n: self.resolve(n, binds, shadow, seen)
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            if node.id in binds:
                return binds[node.id]
            if node.id in shadow:
                raise Unresolved(node.id)
            return self.const(node.id, seen)
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            base = node.value.id
            if base in binds or base in shadow:
                raise Unresolved(base)
            other = self.module_of(base)
            if other is None:
                raise Unresolved(base)
            return other.const(node.attr, seen)
        if isinstance(node, (ast.Tuple, ast.List)):
            return tuple(go(e) for e in node.elts)
        if isinstance(node, ast.Set):
            return frozenset(go(e) for e in node.elts)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            a, b = go(node.left), go(node.right)
            if type(a) is type(b) and isinstance(a, (str, tuple)):
                return a + b
            raise Unresolved("+")
        if isinstance(node, ast.JoinedStr):
            out = []
            for part in node.values:
                if isinstance(part, ast.Constant):
                    out.append(str(part.value))
                elif isinstance(part, ast.FormattedValue) and part.conversion == -1 and part.format_spec is None:
                    out.append(str(go(part.value)))
                else:
                    raise Unresolved("f-string")
            return "".join(out)
        if isinstance(node, ast.Subscript):
            value = go(node.value)
            if not isinstance(value, (str, tuple)):
                raise Unresolved("[]")
            s = node.slice
            try:
                if isinstance(s, ast.Slice):
                    return value[slice(*(None if x is None else go(x) for x in (s.lower, s.upper, s.step)))]
                return value[go(s)]
            except (TypeError, IndexError) as e:
                raise Unresolved(str(e))
        if isinstance(node, ast.BoolOp):
            values = [go(v) for v in node.values]
            out = values[0]
            for v in values[1:]:
                out = (out or v) if isinstance(node.op, ast.Or) else (out and v)
            return out
        if isinstance(node, ast.Call) and not node.keywords:
            f = node.func
            if isinstance(f, ast.Name) and f.id in ("frozenset", "set", "tuple", "list") and f.id not in shadow and len(node.args) == 1:
                value = go(node.args[0])
                if isinstance(value, (tuple, frozenset)):
                    return frozenset(value) if f.id in ("frozenset", "set") else tuple(value)
            if isinstance(f, ast.Attribute) and f.attr in ("split", "strip", "lower", "upper"):
                value = go(f.value)
                if isinstance(value, str):
                    out = getattr(value, f.attr)(*[go(a) for a in node.args])
                    return tuple(out) if isinstance(out, list) else out
        raise Unresolved(type(node).__name__)


class Read:
    """One place that asks for a setting (or, kind "call", one call of a helper that does)."""

    def __init__(self, mod, node, kind, name_node=None, default_node=None, via=""):
        self.mod, self.node, self.kind, self.name_node, self.default_node, self.via = mod, node, kind, name_node, default_node, via
        self.names: list = []                            # the names it can ask for
        self.helper = None                               # (function, [parameter names]) if the name is a parameter
        self.how = ""                                    # how the names were found
        self.reader = None                               # for kind "call": the Read in the helper's body


class Helper:
    """A function that reads the setting whose name it is given."""

    def __init__(self, mod, func, needs, name_of, read):
        self.mod, self.func, self.needs, self.name_of, self.read = mod, func, needs, name_of, read


class Tree:
    def __init__(self, root, folders=("ds",)):
        self.root = Path(root)
        self.mods, self.failed = {}, []
        for folder in folders:
            for path in sorted((self.root / folder).rglob("*.py")):
                if "__pycache__" in path.parts:
                    continue
                if folder == "tests" and path.name.startswith("test_"):
                    continue                             # a test sets settings; what it reads of its own is not the server's
                try:
                    mod = Mod(self.root, path, self)
                except (SyntaxError, UnicodeDecodeError) as e:
                    self.failed.append((path.relative_to(self.root).as_posix(), str(e)))
                    continue
                self.mods[mod.name] = mod
        self.switches_names = {}                         # per module: the local names that mean ds/switches.py
        for mod in self.mods.values():
            self.switches_names[mod.name] = {k for k, v in mod.alias.items()
                                             if (f"{v[0]}.{v[1]}" if v[1] and v[0] else (v[1] or v[0])) == "ds.switches"}
        self.reads, self.others = [], []
        for mod in self.mods.values():
            if mod.rel != "ds/switches.py":              # the one place that may read the environment: its calls are the reads
                self._find(mod)
        self._names()

    # -- finding --
    @staticmethod
    def _is_environ(n) -> bool:
        return isinstance(n, ast.Attribute) and n.attr == "environ" and isinstance(n.value, ast.Name) and n.value.id == "os"

    def _given_environ(self, mod, node, name: str) -> bool:
        """Is `name` here a parameter whose default is os.environ?"""
        for func in mod.chain(node):
            if isinstance(func, ast.Lambda):
                continue
            a = func.args
            pos = a.posonlyargs + a.args
            pairs = list(zip(pos[len(pos) - len(a.defaults):], a.defaults)) + [(p, d) for p, d in zip(a.kwonlyargs, a.kw_defaults) if d]
            if any(p.arg == name and self._is_environ(d) for p, d in pairs):
                return True
            if name in mod.locals_of(func):
                return False
        return False

    def _find(self, mod) -> None:
        P, used = mod.parent, set()
        own = self.switches_names[mod.name]
        for n in mod.nodes:
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
                f = n.func
                plain = not n.keywords and not any(isinstance(a, ast.Starred) for a in n.args)
                if self._is_environ(f.value):
                    used.add(f.value)
                    if f.attr == "get" and plain and 1 <= len(n.args) <= 2:
                        self.reads.append(Read(mod, n, "get", n.args[0], n.args[1] if len(n.args) == 2 else None))
                    elif f.attr in ("setdefault", "pop", "update", "clear", "popitem"):
                        self.others.append((mod, n, "sets", mod.seg(n.args[0]) if n.args else ""))
                    else:
                        self.others.append((mod, n, "whole", f"os.environ.{f.attr}()"))
                elif isinstance(f.value, ast.Name) and f.attr == "get" and plain and 1 <= len(n.args) <= 2 \
                        and self._given_environ(mod, n, f.value.id):
                    # def apply(environ=os.environ): environ.get(...) - a read of whatever environment the caller hands in
                    self.reads.append(Read(mod, n, "handed-in environ", n.args[0], n.args[1] if len(n.args) == 2 else None))
                elif isinstance(f.value, ast.Name) and f.value.id == "os" and f.attr == "getenv" and plain and 1 <= len(n.args) <= 2:
                    self.reads.append(Read(mod, n, "getenv", n.args[0], n.args[1] if len(n.args) == 2 else None))
                elif isinstance(f.value, ast.Name) and f.value.id in own and f.value.id not in mod.shadow(n) and f.attr in READERS:
                    args = list(n.args)
                    default = args[1] if len(args) > 1 else next((k.value for k in n.keywords if k.arg == "default"), None)
                    if args and not isinstance(args[0], ast.Starred):
                        self.reads.append(Read(mod, n, "switches." + f.attr, args[0], default))
            elif isinstance(n, ast.Subscript) and self._is_environ(n.value):
                used.add(n.value)
                if isinstance(n.ctx, ast.Load):
                    self.reads.append(Read(mod, n, "index", n.slice))
                else:
                    self.others.append((mod, n, "sets", mod.seg(n.slice)))
            elif isinstance(n, ast.Compare) and len(n.ops) == 1 and isinstance(n.ops[0], (ast.In, ast.NotIn)) \
                    and self._is_environ(n.comparators[0]):
                used.add(n.comparators[0])
                self.reads.append(Read(mod, n, "in", n.left))
        for n in mod.nodes:
            if self._is_environ(n) and n not in used:
                up = P.get(n, n)
                self.others.append((mod, n, "whole", mod.seg(up if hasattr(up, "lineno") else n)[:80]))

    # -- which names --
    def callee(self, mod, call):
        """-> (module, function, called as a method) or None."""
        f = call.func
        if isinstance(f, ast.Name):
            for owner in mod.chain(call):
                if f.id in mod.nested.get(owner, {}):
                    return mod, mod.nested[owner][f.id], False
            if f.id in mod.shadow(call):
                return None
            if f.id in mod.top:
                return mod, mod.top[f.id], False
            hit = mod.alias.get(f.id)
            if hit and hit[1] and hit[0] in self.mods and hit[1] in self.mods[hit[0]].top:
                return self.mods[hit[0]], self.mods[hit[0]].top[hit[1]], False
        elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
            base = f.value.id
            if base in ("self", "cls"):
                cls = mod.class_of(call)
                if cls is not None and (cls.name, f.attr) in mod.methods:
                    return mod, mod.methods[(cls.name, f.attr)], True
                return None
            if base in mod.shadow(call):
                return None
            other = mod.module_of(base)
            if other is not None and f.attr in other.top:
                return other, other.top[f.attr], False
        return None

    @staticmethod
    def bind(func, call, method: bool) -> dict:
        """parameter -> (the node that gives it, True if that is the function's own default)."""
        a = func.args
        pos = a.posonlyargs + a.args
        out = {}
        for p, d in zip(pos[len(pos) - len(a.defaults):], a.defaults):
            out[p.arg] = (d, True)
        for p, d in zip(a.kwonlyargs, a.kw_defaults):
            if d is not None:
                out[p.arg] = (d, True)
        names = [p.arg for p in pos]
        if method and names and names[0] in ("self", "cls"):
            names = names[1:]
        for name, arg in zip(names, call.args):
            if isinstance(arg, ast.Starred):
                break
            out[name] = (arg, False)
        for k in call.keywords:
            if k.arg:
                out[k.arg] = (k.value, False)
        return out

    def _names(self) -> None:
        helpers = {}                                     # function node -> [Helper]
        for r in self.reads:
            mod = r.mod
            try:
                value = mod.resolve(r.name_node)
                r.names, r.how = ([value] if isinstance(value, str) else []), "constant"
                continue
            except Unresolved:
                pass
            for func in mod.chain(r.name_node):
                if isinstance(func, ast.Lambda):
                    continue
                params = [p for p in mod.params(func) if any(isinstance(n, ast.Name) and n.id == p for n in ast.walk(r.name_node))]
                if not params:
                    continue
                shadow = mod.shadow(r.name_node) - set(params)
                try:
                    mod.resolve(r.name_node, {p: "\0" for p in params}, shadow)
                except Unresolved:
                    continue
                node = r.name_node
                r.helper, r.how = (func, params), "parameter"
                helpers.setdefault(func, []).append(Helper(
                    mod, func, params, lambda b, mod=mod, node=node, shadow=shadow: mod.resolve(node, b, shadow), r))
                break
        by_word = defaultdict(list)                      # the word a call is made by -> the calls
        at_import = []
        for mod in self.mods.values():
            for n in mod.nodes:
                if isinstance(n, ast.Call):
                    word = n.func.id if isinstance(n.func, ast.Name) else n.func.attr if isinstance(n.func, ast.Attribute) else None
                    if word:
                        by_word[word].append((mod, n))
                        if not mod.chain(n):
                            at_import.append((mod, n))
        self.called_at_import = {c[1] for c in (self.callee(mod, n) for mod, n in at_import) if c}
        seen, found = set(), {}
        for _round in range(5):
            new = {}
            hits = []
            for word in sorted({f.name for f in helpers}):
                for mod, call in by_word.get(word, ()):
                    if call not in found:
                        found[call] = self.callee(mod, call)
                    if found[call] is not None:
                        hits.append((mod, call, found[call]))
            for mod, call, (cmod, func, method) in hits:
                for h in helpers.get(func, ()):
                    key = (call, id(h))
                    if key in seen:
                        continue
                    bound = self.bind(func, call, method)
                    if any(p not in bound for p in h.needs):
                        continue
                    values, loose = {}, []
                    for p in h.needs:
                        node, own = bound[p]
                        try:
                            values[p] = (cmod if own else mod).resolve(node)
                        except Unresolved:
                            loose.append(p)
                    if not loose:
                        seen.add(key)
                        try:
                            name = h.name_of(values)
                        except Unresolved:
                            continue
                        if isinstance(name, str) and name.startswith("ALTA_"):
                            site = Read(mod, call, "call", via=f"{cmod.rel}:{func.name}")
                            site.names, site.how, site.reader = [name], "helper", h.read
                            if h.read.helper and h.read.helper[0] is func:
                                site.callee = (cmod, func, method)
                            self.reads.append(site)
                            if name not in h.read.names:
                                h.read.names.append(name)
                        continue
                    if any(bound[p][1] for p in loose):
                        continue
                    for outer in mod.chain(call):        # the caller hands on a name it was given itself
                        if isinstance(outer, ast.Lambda):
                            continue
                        nodes = [bound[p][0] for p in loose]
                        params = [q for q in mod.params(outer)
                                  if any(isinstance(n, ast.Name) and n.id == q for node in nodes for n in ast.walk(node))]
                        if not params:
                            continue
                        shadow = mod.shadow(call) - set(params)
                        try:
                            for node in nodes:
                                mod.resolve(node, {q: "\0" for q in params}, shadow)
                        except Unresolved:
                            continue
                        seen.add(key)

                        def name_of(b, h=h, mod=mod, bound=bound, loose=tuple(loose), values=dict(values), shadow=shadow):
                            got = dict(values)
                            for p in loose:
                                got[p] = mod.resolve(bound[p][0], b, shadow)
                            return h.name_of(got)
                        new.setdefault(outer, []).append(Helper(mod, outer, params, name_of, h.read))
                        break
            if not new:
                break
            for func, more in new.items():
                helpers.setdefault(func, []).extend(more)
        for func, hs in helpers.items():                 # a name that is the parameter's own default
            for h in hs:
                a = func.args
                pos = a.posonlyargs + a.args
                defaults = {p.arg: d for p, d in zip(pos[len(pos) - len(a.defaults):], a.defaults)}
                defaults.update({p.arg: d for p, d in zip(a.kwonlyargs, a.kw_defaults) if d is not None})
                if h.read.helper and h.read.helper[0] is func and all(p in defaults for p in h.needs):
                    try:
                        name = h.name_of({p: h.mod.resolve(defaults[p]) for p in h.needs})
                    except Unresolved:
                        continue
                    if isinstance(name, str) and name.startswith("ALTA_") and name not in h.read.names:
                        h.read.names.append(name)
        self.helpers = helpers

    # -- what a read means --
    def when(self, r) -> str:
        chain = r.mod.chain(r.node)
        if not chain:
            return "import"
        if any(f in self.called_at_import for f in chain):
            return "run, and at import (its function is called while a module is imported)"
        return "run"

    def climb(self, mod, node):
        """-> (the steps taken on the value, the outermost expression that is still only this value)."""
        P, steps, cur = mod.parent, [], node
        while True:
            p = P.get(cur)
            if isinstance(p, ast.IfExp) and p.body is cur:
                steps.append(("unless", mod.seg(p.test)))
            elif isinstance(p, ast.Attribute) and p.value is cur and isinstance(P.get(p), ast.Call) and P[p].func is p:
                steps.append(("." + p.attr, [mod.seg(a) for a in P[p].args]))
                p = P[p]
            elif isinstance(p, ast.BoolOp) and isinstance(p.op, ast.Or) and cur in p.values:
                i = p.values.index(cur)
                if i < len(p.values) - 1:
                    steps.append(("or", " or ".join(mod.seg(v) for v in p.values[i + 1:])))
                if i:
                    steps.append(("after", " or ".join(mod.seg(v) for v in p.values[:i])))
            elif isinstance(p, ast.Call) and cur in p.args and isinstance(p.func, ast.Name) and p.func.id in ("int", "float"):
                steps.append((p.func.id, [mod.seg(a) for a in p.args if a is not cur]))
            else:
                return steps, cur
            cur = p

    def meaning(self, r) -> tuple:
        """-> (family, a sentence). Families: on/off, on/off (odd), word, number, list, text, set?, passed on."""
        mod = r.mod
        if r.kind == "call":
            family, text = self.meaning(r.reader)
            return family, text
        if r.kind == "in":
            return "set?", "only whether it is set at all"
        if r.kind == "index":
            return "text", "the text; an error if it is not set"
        if r.kind == "switches.on":
            kw = {k.arg: mod.seg(k.value) for k in r.node.keywords}
            other, empty = kw.get("other") == "True", kw.get("empty") == "True"
            return "on/off", self._onoff_words(other, empty)
        if r.kind == "switches.number":
            kind = mod.seg(r.node.args[2]) if len(r.node.args) > 2 else "float"
            return "number", f"a number ({kind}); not set or empty: the default; anything else that is no number is an error"
        steps, top = self.climb(mod, r.node)
        names = [s[0] for s in steps]
        extra = []
        for s in steps:
            if s[0] == "unless":
                extra.append(f"only when the caller gives no text itself ({s[1]})")
            elif s[0] == "or":
                extra.append(f"empty or not set: {s[1]}")
            elif s[0] == "after":
                extra.append(f"only if ({s[1]}) is empty")
        tail = ("; " + "; ".join(extra)) if extra else ""
        norm = [n for n in names if n in (".strip", ".lower")]
        tidy = {".strip": "trimmed", ".lower": "small letters"}
        how = ", ".join(tidy[n] for n in dict.fromkeys(norm)) or "exactly as written"
        for kind in ("float", "int"):
            if kind in names:
                args = next(s[1] for s in steps if s[0] == kind)
                base = f", base {args[0]}" if args else ""
                return "number", f"a number ({kind}{base}){tail}"
        p = mod.parent.get(top)
        if isinstance(p, ast.Compare) and p.left is top and len(p.ops) == 1:
            op, right = p.ops[0], p.comparators[0]
            try:
                words = mod.resolve(right)
            except Unresolved:
                words = None
            if isinstance(op, (ast.In, ast.NotIn)) and isinstance(words, (tuple, frozenset)) and all(isinstance(w, str) for w in words):
                fit = fits(frozenset(words), isinstance(op, ast.In))
                clean = set(names) - {"unless"} == {".strip", ".lower"} and all(not s[1] for s in steps if s[0] in (".strip", ".lower"))
                shown = ", ".join(repr(w) for w in sorted(words))
                if fit and clean:
                    neg, other, empty = fit
                    return "on/off", self._onoff_words(other, empty) + (" (asked as: is it off?)" if neg else "") + tail
                if frozenset(words) & (ON | OFF | {""}):
                    verb = "is one of" if isinstance(op, ast.In) else "is none of"
                    return "on/off (odd)", f"{verb} {shown} ({how}){tail}"
                verb = "is one of" if isinstance(op, ast.In) else "is none of"
                return "word", f"{verb} {shown} ({how}){tail}"
            if isinstance(op, (ast.Eq, ast.NotEq)) and isinstance(words, str):
                verb = "is" if isinstance(op, ast.Eq) else "is not"
                family = "on/off (odd)" if words in (ON | OFF | {""}) else "word"
                return family, f"{verb} {words!r} ({how}){tail}"
            if isinstance(op, (ast.In, ast.NotIn, ast.Eq, ast.NotEq)):
                return "word", f"compared with {mod.seg(right)} ({how}){tail}"
        if ".split" in names:
            sep = next(s[1] for s in steps if s[0] == ".split")
            return "list", f"a list, parts divided by {sep[0] if sep else 'blanks'} ({how}){tail}"
        if isinstance(p, ast.Call) and top in p.args:
            hit = self.callee(mod, p)
            judge = word_test(hit[0], hit[1]) if hit else None
            if judge:
                return "on/off", self._onoff_words(judge[1], judge[2]) + f" (through {mod.seg(p.func)}())" + tail
            return "passed on", f"given to {mod.seg(p.func)}() ({how}){tail}"
        return "text", f"the text ({how}){tail}"

    @staticmethod
    def _onoff_words(other: bool, empty: bool) -> str:
        if not other:
            return "on: 1, on, yes, true" + (", and an empty value" if empty else "") + "; everything else is off"
        return "off: 0, off, no, false" + ("" if empty else ", and an empty value") + "; everything else is on"

    def default_of(self, r):
        """-> (as written, the value if it is a constant else None)."""
        if r.kind == "call":
            return self.default_of(r.reader)
        if r.default_node is None:
            return "", None
        text = r.mod.seg(r.default_node)
        try:
            return text, r.mod.resolve(r.default_node)
        except Unresolved:
            return text, None

    def rows(self) -> list:
        out = []
        for r in self.reads:
            mod = r.mod
            family, sentence = self.meaning(r)
            written, value = self.default_of(r)
            todo = plan(self, r)
            out.append({
                "file": mod.rel, "line": r.node.lineno, "function": mod.qualname(r.node), "kind": r.kind,
                "names": sorted(r.names), "name_as_written": mod.seg(r.name_node) if r.name_node is not None else "",
                "name_found_by": r.how or "not found", "helper": bool(r.helper), "through": r.via,
                "default_as_written": written, "default": value, "family": family, "meaning": sentence,
                "when": self.when(r), "codemod": todo.what if todo else "",
                "was": " ".join(mod.seg(todo.node).split()) if todo else "", "becomes": todo.new if todo else "",
                "code": " ".join(mod.seg(self.climb(mod, r.node)[1] if r.kind in ("get", "getenv") else r.node).split())[:200],
            })
        out.sort(key=lambda row: (row["file"], row["line"], row["kind"], row["names"], row["code"]))
        return out


def fits(words: frozenset, is_in: bool):
    """Is `word in/not in words` the same question as switches.on()? -> (negated, other, empty) or None."""
    for other in (False, True):
        for empty in (False, True):
            yes = (ON | ({""} if empty else set())) if not other else None
            no = (OFF | (set() if empty else {""})) if other else None
            if not other and words == yes:
                return (not is_in, other, empty)
            if other and words == no:
                return (is_in, other, empty)
    return None


def word_test(mod, func):
    """A helper that judges a word it is given: `def _on(text): return text.strip().lower() in (...)`.
    -> (the Compare node, other, empty, negated, the parameter) or None."""
    if isinstance(func, ast.Lambda):
        return None
    body = [s for s in func.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
    a = func.args
    if len(body) != 1 or not isinstance(body[0], ast.Return) or a.vararg or a.kwarg or a.kwonlyargs or len(a.posonlyargs + a.args) != 1:
        return None
    test = body[0].value
    if not (isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], (ast.In, ast.NotIn))):
        return None
    subject = _normalised(test.left)
    param = (a.posonlyargs + a.args)[0].arg
    if not (isinstance(subject, ast.Name) and subject.id == param):
        return None
    try:
        words = mod.resolve(test.comparators[0])
    except Unresolved:
        return None
    if not isinstance(words, (tuple, frozenset)) or not all(isinstance(w, str) for w in words):
        return None
    fit = fits(frozenset(words), isinstance(test.ops[0], ast.In))
    if fit is None:
        return None
    return test, fit[1], fit[2], fit[0], param


def _normalised(node):
    """x for `x.strip().lower()` or `x.lower().strip()`; None for anything else."""
    seen = []
    for _ in range(2):
        if not (isinstance(node, ast.Call) and not node.args and not node.keywords and isinstance(node.func, ast.Attribute)):
            return None
        seen.append(node.func.attr)
        node = node.func.value
    return node if sorted(seen) == ["lower", "strip"] else None


class Plan:
    def __init__(self, node, new, what, record=None, repair=""):
        self.node, self.new, self.what, self.repair = node, new, what, repair
        self.record = record                             # for the proof: the names old and new must agree on


def _simple(node) -> bool:
    """An expression that costs nothing and can fail in no way: it may be worked out earlier than before."""
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, ast.Name):
        return True
    if isinstance(node, ast.Attribute):
        return _simple(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return isinstance(node.operand, ast.Constant)
    return False


def _wrap(mod, node, text: str) -> str:
    """`not x` in place of a comparison needs brackets where a comparison needs none."""
    p = mod.parent.get(node)
    loose = (ast.BoolOp, ast.IfExp, ast.Return, ast.Assign, ast.AnnAssign, ast.If, ast.While, ast.Expr, ast.Call, ast.keyword,
             ast.comprehension, ast.Assert, ast.Tuple, ast.List, ast.NamedExpr, ast.Starred, ast.FormattedValue, ast.Dict)
    if isinstance(p, ast.UnaryOp) and isinstance(p.op, ast.Not):
        return text
    if isinstance(p, ast.Call) and p.func is node:
        return f"({text})"
    a, b = mod.span(node)
    if mod.text[:a].rstrip().endswith("(") and mod.text[b:].lstrip().startswith(")"):
        return text                                      # it stands in brackets of its own already
    return text if isinstance(p, loose) else f"({text})"


def plan(tree: Tree, r: Read, lib: str = "switches"):
    """What the codemod writes in place of this read, or None (with the reason in tree.left). The meaning of every
    value stays what it was; only REPAIRED names change, and they are marked."""
    mod = r.mod
    if r.kind not in ("get", "getenv"):
        return None
    names = r.names
    if not names or not all(n.startswith("ALTA_") for n in names):
        return None
    P, E = mod.parent, r.node
    N = mod.seg(r.name_node)
    D = r.default_node
    d_const = D.value if isinstance(D, ast.Constant) and isinstance(D.value, str) else None
    # 1. the review's fault: exactly "1"
    p = P.get(E)
    if set(names) <= set(REPAIRED) and isinstance(p, ast.Compare) and p.left is E and len(p.ops) == 1 \
            and isinstance(p.ops[0], (ast.Eq, ast.NotEq)) and isinstance(p.comparators[0], ast.Constant) \
            and p.comparators[0].value == "1" and (D is None or d_const in ("", "0")):
        neg = isinstance(p.ops[0], ast.NotEq)
        new = f"{lib}.on({N})"
        return Plan(p, _wrap(mod, p, "not " + new) if neg else new, "REPAIRED: on()" if not neg else "REPAIRED: not on()",
                    repair="exactly \"1\" before; now 1, on, yes, true")
    # 2. an on/off test: get(N, D).strip().lower() in/not in (words)
    if D is not None:
        cur = E
        seen = []
        for _ in range(2):
            a = P.get(cur)
            c = P.get(a)
            if isinstance(a, ast.Attribute) and a.value is cur and isinstance(c, ast.Call) and c.func is a and not c.args and not c.keywords:
                seen.append(a.attr)
                cur = c
            else:
                break
        test = P.get(cur)
        if sorted(seen) == ["lower", "strip"] and isinstance(test, ast.Compare) and test.left is cur and len(test.ops) == 1 \
                and isinstance(test.ops[0], (ast.In, ast.NotIn)):
            try:
                words = mod.resolve(test.comparators[0])
            except Unresolved:
                words = None
            if isinstance(words, (tuple, frozenset)) and all(isinstance(w, str) for w in words):
                fit = fits(frozenset(words), isinstance(test.ops[0], ast.In))
                if fit:
                    neg, other, empty = fit
                    args = [N]
                    if d_const is not None:
                        if means_on(d_const, other, empty):
                            args.append("True")
                    else:
                        args.append(mod.seg(D))
                    if other:
                        args.append("other=True")
                    if empty:
                        args.append("empty=True")
                    new = f"{lib}.on({', '.join(args)})"
                    target = test
                    if neg:
                        up = P.get(test)
                        if isinstance(up, ast.UnaryOp) and isinstance(up.op, ast.Not):
                            target = up                  # `not (x in OFF)` is simply on()
                        else:
                            new = _wrap(mod, test, "not " + new)
                    return Plan(target, new, "on()" if not neg or target is not test else "not on()")
    # 3. a number: float(get(N) or D), int(get(N, "") or D)
    p = P.get(E)
    if (D is None or d_const == "") and isinstance(p, ast.BoolOp) and isinstance(p.op, ast.Or) and len(p.values) == 2 \
            and p.values[0] is E and _simple(p.values[1]):
        c = P.get(p)
        if isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id in ("float", "int") and c.args == [p] \
                and not c.keywords and c.func.id not in mod.shadow(c) and c.func.id not in mod.consts and c.func.id not in mod.top:
            kind = "" if c.func.id == "float" else ", int"
            return Plan(c, f"{lib}.number({N}, {mod.seg(p.values[1])}{kind})", "number()")
    # 4. everything else: the text, and what is done with it stays where it is
    if D is None:
        first = isinstance(p, ast.BoolOp) and isinstance(p.op, ast.Or) and E in p.values[:-1]
        if first:                                        # `get(N) or x`: None and "" both give x, so "" may stand for None
            return Plan(E, f"{lib}.text({N})", "text()", record="or")
        new = f"{lib}.text({N}, None)"
    elif d_const == "":
        new = f"{lib}.text({N})"
    else:
        new = f"{lib}.text({N}, {mod.seg(D)})"
    return Plan(E, new, "text()")


def means_on(word: str, other: bool = False, empty: bool = False) -> bool:
    """The same rule as ds/switches.py is_on(), kept here so that this tool imports nothing of the server."""
    word = word.strip().lower()
    if word in ON:
        return True
    if word == "":
        return empty
    if word in OFF:
        return False
    return other


# ---- the table ----

def bat_settings(root: Path, name: str = "switches/base_switches.bat") -> tuple:
    """-> ({name: value} that the start file sets, {name: value} of lines with REM in front)."""
    on, rem = {}, {}
    path = root / name
    if not path.is_file():
        return on, rem
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r'^\s*((?:REM\s+)*)set\s+"?(ALTA_[A-Z0-9_]+)=([^"\r\n]*)"?\s*$', line, re.I)
        if m:
            (rem if m.group(1) else on)[m.group(2)] = m.group(3).strip()
    return on, rem


def _list_entry(text: str, name: str) -> str:
    """A docstring that lists its settings, one or two to a line: `  ALTA_X=1   what it does      ALTA_Y=2   what that does`.
    -> what stands behind this name there, with the deeper lines that go on, or ""."""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        cells = re.split(r"\s{3,}(?=ALTA_[A-Z0-9_]+)", line.strip())
        for k, cell in enumerate(cells):
            if not re.match(rf"[-*]?\s*{re.escape(name)}(?![A-Z0-9_])", cell):
                continue
            depth = len(line) - len(line.lstrip())
            after = lines[i + 1] if i + 1 < len(lines) else ""
            deeper = bool(after.strip()) and len(after) - len(after.lstrip()) > depth
            if len(cells) == 1 and after.strip() and not deeper and not re.match(r"\s*[-*]?\s*ALTA_", after):
                return ""                                # a paragraph that happens to begin with the name: not a list
            got = [cell]
            if k == len(cells) - 1:
                for more in lines[i + 1:]:
                    if not more.strip() or len(more) - len(more.lstrip()) <= depth:
                        break
                    got.append(more.strip())
            return re.sub(r"\s+", " ", " ".join(got)).lstrip("-* ")
    return ""


def _sentence(text: str, name: str) -> str:
    """The sentence of a text that tells about this name."""
    best = _list_entry(text, name)
    if best:
        return best if len(best) <= 220 else best[:217].rsplit(" ", 1)[0] + " ..."
    text = re.sub(r"[ \t]+", " ", text)
    best = ""
    for para in re.split(r"\n\s*\n", text):
        flat = " ".join(line.strip() for line in para.split("\n")).strip()
        if not re.search(rf"\b{re.escape(name)}\b(?![A-Z0-9_])", flat):
            continue
        parts = re.split(r"(?<=[.!?])\s+(?=[A-Z(\"'`])", flat)
        for i, part in enumerate(parts):
            if re.search(rf"\b{re.escape(name)}\b(?![A-Z0-9_])", part):
                out = part
                if len(out) < 60 and i + 1 < len(parts):
                    out += " " + parts[i + 1]
                best = out
                break
        if best:
            break
    best = best.strip().strip("#").strip()
    return best if len(best) <= 220 else best[:217].rsplit(" ", 1)[0] + " ..."


def describe(tree: Tree, name: str, owner_rel: str, readers: list, root: Path) -> tuple:
    """-> (one line of what the setting does, where that line was found) or ("", "")."""
    by_rel = {m.rel: m for m in tree.mods.values()}
    order = [by_rel[rel] for rel in [owner_rel] + [r for r in readers if r != owner_rel] if rel in by_rel]
    for mod in order:                                    # the module's own docstring first
        got = _sentence(mod.said()["doc"], name) if name in mod.said()["doc"] else ""
        if got:
            return got, f"{mod.rel} (docstring)"
    for mod in order:                                    # then the docstring of a function in it: one that begins
        found = [(got, inner) for inner, doc in mod.said()["inner"] if name in doc for got in [_sentence(doc, name)] if got]
        found.sort(key=lambda g: not g[0].startswith(name))                  # with the name tells what it is
        if found:
            return found[0][0], f"{mod.rel} ({found[0][1]})"
    for mod in order:                                    # then a comment in it, with the comment lines that follow
        for i, note in mod.said()["notes"]:
            if name in note:
                block = [note]
                j = i + 1
                while j < len(mod.lines) and mod.lines[j].lstrip().startswith("#") and j < i + 3:
                    block.append(mod.lines[j].lstrip().lstrip("#"))
                    j += 1
                got = _sentence("\n".join(block), name)
                if got:
                    return got, f"{mod.rel} (comment)"
    for mod in tree.mods.values():                       # then any module's docstring
        got = _sentence(mod.said()["doc"], name) if name in mod.said()["doc"] else ""
        if got:
            return got, f"{mod.rel} (docstring)"
    for mod in tree.mods.values():                       # then a comment anywhere in the server
        if not mod.rel.startswith("ds/"):
            continue
        for i, note in mod.said()["notes"]:
            got = _sentence(note, name) if name in note else ""
            if got:
                return got, f"{mod.rel} (comment)"
    bat = root / "switches/base_switches.bat"                    # and last what the start file says above its line
    if bat.is_file():
        said = []
        for line in bat.read_text(encoding="utf-8", errors="replace").splitlines():
            if re.match(r"\s*REM\b", line, re.I):
                said.append(re.sub(r"^\s*REM\s*", "", line, flags=re.I))
                if re.search(rf"\b{re.escape(name)}(?![A-Z0-9_])", line) and not re.match(r"\s*REM\s+set\b", line, re.I):
                    got = _sentence(said[-1], name)
                    if got:
                        return got, "switches/base_switches.bat (REM)"
            elif re.match(rf'\s*set\s+"?{re.escape(name)}=', line, re.I) and said:
                return (said[-1] if len(said[-1]) <= 220 else said[-1][:217] + " ..."), "switches/base_switches.bat (the REM line above it)"
            else:
                said = []
    return "", ""


def shown_default(tree: Tree, r: Read) -> str:
    """The default of one read as the table shows it: "on" or "off" for an on/off test, else the text or number that is
    taken; <...> round a default that is worked out while the server runs. The same before and after the codemod."""
    base = r.reader if r.kind == "call" else r
    mod = base.mod
    kind, second, kw = base.kind, base.default_node, {}
    if base.kind == "switches.on":
        kw = {k.arg: getattr(k.value, "value", None) for k in base.node.keywords}
    elif base.kind in ("get", "getenv"):
        todo = plan(tree, base)
        if todo and todo.repair:
            return "off"
        if todo and todo.what != "text()":               # what the codemod makes of it says what kind of read it is
            new = ast.parse(todo.new.strip(), mode="eval").body
            while not isinstance(new, ast.Call):
                new = new.operand
            kind = "switches." + new.func.attr
            kw = {k.arg: getattr(k.value, "value", None) for k in new.keywords}
            if kind == "switches.number":
                second = mod.parent[base.node].values[1]
            elif len(new.args) > 1 and isinstance(new.args[1], ast.Constant):
                second = new.args[1]                     # the default as on() is given it: True, or nothing
            elif len(new.args) < 2:
                second = None
    value, known = None, second is None
    if second is not None:
        try:
            value, known = mod.resolve(second, None, mod.shadow(base.node) if second in mod.parent else frozenset()), True
        except Unresolved:
            callee = getattr(r, "callee", None)          # the default is the helper's parameter: what does this call give?
            if callee and isinstance(second, ast.Name):
                given = Tree.bind(callee[1], r.node, callee[2]).get(second.id)
                if given:
                    try:
                        value, known = (callee[0] if given[1] else r.mod).resolve(given[0]), True
                    except Unresolved:
                        pass
    if known and value in (None, "") and kind in ("get", "getenv", "switches.text"):
        up = mod.parent.get(base.node)                   # text(N) or "622": the default is what stands behind the `or`
        if isinstance(up, ast.BoolOp) and isinstance(up.op, ast.Or) and base.node in up.values[:-1]:
            try:
                value = mod.resolve(up.values[up.values.index(base.node) + 1])
            except Unresolved:
                pass
    if not known:
        return f"<{ast.unparse(second)}>"
    if kind == "switches.on":
        if isinstance(value, str):
            value = means_on(value, bool(kw.get("other")), bool(kw.get("empty")))
        return "on" if value else "off"
    if isinstance(value, float) and value == int(value):
        value = int(value)                               # 600.0 and "600" are one default
    return "" if value is None else str(value)


def table(tree: Tree, root: Path) -> list:
    """One row per ALTA_ name: (name, default, what it does, owner, more) from every read that names it."""
    by_name = defaultdict(list)
    for r in tree.reads:
        for name in r.names:
            if name.startswith("ALTA_"):
                by_name[name].append(r)
    consts = defaultdict(set)                            # name -> modules that hold it in a constant of their own
    for mod in tree.mods.values():
        for key in mod.consts:
            try:
                value = mod.const(key)
            except Unresolved:
                continue
            if isinstance(value, str) and value.startswith("ALTA_"):
                consts[value].add(mod.rel)
    by_rel = {m.rel: m for m in tree.mods.values()}
    out = []
    for name in sorted(by_name):
        reads = [r for r in by_name[name] if not r.helper] or by_name[name]      # a helper's own line is no read of this name
        files = Counter(r.mod.rel for r in reads)
        in_ds = [f for f in files if f.startswith("ds/")] or list(files)
        stem = name[5:].lower()                          # ALTA_HUD_TRACK_PIN -> hud_track.py, if that file tells about it
        while stem and not any(m.rel.startswith("ds/") and m.rel.endswith(f"/{stem}.py") and name in m.said()["doc"]
                               for m in tree.mods.values()):
            stem = stem.rpartition("_")[0]
        named = [m.rel for m in tree.mods.values() if stem and m.rel.startswith("ds/") and m.rel.endswith(f"/{stem}.py")]
        if named and in_ds[0].startswith("ds/"):
            in_ds = sorted(set(in_ds) | set(named))
        docs = {f: by_rel[f].said()["doc"] for f in in_ds}
        exact = [f for f in named if stem == name[5:].lower()]         # ALTA_WILDLIFE is wildlife.py's, whoever reads it
        owner = sorted(in_ds, key=lambda f: (f not in exact, not _list_entry(docs[f], name), f not in consts[name],
                                             name not in docs[f], -files[f], f not in named, f))[0]
        defaults = Counter(shown_default(tree, r) for r in reads)
        own = Counter(shown_default(tree, r) for r in reads if r.mod.rel == owner)
        default = str((own or defaults).most_common(1)[0][0])
        what, where = describe(tree, name, owner, sorted(files), root)
        families = sorted({tree.meaning(r)[0] for r in reads})
        out.append({"name": name, "default": default, "what": what, "owner": owner, "described_in": where,
                    "defaults_seen": sorted(str(d) for d in defaults), "families": families, "reads": sum(files.values()),
                    "files": sorted(files)})
    return out


def table_text(rows: list) -> str:
    lines = [BEGIN, "SWITCHES = ("]
    for row in rows:
        lines.append(f"    ({row['name']!r}, {row['default']!r}, {row['what']!r}, {row['owner']!r}),")
    lines += [")", END]
    return "\n".join(lines) + "\n"


def write_table(root: Path, rows: list, check: bool = False) -> str:
    path = root / "ds" / "switches.py"
    text = path.read_bytes().decode("utf-8")
    a, b = text.find(BEGIN), text.find(END)
    if a < 0 or b < 0:
        return "ds/switches.py has no table marks: nothing written"
    new = text[:a] + table_text(rows).rstrip("\n") + text[b + len(END):]
    if new == text:
        return f"the table in ds/switches.py is up to date ({len(rows)} names)"
    if check:
        return f"STALE: the table in ds/switches.py is not what the code reads now ({len(rows)} names read)"
    path.write_bytes(new.encode("utf-8"))
    return f"wrote the table in ds/switches.py: {len(rows)} names"


def people(tree: Tree, root: Path, rows: list) -> str:
    on, rem = bat_settings(root)
    none = [r for r in rows if not r["what"]]
    same = lambda seen: len({"" if d in ("off", "0") else d for d in seen}) < 2       # off, 0 and nothing are one default
    differ = [r for r in rows if not same(r["defaults_seen"])]
    out = ["# Every ALTA_ setting the server reads", "",
           "Written by `tools/switch_scan.py --people`: do not edit by hand, run it again. The same table is `SWITCHES` in "
           "`ds/switches.py`.", "",
           f"- {len(rows)} names are read; {sum(1 for r in rows if r['name'] in on)} are set in `switches/base_switches.bat`"
           f" ({len(rem)} more stand there with REM in front).",
           f"- {len(none)} have no description anywhere in the code: marked **NO DESCRIPTION FOUND**.",
           f"- {len(differ)} are read with different defaults in different places: marked DIFFERS in the default column "
           "(off, 0 and empty count as the same).",
           "- Default: what the owner module takes when the setting is not there. Empty means off or nothing.",
           "- \"What it does\" is a sentence the code itself says about the setting (the owner's docstring first, then a "
           "function's, then a comment); it is copied, not judged.", "",
           "| Setting | Default | In switches/base_switches.bat | What it does | Owner |", "| --- | --- | --- | --- | --- |"]
    esc = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
    for r in rows:
        bat = f"`{on[r['name']]}`" if r["name"] in on else (f"REM (`{rem[r['name']]}`)" if r["name"] in rem else "no")
        default = f"`{r['default']}`" if r["default"] else "(empty)"
        if not same(r["defaults_seen"]):
            default += " DIFFERS: " + ", ".join(f"`{d}`" if d else "(empty)" for d in r["defaults_seen"])
        out.append(f"| {r['name']} | {esc(default)} | {esc(bat)} | {esc(r['what']) or '**NO DESCRIPTION FOUND**'} | {r['owner']} |")
    stray = sorted(set(on) - {r["name"] for r in rows})
    out += ["", "## Set in switches/base_switches.bat and read nowhere", "", ", ".join(stray) or "None."]
    return "\n".join(out) + "\n"


def reads_md(rows: list, tree: Tree) -> str:
    names = {n for r in rows for n in r["names"] if n.startswith("ALTA_")}
    fam = Counter(r["family"] for r in rows)
    out = ["# Every read of an ALTA_ setting in ds/ (written by tools/switch_scan.py)", "",
           f"{sum(1 for r in rows if r['kind'] != 'call')} places read the environment, in "
           f"{len({r['file'] for r in rows if r['kind'] != 'call'})} files; {sum(1 for r in rows if r['helper'])} of them are helper "
           f"functions that are given the name, and {sum(1 for r in rows if r['kind'] == 'call')} more rows are the calls of those "
           f"helpers (\"through ...\"). {len(names)} different ALTA_ names. "
           f"{sum(1 for r in rows if r['when'] != 'run')} rows happen while a module is imported.", "",
           "By meaning (all rows): " + ", ".join(f"{k} {v}" for k, v in fam.most_common()) + ".", "",
           "Codemod: what apply_switches.py makes of the place (on(), not on(), number(), text(), REPAIRED); \"left\" = not touched; "
           "a helper's calls need no change.", "",
           "| File:line | In | Name | Default | Meaning | When | Codemod |", "| --- | --- | --- | --- | --- | --- | --- |"]
    esc = lambda s: str(s).replace("|", "\\|")
    for r in rows:
        name = ", ".join(r["names"]) or f"? `{r['name_as_written']}`"
        if r["helper"]:
            name = f"(helper, given: {', '.join(r['names']) or 'nothing found'})"
        if r["kind"] == "call":
            name += f" through {r['through'].split(':')[-1]}()"
        out.append(f"| {r['file']}:{r['line']} | {r['function'] or '(module)'} | {esc(name)} | {esc(r['default_as_written']) or '-'} | "
                   f"{esc(r['meaning'])} | {r['when']} | {r['codemod'] or 'left'} |")
    out += ["", "## Not reads: the environment is set, or used whole", ""]
    for mod, n, kind, what in sorted(tree.others, key=lambda o: (o[0].rel, o[1].lineno)):
        out.append(f"- {mod.rel}:{n.lineno} {kind}: `{what}`")
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tree", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--json")
    ap.add_argument("--md")
    ap.add_argument("--table", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--people")
    args = ap.parse_args(argv)
    root = Path(args.tree)
    tree = Tree(root)
    rows = tree.rows()
    names = {n for r in rows for n in r["names"] if n.startswith("ALTA_")}
    print(f"{len(rows)} reads in {len({r['file'] for r in rows})} files, {len(names)} ALTA_ names, "
          f"{sum(1 for r in rows if not r['names'])} reads whose name was not found")
    for rel, why in tree.failed:
        print(f"NOT READ: {rel}: {why}")
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=1), encoding="utf-8")
    if args.md:
        Path(args.md).write_text(reads_md(rows, tree), encoding="utf-8")
    status = 0
    if args.table or args.check or args.people:
        both = table_tree(root)
        t = table(both, root)
        if args.table or args.check:
            said = write_table(root, t, check=args.check)
            print(said)
            status = 1 if said.startswith("STALE") else 0
        if args.people:
            Path(args.people).write_text(people(both, root, t), encoding="utf-8")
    return status


if __name__ == "__main__":
    sys.exit(main())
