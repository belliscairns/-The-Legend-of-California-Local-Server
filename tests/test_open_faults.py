"""The open faults of the server and what area 12 lacked (swarm 13 worker 15): with the real parts of the server, no game.
python tests/test_open_faults.py [part of a name]"""
import json
import logging
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_rejoin import Clock, Game, new_server, play_a_while, view_call  # noqa: E402 - clears every ALTA_ setting

from ds import normal_start, switches  # noqa: E402
from ds.unreal import bunch as bunch_mod  # noqa: E402
from ds.unreal.bitio import BitWriter  # noqa: E402
from ds.world import (animals, body_report, camps_kept, encounters, guards_down, kept_look, looks, more_commands, persistence as P,  # noqa: E402
                      producer, quiet, start_over)

FOLDER = Path(tempfile.mkdtemp(prefix="open-faults-"))
EYE = body_report.EYE_PIVOT_ABOVE_BODY + body_report.EYE_ARM
START = -282_037.53, -89_212.23, 14.8                    # the usual start
logging.getLogger().setLevel(logging.CRITICAL)
P.AGAIN, P.AT_THE_END = 0.02, 0.3


class One:
    """A server with its file and the game in it, as tests/test_world_start.py has it."""

    def __init__(self, name, clock, **more):
        for k in [k for k in os.environ if k.startswith("ALTA_")]:
            del os.environ[k]
        self.path = str(FOLDER / f"{name}.json")
        os.environ.update({"ALTA_SAVE": self.path, "ALTA_WILDLIFE": "0", "ALTA_LOOT": "around", "ALTA_LOOT_SEED": "4",
                           "ALTA_SPAWNS": "vendor_outpost+@650,450,0", **more})
        normal_start.apply()
        producer.ANNOUNCED.clear()
        animals.own_time.__init__()
        self.clock, self.port = clock, 50000
        self.s = new_server()
        self.s.keeper = P.from_env(self.s)
        self.s.body_tracker.heights = self.s.world.heights = body_report.HeightMap(FOLDER / f"h{id(self)}.json")

    def join(self, place=None, seconds=2.0):
        self.port += 1
        self.frame = 26
        self.game = Game(self.s, self.port).join()
        if seconds:
            self.play(place or self.s.world.player.position, seconds)
        return self

    def play(self, place=None, seconds=1.0, *buttons):
        if place:
            self.game.call(*view_call(place[0], place[1], place[2] + EYE))
        play_a_while(self.s, self.game, self.clock, self.frame, *buttons, seconds=seconds)
        self.frame += round(seconds * 60)

    def silent(self, seconds):
        """The game is there no more and said no goodbye: only the server's own clock goes on."""
        for _ in range(round(seconds * 30)):
            self.clock.now += 1 / 30
            self.s.step_world(self.clock.now)
            if self.s.keeper:
                self.s.keeper.look()

    def leave(self):
        self.game.leave()
        if self.s.keeper.thread:
            self.s.keeper.thread.join(5.0)

    def say(self, text):
        return self.s._command(text)

    world = property(lambda self: self.s.world)
    file = property(lambda self: P.read(self.path)[1])

    def count(self, key):
        return sum(n for _, k, n in self.s.world.bag.slots.values() if k == key)


# --- a new join -----------------------------------------------------------------------------------------------------------
def test_deaths_do_not_go_over_a_join():
    with Clock() as clock:
        v = One("died", clock).join()
        v.world._died.append(7)
        v.leave()
        v.join()
        assert v.world._died == [], "who fell in the game before is not reported in this one"


def test_freezeai_over_a_join():
    for keep in ("", "1"):
        with Clock() as clock:
            v = One(f"freeze{keep}", clock, ALTA_FREEZEAI_KEEP=keep).join()
            assert "stand still" in v.say("/freezeai on")
            v.leave()
            v.join()
            assert (animals.own_time.since is not None) is bool(keep), "without the switch a join unfreezes them, as before"
            if keep:
                assert "go on" in v.say("/freezeai")                           # ends it, and that stays too
                v.leave()
                v.join()
                assert animals.own_time.since is None


