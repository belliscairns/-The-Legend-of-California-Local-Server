"""tools/tests_for.py: which tests touch a module. Real cases of this server, and a small made-up tree for the exact lists.

Nothing is started and nothing of the server is imported: the tool only reads the files. A real case is checked
against a plain text search of the test files, so the check stays right when somebody adds a test.
Standalone: `python tests/test_tests_for.py [part of a name]`."""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tests.support import run  # noqa: E402
from tools import tests_for as T  # noqa: E402

_web = []


def web() -> T.Web:
    """This server's own files, read once for all the tests here."""
    if not _web:
        began = time.perf_counter()
        _web.append(T.Web(ROOT))
        _web.append(time.perf_counter() - began)
    return _web[0]


def tests_with(pattern: str) -> set:
    """The plain search: the test files with a line that fits (not this file: it names modules as its examples)."""
    found, wanted = set(), re.compile(pattern, re.M)
    for name in os.listdir(os.path.join(ROOT, "tests")):
        if name.startswith("test_") and name.endswith(".py") and name != os.path.basename(__file__):
            with open(os.path.join(ROOT, "tests", name), encoding="utf-8-sig", errors="replace") as f:
                if wanted.search(f.read()):
                    found.add("tests/" + name)
    return found


def direct(answer: dict) -> set:
    return {r["test"] for r in answer["tests"] if r["distance"] == 1}


def cli(*words, cwd=None):
    """The command line, in this process: (exit code, lines of stdout, stderr)."""
    out, err, was = io.StringIO(), io.StringIO(), os.getcwd()
    try:
        if cwd:
            os.chdir(cwd)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = T.main(list(words), web() if ROOT in words else None)       # this server's files are read once
    finally:
        os.chdir(was)
    return code, out.getvalue().splitlines(), err.getvalue()


# -- real cases of this server --
def test_a_module_with_direct_tests():
    got = web().answer("ds/world/health.py", 2, 12)
    mine = direct(got)
    assert got["tests"][0]["test"] == "tests/test_health.py", got["tests"][0]              # the one named after it comes first
    assert got["tests"][0]["why"].endswith("-> ds/world/health.py") and got["tests"][0]["why"].startswith("tests/test_health.py:")
    plain = tests_with(r"^\s*(?:from ds\.world import [^\n]*\bhealth\b|from ds\.world\.health import|import ds\.world\.health)")
    assert plain and plain <= mine, sorted(plain - mine)                                    # everything a plain search finds
    assert mine <= tests_with(r"\bhealth\b"), sorted(mine - tests_with(r"\bhealth\b"))      # and nothing out of thin air
    far = {r["test"] for r in got["tests"] if r["distance"] == 2}
    assert far and not far & mine and all(r["distance"] in (1, 2) for r in got["tests"])
    assert [r["distance"] for r in got["tests"]] == sorted(r["distance"] for r in got["tests"]), "the most direct first"


def test_an_import_inside_a_function():
    edges = [e for e in web().files["tests/test_downed.py"].edges if e[0] == "ds/world/health.py"]
    assert edges and all(inside.startswith("test_") for _t, _line, inside, _how in edges), edges
    with open(os.path.join(ROOT, "tests", "test_downed.py"), encoding="utf-8-sig") as f:
        lines = f.read().split("\n")
    assert all(lines[line - 1].startswith("    ") and "import" in lines[line - 1] for _t, line, _i, _h in edges)
    assert not re.search(r"^(?:from|import)\b[^\n]*\bhealth\b", "\n".join(lines), re.M), "test_downed imports it at the top now: take another file"
    row = next(r for r in web().answer("ds/world/health.py", 1, 12)["tests"] if r["test"] == "tests/test_downed.py")
    assert row["distance"] == 1 and "(in test_" in row["why"], row


