"""The player's body: swimming and breath (swimming.py), what gear and food make of the pace (body_moves.py), what each meal gives
(meals.py), the small rules (body_rules.py), sitting by a fire (sitting.py), being thrown down (knockdown.py), the sign Burning
(burning_sign.py). Played in the whole server with a stand-in for the game and the owner's start file. No game, no port.
Standalone: PYTHONPATH=. python tests/test_player_body.py [part of a name]

`--digest <folder of a server>`: one fixed visit with the code of that folder; prints a number for every byte it sent."""
import hashlib
import logging
import os
import random
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIGEST = len(sys.argv) > 2 and sys.argv[1] == "--digest"
TREE = Path(sys.argv[2]).resolve() if DIGEST else ROOT
sys.path.insert(0, str(TREE))
if DIGEST:                                               # dice with no number of their own get one: the same in every run
    class _Dice(random.Random):
        made = 0

        def __init__(self, x=None):
            if x is None:
                _Dice.made += 1
                x = _Dice.made
            super().__init__(x)
    random.Random = _Dice
BAT = dict(re.findall(r'^set "(ALTA_\w+)=(.*?)"', (TREE / "switches/base_switches.bat").read_text(encoding="utf-8"), re.M))

from ds import server as SV  # noqa: E402
from ds.world import producer, red_message  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

SV.DSProtocol.WORLD_MESSAGE_BITS_MAX = SV.bunch_mod.SPLIT_PIECE_BITS * SV.world_packets(BAT["ALTA_WORLD_PACKETS"])
MINE = ("ALTA_SWIM", "ALTA_MOVES", "ALTA_MEALS", "ALTA_BODY", "ALTA_SIT", "ALTA_KNOCKDOWN", "ALTA_BURNING_SIGN")
ON = {k: v for k, v in {**BAT, "ALTA_SPAWNS": "", "ALTA_GIVE_COMMANDS": "1", "ALTA_WEATHER_SEED": "7"}.items()
      if k not in ("ALTA_SAVE", "ALTA_SAVE_WORLD", "ALTA_WORLD_START", *MINE)}
FIRE, SHIFT, CTRL, SPACE, AUTO, F, Z = 0, 18, 19, 20, 22, 25, 26
FORWARD = 72


def started(**more):
    producer.ANNOUNCED.clear()
    return Started(**{**ON, **more})


def told(part):
    return any(part in text for text in (red_message._now.told if red_message._now is not None else {}))


def mover(g):
    """Member -> value of the mover's script as it goes out now."""
    from tests.support import shape
    from ds.world import body_moves, downed, run_anim
    s = g.server
    st = getattr(g, "sent_mover", None) or dict(shape(12), var_values={21: 1.0, 24: 1.0, 17: 1.0, 22: 425.0})
    st = downed.live_state(12, st, s.health) or st
    st = body_moves.mover_state(s, 12, run_anim.live_state(s, 12, st))
    g.sent_mover = st
    return st["var_values"]


def forward(g, *keys, n=3):
    """So many input commands with W and these keys, straight into the hooks, as ds/server.py calls them."""
    from ds.world import body_moves, run_anim
    s = g.server
    for _ in range(n):
        g.clock.now += 1 / 30
        s.world.step(1 / 30)
        able = body_moves.feed_input(s, frozenset({FORWARD, *keys}), 1, False)
        s.body_anim.feed_input(able, 1, 0, False)
        run_anim.feed(s, 1)
        body_moves.fed(s, 1)


def eat(g, key):
    survival = g.server.gameplay.survival
    survival.on_eaten(key)
    assert survival.meal == key


# --- swimming -------------------------------------------------------------------------------------------------------------------
class Sea:
    """Land everywhere at -1000: the bottom of the sea."""
    def __init__(self, deep=-1000.0):
        self.deep = deep

    def at(self, x, y):
        return self.deep


def dive(g, z, seconds, report=0.25):
    s = g.server
    for _ in range(round(seconds / report)):
        g.clock.now += report
        s.world.player.position = (0.0, 5.0, z)
        s.health.feed_location((0.0, 5.0, z))
        s.world.step(report)