# --- the game fell silent --------------------------------------------------------------------------------------------------
def test_the_world_waits_for_a_silent_game():
    for start in ("0", "1"):
        for on in ("0", "1"):
            with Clock() as clock:
                v = One(f"quiet{start}{on}", clock, ALTA_QUIET_HOLD=on, ALTA_WORLD_START=start).join()
                at, health = v.world.clock, v.s.health.current
                v.silent(4.0)
                went = v.world.clock - at
                if on == "0":
                    assert went > 3.8, "without the switch the world goes on, as before"
                    continue
                assert quiet.QUIET - 0.05 <= went < quiet.QUIET + 0.2, went
                v.world.at(v.world.clock + 0.5, lambda: v.world.hurt(30.0, "a shot", "bullet") if hasattr(v.world, "hurt") else v.world.apply_damage(30.0))
                v.silent(3.0)
                assert v.s.health.current == health, "nobody is hurt while nobody plays"
                at = v.world.clock
                v.play(v.world.player.position, 2.0)                          # it was only a pause
                assert v.world.clock - at > 1.8 and not v.s.world_errors and not v.s.errors, "heard again: the world goes on"
                assert v.s.health.current < health, "what was planned comes then"


def test_a_loading_game_is_not_silent():
    with Clock() as clock:
        v = One("loads", clock, ALTA_QUIET_HOLD="1").join(seconds=0)
        v.s.heard_at = min(v.s.heard_at, max(r[0] for r in v.s.world_ready.values()))
        clock.now += 30.0
        assert quiet.silent(v.s) == 0.0 and not quiet.holds(v.s, 0.03)


def test_a_used_bandage_is_not_lost():
    with Clock() as clock:
        v = One("bandage", clock).join()
        v.world.apply_damage(60.0)
        healer = v.s.item_moves.healer()
        healer.owed, healer._owed_to = 25.0, v.world.bag
        had = v.s.health.current
        assert v.s.keeper._as_now()["health"]["now"] == min(v.s.health.maximum, had + 25.0)
        healer._add(5.0, v.world.bag)
        assert v.s.health.current == had + 5.0 and v.s.keeper._as_now()["health"]["now"] == min(v.s.health.maximum, had + 25.0), "never counted twice"
        healer._add(20.0, object())                                            # planned for a player who left
        assert v.s.health.current == had + 5.0 and healer.owed_now() == 20.0


# --- starting over -------------------------------------------------------------------------------------------------------
def _again(name, clock, **more):
    return One(name, clock, **more)


def test_a_new_character_and_back():
    with Clock() as clock:
        v = One("newchar", clock, ALTA_SAVE_WORLD="1").join()
        usual = v.count("potato")                                              # what a new player is given
        v.say("/give potato 7"), v.play(None, 1.5)
        assert v.count("potato") == usual + 7
        before = v.count("potato"), v.s.panels.purse.amounts.copy()
        v.s.keeper.world_parts.add("mine_too", lambda: {"chest": 5}, lambda saved: None)
        assert v.say("/startover").startswith("/startover character yes") and "Sure?" in v.say("/startover character")
        assert "start_over" not in v.s.keeper.data, "nothing is asked for without the yes"
        assert "no character is put aside" in v.say("/startover character back yes") and "Not done" in v.say("/startover everything yes")
        assert "Done at the next start" in v.say("/startover character yes") and v.file["start_over"] == "character"
        assert v.count("potato") == usual + 7, "until then they play on"
        v.leave()
        v.join()
        assert v.count("potato") == usual + 7, "a second join is not a start of the server"
        v.leave()

        w = _again("newchar", clock, ALTA_SAVE_WORLD="1")
        assert w.s.keeper.noted is None and "start_over" not in w.file and w.file["world"]["parts"]["mine_too"] == {"chest": 5}
        assert Path(w.path + start_over.COPY).exists()
        w.join()
        assert w.count("potato") == usual and w.s.played.seconds() < 60 and not w.s.errors
        w.say("/give stone 3"), w.play(None, 1.5)
        stones = w.count("stone")
        assert "Done at the next start" in w.say("/startover character back yes")
        w.leave()

        x = _again("newchar", clock, ALTA_SAVE_WORLD="1").join()               # the old one, and the new one is not lost
        assert (x.count("potato"), x.s.panels.purse.amounts) == before
        assert sum(row[2] for row in x.file["aside"]["character"]["player"]["bag"] if row[1] == "stone") == stones
        x.leave()
        y = _again("newchar", clock, ALTA_SAVE_WORLD="1")
        assert y.s.keeper.noted is not None and len(list(FOLDER.glob("newchar.json" + start_over.COPY + "*"))) == 2, "done once each"