def test_relative_imports():
    w = web()
    of = lambda rel: {e[0] for e in w.files[rel].edges}                                    # noqa: E731
    assert {"ds/world/combat.py", "ds/world/give.py", "ds/world/gameplay_commands.py"} <= of("ds/world/commands.py")     # from . import a, b
    assert "ds/unreal/bitio.py" in of("ds/world/body_report.py")                           # from ..unreal.bitio import BitReader
    assert "ds/world/health.py" in of("ds/server.py") and "ds/world/sim.py" in of("ds/server.py")       # from .world import x
    assert w.files["ds/world/commands.py"].alias["combat"] == ("mod", "ds/world/combat.py")
    assert w.absolute("unreal.bitio", 2, "ds/world/chat.py") == "ds.unreal.bitio" and w.absolute("", 1, "ds/world/chat.py") == "ds.world"


def test_a_module_reached_only_in_two_steps():
    assert not tests_with(r"^\s*(?:from|import)\b[^\n]*\bgameplay_commands\b"), "a test imports gameplay_commands now: take another module"
    near = web().answer("ds/world/gameplay_commands.py", 1, 12)
    assert not near["tests"], near["tests"]
    got = web().answer("ds/world/gameplay_commands.py", 2, 12)
    rows = {r["test"]: r for r in got["tests"]}
    assert "tests/test_commands.py" in rows and all(r["distance"] == 2 for r in rows.values()), sorted(rows)
    assert " -> ds/world/commands.py:" in rows["tests/test_commands.py"]["why"], rows["tests/test_commands.py"]["why"]
    code, lines, _err = cli("--tree", ROOT, "ds/world/gameplay_commands.py", "--depth", "1")
    assert code == 0 and "tests/test_commands.py" not in lines
    code, lines, _err = cli("--tree", ROOT, "ds/world/gameplay_commands.py")
    assert code == 0 and "tests/test_commands.py" in lines


def test_a_module_with_no_test():
    assert not tests_with(r"^\s*(?:from|import)\b[^\n]*__main__"), "a test imports ds/__main__.py now: take another module"
    got = web().answer("ds/__main__.py", 4, 12)
    assert got["tests"] == [] and got["by_name"] == [] and not got["join"]["reached"] and got["join"]["tests"] == []
    assert any("NO TEST FOUND" in n for n in got["notes"]), got["notes"]
    code, lines, err = cli("--tree", ROOT, "ds/__main__.py")
    assert code == 0 and lines == [] and "NO TEST FOUND" in err


def test_imports_by_a_fixed_name():
    w = web()
    how = lambda rel, target: {e[3] for e in w.files[rel].edges if e[0] == target}         # noqa: E731
    assert "by its name" in how("tests/test_own_shot.py", "ds/world/combat.py")            # __import__("ds.world.combat", fromlist=...)
    assert "by its name" in how("tests/test_progression_flow.py", "ds/world/events.py")    # module("events") -> import_module(f"ds.world.{name}")
    joined = {e[0] for e in w.files["ds/server.py"].edges if e[3] == "by its name"}        # for name in ("company", ...): import_module(f".world.{name}", ...)
    assert {"ds/world/company.py", "ds/world/storage.py", "ds/world/emotes.py"} <= joined, sorted(joined)
    assert all(e[2].startswith("DSProtocol.") for e in w.files["ds/server.py"].edges if e[3] == "by its name")
    computed = [(i.rel, pattern) for i in w.files.values() for _line, pattern in i.computed]
    assert ("ds/world/second_player.py", "ds.world.*") in computed, computed               # a name it cannot know: said, not guessed


def test_a_shelf_of_helpers_is_not_a_chain():
    """This file takes run() from tests/support.py. shape() of that file imports script_state.py: not this file's business."""
    w = web()
    assert ("name", "tests/support.py", "run") in w.files["tests/test_tests_for.py"].alias.values()
    assert any(e[0] == "ds/world/script_state.py" and e[2] == "shape" for e in w.files["tests/support.py"].edges)
    rows = {r["test"]: r for r in w.answer("ds/world/script_state.py", 2, 12)["tests"]}
    assert "tests/test_tests_for.py" not in rows and rows["tests/test_support.py"]["distance"] == 1
    assert not [r["why"] for r in rows.values() if "-> tests/support.py" in r["why"] and "(uses shape)" not in r["why"]]
    assert "tests/test_tests_for.py" in {r["test"] for r in w.answer("tests/support.py", 1, 12)["tests"]}       # the shelf itself: yes


