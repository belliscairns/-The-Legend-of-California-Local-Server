"""ds/switches.py, the one place that reads the ALTA_ settings: what the words mean, that reading is live, that an unknown
name is a warning and never an error, that the SWITCHES table is what the code reads, and the proof that every read the
codemod rewrote (tests/switch_rewrites.json: the old text and the new one) means the same for every value.
Nothing here opens a port or writes a save. `python tests/test_switches.py [name]`."""
import ast
import builtins
import importlib
import importlib.util
import itertools
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ds import switches  # noqa: E402

VALUES = (None, "", "0", "1", "on", "off", "yes", "no", "true", "false", "2", "x")       # None: the setting is not there
MORE = (" ON ", "True", "YES", " 0", "Off", "  ", "8", "back", "beam,arrow", "1 ", "\ttrue\n", "No", "FALSE", "tents", "0.5")
PROBE = "ALTA_ZZ_SWITCH_TEST"
REPAIRED = {"ALTA_SAVE_WORLD"}                           # code review 24 December 2026, note 5: was tested as exactly "1"


class Setting:
    """One setting has one value (None: it is not there) for the time of a `with`."""

    def __init__(self, name, value):
        self.name, self.value = name, value

    def __enter__(self):
        self.before = os.environ.get(self.name)
        if self.value is None:
            os.environ.pop(self.name, None)
        else:
            os.environ[self.name] = self.value

    def __exit__(self, *_):
        if self.before is None:
            os.environ.pop(self.name, None)
        else:
            os.environ[self.name] = self.before