def test_a_new_world_and_back_and_called_off():
    with Clock() as clock:
        v = One("newworld", clock).join()
        usual = v.count("potato")
        v.say("/give potato 4"), v.play(None, 1.5)
        v.s.keeper.world_parts.add("storage", lambda: {"box": 1}, lambda saved: None)
        assert "Done" in v.say("/startover world yes") and "Called off" in v.say("/startover off") and "start_over" not in v.file
        assert v.say("/startover off") == "Nothing was asked for."
        v.say("/startover world yes")
        v.leave()
        w = _again("newworld", clock)
        assert "storage" not in w.file["world"]["parts"] and w.file["aside"]["world"]["world"]["parts"]["storage"] == {"box": 1}
        w.join()
        assert w.count("potato") == usual + 4 and w.s.keeper.age < 60, "the character keeps everything"
        w.say("/startover world back yes")
        w.leave()
        x = _again("newworld", clock)
        assert x.file["world"]["parts"]["storage"] == {"box": 1} and x.s.keeper.noted is not None


def test_starting_over_on_an_old_file_and_what_goes_wrong():
    old = {"players": {"1": {"bag": []}}, "progression": {"version": 1, "parts": {"gathering_sites": {"n": 1}, "tiers": {"tier": 2}}},
           "local_world": {"camp": [1]}, "start_over": "world"}
    new = start_over.changed(old)
    assert new["progression"]["parts"] == {"tiers": {"tier": 2}} and new["local_world"] == {} and new["world"] == start_over.EMPTY
    assert old["local_world"] == {"camp": [1]} and "aside" not in old, "what was given stays"
    back = start_over.changed({**new, "start_over": "world back"})
    assert back["world"]["parts"]["gathering_sites"] == {"n": 1} and back["local_world"] == {"camp": [1]}, "nothing is lost"
    for wrong in ("", "everything", "character back", "world twice", 7):
        assert start_over.changed({"players": {}, "start_over": wrong}) is None
    path = str(FOLDER / "wrong.json")
    P.write(3, json.dumps(old).encode(), path)
    was, P.write = P.write, lambda *a: 1 / 0                                    # the disk says no
    try:
        assert start_over.at_start(path, 3, dict(old)) == (3, old), "then everything stays"
    finally:
        P.write = was
    assert P.read(path) == (3, old)
    same = {"players": {}, "world": {}}
    assert start_over.at_start(path, 3, same)[1] is same, "nothing was asked for: nothing is touched"


# --- /played, /unstuck, the game's own words ------------------------------------------------------------------------------
def test_the_time_played():
    assert more_commands.played_text(59.9) == "Played 0 min" and more_commands.played_text(3599) == "Played 59 min"
    assert more_commands.played_text(3600) == "Played 1 hr 0 min" and more_commands.played_text(7265 + 3600 * 24) == "Played 26 hr 1 min"
    for start in ("0", "1"):
        with Clock() as clock:
            v = One(f"played{start}", clock, ALTA_WORLD_START=start).join()
            v.play(v.world.player.position, 5.0)
            one = v.s.played.seconds()
            assert 6.0 < one < 9.0 and v.say("/played") == "Played 0 min"
            v.leave()
            v.silent(20.0)                                                     # nobody is in: that does not count
            v.join()
            assert one + 1.0 < v.s.played.seconds() < one + 4.0, (start, one, v.s.played.seconds())
            v.s.played.before += 3600.0
            v.leave()
            w = One(f"played{start}", clock, ALTA_WORLD_START=start).join()
            assert w.say("/played") == "Played 1 hr 0 min", w.say("/played")