def test_the_tests_own_ways_to_import():
    w = web()
    of = lambda rel: {e[0] for e in w.files[rel].edges}                                    # noqa: E731
    assert "tests/test_combat.py" in of("tests/test_bandits.py")                           # from test_combat import ... (its own folder on the path)
    assert "tests/test_trade_play.py" in of("tests/test_beach.py")                         # from tests import test_trade_play as T
    assert "tools/hidden_run.py" in of("tests/test_hidden_run.py")                         # from tools import hidden_run as H
    assert "tests/support.py" in of("tests/test_purse.py")
    assert not any(e[0].startswith("ds/world/") and e[0].endswith(("/types.py", "/random.py")) for i in w.files.values() for e in i.edges)
    got = w.answer("tests/test_combat.py", 1, 12)
    assert got["tests"][0]["test"] == "tests/test_combat.py" and got["tests"][0]["distance"] == 0           # the file itself first
    assert "tests/test_bandits.py" in direct(got)


def test_the_join_is_a_list_of_its_own():
    w = web()
    whole = [t["test"] for t in w.join_tests()]
    assert {"tests/test_everything.py", "tests/test_trade_play.py", "tests/test_rejoin.py", "tests/test_gameplay.py"} <= set(whole)
    assert not {"tests/test_purse.py", "tests/test_tests_for.py", "tests/test_worn_look.py"} & set(whole)
    by = {t["test"]: t for t in w.join_tests()}
    assert by["tests/test_everything.py"]["all_switches"] and by["tests/test_everything.py"]["plays"]
    assert any("Started" in s for s in by["tests/test_everything.py"]["starts_with"]), by["tests/test_everything.py"]
    assert whole.index("tests/test_everything.py") < whole.index("tests/test_join_world.py"), "who takes every switch comes first"
    # ds/server.py imports world_save.py when a game joins; no test imports it. Tests that import ds.server are NOT its tests
    assert not tests_with(r"^\s*(?:from|import)\b[^\n]*\bworld_save\b(?!\.py)(?! as)") - tests_with(r"import tests\.test_world_save|from tests\.test_world_save|test_world_save as")
    got = w.answer("ds/world/world_save.py", 2, 12)
    assert got["tests"] == [] and got["join"]["reached"] and "ds/server.py:" in got["join"]["how"]
    assert [r["test"] for r in got["by_name"]] == ["tests/test_world_save.py"], got["by_name"]             # by its own name
    listed = [r["test"] for r in got["join"]["tests"]]
    assert "tests/test_everything.py" in listed and "tests/test_world_save.py" not in listed
    code, lines, err = cli("--tree", ROOT, "ds/world/world_save.py")
    assert lines == ["tests/test_world_save.py"] and "--join lists them" in err
    code, lines, err = cli("--tree", ROOT, "ds/world/world_save.py", "--join")
    assert lines[0] == "tests/test_world_save.py" and "tests/test_everything.py" in lines and len(lines) == 1 + len(listed)
    code, lines, err = cli("--tree", ROOT, "ds/server.py", "--depth", "1")                 # asked for the join itself: the list comes unasked
    assert "tests/test_everything.py" in lines and "tests/test_gameplay.py" in lines and "tests/test_purse.py" not in lines


