"""After a fall nothing about the body is told anew, whatever keys are held, until the fall itself goes on or the player is up again.

The owner's note 21 of 26 December ("dead animation replaying leg moving when still"). A stand-in game plays with the switches of the start
file: the player stands, swings, or runs and swings, and then falls (bleeding out) or dies at once, with the keys still held and then
pressed and let go by turns. Looked at: every message with the body's scripts, every place of the body, every blow and every sound of the
player's own hands. ALTA_DOWNED_QUIET (no place), ALTA_DOWNED_STILL (no scripts), ALTA_DOWNED_HANDS (no swing, punch or cry).
What only the game can show is not tested here: whether its fallen body lies still."""
import logging
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ds.world import body_anim, combat as C, downed as D, melee_sound, producer as P, sound  # noqa: E402

START = (-282000.0, -89200.0)
FIRE, SHIFT, FORWARD, RIGHT = 0, 18, 72, 75
SHOWN = ("BaseHandState", "HandState", "BaseMovementState", "MovementState", "Character_State", "IsSprinting", "RightHandItem",
         "FinalRightHandItem", "AttackCounter")
# (keys at the fall, seconds they were held, the weapon). 0.07 s: the click and the fall reach the server nearly together.
CASES = {"stands": ((), 0.3, "axe"), "swings": ((FIRE,), 0.3, "axe"), "has just clicked": ((FIRE,), 0.07, "axe"),
         "runs": ((FORWARD, SHIFT), 1.0, "axe"), "runs and swings": ((FIRE, FORWARD, SHIFT), 0.3, "axe"),
         "punches": ((FIRE,), 0.2, "")}


def start_switches():
    """What run_server.bat sets, in its order: all 8 start files (round2 calls never_sent at its end; swarm17 is the last, added here on
    28 December 2026)."""
    found = {}
    for name in ("base", "swarm13", "swarm14", "swarm15", "round2", "never_sent", "playtest", "swarm17"):
        name += "_switches.bat"
        found.update(re.findall(r'^set "(ALTA_\w+)=([^"]*)"', (ROOT / "switches" / name).read_text(encoding="utf-8"), re.M))
    assert found["ALTA_DOWNED_QUIET"] == found["ALTA_DOWNED_STILL"] == found["ALTA_DOWNED_HANDS"] == "1"
    return {k: v for k, v in found.items() if "SAVE" not in k and "%" not in v}


def word(value):
    from ds.world import sim
    if not hasattr(value, "number"):
        return value
    return "Crawl" if value.number == D.CRAWL_NUMBER else sim.ADIC_RECORDS[value.number]


def fall(keys=(), held=0.3, weapon="axe", dead=False, seconds=7.0, then=None, **more):
    """-> what went out after the fall: {"told": [(seconds since, words)], "places", "sounds", "blows"}, and "before": the words before it."""
    from tests.test_rejoin import Clock, Game, new_server, view_call
    from ds import normal_start
    before, told, places, sounds, blows = dict(os.environ), [], [], [], []
    real = P.encode_ds_data, P.encode_movement_bucket, sound.play, melee_sound._safely, C.Combat._wear
    os.environ.update(start_switches())
    os.environ.update({"ALTA_WEAPON": weapon, "ALTA_WEAPON_START": "hand", **more} if weapon else more)
    normal_start.apply()
    try:
        with Clock() as clock:
            def data(instances, mode, *args, **kw):
                rows = {net: st for _i, net, st in instances}
                if 225 in rows:
                    values = rows[9]["var_values"]
                    told.append((clock.now, {name: word(values.get(body_anim.VAR[name])) for name in SHOWN}))
                return real[0](instances, mode, *args, **kw)

            def place(where, *args, **kw):
                if "teleport_index" in kw:                   # only the player's own body sends it
                    places.append((clock.now, tuple(where)))
                return real[1](where, *args, **kw)

            def play(world, name, place=None, after=0.0):
                if place is None and not after:
                    sounds.append((clock.now, name))
                return real[2](world, name, place, after)

            def swish(me, which, path):
                sounds.append((clock.now, path.rsplit("/", 1)[-1]))
                return real[3](me, which, path)

            def wear(me, how, kind):
                blows.append((clock.now, how))
                return real[4](me, how, kind)
            P.encode_ds_data, P.encode_movement_bucket, sound.play, melee_sound._safely, C.Combat._wear = data, place, play, swish, wear
            server = new_server()
            game, frame, walks, height = Game(server, 50001).join(), [26], [False], [420.0]
            feed = server.body_anim.feed_input               # the stand-in's messages carry no throttle
            server.body_anim.feed_input = lambda buttons, x, y, window=False: feed(buttons, 127 if walks[0] else 0, 0, window)

            def go(time, *buttons):
                walks[0] = FORWARD in buttons
                for n in range(max(1, round(time * 30))):
                    clock.now += 1 / 30
                    if n % 8 == 0:
                        game.call(*view_call(*START, height[0]))
                    game.keys(frame[0], *buttons)
                    frame[0] += 2
                    server.send_world_heartbeats()
                server.send_keepalives()
            go(3.0)
            go(held, *keys)
            fell, words = clock.now, told[-1][1]
            if dead:
                server.health.injury.fell = lambda now: True
            server.health.damage(100.0, "test")
            assert server.health.downed.phase == (D.DEAD if dead else D.BLEEDING)
            clock.now += 0.01
            server.send_world_heartbeats()                   # the world goes on before the next key arrives
            height[0] = 260.0                                # the view is outside
            go(0.7, *keys)
            for n in range(round((seconds - 0.7) / 0.5)):    # and the fingers do not rest
                go(0.5, *((FIRE, FORWARD), (), (SHIFT, FORWARD, RIGHT), (FIRE,))[n % 4])
            out = {"before": words, "told": [(t - fell, w) for t, w in told if t > fell], "places": [t - fell for t, _w in places if t > fell],
                   "sounds": [(t - fell, name) for t, name in sounds if t > fell], "blows": [(t - fell, how) for t, how in blows if t > fell]}
            if then:
                then(server, go, told, out)
            return out
    finally:
        P.encode_ds_data, P.encode_movement_bucket, sound.play, melee_sound._safely, C.Combat._wear = real
        os.environ.clear()
        os.environ.update(before)
        P.ANNOUNCED.clear()