def test_unstuck():
    with Clock() as clock:
        v = One("unstuck", clock).join()
        here = tuple(v.world.player.position)
        assert "Not done" in v.say("/unstuck stop") and "Not done" in v.say("/unstuck please")
        assert "30 seconds" in v.say("/unstuck") and "under way" in v.say("/unstuck")
        v.play(None, 28.0)
        assert math.dist(v.world.player.position, here) < 50.0, "not before the time"
        v.play(None, 3.0)
        there = tuple(v.world.player.position)
        assert more_commands.LEAST <= math.dist(there[:2], here[:2]) <= more_commands.FAR + 200.0, there
        assert v.s.searching is None and not v.s.world_errors
        v.play(there, 2.0)
        assert "called off" in (v.say("/unstuck"), v.say("/unstuck stop"))[1]
        v.play(None, 32.0)
        assert math.dist(v.world.player.position, there) < 50.0
        v.say("/unstuck")                                                      # walks away: they are not stuck
        for n in range(1, 9):
            v.play((there[0] + 100.0 * n, there[1], there[2]), 0.25)
        away = tuple(v.world.player.position)
        v.play(None, 31.0)
        assert math.dist(v.world.player.position[:2], away[:2]) < 50.0
        v.say("/unstuck")                                                      # leaves meanwhile: the next game is not moved
        v.leave()
        v.join()
        place = tuple(v.world.player.position)
        v.play(None, 32.0)
        assert math.dist(v.world.player.position[:2], place[:2]) < 50.0
        v.world.apply_damage(500.0)
        assert "you are down" in v.say("/unstuck")


def _console(v, line):
    p = BitWriter()
    p.write_bit(1)
    bunch_mod._write_fstring(p, line)
    p.write_bit(0), p.write_bit(0)
    call = type("Call", (), {"params": p.to_bytes(), "param_bits": p.num_bits, "name": "ServerScriptConsoleCommandExec"})()
    sent = []
    was, v.s._send_bunch = v.s._send_bunch, lambda *a, **k: sent.append((a, k)) or 0
    try:
        (addr,), channel = v.s.world_ready, next(c for c, kind in v.s.actor_channels.items() if kind == "pc")
        v.s._menu_logout(addr, channel, call)
    finally:
        v.s._send_bunch = was
    return len(sent)


def test_the_games_own_words():
    t = more_commands.translate
    assert t("Played") == "played" and t('Climate.SetWeather "STUI_Weather_Light_Rain"') == "weather Light Rain"
    assert t("Players.List") == "players" and t("Emote.Play STUI_Emote_Wave") == "emote Wave" and t("Waypoint.Clear") == "waypoint off"
    assert t("WorldTime.SetHour 18") == "time 18" and t("Teleport.To 100 -200.5 30") == "tp 100 -200.5 30"
    from ds.world import inventory
    assert t(f'CreateItem "{inventory.ITEMS["wooden_bow"]["asset"]}", 2') == "give wooden_bow 2"
    for unknown in ("Server.Shutdown", "stop", "quit", "PlayScript x", "", "Players.Lists", "exec /stop", "played\n/stop"):
        assert t(unknown) is None, unknown
    from ds.world import commands
    for form in more_commands.CONSOLE.values():
        assert form == "bug" or form.split()[0] in commands.Commands.names(), form
    assert set(more_commands.HONEST) <= set(more_commands.CONSOLE)
    for bad in ("cash a lot", "CreateItem /Game/Nothing.Nothing", "CreateItem potato; /stop", "WorldTime.SetHour", "Teleport.To here"):
        try:
            assert t(bad) is None, bad
        except ValueError:
            pass
        else:
            raise AssertionError(bad)
    for on in ("0", "1"):
        with Clock() as clock:
            v = One(f"words{on}", clock, ALTA_GAME_COMMANDS=on, ALTA_EMOTES="play").join()
            had = v.count("potato")
            answers = _console(v, "CreateItem potato, 3"), _console(v, "Server.Shutdown"), _console(v, "cash many")
            v.play(None, 1.5)
            wave = v.say("/wave")
            if on == "0":
                assert answers == (0, 0, 0) and v.count("potato") == had and "There is no command /wave" in wave
            else:
                assert answers == (1, 0, 1) and v.count("potato") == had + 3 and "no command" not in wave
                assert "only yours" in v.say("/feedback") and "There is no command /blah" in v.say("/blah")


