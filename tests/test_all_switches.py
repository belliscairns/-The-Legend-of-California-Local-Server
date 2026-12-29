"""Every switch of the start files at once, also the lines that still have REM (swarm 13 round 2, checker 2, 25 December 2026), and each
fault that was found that way. Offline: no port, no game. Standalone: python tests/test_all_switches.py [part of a name]"""
import logging
import math
import os
import re
import subprocess
import sys
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tests import support  # noqa: E402
from tests import test_swarm13_together as T  # noqa: E402  (clears every ALTA_ setting)
from ds import switches  # noqa: E402

FILES = ("switches/base_switches.bat", "switches/swarm13_switches.bat", "switches/swarm14_switches.bat", "switches/swarm15_switches.bat", "switches/round2_switches.bat",
         "switches/never_sent_switches.bat")
FINE = ("poi_placements.json",)                          # a file of the game's data that this copy may lack


def sets(name: str, rem: bool) -> list:
    """The (name, value) lines; `rem`: those behind a REM as well, wherever in the line they stand."""
    with open(os.path.join(ROOT, name), encoding="utf-8", errors="replace") as f:
        return [pair for line in f if rem or not line.upper().lstrip().startswith("REM") for pair in re.findall(r'set "(ALTA_\w+)=([^"]*)"', line)]


def everything() -> dict:
    env = {}
    for rem in (False, True):                            # as the start file leaves it; then what has REM, on top
        for name in FILES:
            env.update(sets(name, rem))
        if not rem:
            plain = dict(env)
    for name, words in (("ALTA_GAME_NUMBERS", "aim_time,close_pause,starving,heal_broken,log_no_sprint,predator_side_sight,defence_taking,"
                         "bunker_taking,throw_walls"), ("ALTA_HORSE_RULES", "needstables"), ("ALTA_RANCH_MORE", "where"), ("ALTA_BODY", "starve")):
        env[name] = f"{plain[name]},{words}"             # the words that the files tell of in sentences only
    for name in ("ALTA_SAVE", "ALTA_GAME_EXE", "ALTA_DATA"):
        env.pop(name, None)
    return env


def clean(g) -> None:
    g.clean(*FINE)


# --- all of it ---------------------------------------------------------------------------------------------------------------
def test_all_of_it_joins_and_plays():
    """The first join, a fight, a second join, a crash and a new run: nobody is left out, no warning, no error, and every part of the
    player's body stands there once and in order."""
    from ds import server as whole
    from ds.world import hooks, producer
    env, bodies, real = everything(), [], producer.encode_ds_data

    def spy(instances, mode=0, *more, **kw):
        if mode == 2:
            bodies.append([(row[0], (row[2] or {}).get("parent")) for row in instances])
        return real(instances, mode, *more, **kw)
    places = [m for m in (producer, whole) if getattr(m, "encode_ds_data", None) is real]
    for m in places:
        m.encode_ds_data = spy
    try:
        with T.Play() as g:
            v = g.server("everything", **env).join()
            assert g.warned.lines, "the stand-in game has no name, which is always said: so warnings do come here"
            lives = v.s.combat.bandits
            assert {"floored", "burning", "crouch", "beasts"} <= set(lives._live.names()) and isinstance(lives.step, hooks.Hooks)
            v.say("/tp %d %d" % T.PLAIN, 12.0), v.say("/testkit", 1.0), v.say("/equip rifle_repeater", 1.0)
            for what in ("bandit_sniper_t4@2000", "wolf_tier1@1200,300", "bandit_pistol_t2@1500,-300", "doe@900"):
                assert v.say("/spawn " + what, 0.4).startswith("There is now"), what
            for n in range(12):
                v.yaw = n * 37 % 60 - 30
                v.tap(T.FIRE)
            for key in (70, 71, *T.KEYS.values()):       # X, the middle mouse button, and the others
                v.tap(key), v.tap(T.ESCAPE)
            v.leave()
            v.join(seconds=5.0)
            v.join()                                     # without a goodbye
            v.leave()
            v = g.server("everything", **env).join()
            v.leave()
            clean(g)
    finally:
        for m in places:
            m.encode_ds_data = real
    assert len(bodies) > 20
    for rows in bodies:
        at = [n for n, _ in rows]
        assert at == sorted(set(at)) and {p for _, p in rows} - {None} <= set(at), rows


