"""ds/world/hooks.py: the ordered hook list that stands where parts used to replace each other's functions, the lists the
server has today with their numbers, and the event bus that no longer goes deaf at a join (swarm 11, 24 December 2026).

What the joined parts DO, step by step, before and after the lists: tests/test_hooks_keep_order.py.
Standalone: `python tests/test_hooks.py [test_name ...]`."""
import ast
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ds.world import events, hooks  # noqa: E402
from ds.world.hooks import HookClash, Hooks  # noqa: E402


def refused(do, kind, *words):
    try:
        do()
    except kind as ex:
        assert type(ex) is kind or kind is ValueError, type(ex)
        assert all(word in str(ex) for word in words), (str(ex), words)
        return str(ex)
    raise AssertionError(f"no {kind.__name__} was raised")


# --- the list itself -----------------------------------------------------------------------------------------------------
def test_small_numbers_are_outside():
    seen = []
    row = Hooks("a swing", lambda how: seen.append(("the thing itself", how)) or "done")
    row.add(lambda how: seen.append(("after 10", how)), order=10, name="last to act", kind="after")
    row.add(lambda how: seen.append(("before 30", how)), order=30, name="inner", kind="before")
    row.add(lambda go, how: (seen.append(("around 20 in", how)), go(how), seen.append(("around 20 out", how)))[1],
            order=20, name="middle", kind="around")
    assert row("axe") == "done"
    assert seen == [("around 20 in", "axe"), ("before 30", "axe"), ("the thing itself", "axe"), ("around 20 out", "axe"),
                    ("after 10", "axe")], seen
    assert row.names() == ["last to act", "middle", "inner"]
    assert row.listed() == [(10, "last to act", "after"), (20, "middle", "around"), (30, "inner", "before")]
    assert "a swing" in repr(row) and "20 middle (around)" in repr(row)
    print("the smallest number hears of the call first and of its result last; before, after, around: OK")


def test_around_changes_the_arguments_the_result_or_stops():
    got = []
    row = Hooks("a hit", lambda number, damage, head=False: got.append((number, damage, head)) or True)
    row.add(lambda go, number, damage, *more, **named: go(number, damage * 2, *more, **named), order=10, name="doubles", kind="around")
    row.add(lambda go, number, damage, *more, **named: False if number == 7 else go(number, damage, *more, **named),
            order=20, name="spares number 7", kind="around")
    row.add(lambda go, *a, **k: "hit" if go(*a, **k) else "missed", order=5, name="says it in a word", kind="around")
    assert row(1, 10.0) == "hit" and row(1, 10.0, True) == "hit" and row(1, 10.0, head=True) == "hit"
    assert got == [(1, 20.0, False), (1, 20.0, True), (1, 20.0, True)], got
    assert row(7, 10.0) == "missed" and len(got) == 3, "the call ended at the hook that did not go on"
    print("around: other arguments, another result, or the call ends there: OK")


def test_nothing_behind_and_more():
    empty = Hooks("nothing")
    assert empty() is None and empty(1, a=2) is None and empty.names() == []
    said = []
    row = Hooks("a right click")
    row.add(lambda go, key: said.append((key, go.more)) or go(key), order=10, name="outer", kind="around")
    assert row("hat") is None and said == [("hat", False)], "no hook and no base behind it: go.more is False, go gives None"
    row.add(lambda go, key: said.append((key, go.more)) or go(key), order=20, name="inner", kind="around")
    row("hat")
    assert said[1:] == [("hat", True), ("hat", False)]
    row.base = lambda key: key.upper()
    assert row("hat") == "HAT" and said[-2:] == [("hat", True), ("hat", True)]
    print("go.more says whether anything stands behind a hook; nothing behind gives None: OK")