# --- the camps over a restart ----------------------------------------------------------------------------------------------
CAMP = {"ALTA_ZONES": "1", "ALTA_ZONE_ANIMALS": "0", "ALTA_ZONE_CAMPS": "1", "ALTA_PEOPLE": "live,pose", "ALTA_CAMP_HERE": "camp site"}


def _camps(v):
    return next(m for m in v.world.life.managers if isinstance(m, encounters.Camps))


def test_a_cleared_camp_over_a_restart():
    for on, start in (("1", "0"), ("1", "1"), ("0", "0")):
        name = f"camps{on}{start}"
        with Clock() as clock:
            v = One(name, clock, ALTA_CAMPS_KEPT=on, ALTA_WORLD_START=start, **CAMP).join(seconds=4.0)
            camps = _camps(v)
            (camp,) = camps.stand
            men, middle = len(camp.men), camp.middle
            v.world.remove_thing(camp.men[0])
            camps.spots.append((v.world.life_clock + 500.0, 1000.0, 2000.0))
            v.play(None, 1.0)
            v.leave()
            w = One(name, clock, ALTA_CAMPS_KEPT=on, ALTA_WORLD_START=start, **{**CAMP, "ALTA_CAMP_HERE": ""}).join(seconds=4.0)
            camps = _camps(w)
            if on == "0":
                assert not camps.stand and not camps.spots and "camps" not in w.file["world"]["parts"]
                continue
            (camp,) = camps.stand
            assert camps.alive(camp) == men - 1 and math.dist(camp.middle, middle) < 1.0 and camps.camp is camp
            assert any(spot[1:] == (1000.0, 2000.0) and 400.0 < spot[0] - w.world.life_clock < 500.0 for spot in camps.spots)
            things = len(w.world.things)
            w.leave()
            w.join(seconds=4.0)                                                # a second join doubles nothing
            assert len(_camps(w).stand) == 1, [c.name for c in _camps(w).stand]
            if start == "1":
                assert len(w.world.things) <= things + 1
            boxes = [n for n in (camp.chest, camp.supplies, *camp.boxes) if n is not None]
            (camp,) = _camps(w).stand
            boxes = [n for n in (camp.chest, camp.supplies, *camp.boxes) if n is not None]
            w.s.loot.boxes[boxes[0]].holds = {}
            assert camps_kept.dump(_camps(w))["stand"] == [], "its chest was opened: the camp is not dealt a second time"
            assert not w.s.world_errors and not w.s.errors


# --- the look ---------------------------------------------------------------------------------------------------------------
def test_the_look_is_kept():
    head = {"Head": looks.DEFAULT_LOOK["Head"], "Gender": "/Game/X/Female.Female"}
    session = json.dumps({"Data": {"LookSettings": {"Value": {"Data": {**head, "Name": "Test Rider"}}}}})
    for on in ("0", "1"):
        with Clock() as clock:
            v = One(f"look{on}", clock, ALTA_KEEP_LOOK=on).join()
            v.s.begun_play.session_json = session                              # as if the game had sent it
            kept_look.joined(v.s)
            v.play(None, 1.0)
            v.leave()
            assert "Test Rider" not in Path(v.path).read_text()
            w = One(f"look{on}", clock, ALTA_KEEP_LOOK=on).join()              # this join brings none
            assert kept_look.of(w.s) == (head if on == "1" else {})
            w.leave()
            x = One(f"look{on}", clock, ALTA_KEEP_LOOK=on).join()
            assert kept_look.of(x.s) == (head if on == "1" else {}), "and it is still there after a join without one"