def test_swimming_the_depths():
    from ds.world import swimming as W
    assert W.state_at((0, 0, -124), -1000) == "SwimSurface" and W.state_at((0, 0, -205), -1000) == "SwimSurface"
    assert W.state_at((0, 0, -305), -1000) == "SwimSubmerged"      # 200 below a sea that may lie 100 lower (MAYBE_LOWER)
    assert W.state_at((0, 0, -60), -70) == "" and W.state_at((0, 0, -60), -1000) == ""       # wading; on a pier's edge
    assert W.state_at((0, 0, -900), 300) == ""                                                # a mine under dry land
    assert W.state_at((0, 0, -900), -300) == ""                                               # ... and under the sea's floor
    assert W.state_at((0, 0, -500), None) == ""


def test_breath_and_drowning():
    with started(ALTA_SWIM="1", ALTA_SOUNDS="0") as g:      # dive() lets no message out: no sound could be told
        s = g.server
        s.swimmer._land = Sea()
        s.health.falls._reset(-130.0)
        dive(g, -130.0, 2.0)
        assert s.swimmer.state == "SwimSurface" and s.world.player.movement_state == "SwimSurface" and s.health.current == 100
        dive(g, -300.0, 9.5)
        assert s.swimmer.state == "SwimSubmerged" and s.swimmer.breath < 0.1 and s.health.current == 100
        assert told("running out of breath") and not told("drowning")
        dive(g, -300.0, 1.0)
        assert told("You are drowning") and s.health.current == 100, "the first second without breath does not hurt"
        dive(g, -300.0, 3.0)
        assert s.health.current == 100 - 10 * s.swimmer.hurt and s.swimmer.hurt == 3, (s.health.current, s.swimmer.hurt)
        dive(g, -130.0, 1.5)
        left = s.health.current
        assert s.swimmer.breath == 1.0 and not s.swimmer._ticking
        dive(g, -130.0, 3.0)
        assert s.health.current == left, "with breath nothing hurts"
        dive(g, -300.0, 60.0)
        assert s.health.current == 0 and s.health.down and s.swimmer.state == ""
        hurt = s.swimmer.hurt
        dive(g, -300.0, 5.0)
        assert s.swimmer.hurt == hurt, "who lies there is not hurt any more"
        assert not g.faults.lines, g.faults.lines


def test_the_sea_breaks_a_fall_and_the_weapon_goes_away():
    from ds.world import swimming as W
    with started(ALTA_SWIM="1") as g:
        s = g.server
        s.swimmer._land = Sea()
        assert W.seen(s.health, (0.0, 5.0, -160.0), 2500.0) is None
        s.swimmer._land = Sea(500.0)
        assert W.seen(s.health, (0.0, 5.0, 500.0), 2500.0) == 2500.0, "on land it is a fall"
        g.say("/give revolver")
        hands = s.body_anim
        if hands.slots:
            hands.select(next(iter(hands.slots)))
            s.swimmer._land = Sea()
            dive(g, -300.0, 0.5)
            assert hands.wanted == 0
    with started() as g:
        assert g.server.swimmer is None and W.seen(g.server.health, (0.0, 5.0, -160.0), 2500.0) == 2500.0


# --- the pace -------------------------------------------------------------------------------------------------------------------------
def test_the_roast_makes_one_run_and_climb_faster():
    from ds.world import body_moves as M
    with started(ALTA_MOVES="1") as g:
        s = g.server
        forward(g, SHIFT)
        assert s.run_anim.on and mover(g)[21] == 1.5
        eat(g, "cooked_meal_roast")
        g.play(seconds=1.0)
        assert s.body_moves.stats["SprintSpeed"] == 0.2
        forward(g, SHIFT)
        values = mover(g)
        assert values[21] == 1.6 and values[M.CLIMBING] == 90.0 or values[M.CLIMBING] > 90.0, values
        forward(g)
        assert mover(g)[21] == 1.0
        s.gameplay.survival._clear_meal()
        g.play(seconds=1.0)
        forward(g, SHIFT)
        assert mover(g)[21] == 1.5
        assert not g.faults.lines, g.faults.lines


def test_too_wounded_to_sprint():
    with started(ALTA_MOVES="tired") as g:
        s = g.server
        s.world.hurt(80.0, "test", "test")
        forward(g, SHIFT)
        assert told("too wounded to sprint") and not s.run_anim.on
        red_message._now.told.clear()
        forward(g, SHIFT, n=60)
        assert not told("too wounded"), "once for each press"
        forward(g)
        forward(g, SHIFT)
        assert told("too wounded")
    with started() as g:
        g.server.world.hurt(80.0, "test", "test")
        forward(g, SHIFT)
        assert not told("too wounded")