def test_by_a_switch_and_by_a_command():
    w = web()
    got = w.answer("ds/world/fishing.py", 2, 12)
    assert "ALTA_FISHING" in got["switches"] and "fish" in got["commands"], (got["switches"], got["commands"])
    have = {r["test"] for r in got["tests"]}
    named = {r["test"]: r for r in got["by_name"]}
    assert not have & set(named)
    users = tests_with(r"ALTA_FISHING\b")
    assert users, "no test names ALTA_FISHING any more: take another switch"
    if len(users) <= 12:
        assert users <= have | set(named), sorted(users - have - set(named))
        assert all("ALTA_FISHING" in named[t]["why"] for t in users - have if "is named after" not in named[t]["why"])
    else:
        assert any("ALTA_FISHING" in x for x in got["left_out"]), got["left_out"]
    cmds = w.answer("ds/world/gameplay_commands.py", 2, 12)                                # no test imports it: its commands find its tests
    assert {"horse", "lawless", "waypoint"} <= set(cmds["commands"]), sorted(cmds["commands"])
    said = tests_with(r"""["'][/!]waypoint\b""")
    assert said and said <= {r["test"] for r in cmds["tests"] + cmds["by_name"]}, sorted(said)
    assert w.own_switches("ds/server.py")[0] == [] and w.own_switches("ds/normal_start.py")[0] == []     # they only pass the switches on
    combat = w.answer("ds/world/combat.py", 1, 12)
    assert "kill" in combat["commands"] and 'names "combat"' in combat["commands"]["kill"], combat["commands"]   # self._part("combat", ...)