def test_each_line_of_round_2_alone():
    """On top of run_everything.bat, one line at a time, the REM lines too: a line that needs another one says so or does nothing."""
    base = dict(sets(FILES[0], False))
    for name, value in dict.fromkeys(sets(FILES[4], True)):
        with T.Play() as g:
            v = g.server("alone", new=False, **{**base, name: value}).join(seconds=1.0)
            v.leave()
            g.clean(*FINE, "need", "without", "nothing of it", "is off")
    print(len(dict.fromkeys(sets(FILES[4], True))), "lines")


def test_a_second_player_with_all_of_it():
    """FOUND: six parts of round 2 (bullet_holes, cracks, job_tent, left_feather, trading_stand, vendor_mark) went over to the second player
    when he joined, and the first had them no longer."""
    from tests import test_second_player as P
    usual = dict(P.BAT)
    P.BAT.clear()
    P.BAT.update(everything())
    try:
        P.test_watchman_while_the_second_plays()
        with P.Two() as t:
            a, b = t.game(P.OWNER).join(), t.game(P.OTHER, client_id=2).join()
            for key in (0, 25, 26, 46, 31, 70, 71, 13):
                t.play(0.15, owner=(key,), other=(key,)), t.play(0.2)
            b.leave(), t.play(1.0), b.join(), a.leave(), t.play(1.0), a.join()
            assert a.inside and b.inside and not any(s.errors or s.world_errors for s in t.servers), t.lines.bad
            assert not [line for line in t.lines.bad if "left out" in line], t.lines.bad
    finally:
        P.BAT.clear()
        P.BAT.update(usual)


# --- a part that fails -------------------------------------------------------------------------------------------------------
def test_a_part_of_the_fight_that_fails_is_left_out():
    """FOUND: these seven were made in the open; one HookClash in one of them and there was no world for
    the player (the middle mouse button: every key was lost)."""
    from ds.world import bandit_crouch, body_forms, burning_men, floored, ping, sniper_glint, spent_cases

    def boom(*_a, **_k):
        raise RuntimeError("made to fail")
    for owner, name, word in ((burning_men.Burning, "hang", "burn"), (bandit_crouch, "hang", "crouch"), (floored, "join", "floored"),
                              (spent_cases, "join", "spent_cases"), (sniper_glint, "join", "sniper_glint"), (ping.Ping, "__init__", "PING"),
                              (body_forms, "misfit", "[BODY]")):
        with T.Play() as g:
            kept = getattr(owner, name)
            setattr(owner, name, boom)
            try:
                v = g.server("fails", **everything()).join(seconds=1.0)
                assert v.s.combat is not None and v.s.combat.bandits is not None and v.s.world.life is not None and v.s.world_started
                assert v.s.combat.bandits.fire.names(), "the other parts are there"
                assert not v.s.errors and not v.s.world_errors, word
                assert any(word in line and "made to fail" in line for line in g.warned.lines), (word, g.warned.lines)
                v.leave()
            finally:
                setattr(owner, name, kept)


def test_folded_buildings_in_the_order_of_a_real_start():
    """FOUND: with ALTA_BUILDING_ITEMS the first reading of building.json ended in a ring of imports (placing, building, build_more,
    build_place, placing), and the rows of ALTA_HOME and ALTA_FURNISH were missing for the whole run."""
    code = ("import ds.world.placing; from ds.world import building as b, home_more as h, inventory as i;"
            "rows = [k for r in h.STAND_INS.values() for k in r];"
            "print(all(k in i.ITEMS for k in b.data()['buildings']), bool(rows) and all(b.data()['placed'].get(k, {}).get('stand_in') for k in rows))")
    env = {**{k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}, "PYTHONPATH": ROOT, "ALTA_BUILDING": "1", "ALTA_BUILDING_ITEMS": "1",
           "ALTA_BUILD_MORE": "1", "ALTA_HOME": "1"}
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert done.stdout.split() == ["True", "True"] and not done.stderr, (done.stdout, done.stderr[-600:])


# --- two switches for one thing -----------------------------------------------------------------------------------------------
def test_beside_the_bed_once():
    """FOUND: ALTA_BUILD_SOLID moved the place to wake up at 1.7 m aside, and building.beds_of another 1.5 m, not looking for walls."""
    from ds.world import building
    found = [(170.0, 0.0, 0.0)]
    world = SimpleNamespace(beds=lambda: list(found), things={})
    for solid, place, want in (("", "", 170.0), ("1", "", 170.0), ("1", "1", 170.0), ("shots", "1", None), ("", "1", None)):
        with support.env(ALTA_BUILD_SOLID=solid, ALTA_PLACE_SOLID=place):
            (at,) = building.beds_of(world)
        assert at == found[0] if want else math.dist(at, found[0]) == building.BESIDE, (solid, place, at)