def test_a_pelt_lets_the_wounded_sprint():
    with started(ALTA_MOVES="1", ALTA_PELT_BONUSES="1") as g:
        s = g.server
        game = s.gameplay
        game.equipment.worn["boots"] = (77001, "boots_t1")
        material = next(m for m in game.pelts.options("Boots")
                        if (game.pelts.bonus(m, "Boots").get("wearer_stats") or {}).get("CanSprintWhileInjured"))
        assert game.pelts.note(77001, material, "Boots")
        s.world.hurt(80.0, "test", "test")
        s.body_moves.reckon()
        forward(g, SHIFT)
        assert s.run_anim.on and not told("too wounded") and mover(g)[21] > 1.5


def test_auto_run():
    with started(ALTA_MOVES="autorun") as g:
        s = g.server
        forward(g, AUTO)
        assert s.run_anim.on, "it sprints without Shift while the key is down"
        forward(g, AUTO, SHIFT)
        assert not s.run_anim.on, "Shift is the other way round"
        forward(g, AUTO, CTRL)
        assert not s.run_anim.on
        forward(g, AUTO)
        assert s.run_anim.on
        # READ DR_Sprint [1] [2]: over when the key is let go. The owner's note 30: it stayed on for the rest of the session.
        forward(g)
        assert not s.run_anim.on and s.body_moves.auto is False
        forward(g, SHIFT)
        assert s.run_anim.on, "Shift sprints as always afterwards"
    with started() as g:
        forward(g, AUTO, n=1)
        forward(g)
        assert not g.server.run_anim.on


def test_a_load_falls_in_a_sprint():
    with started(ALTA_MOVES="carry") as g:
        s, dropped = g.server, []

        class Timber:
            hand = object()

            def put(self, n):
                dropped.append(n)
                self.hand = None
        s.timber = Timber()
        forward(g, n=30)
        assert not dropped
        forward(g, SHIFT, n=4)
        assert not dropped
        forward(g, SHIFT, n=10)
        assert dropped == [None]


# --- meals ------------------------------------------------------------------------------------------------------------------------------------
def test_what_the_meals_give():
    from ds.world import meals, prey, throwing
    with started(ALTA_MEALS="1") as g:
        s = g.server
        w, anim = s.world, s.body_anim
        assert meals.reload(anim, (1.0, 2.0, 1.0, 0.0)) == (1.0, 2.0, 1.0, 0.0)
        eat(g, "cooked_meal_chili")
        assert abs(meals.reload(anim, (1.1, 2.2, 1.1, 0.0))[1] - 2.0) < 1e-9
        eat(g, "cooked_meal_flapjacks")
        anim._attack_until, anim.swing_plan = 100.0 + 1.15, None
        meals.swing(anim, 100.0)
        assert abs(anim._attack_until - 101.0) < 1e-9
        eat(g, "cooked_meal_enchiladas")
        far, loud = prey.STEPS["walks"]
        assert meals.steps(w, (far, loud)) == (far, loud * 0.88)
        eat(g, "cooked_meal_pie")
        hawk = next(row for row in throwing.THROWN.values() if row.damage > 0)
        more = meals.thrown(w, hawk)
        assert abs(more.damage / hawk.damage - 1.18) < 1e-9 and abs(more.speed / hawk.speed - 1.18) < 1e-9
        s.gameplay.survival._attack = ("shot", True)
        s.combat.blow.base("fists") if hasattr(s.combat.blow, "base") else s.combat.blow("fists")
        assert abs(s.gameplay.survival.damage_multi() - 1.24) < 1e-9, "a swing begun by the weapons counts as one"
        eat(g, "cooked_meal_pemmican")

        class Dice:
            def __init__(self, n):
                self.n = n

            def random(self):
                return self.n
        assert meals.skinned(w, {"hide": 2}, Dice(0.07)) == {"hide": 4} and meals.skinned(w, {"hide": 2}, Dice(0.09)) == {"hide": 2}
    with started() as g:
        eat(g, "cooked_meal_pie")
        assert meals.thrown(g.server.world, hawk) is hawk
        eat(g, "cooked_meal_pemmican")
        assert meals.skinned(g.server.world, {"hide": 2}, None) == {"hide": 2}, "no die is thrown"
        g.server.gameplay.survival._attack = ("shot", True)
        meals.blow(g.server.combat)
        assert g.server.gameplay.survival._attack == ("shot", True)