def test_two_hooks_cannot_have_one_place_or_one_name():
    row = Hooks("combat.strike")
    first = row.add(lambda *a: None, order=10, name="meal", kind="before")
    assert callable(first)
    said = refused(lambda: row.add(lambda *a: None, order=10, name="worn stats", kind="before"), HookClash,
                   "combat.strike", "order 10", "'meal'", "'worn stats'")
    assert "number of its own" in said
    refused(lambda: row.add(lambda *a: None, order=20, name="meal", kind="before"), HookClash, "combat.strike", "'meal'",
            "there already", "order 10")
    assert row.listed() == [(10, "meal", "before")], "a clash adds nothing"
    row.add(lambda *a: None, order=20, name="worn stats", kind="around")
    refused(lambda: row.add(lambda *a: None, order=20, name="meal", kind="before", replace=True), HookClash, "order 20", "'worn stats'")
    assert issubclass(HookClash, ValueError)
    # a part that joins the same thing again: the newest takes the place of its older self
    newest = []
    row.add(lambda *a: newest.append(a), order=10, name="meal", kind="before", replace=True)
    row(1)
    assert newest == [(1,)] and row.names() == ["meal", "worn stats"]
    row.add(lambda *a: None, order=30, name="meal", kind="before", replace=True)
    assert row.listed() == [(20, "worn stats", "around"), (30, "meal", "before")], "with replace it may also move"
    for bad, words in ((dict(order=40, name="x", kind="first"), ("before, after, around", "'first'")),
                       (dict(order="40", name="x"), ("whole number",)), (dict(order=True, name="x"), ("whole number",)),
                       (dict(order=40, name=""), ("needs a name",))):
        refused(lambda bad=bad: row.add(lambda: None, **bad), ValueError, "combat.strike", *words)
    refused(lambda: row.add("not a function", order=40, name="x"), ValueError, "nothing that can be called")
    assert row.has("meal") and row.remove("meal") and not row.has("meal") and not row.remove("meal")
    print("the same number or the same name twice is a clear fault; replace is for the same part joining again: OK")


def test_a_fault_in_a_hook_reaches_the_caller_and_a_change_counts_from_the_next_call():
    row = Hooks("a shot", lambda: "bang")

    def broken():
        raise KeyError("no such gun")
    row.add(broken, order=10, name="broken", kind="before")
    refused(row, KeyError, "no such gun")
    row.remove("broken")
    late = []
    row.add(lambda: row.add(lambda: late.append(1), order=20, name="came late", kind="before", replace=True), order=10,
            name="adds one", kind="before")
    assert row() == "bang" and late == [], "the list is read once, at the start of a call"
    assert row() == "bang" and late == [1]
    print("what a hook raises is raised to the caller; a hook added in a call counts from the next one: OK")


def test_on_stands_in_the_place_of_the_function():
    class Fight:
        def __init__(self):
            self.hits = []

        def strike(self, number, damage):
            self.hits.append((number, damage))
            return True

        def twice(self, number, damage):
            return self.strike(number, damage) and self.strike(number, damage)     # asks by name, as combat.py does

    fight = Fight()
    hits = hooks.on(fight, "strike")
    assert isinstance(hits, Hooks) and fight.strike is hits and hooks.on(fight, "strike") is hits, "made once"
    assert hits.what == "Fight.strike" and hits.base == Fight.strike.__get__(fight) and hits.names() == []
    assert fight.strike(1, 5.0) is True and fight.hits == [(1, 5.0)], "with no hook it is the function"
    hits.add(lambda go, number, damage: go(number, damage + 1), order=10, name="one more", kind="around")
    assert fight.twice(2, 5.0) and fight.hits[1:] == [(2, 6.0), (2, 6.0)], "who asks by name passes the hooks"
    bare = type("Anim", (), {"on_blow": None})()
    blows = hooks.on(bare, "on_blow", "a swing")
    assert blows.base is None and blows.what == "a swing" and bare.on_blow("fists") is None
    assert hooks.on(type("None_", (), {})(), "missing").base is None
    print("hooks.on: the list takes the function's place once, the function is what stands behind it: OK")