def test_a_horses_health_with_the_level_alone():
    """FOUND: ALTA_HORSE_RULES=level without `health` put the 200 of ALTA_GAME_NUMBERS=horse_health back to 100."""
    from tests import test_horse_rules as H
    for numbers, words, want in (("", "level", 100.0), ("horse_health", "level", 200.0), ("", "level,health", 200.0), ("horse_health", "level,health", 200.0)):
        with support.env(ALTA_GAME_NUMBERS=numbers):
            s, *_ = H.made(words)
            H.horse(s)
            H.go(s, 0.5)
            assert s.animal.max_health == want, (numbers, words, s.animal.max_health)


def test_the_true_pace_is_the_pace_that_is_sent():
    """FOUND: true_pace reckoned every sprint with 1.5, also where ALTA_MOVES tells the game another factor."""
    from ds.world import body_moves, run_anim
    from tests import test_game_numbers_body as N
    with N.words("true_pace", ALTA_RUN="scalar", ALTA_MOVES="gear"):
        s = N.a_server()
        s.body_moves = body_moves.Moves(s)
        s.body_moves.stats["SprintSpeed"] = 0.2
        assert abs(N.walked(s) - 425.0 * 1.6) < 0.01 and s.body_moves.factor() == 1.6
        s.body_moves = None
        assert abs(N.walked(s) - 425.0 * run_anim.FACTOR) < 0.01


def test_one_clock_for_one_event():
    """ALTA_HUD_BOXES=mission,left and ALTA_WORLD_PLAQUE both count the defence down: while the game's plaque stands the box is away."""
    from ds.world import bunker, hud_boxes as B
    event = SimpleNamespace(word="defence", phase="soon", left=600.0, taken=0.0)
    world = SimpleNamespace(clock=1.0, things={}, world_events=SimpleNamespace(events=[event]), plaques=None)
    kept = bunker._now
    with support.env(ALTA_HUD_BOXES="mission,left"):
        try:
            bunker._now = None
            box = B.Boxes(SimpleNamespace(world=world))
            plaque = lambda key, *words: SimpleNamespace(words=frozenset(words), shown=SimpleNamespace(want=SimpleNamespace(key=key)))  # noqa: E731
            assert box._mission()["key"] == "defence:soon"
            world.plaques = plaque("outpost:x", "outpost")
            assert box._mission() is None
            world.plaques = plaque("outpost:x", "outpost", "bare")
            assert box._mission()["key"] == "defence:soon", "bare shows nothing"
            world.plaques.shown = None
            assert box._mission()["key"] == "defence:soon", "too far away for the plaque"
            event.phase = "won"
            bunker._now = SimpleNamespace(world=world, stage=2, credits=3, elapsed=0.0, charges=[SimpleNamespace(held=False)],
                                          burning=lambda: SimpleNamespace(since=20.0), hold=lambda: 300.0)
            assert [o["count"] for o in box._mission()["objectives"]][1] == 300
            world.plaques = plaque("bunker:x", "bunker")
            assert box._mission()["key"] == "bunker:charges"
        finally:
            bunker._now = kept
            box.step(1e9, 0.0, 0.0)


def test_f_at_a_station_opens_one_page():
    """ALTA_STATION_PAGE beside ALTA_STATION_WORK: the page of the working station, once, never both."""
    from ds.world import shop_window
    for work, page in (("1", "1"), ("1", "0"), ("0", "1")):
        with T.Play() as g:
            v = g.server("page" + work + page, ALTA_STATION_WORK=work, ALTA_STATION_PAGE=page).join()
            v.say("/tp %d %d" % T.PLAIN, 12.0)
            v.play(seconds=1.0, at=(*T.PLAIN, v.body[2]))
            v.say("/build ranch", 1.0)
            opened, window = [], shop_window.current(v.s.trade)
            real = window.show_page
            window.show_page = lambda one, *a, **k: (opened.append(type(one).__module__), real(one, *a, **k))[1]
            v.at(v.put("processing_station_kiln", -900, -1800))
            v.tap(T.F, after=0.7)
            assert len(opened) <= 1 and v.s.panels.shown == ["shop"] and v.rows(), (work, page, opened, v.s.panels.shown)
            assert opened != ["ds.world.station_window"] or work == "0", opened


if __name__ == "__main__":
    logging.getLogger("ds").setLevel(logging.NOTSET)
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not sys.argv[1:] or any(part in name for part in sys.argv[1:])):
            test()
            print("ok", name, flush=True)