def test_who_had_not_noticed():
    from ds.world import meals
    with started(ALTA_MEALS="unaware", ALTA_SPAWNS="pistol_tier2@900,0") as g:
        s = g.server
        g.play(seconds=0.5)
        number = next(n for n, t in s.world.things.items() if s.combat.full_health(t) > 0)
        thing, full = s.world.things[number], s.combat.full_health(s.world.things[number])
        s.combat._meal_unaware = frozenset({number})
        s.combat.strike(number, 10.0)
        assert thing.health == full - 10, "no meal, no more"
        eat(g, "cooked_meal_enchiladas")
        s.combat._meal_unaware = frozenset({number})
        s.combat.strike(number, 10.0)
        assert abs(thing.health - (full - 24)) < 1e-6, thing.health
        s.combat.strike(number, 10.0)
        assert abs(thing.health - (full - 34)) < 1e-6, "now it knows"
        assert isinstance(meals.unaware(s.combat), frozenset)


# --- the small rules ---------------------------------------------------------------------------------------------------------------
def test_starving_takes_health():
    for word, lost in (("starve", True), ("", False)):
        with started(**({"ALTA_BODY": word} if word else {})) as g:
            s = g.server
            s.gameplay.survival.hunger.current = 0.0
            before = s.health.current
            g.play(seconds=10.0)
            took = before - s.health.current
            assert (9.0 <= took <= 11.0) if lost else took == 0, (word, took)


def test_the_edges():
    from ds.world import health as H
    for word, yes in (("edge", True), ("0", False)):
        os.environ["ALTA_BODY"] = word
        try:
            h = H.PlayerHealth()
            h.current = h.maximum * 0.5
            assert h.wounded is yes and bool(H.component_branch(h) >> 7 & 1)
            h.current = h.maximum * 0.25
            assert h.critical is yes and bool(H.component_branch(h) >> 8 & 1)
            h.current = h.maximum * 0.25 + 0.1
            assert not h.critical and h.wounded
        finally:
            del os.environ["ALTA_BODY"]


def test_who_did_it():
    from ds.world import body_rules as B
    assert B.killer("shot by bandit_carbine_t3") == "a bandit" and B.killer("bitten by bear_black_t2") == "a bear black"
    assert B.killer("fell 12.0 m") == "a fall" and B.killer("the command /kill") == "" and B.killer("starving") == "hunger"
    with started(ALTA_BODY="killer") as g:
        s = g.server
        s.world.hurt(500.0, "shot by bandit_bow", "arrow")
        assert told("Brought down by a bandit") and not told("Killed by") and s.health.down
        g.play(seconds=0.5)
        g.play(F, seconds=12.0)
        assert told("Killed by a bandit"), red_message._now.told
        assert not g.faults.lines, g.faults.lines
    with started() as g:
        g.server.world.hurt(500.0, "shot by bandit_bow", "arrow")
        assert not told("Brought down") and g.server.health.down


def test_the_dire_wolf_coat():
    with started(ALTA_BODY="wolf", ALTA_PELT_BONUSES="1") as g:
        s = g.server
        game, rules = s.gameplay, s.health.rules
        game.equipment.worn["coat"] = (77002, "coat_t1")
        material = next(m for m in game.pelts.options("Coat")
                        if (game.pelts.bonus(m, "Coat").get("wearer_stats") or {}).get("DirewolfPeltRecoveryChance"))
        assert game.pelts.note(77002, material, "Coat")

        class Dice:
            n = 0.0

            def random(self):
                return self.n
        rules.rng, place = Dice(), tuple(s.world.player.position)
        s.world.hurt(500.0, "shot by bandit_bow", "arrow")
        assert s.health.downed.recovering and s.health.down
        g.play(seconds=s.health.downed.bleed_seconds + 1.0)
        assert not s.health.down and s.health.current >= 50 and tuple(s.world.player.position) == place, "up on the spot, no respawn"
        assert told("back on your feet") and s.world.respawns == 0
        s.world.hurt(500.0, "shot by bandit_bow", "arrow")   # injured now: no second time (READ HadInjury)
        assert s.health.downed.phase == "dead" and not s.health.downed.recovering
    with started(ALTA_BODY="wolf") as g:
        g.server.world.hurt(500.0, "shot by bandit_bow", "arrow")
        assert not g.server.health.downed.recovering, "no pelt, no chance"


