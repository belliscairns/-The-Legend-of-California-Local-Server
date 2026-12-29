"""ping.py, second_key.py, after_fall.py, banner_rules.CALM (swarm 13, second round): the whole server with a stand-in for the game.
Standalone: `python tests/test_small_keys.py [part of a name]`."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import banner_rules, hud_status, ping, red_message, second_key, tent, treasure, waymarks as W  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

PING, FIRE, HEAL, P = 71, 0, 16, 84
MARKS = {"ALTA_MAP_MARKS": "1", "ALTA_COMPASS": "1", "ALTA_PING": "1", "ALTA_WILDLIFE": "0", "ALTA_SPAWNS": ""}


def on(**more):
    return Started(**{**switches(), **more})


def good(g):
    bad = [x for x in g.faults.lines if any(w in x for w in ("failed", "left out", "PING", "Traceback", "refused"))]
    assert not bad and not g.server.world_errors and not g.server.world.producer.failures, bad


def told(text):
    return any(text in x for x in red_message._now.told)


def look(g, pitch, yaw):
    """The next presses are made with this look (the test's input messages have none)."""
    real = ping.feed_input
    ping.feed_input = lambda server, buttons, _p, _y, blocked: real(server, buttons, pitch, yaw, blocked)
    return real


def test_the_ray_meets_the_land():
    flat = lambda x, y: 0.0  # noqa: E731
    down45 = (math.sqrt(0.5), 0.0, -math.sqrt(0.5))
    x, y, z = ping.on_land((0.0, 0.0, 160.0), down45, flat)
    assert abs(x - 160) < 2 and y == 0 and z == 0
    far = ping.on_land((0.0, 0.0, 160.0), (math.cos(0.001), 0.0, -math.sin(0.001)), flat)
    assert abs(far[0] - 160_000) < 300, far
    assert ping.on_land((0.0, 0.0, 160.0), (0.0, 0.0, 1.0), flat) is None, "the sky"
    assert ping.on_land((0.0, 0.0, 160.0), (1.0, 0.0, 0.0), lambda x, y: None if x > 5000 else 0.0) is None, "the edge of the map"


def test_ping_marks_and_takes_away():
    with on(**MARKS) as g:
        g.play(seconds=2.0)
        real = look(g, -10.0, 0.0)
        try:
            g.play(PING, seconds=0.3)
            at = W._now.waypoint
            x, y, _z = g.server.world.player.position
            assert at is not None and at[0] > x + 300 and abs(at[1] - y) < 100, (at, x, y)
            assert told("Waypoint set")
            g.play(PING, seconds=0.3)
            assert W._now.waypoint == at, "held is one press"
            g.play(seconds=1.0)
            g.play(PING, seconds=0.2)
            assert W._now.waypoint is None and told("taken away")
            g.play(seconds=0.2)
            g.play(PING, seconds=0.2)
            g.play(seconds=0.2)
            g.play(PING, seconds=0.2)
            g.play(seconds=0.2)
            g.play(PING, seconds=0.2)                    # the fifth within four seconds: the store is empty
            assert W._now.waypoint is None and told("Too many pings")
            g.play(seconds=8.0)
            ping.feed_input = lambda server, buttons, _p, _y, blocked: real(server, buttons, 80.0, 0.0, blocked)
            before = W._now.waypoint
            g.play(PING, seconds=0.2)
            assert W._now.waypoint == before and told("Nothing there")
        finally:
            ping.feed_input = real
        good(g)


def test_ping_at_a_thing_in_a_window_and_off():
    with on(**MARKS) as g:
        g.play(seconds=1.0)
        s = g.server
        x, y, z = s.world.player.position
        g.say("/spawn deer")
        number = max(s.world.things)
        s.world.things[number].entity.position = (x + 1000, y + 700, z)
        thing = s.world.things[number].place
        pinger = ping.Ping(s)
        eye = s.combat.eye()
        dx, dy, dz = thing[0] - eye[0], thing[1] - eye[1], thing[2] + 60 - eye[2]
        at = pinger.looks_at(math.degrees(math.atan2(dz, math.hypot(dx, dy))), math.degrees(math.atan2(dy, dx)))
        assert math.dist(at[:2], thing[:2]) < 1, (at, thing, [(t.key, t.place) for t in s.world.things.values() if math.dist(t.place, at) < 5])
        g.play(12, seconds=0.2)
        ping.feed_input(s, [], -10.0, 0.0, True)
        ping.feed_input(s, [PING], -10.0, 0.0, True)
        ping.feed_input(s, [PING], -10.0, 0.0, False)
        assert W._now.waypoint is None, "pressed in a window: nothing, also not when it closes"
        os.environ["ALTA_PING"] = "0"
        ping.feed_input(s, [], -10.0, 0.0, False)
        ping.feed_input(s, [PING], -10.0, 0.0, False)
        assert W._now.waypoint is None
        good(g)


def test_the_second_key_is_told():
    with on(ALTA_SECOND_KEY="1", ALTA_SIT="1", ALTA_WILDLIFE="0", ALTA_SPAWNS="") as g:
        s = g.server
        g.play(seconds=1.0)
        for what in ("campfire", "workbench"):
            g.say("/give " + what, 1.0)
        for turn in range(0, 360, 45):                   # the first side with room for it
            s.commands.look(0.0, float(turn))
            s.trade.yaw = float(turn)
            said = g.say("/place campfire", 0.0)
            if "is up" in said:
                break
        assert "is up" in said, said
        number = next(iter(s.trade.placing.up))
        x, y, _ = s.world.things[number].place
        yaw = math.degrees(math.atan2(y - s.world.player.position[1], x - s.world.player.position[0]))
        feed = s.trade.feed_input
        s.trade.feed_input = lambda buttons, _yaw, in_window=False: feed(buttons, yaw, in_window)
        g.play(seconds=1.5)
        first = [t for t in red_message._now.told if t.startswith("P ")]
        assert first in (["P picks up, Z sits"], ["P picks up"]), red_message._now.told
        assert s.sitter.near.by_fire() is ("Z sits" in first[0])
        many = len(red_message._now.told)
        g.play(seconds=20.0)
        assert len([t for t in red_message._now.told if t.startswith("P ")]) == 1 and many
        s.trade.feed_input = lambda buttons, _yaw, in_window=False: feed(buttons, yaw + 180, in_window)
        g.play(seconds=0.5)
        assert second_key._now.seen is None, "looked away"
        good(g)
    with on(ALTA_WILDLIFE="0", ALTA_SPAWNS="") as g:
        assert second_key._now is None


def hurt(g):
    s = g.server
    s.world.hurt(500.0, "a test", "test")


def test_a_fall_in_the_middle_of_a_bandage():
    words = {"ALTA_MEDICAL": "regen,hold,carry,slow,arms,sounds,bleed", "ALTA_WILDLIFE": "0", "ALTA_SPAWNS": "", "ALTA_LOST_GEAR": "0"}
    for switch in ("1", "0"):
        with on(ALTA_AFTER_FALL=switch, **words) as g:
            s, new = g.server, switch == "1"
            g.play(seconds=6.0)
            anim = s.body_anim
            slot = next(n for n, key in anim.slots.items() if "pistol" in key or "rifle" in key)
            anim.select(slot)
            g.say("/give bandage_t2 5", 1.5)
            assert s.quick_slots is None or "heals" in s.quick_slots.held or s.quick_slots.fetch("heals", "bandage_t2")
            s.world.health.current = 50.0
            g.play(seconds=1.0)
            g.play(HEAL, seconds=0.15)
            g.play(seconds=1.0)
            assert s.item_moves.healing.busy == "bandage_t2" and anim.wanted == 0, (s.item_moves.healing and s.item_moves.healing.busy, anim.wanted)
            assert shown() == "Bandaging...", shown()
            hurt(g)
            g.play(seconds=0.3)
            assert s.world.health.down
            assert (shown() == "Bandaging...") is not new, shown()
            assert bool(s.item_moves.healing.busy) is not new
            g.play(seconds=4.0)                          # longer than the bandage takes
            assert anim.wanted == 0, "who lies there has nothing in the hands"
            g.say("/respawn", 12.0)
            assert not s.world.health.down and anim.wanted == (slot if new and slot in anim.slots else 0), (anim.wanted, slot)
            assert not new or slot in anim.slots
            good(g)


def shown():
    now = hud_status._now
    return next((t for t, n in hud_status._numbers.items() if n == now.active), None)


def test_a_weapon_put_away_stays_away():
    with on(ALTA_AFTER_FALL="weapon", ALTA_WILDLIFE="0", ALTA_SPAWNS="", ALTA_LOST_GEAR="0") as g:
        s = g.server
        g.play(seconds=1.0)
        s.body_anim.select(0)
        g.play(seconds=1.0)
        hurt(g)
        g.play(seconds=1.0)
        g.say("/respawn", 12.0)
        assert not s.world.health.down and s.body_anim.wanted == 0
        good(g)


def test_the_log_does_not_hide_the_bandage():
    """The fault of run 070620 (the carried log's line stood for the whole bandage): ALTA_BANNER_RULES=log has it, here with a log in the hands."""
    for rule in ("1", "0"):
        with on(ALTA_BANNER_RULES=rule, ALTA_MEDICAL="regen,hold,carry,slow,arms,sounds,bleed", ALTA_WILDLIFE="0", ALTA_SPAWNS="") as g:
            s = g.server
            g.play(seconds=6.0)
            g.say("/give bandage_t2 5", 1.5)
            assert s.quick_slots is None or "heals" in s.quick_slots.held or s.quick_slots.fetch("heals", "bandage_t2")
            s.world.health.current = 50.0
            piece = log_in_hand(g)
            assert s.timber.hand, piece
            g.play(HEAL, seconds=0.15)
            assert not s.timber.hand and s.item_moves.healing.busy
            g.play(seconds=1.0)
            assert (shown() == "Bandaging...") is (rule == "1"), shown()
            g.play(seconds=2.3)
            assert (shown() == "Bandaged") is (rule == "1"), shown()
            good(g)


def log_in_hand(g):
    from ds.world.timber import Piece
    t, player = g.server.timber, g.server.world.player.position
    piece = Piece((player[0] + 100.0, player[1], player[2]), 0.0, ["log", 10.0, []])
    t.logs.append(piece)
    t.carry(piece)
    return piece


def test_calm_lines():
    calm = ["Stronghold Chest unlocked", tent.MADE, tent.FOLDED, tent.CARRIED, tent.UP,
            "New mail: A letter", ping.SET, ping.GONE, "P picks up, Z sits", "P folds it", "Y opens its page", "Z: sit by the fire", "Job taken",
            "All the bandits here are dead", "Company tier 2: 12 more recipes can be made", "+4 comfort"]
    red = ["Out of ammo", "Defeat 3 more Outlanders", ping.TOO_MANY, ping.NOTHING, tent.HAVE_ONE, tent.NONE_UP, tent.BEING_MADE, "You are bleeding. A bandage stops it.",
           "Pistol is broken: repair it", "You cannot pay for that", "-4 comfort", "Job was lost"]
    assert treasure.UNLOCKED in calm
    from tests.support import with_env
    for text in calm + red:
        assert with_env(lambda: banner_rules.type_of(text, 1468), ALTA_CALM_LINES="1") == (3024 if text in calm else 1468), text
        assert with_env(lambda: banner_rules.type_of(text, 1468), ALTA_CALM_LINES="0") == 1468


def test_who_is_in():
    from tests.test_second_player import OTHER, OWNER, Two
    with on(ALTA_WILDLIFE="0", ALTA_SPAWNS="") as g:
        g.play(seconds=1.0)
        said = g.say("/players")
        assert said == "1 player in. You: here for less than a minute.", said
    with Two(full=False) as t:
        t.game(OWNER).join(), t.game(OTHER, client_id=2).join()
        t.play(1.0)
        said = [server._command("/players") for server in (t.first, t.second)]
        assert said[0] == said[1] == "2 players in. You: here for less than a minute. Another player: here for less than a minute.", said
        t.players[1].leave()
        t.play(0.5)
        assert t.first._command("/players").startswith("1 player in.")


if __name__ == "__main__":
    from tests.support import run
    run(globals())