# --- the test commands, settings, pictures, guards ---------------------------------------------------------------------------
def test_the_test_commands():
    with Clock() as clock:
        v = One("test", clock, ALTA_WEAPON="1").join()
        v.say("/give wood 3"), v.play(None, 1.5)
        assert v.count("timber_base") == 3, "Wood is what the game calls it"
        v.say("/clearinventory")
        assert "Not done" not in v.say("/equip rifle_bolt_action")
        v.play(None, 2.0)
        hands = v.s.body_anim
        slot = next(n for n, key in hands.slots.items() if "bolt" in key)
        assert hands.rounds[slot] > 0, "a gun made by /equip is loaded"
        assert "bandit" in v.say("/debug").lower()


def test_see_and_tp():
    with Clock() as clock:
        v = One("see", clock, ALTA_TEST_VIEW="1", ALTA_PROMPTS="1", ALTA_SPAWNS="vendor_outpost+@1500,300,0|doe+@900,-600,0").join()
        assert "no 'deer' with a button" in v.say("/see deer"), "a living animal has none: a sentence, not a fault"
        said = v.say("/see vendor")
        assert said.startswith("before the"), said
        assert "failed" not in said and "Not done" not in said, said
        v.play(v.world.player.position, 1.0)
        man = next(t for t in v.world.things.values() if t.kind in ("vendor", "npc") or "vendor" in t.key)
        x, y = v.world.player.position[:2]
        assert 90.0 <= math.dist((x, y), man.place[:2]) <= 400.0 and x < man.place[0], "west of it: a move turns the view to the east"
        at = tuple(v.world.player.position)
        assert "failed" not in v.say("/see vendor")
        v.play(None, 0.5)
        assert math.dist(v.world.player.position, at) < 200.0
        assert "failed" not in v.say("/turn 20")
        v.play(v.world.player.position, 1.5)
        ground = v.s.commands._on_the_ground(*v.world.player.position[:2])[2]
        x, y = v.world.player.position[:2]
        v.play((x, y, ground + 300.0), 2.0)                                    # on a floor the map does not know
        here = v.world.player.position
        assert here[2] > ground + 250.0, (here, ground)
        assert "You are moved" in v.say("/tp 3") and v.world.player.position[2] > ground + 200.0
        v.play(v.world.player.position, 2.0)
        assert not v.s.world_errors


def test_seven_settings_take_every_yes():
    from ds.world import tip_widget, view_test
    for text, on in (("1", True), ("on", True), ("yes", True), ("0", False), ("", False)):
        os.environ["ALTA_TEST_VIEW"] = text
        assert view_test.on() is on
    os.environ.pop("ALTA_TEST_VIEW")
    source = "".join((Path(__file__).parents[1] / "ds" / p).read_text(encoding="utf-8")
                     for p in ("console.py", "world/progression.py", "world/tip_widget.py", "world/view_test.py", "world/bow.py"))
    for name in ("ALTA_CONSOLE_LOOK", "ALTA_TIMBER", "ALTA_TIP_FADE", "ALTA_TIP_AGAIN", "ALTA_TEST_VIEW", "ALTA_BOW_DRAW", "ALTA_BOW_POSE"):
        assert f'switches.on("{name}"' in source, name
    assert tip_widget and switches