def test_under_is_the_thing_itself():
    anim = type("Anim", (), {"on_blow": None})()
    hooks.under(anim, "on_blow", len)
    assert anim.on_blow is len, "with no list it is the plain attribute, as it always was"
    heard = []
    hooks.on(anim, "on_blow").add(lambda how: heard.append(how), order=10, name="listens", kind="after")
    assert anim.on_blow("fists") == 5 and heard == ["fists"]
    hooks.under(anim, "on_blow", str.upper)
    assert isinstance(anim.on_blow, Hooks) and anim.on_blow("axe") == "AXE" and heard == ["fists", "axe"], \
        "with a list it becomes the base, and who hung himself on before stays"
    print("hooks.under: the base of the list, or the plain attribute when there is none: OK")


def test_hooks_imports_nothing_of_the_server():
    tree = ast.parse(open(os.path.join(ROOT, "ds", "world", "hooks.py"), encoding="utf-8").read())
    imports = [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]
    assert [(getattr(n, "module", None), [a.name for a in n.names]) for n in imports] == [("__future__", ["annotations"])]
    print("hooks.py imports nothing but annotations: OK")


# --- the lists the server has ---------------------------------------------------------------------------------------------
REPLACED = re.compile(r"^\s*(?:[\w\.]+,\s*)*\b(?:(?!self\b)\w+\.(?:fire|strike|blow|on_blow|on_equip)|(?:items|moves)\.use)"
                      r"\s*(?:,\s*[\w\.]+\s*)*=(?!=)")


def test_nobody_replaces_these_functions_any_more():
    """combat.fire, combat.strike, combat.blow, the animation's on_blow, item_moves' on_equip and use: an assignment to one
    of them from outside is the old way. (A plain `x.y = z` is looked for; tests may still put a stand-in there.)"""
    found = []
    folder = os.path.join(ROOT, "ds", "world")
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".py"):
            continue
        for n, line in enumerate(open(os.path.join(folder, name), encoding="utf-8-sig"), 1):
            if REPLACED.match(line):
                found.append(f"{name}:{n}: {line.strip()[:110]}")
    assert not found, "replaced by hand again:\n  " + "\n  ".join(found)
    print("no file of ds/world assigns fire, strike, blow, on_blow, on_equip or use of another part: OK")


def test_the_lists_of_a_whole_server_and_their_numbers():
    from ds.world import gameplay, progression, stations
    from tests.test_trade_play import Started
    progression._last, progression._kept, gameplay._last, gameplay._kept = None, {}, None, {}
    events.forget()
    on = {"ALTA_SURVIVAL": "1", "ALTA_EQUIPMENT": "1", "ALTA_DURABILITY": "1", "ALTA_HORSES": "1", "ALTA_MOUNTS": "1",
          "ALTA_COMBAT": "1", "ALTA_COMBAT_ANIMALS": "1", "ALTA_TRADE": "1", "ALTA_BLOWS": "1", "ALTA_GATHER": "1",
          "ALTA_THROW": "1", "ALTA_STATIONS": "1", "ALTA_DIG": "1", "ALTA_FISHING": "1"}
    with Started(**on) as g:
        s = g.server
        fight, anim, items = s.combat, s.body_anim, s.item_moves
        assert not g.faults.lines, g.faults.lines
        plain = type(fight)
        assert fight.fire.listed() == [(10, "meal", "before"), (20, "wear", "around")]
        assert fight.fire.base == plain.fire.__get__(fight) and anim.on_shot is fight.fire, "the weapons call the list"
        assert fight.strike.listed() == [(10, "meal", "around"), (20, "worn stats", "around"), (30, "own animal", "around")]
        assert fight.strike.base == plain.strike.__get__(fight)
        assert fight.blow.listed() == [(10, "meal", "before")] and fight.blow.base == plain.blow.__get__(fight)
        assert anim.on_blow.listed() == [(10, "digging", "after"), (20, "throwing", "around"), (30, "gathering", "after")]
        assert anim.on_blow.base == plain.blow.__get__(fight), "the bare blow, not combat.blow's list: as it always was"
        assert items.on_equip.listed() == [(10, "throwing", "around"), (20, "clothing", "around")] and callable(items.on_equip.base)
        assert items.use.listed() == [(10, "fishing", "around")] and items.use.base == type(items).use.__get__(items)
        assert stations.of(s.trade).dig is not None
        again = s.gameplay = gameplay.from_env(s)        # a second join on the same fight and backpack adds nothing twice
        assert again is not None and len(fight.fire.names()) == 2 and len(fight.strike.names()) == 3
        assert items.on_equip.names() == ["throwing", "clothing"]
    with Started(ALTA_BLOWS="1") as g:                   # nothing joined: plain functions, no list anywhere but the fight's own two
        s = g.server
        assert s.gameplay is None and s.combat.fire.names() == [] and s.combat.strike.names() == []
        assert s.body_anim.on_shot is s.combat.fire and s.body_anim.on_blow == s.combat.blow
        assert not isinstance(s.combat.blow, Hooks) and not isinstance(s.item_moves.on_equip, Hooks)
        assert not isinstance(s.item_moves.use, Hooks)
    events.forget()
    print("a whole server: shot 10 meal 20 wear; hit 10 meal 20 worn stats 30 own animal; swing 10 digging 20 throwing "
          "30 gathering; right click 10 throwing 20 clothing; use 10 fishing: OK")