def test_fast_and_only_the_standard_library():
    web()
    assert _web[1] < 60.0, f"{_web[1]:.1f} s to read {len(web().files)} files"                 # MEASURED 2 to 4 s, 8 s on a busy machine
    assert len(web().files) > 300 and not [i.rel for i in web().files.values() if i.fault]
    import ast
    with open(T.__file__, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    names = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} \
        | {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert names - {"__future__"} <= set(sys.stdlib_module_names), names
    print(f"   ({len(web().files)} files read in {_web[1]:.1f} s)")


def test_started_from_anywhere():
    tool = os.path.join(ROOT, "tools", "tests_for.py")
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    health = os.path.join(ROOT, "ds", "world", "health.py")
    with tempfile.TemporaryDirectory() as elsewhere:
        for cwd, words in ((os.path.join(ROOT, "tools"), ["../ds/world/health.py"]), (elsewhere, ["--tree", ROOT, "health.py"])):
            out = subprocess.run([sys.executable, "-B", tool, *words, "--depth", "1"], cwd=cwd, env=env, capture_output=True, text=True, timeout=100)
            lines = out.stdout.splitlines()
            assert out.returncode == 0 and lines and lines[0] == "tests/test_health.py", (cwd, words, out.stdout[:300], out.stderr[:600])
            assert all(re.fullmatch(r"tests/test_\w+\.py", line) for line in lines), lines     # nothing but paths: it can be piped
            assert "# ds/world/health.py:" in out.stderr and f"# tree {ROOT}" in out.stderr
        was = os.getcwd()
        try:                                             # which tree: the one said, the one of the file, where we are, the tool's own
            os.chdir(elsewhere)
            assert T.find_tree(None, [health]) == ROOT and T.find_tree(None, ["ds.world.health"]) == ROOT
            assert T.find_tree(elsewhere, [health]) == os.path.abspath(elsewhere)
            os.makedirs(os.path.join(elsewhere, "ds")), os.makedirs(os.path.join(elsewhere, "tests", "deep"))
            assert os.path.samefile(T.find_tree(None, ["x.py"]), elsewhere)
            os.chdir(os.path.join(elsewhere, "tests", "deep"))
            assert os.path.samefile(T.find_tree(None, []), elsewhere) and T.find_tree(None, [health]) == ROOT
        finally:
            os.chdir(was)
    for word in ("ds/world/health.py", "ds\\world\\health.py", "ds.world.health", "health", "health.py", health, "./ds/world/health.py",
                 os.path.join("C:\\" if os.name == "nt" else "/", "some", "other", "copy", "ds", "world", "health.py")):
        assert T.rel_of(web(), word) == ("ds/world/health.py", ""), (word, T.rel_of(web(), word))
    assert T.rel_of(web(), "data/trade.json")[0] == "data/trade.json" and T.rel_of(web(), "__init__.py")[0] is None      # two have that name
    code, lines, err = cli("--tree", ROOT, "no_such_module.py", "ds/world/health.py", "--depth", "1")
    assert code == 2 and "NOT FOUND: no_such_module.py" in err and lines[0] == "tests/test_health.py"      # the others are still answered
    assert cli("--tree", os.path.join(ROOT, "data"), "x.py")[0] == 2 and cli("--tree", ROOT)[0] == 2


# -- a made-up tree: the exact lists --
FILES = {
    "run_all.bat": '@echo off\nset "ALTA_ALPHA=1"\nset "ALTA_GAMMA=1"\n',
    "data/alpha.json": "{}",
    "ds/__init__.py": "",
    "ds/server.py": '''"""The join."""
import importlib
from .world import core


class DSProtocol:
    def join(self):
        from .world import delta
        for name in ("alpha", "beta"):
            importlib.import_module(f".world.{name}", __package__).joined(self)

    def datagram_received(self, data, addr):
        pass
''',
    "ds/world/__init__.py": "",
    "ds/world/core.py": "VALUE = 1\n",
    "ds/world/alpha.py": '''"""ALTA_NOT_READ is only talked about here."""
import json
import os
from . import core
FILE = os.path.join(os.path.dirname(__file__), "..", "..", "data", "alpha.json")


def on():
    return os.environ.get("ALTA_ALPHA") == "1"
''',
    "ds/world/beta.py": "from .alpha import on\nfrom ..world import core as C\n",
    "ds/world/gamma.py": 'import os\n\n\ndef on():\n    return os.environ.get("ALTA_GAMMA")\n',
    "ds/world/delta.py": "import types\nimport random\n",
    "ds/world/lonely.py": "X = 1\n",
    "ds/world/commands.py": '''def command(usage, what):
    return lambda f: f


class Commands:
    @command("/zap [n]", "zaps")
    def cmd_zap(self, rest):
        return self._part("gamma", "gamma is off")

    @command("/core", "the core")
    def cmd_core(self, rest):
        from . import core
        return core.VALUE
''',
    "tests/test_alpha.py": "from ds.world import alpha\n\n\ndef helper():\n    return alpha.on()\n\n\ndef test_a():\n    assert helper() in (True, False)\n",
    "tests/test_beta.py": "def test_b():\n    from ds.world.beta import on\n    assert on() in (True, False)\n",
    "tests/test_far.py": "from tests.test_alpha import helper\n",
    "tests/test_bare.py": "import sys\nimport test_alpha\n",
    "tests/test_farther.py": "from tests import test_far as F\n",
    "tests/test_switch_only.py": 'import os\n\n\ndef test_g():\n    os.environ["ALTA_GAMMA"] = "1"\n',
    "tests/test_named.py": "def test_n(started):\n    started(ALTA_ALPHA='1')\n",
    "tests/test_zap.py": 'def test_z(c):\n    assert c.answer("/zap 3") and c.answer(f"!core {1}") and "x/zap" and f"{c}/zap"\n',
    "tests/test_whole.py": '''import re
from ds.server import DSProtocol
BAT = "run_all.bat"


def switches():
    return dict(re.findall(r'set "(ALTA_\\w+)=([^"]*)"', open(BAT).read()))


def new_server():
    return DSProtocol()


def started(**env):
    server = new_server()
    server.datagram_received(b"", None)
    return server


def test_w():
    assert started(**switches())
''',
    "tests/test_uses_started.py": "from tests.test_whole import started as begin\n\n\ndef test_u():\n    assert begin()\n",
    "tests/test_only_makes.py": "import ds.server as S\n\n\ndef test_m():\n    assert S.DSProtocol()\n",
    "tests/test_names_the_class.py": "from ds.server import DSProtocol\nLIMIT = DSProtocol.LIMIT if hasattr(DSProtocol, 'LIMIT') else 0\n",
    "tests/test_lonely_thing.py": '"""ds/world/lonely.py is only talked about here."""\n',
    "tests/test_broken.py": "def test_x(:\n",
    "tests/helper.py": "from ds.world import delta\n",
    "tests/test_through_helper.py": "\ufefffrom tests import helper\n",
    "tools/thing.py": "from ds.world import core\n",
    "ds/world/epsilon.py": "E = 5\n",
    "tests/shelf.py": "def with_eps():\n    from ds.world import epsilon\n    return epsilon.E\n\n\ndef other():\n    return 1\n\n\ndef through():\n    return with_eps()\n",
    "tests/test_takes_eps.py": "from tests.shelf import with_eps as eps\n\n\ndef test_e():\n    assert eps()\n",
    "tests/test_takes_other.py": "from tests.shelf import other\n\n\ndef test_o(with_eps=None):\n    assert other()\n",
    "tests/test_takes_through.py": "from tests import shelf as S\n\n\ndef test_t():\n    assert S.through()\n",
    "tests/test_takes_all.py": "from tests.shelf import *\n",
    "tests/test_leans_on_a_user.py": "from tests.test_takes_eps import test_e\n",
    "tests/test_takes_it_second_hand.py": "from tests.test_takes_eps import eps\n\n\ndef test_s():\n    assert eps()\n",
    "tests/test_leans_on_another.py": "from tests.test_takes_other import test_o\n",
    "tests/test_tool.py": "from tools import thing\n",
}


@contextlib.contextmanager
def made_up(changes=None):
    with tempfile.TemporaryDirectory() as folder:
        for rel, text in {**FILES, **(changes or {})}.items():
            if text is None:
                continue
            path = os.path.join(folder, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        yield folder


def test_the_exact_lists():
    with made_up() as tree:
        w = T.Web(tree)
        assert w.files["tests/test_broken.py"].fault.startswith("SyntaxError") and len(w.files) == len([f for f in FILES if f.endswith(".py")])
        got = w.answer("ds/world/alpha.py", 2, 12)
        rows = [(r["test"], r["distance"]) for r in got["tests"]]
        assert rows == [("tests/test_alpha.py", 1), ("tests/test_bare.py", 2), ("tests/test_beta.py", 2), ("tests/test_far.py", 2)], rows
        assert got["tests"][2]["why"] == "tests/test_beta.py:2 (in test_b) -> ds/world/beta.py:1 -> ds/world/alpha.py", got["tests"][2]["why"]
        assert [(r["test"], r["distance"]) for r in w.answer("ds/world/alpha.py", 3, 12)["tests"]][-1] == ("tests/test_farther.py", 3)
        assert got["switches"] == ["ALTA_ALPHA"] and "ALTA_NOT_READ" not in w.files["ds/world/alpha.py"].switches      # code, not explanations
        assert [r["test"] for r in got["by_name"]] == ["tests/test_named.py"] and "ALTA_ALPHA" in got["by_name"][0]["why"]     # a named argument
        assert got["join"]["reached"] and got["join"]["how"] == "ds/server.py:10 (in DSProtocol.join) imports ds/world/alpha.py", got["join"]["how"]
        # the join: who makes a DSProtocol, also through helpers and under another name; naming the class is not making one
        assert [(t["test"], t["plays"], t["all_switches"]) for t in w.join_tests()] == [
            ("tests/test_whole.py", True, True), ("tests/test_uses_started.py", True, False), ("tests/test_only_makes.py", False, False)]
        assert w.join_tests()[1]["starts_with"] == ["started (tests/test_whole.py)"] and w.join_tests()[2]["starts_with"] == ["DSProtocol"]
        joined = [r["test"] for r in got["join"]["tests"]]
        assert joined == ["tests/test_whole.py", "tests/test_uses_started.py", "tests/test_only_makes.py"], joined
        assert "takes every switch of a .bat, ALTA_ALPHA is in it" in got["join"]["tests"][0]["why"], got["join"]["tests"][0]["why"]
        # chains through ds/server.py are not followed: test_whole imports the server, the server imports core
        core = w.answer("ds/world/core.py", 2, 12)
        assert [(r["test"], r["distance"]) for r in core["tests"]] == [("tests/test_alpha.py", 2), ("tests/test_beta.py", 2), ("tests/test_tool.py", 2)]
        assert [r["test"] for r in core["by_name"]] == ["tests/test_zap.py"] and "/core" in core["by_name"][0]["why"]    # "!core" of an f-string
        server = w.answer("ds/server.py", 1, 12)
        assert [r["test"] for r in server["tests"]] == ["tests/test_names_the_class.py", "tests/test_only_makes.py", "tests/test_whole.py"]
        assert [r["test"] for r in server["join"]["tests"]] == ["tests/test_uses_started.py"]
        # by a name only: a switch, a command that names the module, the file's name in a test's explanation
        gamma = w.answer("ds/world/gamma.py", 2, 12)
        assert gamma["tests"] == [] and gamma["commands"] == {"zap": 'ds/world/commands.py:7 names "gamma"'}, gamma["commands"]
        assert [(r["test"], r["how"]) for r in gamma["by_name"]] == [("tests/test_switch_only.py", "name"), ("tests/test_zap.py", "name")]
        assert not gamma["join"]["reached"] and "/zap" in gamma["by_name"][1]["why"]
        lonely = w.answer("ds/world/lonely.py", 2, 12)
        assert [r["test"] for r in lonely["by_name"]] == ["tests/test_lonely_thing.py"] and lonely["tests"] == []
        assert "lonely.py" in lonely["by_name"][0]["why"]
        assert w.answer("ds/world/gamma.py", 2, 0)["by_name"] == [] and len(w.answer("ds/world/gamma.py", 2, 0)["left_out"]) == 2      # --common 0
        # a helper that is no test is walked through and never listed; a file that begins with a byte order mark is read
        delta = w.answer("ds/world/delta.py", 2, 12)
        assert [(r["test"], r["distance"]) for r in delta["tests"]] == [("tests/test_through_helper.py", 2)]
        assert not w.files["ds/world/delta.py"].edges, w.files["ds/world/delta.py"].edges      # import types, random: not ours
        assert w.answer("ds/world/__init__.py", 1, 12)["tests"][0]["why"].endswith("(its package) -> ds/world/__init__.py")
        # a file of helpers is a shelf: what one helper imports is reached only by who takes that helper (also through
        # another helper, also under another name), or by who takes all of it and cannot be followed
        eps = w.answer("ds/world/epsilon.py", 3, 12)
        assert [(r["test"], r["distance"]) for r in eps["tests"]] == [
            ("tests/test_takes_all.py", 2), ("tests/test_takes_eps.py", 2), ("tests/test_takes_through.py", 2),
            ("tests/test_leans_on_a_user.py", 3), ("tests/test_takes_it_second_hand.py", 3)], eps["tests"]
        why = {r["test"]: r["why"] for r in eps["tests"]}
        assert why["tests/test_takes_eps.py"] == "tests/test_takes_eps.py:1 (uses with_eps) -> tests/shelf.py:2 (in with_eps) -> ds/world/epsilon.py"
        assert why["tests/test_takes_through.py"].startswith("tests/test_takes_through.py:1 (uses with_eps) -> tests/shelf.py:2")
        assert why["tests/test_leans_on_a_user.py"].startswith("tests/test_leans_on_a_user.py:1 (uses test_e, with_eps) -> tests/test_takes_eps.py:1 (uses with_eps)")
        assert why["tests/test_takes_it_second_hand.py"].startswith("tests/test_takes_it_second_hand.py:1 (uses test_e, with_eps) -> tests/test_takes_eps.py:1 ")
        assert "(uses" not in why["tests/test_takes_all.py"]
        shelf = [r["test"] for r in w.answer("tests/shelf.py", 1, 12)["tests"]]             # asked for the shelf itself: all who import it
        assert shelf == ["tests/test_takes_all.py", "tests/test_takes_eps.py", "tests/test_takes_other.py", "tests/test_takes_through.py"], shelf


def test_the_command_line_and_since():
    changed = {"ds/world/core.py": "VALUE = 2\n", "data/alpha.json": '{"a": 1}', "tests/test_new.py": "from ds.world import gamma\n",
               "ds/world/lonely.py": None, "run_all.bat": 'set "ALTA_ALPHA=0"\n', "data/saved_game.json": "{}", "gateway/x.py": "import os\n"}
    with made_up() as old, made_up(changes=changed) as new:
        code, lines, err = cli("--tree", new, "ds/world/alpha.py", "ds/world/gamma.py", "--why")
        assert code == 0 and [line.split("\t")[:2] for line in lines] == [
            ["tests/test_alpha.py", "1"], ["tests/test_new.py", "1"], ["tests/test_bare.py", "2"], ["tests/test_beta.py", "2"],
            ["tests/test_far.py", "2"], ["tests/test_named.py", "name"], ["tests/test_switch_only.py", "name"], ["tests/test_zap.py", "name"]], lines
        assert all(len(line.split("\t")) == 3 for line in lines) and "could not be read" in err and "tests/test_broken.py" in err
        code, plain, _err = cli("ds/world/alpha.py", "ds/world/gamma.py", cwd=new)          # started in the server folder, no --tree
        assert code == 0 and plain == [line.split("\t")[0] for line in lines]
        code, lines, err = cli("--tree", new, "--since", old, "--why")
        assert code == 0 and "5 files differ" in err and "gone: ds/world/lonely.py" in err and "gateway/" in err, err
        assert "saved_game" not in err and "new: tests/test_new.py" in err and "changed: ds/world/core.py" in err
        got = {line.split("\t")[0]: line.split("\t")[1:] for line in lines}
        assert got["tests/test_new.py"] == ["0", "it is the file itself"] and lines[0].startswith("tests/test_new.py\t0\t")
        assert got["tests/test_alpha.py"][0] == "2" and got["tests/test_tool.py"][0] == "2"                 # through core.py
        assert got["tests/test_whole.py"] == ["1", "tests/test_whole.py:3 names run_all.bat; it is the file itself"], got["tests/test_whole.py"]
        assert got["tests/test_uses_started.py"] == ["2", "tests/test_whole.py:3 names run_all.bat; tests/test_uses_started.py:1 -> tests/test_whole.py"]
        assert "tests/test_switch_only.py" not in got, "gamma.py did not change"
        assert "data/alpha.json (not a module; named in the code of 1 file: ds/world/alpha.py)" in err, err
        code, lines, _err = cli("--tree", new, "data/alpha.json", "--why")                  # a data file: the tests of who names it, one step on
        assert [line.split("\t") for line in lines] == [
            ["tests/test_alpha.py", "2", "ds/world/alpha.py:5 names alpha.json; tests/test_alpha.py:1 -> ds/world/alpha.py"],
            ["tests/test_named.py", "name", "tests/test_named.py:2 names the switch ALTA_ALPHA"]], lines
        code, lines, _err = cli("--tree", new, "--since", old, "--json")
        full = json.loads("\n".join(lines))
        assert {d["file"]: d["what"] for d in full["differs"]} == {
            "data/alpha.json": "changed", "ds/world/core.py": "changed", "ds/world/lonely.py": "gone", "run_all.bat": "changed", "tests/test_new.py": "new"}
        assert full["tests"][0]["test"] == "tests/test_new.py" and full["cannot_see"] and full["files_read"] == len(T.Web(new).files)
        assert [t["test"] for t in full["join_tests"]][0] == "tests/test_whole.py" and full["unread"][0].startswith("tests/test_broken.py")
        assert full["answers"]["ds/world/core.py"]["join"]["reached"] is True
        assert cli("--tree", new, "--since", os.path.join(old, "nowhere"))[0] == 2


if __name__ == "__main__":
    run(globals())