def test_guards_come_down():
    class Ground:
        def __call__(self, x, y): return 100.0
        def way_out(self, at, taken, far, high): return (at[0] + 100.0, at[1], 100.0) if high == math.inf else None
    down = lambda at: guards_down.spot(Ground(), at, [])     # noqa: E731
    os.environ.pop("ALTA_GUARDS_DOWN", None)
    assert down((0.0, 0.0, 900.0)) is None
    os.environ["ALTA_GUARDS_DOWN"] = "all"
    assert down((0.0, 0.0, 900.0)) == (100.0, 0.0, 100.0) and down((0.0, 0.0, 110.0)) is None, "who can walk already stays"
    os.environ["ALTA_GUARDS_DOWN"] = "half"
    assert [down((float(x), 0.0, 900.0)) is None for x in range(4)] == [False, True, False, True]
    os.environ.pop("ALTA_GUARDS_DOWN")


def test_the_lights_picture():
    from ds.world import producer as made
    from tests.test_quick_slots import body, given, right_click, started
    with started(ALTA_QUICK_HUD="icons") as g:
        given(g, "weapon_lantern 1", "torch 1")
        assert right_click(g, "weapon_lantern")
        assert 17 not in body(g)(279)["var_values"] and not [n for n in made.ANNOUNCED if 19900 <= n < 20000], "off: nothing, as before"
        os.environ["ALTA_LIGHT_ICON"] = "lantern"
        assert body(g)(279)["var_values"][17].netid == 19901 and 19901 in made.ANNOUNCED
        right_click(g, "torch")
        assert body(g)(279)["var_values"][17].netid == 6874
        torch = g.server.quick_slots.torch
        torch._broken = lambda: True                                           # burned out
        assert body(g)(279)["var_values"][17].netid == 6874, "its picture stays: the game has no mark for a burned-out one"


BYTES = """
import hashlib, json, logging, os, random, sys, tempfile
sys.path.insert(0, os.getcwd())
from tests.test_trade_play import Started
from ds import server
logging.getLogger().setLevel(logging.CRITICAL)
random.seed(3)
class Same(random.Random):
    def __init__(self, seed=None): super().__init__(7 if seed is None else seed)
random.Random = Same
sent, real = [], server.DSProtocol._sendto
def send(self, data, addr, **k):
    sent.append(bytes(data))
    return real(self, data, addr, **k)
server.DSProtocol._sendto = send
with Started(ALTA_SAVE=tempfile.mktemp(suffix=".json"), **json.loads(sys.argv[1])) as g:
    g.play(seconds=6.0)
print(len(sent), hashlib.sha256(b"".join(sent)).hexdigest())
"""


def test_switched_on_and_nothing_happens_the_same_bytes():
    """Five of the switches change nothing that is sent until their moment comes. Each visit has a process of its own: chance and
    the order of sets are the same in both then. (Off against the server of before was compared by hand: note 15.)"""
    def visit(**more):
        env = {**{k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}, "PYTHONHASHSEED": "0", "PYTHONIOENCODING": "utf-8"}
        return subprocess.run([sys.executable, "-c", BYTES, json.dumps(more)], cwd=Path(__file__).parents[1], env=env, capture_output=True,
                              text=True, timeout=300).stdout.split()
    off = visit()
    assert int(off[0]) > 300, off
    assert off == visit(ALTA_QUIET_HOLD="1", ALTA_FREEZEAI_KEEP="1", ALTA_GAME_COMMANDS="1", ALTA_CAMPS_KEPT="1", ALTA_KEEP_LOOK="1")


if __name__ == "__main__":
    bad = 0
    for name, test in [(n, t) for n, t in list(globals().items()) if n.startswith("test_") and (len(sys.argv) < 2 or any(a in n for a in sys.argv[1:]))]:
        t0 = time.perf_counter()
        try:
            test()
            print(f"ok   {name}  ({time.perf_counter() - t0:.1f} s)", flush=True)
        except Exception:
            bad += 1
            print("FAIL", name)
            traceback.print_exc()
    shutil.rmtree(FOLDER, ignore_errors=True)
    print("failed:", bad)
    sys.exit(bool(bad))