# --- the event bus at a join ----------------------------------------------------------------------------------------------
def test_forget_join_before_leaves_who_came_with_this_join():
    events.forget()
    heard = []
    def old(what, facts): heard.append(("old", what))                    # noqa: E704
    def early(what, facts): heard.append(("early", what))                # noqa: E704
    def late(what, facts): heard.append(("late", what))                  # noqa: E704
    try:
        events.listen(old)
        events.listen(old, "kill")                       # twice, as a part of the join before may have
        events.join_begins()
        events.listen(early)
        events.forget_join_before()
        events.listen(late)
        events.tell("kill")
        assert heard == [("early", "kill"), ("late", "kill")], heard
        del heard[:]
        events.forget_join_before()                      # nobody said that a join began: everybody, as forget() does
        events.tell("kill")
        assert heard == [] and events._listeners == []
        events.listen(old)
        events.listen(late)
        events.join_begins()
        events.forget(late)                              # somebody who leaves by himself in between is no trouble: the
        events.listen(early)                             # others of the join before are still known (FOUND with a kept
        events.forget_join_before()                      # world: challenge_list.py does this at every join)
        assert [f for f, _ in events._listeners] == [early]
    finally:
        events.forget()
    print("the listeners of the join before go, who listened since this join began stays; unmarked it is forget(): OK")


def test_who_listens_early_in_a_join_is_not_deaf_after_it():
    """The fault: progression.from_env emptied the bus for everybody, also for a part of the SAME join that had begun to
    listen before it (the player's own part and the world are made first, ds/server.py)."""
    from ds.world import gameplay, progression
    from tests.test_rejoin import second_game
    from tests.test_trade_play import Started
    progression._last, progression._kept, gameplay._last, gameplay._kept = None, {}, None, {}
    events.forget()
    with Started(ALTA_PROGRESSION="1", ALTA_CHALLENGES="1", ALTA_SURVIVAL="1", ALTA_DURABILITY="1") as g:
        s = g.server
        before, old, early = len(events._listeners), [], []
        assert before >= 2, "the first game's parts listen"
        events.listen(lambda what, facts: old.append(what))          # as a part of the first join would
        made = s._join_world

        def the_world_and_a_listener(prod, what):
            events.listen(lambda what, facts: early.append(what))    # a part of the second join, before its progression
            return made(prod, what)
        s._join_world = the_world_and_a_listener
        second_game(s, g.clock, 50002)
        events.tell("a test")
        assert early == ["a test"], "who listened before the progression of the same join still hears"
        assert old == [], "and nothing of the join before does"
        assert len(events._listeners) == before + 1, (before, len(events._listeners), "nobody listens twice")
    events.forget()
    print("a second join: its own early listener hears, the first join's are gone, nobody is in twice: OK")


if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.CRITICAL)
    only = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not only or name in only):
            test()
    print("all the hook tests passed")