HANDS = re.compile(r"AAE_Wpn_|AttackLight|AttackMedium|AttackHeavy")


def quiet_hands(got, title):
    assert not got["places"], (title, got["places"][:3])
    assert not got["blows"], (title, got["blows"])
    assert not [s for s in got["sounds"] if HANDS.search(s[1])], (title, got["sounds"])
    for t, words in got["told"]:
        assert words["BaseHandState"] == words["HandState"] == "Idle", (title, t, words)
        assert words["RightHandItem"] == words["FinalRightHandItem"] == "Empty", (title, t, words)
        assert words["BaseMovementState"] == "Stand" and words["IsSprinting"] is False, (title, t, words)
    assert len({w["AttackCounter"] for _t, w in got["told"]}) == 1, (title, got["told"])


def test_who_bleeds_out_is_told_of_twice():
    """The fall, and the crawl 3 s later. Nothing else in 7 seconds, whatever keys go up and down."""
    for title, (keys, held, weapon) in CASES.items():
        got = fall(keys, held, weapon)
        quiet_hands(got, title)
        assert [w["Character_State"] for _t, w in got["told"]] == ["Knockdown", "Crawl"], (title, got["told"])
        assert [w["MovementState"] for _t, w in got["told"]] == ["Stand", "Crawl"], (title, got["told"])
        assert abs(got["told"][1][0] - D.KNOCKED_SECONDS) < 0.1, (title, got["told"])


def test_who_is_dead_is_told_of_with_the_death_screen_only():
    """The death, and the game's own steps of the death screen (1.5 s the window, 3 s the black, 5 s the button): the same words each time."""
    for title, (keys, held, weapon) in CASES.items():
        got = fall(keys, held, weapon, dead=True)
        quiet_hands(got, title)
        assert {w["Character_State"] for _t, w in got["told"]} == {w["MovementState"] for _t, w in got["told"]} == {"Dead"}, title
        assert all(w == got["told"][0][1] for _t, w in got["told"]), (title, got["told"])
        assert [round(t, 1) for t, _w in got["told"][1:]] == [1.5, 3.0, 5.0], (title, got["told"])


def test_the_fault_without_the_switch():
    """ALTA_DOWNED_HANDS=0: the held button throws a punch out of the emptied hand, into the message of the fall; the axe cries on."""
    got = fall((FIRE,), 0.07, dead=True, ALTA_DOWNED_HANDS="0")
    assert got["told"][0][1]["HandState"].startswith("Shoot") and got["told"][0][1]["Character_State"] == "Dead", got["told"]
    assert any(how == "fists" for _t, how in got["blows"]), got["blows"]
    assert any("AttackLight" in name for _t, name in got["sounds"]) and any("Axe_Swing" in name for _t, name in got["sounds"]), got["sounds"]


def test_up_again_the_hands_work():
    def then(server, go, told, out):
        server.health.restore()
        go(2.5)
        out["up"] = told[-1][1]
        n = server.body_anim.attacks + getattr(server.body_anim, "shots", 0)
        go(0.3, FIRE)
        out["swung"] = server.body_anim.attacks + getattr(server.body_anim, "shots", 0) - n
    got = fall((FIRE,), 0.2, dead=False, seconds=5.0, then=then)
    assert got["up"]["Character_State"] == "Locomotion" and got["swung"] == 1, (got["up"], got["swung"])


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    from tests.support import run
    run(globals(), end="all passed")