def scan():
    spec = importlib.util.spec_from_file_location("switch_scan", os.path.join(ROOT, "tools", "switch_scan.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["switch_scan"] = mod
    spec.loader.exec_module(mod)
    return mod


# The helpers as the modules wrote them before 24 December 2026, word for word (READ: the base of swarm 11).
OLD = {
    (False, False): lambda name, d="": os.environ.get(name, d).strip().lower() in ("1", "on", "yes", "true"),               # combat._on
    (True, False): lambda name, d="": os.environ.get(name, d).strip().lower() not in ("", "0", "off", "no", "false"),       # building.on
    (True, True): lambda name, d="1": os.environ.get(name, d).strip().lower() not in ("0", "off", "no", "false"),           # join_db
}


def test_the_words_mean_what_the_old_helpers_meant():
    for (other, empty), old in OLD.items():
        for default in ("", "0", "1", "on", "off", "x"):
            for value in VALUES + MORE:
                with Setting(PROBE, value):
                    assert switches.on(PROBE, default, other=other, empty=empty) is old(PROBE, default), (other, empty, default, value)
    for value in VALUES + MORE:
        with Setting(PROBE, value):
            assert switches.on(PROBE) is (value is not None and value.strip().lower() in ("1", "on", "yes", "true")), value
            assert switches.on(PROBE, True) is (value is None or value.strip().lower() in ("1", "on", "yes", "true")), value
    for word in ("1", "on", "ON", " yes ", "True"):
        assert switches.is_on(word) and switches.is_on(word, other=True)
    for word in ("0", "off", "No", " FALSE "):
        assert not switches.is_on(word) and not switches.is_on(word, other=True, empty=True)
    assert not switches.is_on("") and not switches.is_on("  ", other=True) and switches.is_on("", empty=True)
    assert not switches.is_on("8") and switches.is_on("8", other=True) and switches.is_on("back", other=True)


def test_text_and_number():
    for value in VALUES + MORE:
        with Setting(PROBE, value):
            assert switches.text(PROBE) == os.environ.get(PROBE, "") and switches.text(PROBE, "d") == os.environ.get(PROBE, "d")
            assert switches.text(PROBE, None) == os.environ.get(PROBE)
            for kind in (float, int):
                for default in (7, "7", 2.5, 0):
                    try:
                        want = ("value", kind(os.environ.get(PROBE) or default))
                    except ValueError:
                        want = ("ValueError",)
                    try:
                        got = ("value", switches.number(PROBE, default, kind))
                    except ValueError:
                        got = ("ValueError",)
                    assert got == want and type(got[-1]) is type(want[-1]), (value, kind, default, got, want)
    with Setting(PROBE, None):
        assert switches.number(PROBE, 8) == 8.0 and switches.number(PROBE, "3", int) == 3


def test_a_setting_is_read_at_every_call():
    with Setting(PROBE, None):
        assert not switches.on(PROBE) and switches.text(PROBE) == ""
        os.environ[PROBE] = "yes"
        assert switches.on(PROBE) and switches.text(PROBE) == "yes"
        os.environ[PROBE] = "off"
        assert not switches.on(PROBE)
        del os.environ[PROBE]
        assert switches.on(PROBE, True) and switches.number(PROBE, 5) == 5.0


def test_an_unknown_name_is_a_warning_and_never_an_error():
    known = {row[0] for row in switches.SWITCHES}
    assert "ALTA_ZONES" in known and "ALTA_SAVE_WORLD" in known
    here = {"ALTA_ZONES": "1", "ALTA_ZONEZ": "1", "ALTA_NO_SUCH_THING_AT_ALL": "x", "PATH": "c:", "alta_map": "1"}
    assert switches.unknown(here) == ["ALTA_NO_SUCH_THING_AT_ALL", "ALTA_ZONEZ"]
    lines = switches.warnings(here)
    assert len(lines) == 2 and "ALTA_ZONEZ" in lines[1] and "did you mean ALTA_ZONES?" in lines[1], lines
    assert "did you mean" not in lines[0]
    assert switches.unknown({"ALTA_ZONES": "1", "ALTA_SAVE": "on"}) == [] and switches.warnings({}) == []
    with Setting("ALTA_ZONEZ", "1"):                     # in the real environment too, and reading it is no error either
        assert "ALTA_ZONEZ" in switches.unknown() and switches.text("ALTA_ZONEZ") == "1" and switches.on("ALTA_ZONEZ")
        assert "ALTA_ZONEZ" in switches.unlisted         # a read of a name the table does not have is remembered


def test_the_start_says_them():
    """ds.play says the unknown settings right after the line with all settings, through the log (so the console shows it)."""
    with open(os.path.join(ROOT, "ds", "play.py"), encoding="utf-8") as f:
        text = f.read()
    a, b = text.index("normal_start.described()"), text.index("switches.warnings()")
    assert a < b and text.count("switches.warnings()") == 1 and "log.warning(\"%s\", line)" in text[b:b + 200]


def test_the_table_is_what_the_code_reads():
    rows = switches.SWITCHES
    names = [row[0] for row in rows]
    assert len(names) > 300 and names == sorted(set(names))
    for name, default, what, owner in rows:
        assert name.startswith("ALTA_") and isinstance(default, str) and isinstance(what, str), name
        assert os.path.isfile(os.path.join(ROOT, owner)), (name, owner)
    assert switches.described("ALTA_ZONES")[3] == "ds/world/encounters.py" and switches.described("ALTA_NO") is None
    s = scan()
    now = {(r["name"], r["default"]) for r in s.table(s.table_tree(ROOT), s.Path(ROOT))}        # the words about a setting and
    stale = sorted(now ^ {(row[0], row[1]) for row in rows})                                     # its owner may lag behind
    assert not stale, f"the table in ds/switches.py is old: run `python tools/switch_scan.py --table` ({stale[:6]})"
    on, rem = s.bat_settings(s.Path(ROOT))
    assert len(on) > 80, len(on)
    assert not (set(on) | set(rem)) - set(names), sorted((set(on) | set(rem)) - set(names))     # the start file has no typing mistake


def test_no_module_reads_the_environment_itself():
    """Every read of a setting in ds/ goes through ds/switches.py. What is left reads names it is handed while the
    server runs (second_player.py keeps and puts back whole settings; saddle.py is given its names in a loop)."""
    s = scan()
    tree = s.Tree(ROOT)
    left = [f"{r.mod.rel}:{r.node.lineno} {', '.join(r.names)}" for r in tree.reads
            if r.kind in ("get", "getenv", "index", "in") and any(n.startswith("ALTA_") for n in r.names)]
    assert not left, "these read os.environ themselves: use switches.on/text/number (the codemod apply_switches.py does it): " + "; ".join(left)
    nameless = sorted({r.mod.rel for r in tree.reads if r.kind in ("get", "getenv", "index", "in") and not r.names})
    assert set(nameless) <= {"ds/world/second_player.py", "ds/world/saddle.py"}, nameless
    assert not [r for r in tree.reads if r.kind.startswith("switches.") and not r.names and not r.helper], "a read whose name the scan cannot follow"


def _free(expression):
    return {n.id for n in ast.walk(ast.parse("(" + expression + "\n)", mode="eval")) if isinstance(n, ast.Name)}


def _outcome(code, space):
    try:
        value = eval(code, space)
        return ("value", type(value).__name__, value)
    except Exception as e:                               # noqa: BLE001 - the kind of error is part of what a read means
        return ("error", type(e).__name__)


def test_every_rewrite_means_the_same():
    """For each read the codemod rewrote: the old text and the new one, worked out in the module itself, for the setting not
    there and for every value of VALUES and MORE. The same value or the same kind of error, every time. Names that are
    parameters where the read stands get test values: the name of the setting a test name, a default some words and numbers."""
    path = os.path.join(ROOT, "tests", "switch_rewrites.json")
    with open(path, encoding="utf-8") as f:
        records = json.load(f)
    assert len(records) > 300, len(records)
    compared = repaired = 0
    gone, empty_proof, differ = [], [], []
    for rec in records:
        try:
            module = importlib.import_module(rec["file"][:-3].replace("/", "."))
        except ImportError as e:
            gone.append(f"{rec['file']}: {e}")
            continue
        space = dict(vars(module))
        space.setdefault("os", os)
        space.setdefault("switches", switches)
        tail = " or None" if rec.get("used_as") == "or" else ""       # `get(N) or x` -> `text(N) or x`: only a value that counts
        old = compile("(" + rec["old"] + "\n)" + tail, "<old>", "eval")
        new = compile("(" + rec["new"] + "\n)" + tail, "<new>", "eval")
        missing = sorted(n for n in _free(rec["old"]) | _free(rec["new"]) if n not in space and not hasattr(builtins, n))
        for n in list(missing):                          # a module the function imports itself (`from .world import x`)
            for place in (module.__package__, "ds.world", "ds"):
                try:
                    space[n] = importlib.import_module(f"{place}.{n}")
                    missing.remove(n)
                    break
                except ImportError:
                    pass
        if rec["kind"] == "word":                        # a helper that judges a word it is given
            for word in VALUES[1:] + MORE + (None, 5):
                a, b = _outcome(old, {**space, rec["name"]: word}), _outcome(new, {**space, rec["name"]: word})
                compared += 1
                if a != b:
                    differ.append((rec["file"], rec["function"], word, a, b))
            continue
        in_name = [n for n in missing if n in _free(rec["name"])]
        others = [n for n in missing if n not in in_name]
        tries = {"on()": ("", "0", "1", "on", "off", "x", " Yes "), "not on()": ("", "0", "1", "on", "off", "x", " Yes "),
                 "number()": ("7", 7, 2.5, "x", "0", 0)}.get(rec["what"], ("", "d", "0", None))
        real = 0
        for combo in itertools.islice(itertools.product(tries, repeat=len(others)), 64):
            bound = {**space, **{n: PROBE for n in in_name}, **dict(zip(others, combo))}
            try:
                name = eval(compile("(" + rec["name"] + "\n)", "<name>", "eval"), bound)
            except Exception:                            # noqa: BLE001
                name = None
            if not isinstance(name, str) or not name.startswith("ALTA_"):
                continue
            for value in VALUES + MORE:
                with Setting(name, value):
                    a, b = _outcome(old, dict(bound)), _outcome(new, dict(bound))
                compared += 1
                real += a[0] == "value"
                if rec.get("repair"):
                    assert name in REPAIRED, name
                    now_on = value is not None and value.strip().lower() in ("1", "on", "yes", "true")
                    was_on = value == "1"
                    negated = rec["what"].endswith("not on()")
                    assert a == ("value", "bool", was_on != negated) and b == ("value", "bool", now_on != negated), (rec, value, a, b)
                    repaired += a != b
                elif a != b:
                    differ.append((rec["file"], rec["function"], rec["old"], value, combo, a, b))
        if not real:
            empty_proof.append(f"{rec['file']} {rec['function']}: {rec['old'][:60]}")
    assert not differ, f"{len(differ)} differences, the first: {differ[:3]}"
    assert repaired == 2 * len([v for v in VALUES + MORE if v is not None and v != "1" and v.strip().lower() in ("1", "on", "yes", "true")]), repaired
    print(f"  {len(records)} rewrites, {compared} comparisons, none differs; the repair of ALTA_SAVE_WORLD changes {repaired} answers, "
          f"all from off to on for on, yes, true")
    for line in gone:
        print("  module gone, its rewrites not compared:", line)
    for line in empty_proof:
        print("  could not be worked out any more (the code round it has changed):", line)
    assert len(gone) + len(empty_proof) <= len(records) // 20, (gone[:3], empty_proof[:3])


def test_save_world_takes_the_on_words():
    """The review's fault: ALTA_SAVE_WORLD=on was silently off. persistence.py asks switches.on() now, at both places."""
    with open(os.path.join(ROOT, "ds", "world", "persistence.py"), encoding="utf-8") as f:
        text = f.read()
    assert text.count('switches.on("ALTA_SAVE_WORLD")') == 2 and 'get("ALTA_SAVE_WORLD")' not in text
    for value, want in (("1", True), ("on", True), ("yes", True), ("true", True), ("ON", True), ("0", False), ("off", False),
                        ("", False), ("2", False), ("x", False), (None, False)):
        with Setting("ALTA_SAVE_WORLD", value):
            assert switches.on("ALTA_SAVE_WORLD") is want, value


def test_importing_reads_only_known_names():
    """Whatever a module reads while it is imported is in the table (a read of a name that is not shows in `unlisted`)."""
    import pkgutil
    import ds
    failed = []
    for info in pkgutil.walk_packages(ds.__path__, "ds."):
        if info.name.endswith("__main__"):
            continue
        try:
            importlib.import_module(info.name)
        except ModuleNotFoundError as e:                 # a package that is not part of ds (altaproto): not this test's
            if (e.name or "").split(".")[0] == "ds":
                failed.append(f"{info.name}: {e}")
            else:
                print(f"  {info.name} needs {e.name}, which is not here: not imported")
        except Exception as e:                           # noqa: BLE001
            failed.append(f"{info.name}: {type(e).__name__}: {e}")
    assert not failed, failed
    strangers = {n for n in switches.unlisted if not n.startswith(PROBE) and n != "ALTA_ZONEZ"}       # not this file's own
    assert not strangers, f"read, and not in the table of ds/switches.py (run tools/switch_scan.py --table): {sorted(strangers)}"


if __name__ == "__main__":
    for test in [f for n, f in list(globals().items()) if n.startswith("test_") and (len(sys.argv) < 2 or sys.argv[1] in n)]:
        test()
        print(f"{test.__name__}: OK", flush=True)