def test_the_graveyard():
    from ds.world import body_rules as B
    with started(ALTA_BODY="graveyard", ALTA_OUTPOSTS="1") as g:
        w = g.server.world
        posts = w.outposts
        place = posts.outposts()[0]
        w.trail.safe = [tuple(place.at)]
        assert B.safe_places(w) == [tuple(place.at)], "not found yet"
        posts.found["outpost"].append(place.key)
        (grave,) = B.safe_places(w)
        import math
        at = posts.kinds[place.kind]["stands"]["graveyard"]["at"]
        assert abs(math.dist(grave[:2], place.at[:2]) - math.hypot(at[0], at[1])) < 0.1
        os.environ["ALTA_BODY"] = "0"
        assert B.safe_places(w) is w.trail.safe


def test_condors_wing_waits_three_seconds():
    from ds.world import body_rules as B
    with started(ALTA_BODY="launch") as g:
        worn = g.server.gameplay.equipment
        assert B.launches(worn) == "" and "not again" in B.launches(worn)
        g.play(seconds=3.2)
        assert B.launches(worn) == ""
        os.environ["ALTA_BODY"] = ""
        assert B.launches(worn) == ""


# --- the fire, thrown down, burning -----------------------------------------------------------------------------------------------
def test_sitting_by_the_fire_and_a_rejoin():
    from ds.world import buffs
    with started(ALTA_SIT="1") as g:
        s = g.server
        assert not s.sitter.near.by_fire()
        g.play(Z, seconds=0.2)
        assert s.sitter.since is None, "no fire here"
        s.sitter.near.by_fire = lambda: True
        g.play(seconds=0.2), g.play(Z, seconds=0.1)
        assert s.sitter.since is not None and told("You sit by the fire")
        g.play(seconds=1.6)
        assert 61.0 <= s.sitter.left < 75.0, s.sitter.left
        g.play(seconds=10.0)
        assert 150.0 < s.sitter.left < 180.0, s.sitter.left
        s.world.hurt(5.0, "test", "test")
        g.play(seconds=1.0)
        assert s.sitter.since is None, "a hurt ends it"
        s.sitter.near.by_fire = lambda: False
        before = s.sitter.left
        g.play(seconds=5.0)
        assert 4.0 < before - s.sitter.left < 6.0 and "fire" in buffs._now.given
        saved = s.sitter.dump()
        s.sitter.left = 0.0
        s.sitter.load(saved)
        assert abs(s.sitter.left - saved["fire"]) < 0.1
        for old in (None, {}, [], {"fire": None}):
            s.sitter.load(old)
            assert s.sitter.left == 0.0
        assert not g.faults.lines, g.faults.lines


def test_thrown_down_and_up_again():
    from ds.world import downed as D, knockdown as K
    from tests.support import shape
    with started(ALTA_KNOCKDOWN="1") as g:
        s = g.server

        class Tree:
            x, y, z = s.world.player.position
            height, radius, thick = 1500.0, 30.0, 60.0
        s.timber.w, s.timber.server = s.world, s
        full = s.health.maximum                          # 105 when an earlier test of this process ate (rest.py, also in base)
        far = Tree()
        far.x += 5000.0
        K.tree_down(s.timber, far, 0.0, 0.5)
        g.play(seconds=1.0)
        assert s.health.current == full and not s.health.downed.reeling
        K.tree_down(s.timber, Tree(), 0.0, 0.5)
        g.play(seconds=1.0)
        d = s.health.downed
        assert s.health.current < full and d.reeling and d.knocked and not s.health.down and d.rising
        bits = D.live_state(9, shape(9), s.health)["branch_value"]
        assert bits >> D.KNOCKED_BIT & 1 and mover(g)[21] == 0.0
        g.play(seconds=2.6)
        assert d.getting_up and not d.knocked
        g.play(seconds=2.0)
        assert not d.reeling and not d.getting_up and mover(g)[21] == 1.0 and d.falls == 0
        assert K.knock(s, "test") and not K.knock(s, "test"), "not twice at once"
        s.world.hurt(500.0, "shot by x", "arrow")
        assert not d.reeling and d.phase == "bleeding"
        assert not g.faults.lines, g.faults.lines


def test_the_sign_burning():
    from ds.world import buffs, burning_sign
    kept, order = dict(buffs.SIGNS), buffs.ORDER
    try:
        with started() as g:
            burning_sign.burns(g.server.world, 3.0)
            assert "burning" not in buffs.SIGNS and "burning" not in buffs._now.given
        with started(ALTA_BURNING_SIGN="1") as g:
            assert buffs.ORDER[:len(order)] == order
            burning_sign.burns(g.server.world, 3.0)
            g.play(seconds=2.0)
            assert "burning" in buffs._now.signs, (g.faults.lines, buffs._now._warned)
            g.play(seconds=2.5)
            assert "burning" not in buffs._now.given and not g.faults.lines, g.faults.lines
    finally:
        buffs.SIGNS.clear(), buffs.SIGNS.update(kept)
        buffs.ORDER = order


# --- saving, all together, off --------------------------------------------------------------------------------------------------------------
def test_everything_on_and_a_rejoin():
    """All of it at once, saved, with the server the same and made anew: the banked fire and what the Roast does are back."""
    from tests.test_world_save import ALL, new_process
    from tests.test_world_start import Clock, One
    kept = dict(os.environ)
    try:
        for name, restart in (("body_kept", False), ("body_new", True)):
            with Clock() as clock:
                new_process()
                settings = {**ALL, "ALTA_SURVIVAL": "1", "ALTA_REST": "1", **{n: "1" for n in MINE if n != "ALTA_BURNING_SIGN"}}
                v = One(name, clock, **settings).join()
                v.s.sitter.left = 300.0
                v.s.gameplay.survival.on_eaten("cooked_meal_roast")
                v.play(None, 2.0)
                left = v.s.sitter.left
                assert 290 < left < 300 and v.s.body_moves.stats["SprintSpeed"] == 0.2
                v.leave()
                clock.now += 300.0                       # five minutes with nobody in: the fire's time stands still
                if restart:
                    new_process()
                    v = One(name, clock, **settings)
                v.join()
                assert left - 6 < v.s.sitter.left <= left, (left, v.s.sitter.left)
                assert v.s.body_moves.stats["SprintSpeed"] == 0.2 and v.s.swimmer.breath == 1.0
                v.leave()
                new_process()
    finally:
        os.environ.clear()
        os.environ.update(kept)


def visit(g):
    """A run, a hurt to exactly 50 and 25, hunger, a fight's fall, Give Up, waking up."""
    s = g.server
    g.play(FORWARD, SHIFT, seconds=1.0)
    g.play(AUTO, seconds=0.2), g.play(FORWARD, seconds=0.6), g.play(Z, seconds=0.2)
    s.world.hurt(50.0, "test", "test")
    g.play(seconds=0.5)
    s.world.hurt(25.0, "test", "test")
    g.play(FORWARD, SHIFT, seconds=0.5)
    s.gameplay.survival.hunger.current = 0.0
    g.play(seconds=2.0)
    s.gameplay.survival.on_eaten("cooked_meal_roast")
    g.play(FIRE, seconds=0.5)
    s.world.player_moved((0.0, 5.0, -300.0))
    s.world.hurt(500.0, "shot by bandit_bow", "arrow")
    g.play(seconds=4.0), g.play(F, seconds=8.0), g.play(seconds=8.0)


def digest(tree=None, **more):
    if tree is not None:
        env = {k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}
        env.update(PYTHONPATH=str(tree), PYTHONHASHSEED="0", PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", **{"X" + k: v for k, v in more.items()})
        done = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--digest", str(tree)], cwd=str(tree), env=env,
                              capture_output=True, text=True, timeout=200)
        found = re.findall(r"^DIGEST (\w+) (\d+)$", done.stdout, re.M)
        assert found, (done.stdout[-600:], done.stderr[-1500:])
        return found[-1]
    random.seed(7)
    with started(**{k[1:]: v for k, v in os.environ.items() if k.startswith("XALTA_")}) as g:
        visit(g)
        sent = g.server.transport.to(g.game.addr)
    h = hashlib.sha256()
    for data in sent:
        h.update(len(data).to_bytes(4, "little") + data)
    return h.hexdigest(), len(sent)


def test_off_is_the_same_bytes_as_base():
    base = ROOT.parents[1] / "base" / "alta-local-server"
    mine = digest(ROOT)
    assert int(mine[1]) > 500, mine
    assert digest(ROOT, ALTA_BODY="killer") != mine, "the comparison is blind"
    assert digest(ROOT, **{name: "0" for name in MINE}) == mine, "off by its word is off"
    if (base / "ds" / "server.py").exists() and not (base / "ds" / "world" / "swimming.py").exists():
        assert digest(base) == mine, "other bytes than the copy this one began from"
        print("     the same", mine[1], "messages, byte for byte, as", base.parent.name)


if __name__ == "__main__":
    logging.getLogger().setLevel(logging.CRITICAL)
    logging.getLogger("ds").setLevel(logging.WARNING)
    if DIGEST:
        print("DIGEST", *digest())
        sys.exit(0)
    from tests.support import run
    run(globals(), sort=False, end="all passed")
