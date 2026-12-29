"""The game's emotes (ds/world/emotes.py): the keys, the wheel, and what the body's scripts are told. No game, no port."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from ds.world import emotes, producer  # noqa: E402


class World:
    room_bits = None                                         # no limit, as a world without a server

    def __init__(self):
        self.clock, self.things, self._later = 100.0, {}, []

    def used_bits(self):
        return 0

    def at(self, when, do):
        self._later.append((when, do))

    def step(self, dt):
        self.clock += dt
        due = [row for row in self._later if row[0] <= self.clock]
        self._later = [row for row in self._later if row[0] > self.clock]
        for _, do in sorted(due, key=lambda row: row[0]):
            do()


class Panels:
    version = 0


class Server:
    riding = None

    def __init__(self):
        self.world, self.panels = World(), Panels()


def join(step="play", bits=""):
    os.environ[emotes.SWITCH] = step
    os.environ[emotes.BITS_SWITCH] = bits
    producer.ANNOUNCED.clear()
    server = Server()
    return emotes.joined(server), server


def leave():
    os.environ.pop(emotes.SWITCH, None)
    os.environ.pop(emotes.BITS_SWITCH, None)
    producer.ANNOUNCED.clear()
    emotes._now = None


def tap(e, key):
    e.feed_input([key])
    e.feed_input([])


def rows_of(e):
    return {script: (at, state) for at, script, state in e.parts(3)}


def test_off_without_the_switch():
    leave()
    server = Server()
    assert emotes.joined(server) is None and not producer.ANNOUNCED
    body = [(1, 976, {}), (2, 279, {})]
    assert emotes.with_parts(body, 3) is body and emotes.feed_input([29]) == [29]
    assert "off" in emotes.command("wave") and not emotes.feed_click(3, 6111, 0, "Selected")


def test_the_layouts_are_the_ones_it_was_written_for():
    assert emotes.fits() == "", emotes.fits()
    assert len(emotes.table()) == 28 and all(key in emotes.table() for key in emotes.FIRST_SLOTS)
    assert emotes.find("sit") == "SitDown" and emotes.find("Thumbs Up") == "ThumbsUp" and emotes.find("nothing") is None


def test_a_quick_slot_plays_and_ends_by_itself():
    e, server = join()
    try:
        assert e.level == "play" and set(producer.ANNOUNCED) == {emotes.PLAY, emotes.WHEEL, emotes.SLOT}
        before = server.panels.version
        tap(e, 61)                                           # numpad 2: Thumbs Up, 61 frames
        assert e.playing == "ThumbsUp" and server.panels.version == before + 1
        rows = rows_of(e)
        root, part = rows[emotes.ROOT][1], rows[emotes.PLAY][1]
        assert root["branch_value"] == emotes.R_PLAYING and root["var_values"][emotes.R_PLAYS].netid == emotes.table()["ThumbsUp"]["number"]
        assert part["parent"] == emotes.ROOT_AT and part["var_values"][emotes.P_EMOTE].netid == root["var_values"][emotes.R_PLAYS].netid
        assert part["branch_value"] == (emotes.P_IN | emotes.P_UNLOCKED | emotes.P_MAY_CANCEL | emotes.P_ONCE | emotes.P_NO_WEAPON
                                        | emotes.P_ANIMATION)
        server.world.step(61 / 30 - 0.1)
        assert e.playing == "ThumbsUp"
        server.world.step(0.2)
        assert e.playing is None and server.panels.version == before + 2
        rows = rows_of(e)
        assert emotes.PLAY not in rows and rows[emotes.ROOT][1]["branch_value"] == 0
    finally:
        leave()


def test_a_dance_goes_on_until_a_key():
    e, server = join()
    try:
        assert "Dance" in emotes.command("dance") and e.playing == "Dance"
        part = rows_of(e)[emotes.PLAY]
        assert part[1]["branch_value"] == (emotes.P_IN | emotes.P_UNLOCKED | emotes.P_MAY_CANCEL | emotes.P_THIRD | emotes.P_NO_WEAPON
                                           | emotes.P_ANIMATION)
        assert part[1]["var_values"][emotes.P_WIDGET].instance == part[0]       # the crosshair's widget is its own state 27
        server.world.step(0.2)
        tap(e, 72)                                           # W in the first half second: not yet
        assert e.playing == "Dance"
        server.world.step(60.0)                              # it loops
        assert e.playing == "Dance"
        tap(e, 72)
        assert e.playing is None
        root = rows_of(e)[emotes.ROOT][1]                    # the view stays outside for 0.4 s
        assert root["branch_value"] == emotes.R_OUTRO_BIT and root["var_values"][emotes.R_OUTRO] is True
        server.world.step(0.5)
        assert rows_of(e)[emotes.ROOT][1]["branch_value"] == 0
        e.play("SitDown")
        assert rows_of(e)[emotes.PLAY][1]["branch_value"] & emotes.P_CHEST
        e.play("Wave")
        server.world.step(1.0)
        tap(e, 72)                                           # a wave is not seen from outside: walking does not end it
        assert e.playing == "Wave"
        tap(e, 0)                                            # fire does
        assert e.playing is None
        assert "No emote" in emotes.command("stop") and "no emote" in emotes.command("xyz").lower()
    finally:
        leave()


def test_b_without_the_wheel_plays_the_last_one():
    e, server = join()
    try:
        tap(e, 29)
        assert e.playing == "Wave"
        emotes.command("point")
        e.stop()
        tap(e, 29)
        assert e.playing == "Point" and emotes.WHEEL not in rows_of(e)
        e.feed_input([29], blocked=True)                     # a window is open: nothing new
        first = e.at
        e.feed_input([])
        e.feed_input([29], blocked=True)
        assert e.at == first
    finally:
        leave()


def test_the_wheel():
    e, server = join("wheel", "call")
    try:
        assert e.feed_input([29, 0]) == [29]                 # no punch from a click on the wheel
        rows = e.parts(3)
        wheel = e.wheel
        assert [script for _, script, _ in rows] == [emotes.ROOT, emotes.WHEEL] + [emotes.SLOT] * 8
        assert [at for at, _, _ in rows] == [emotes.ROOT_AT, wheel, *range(wheel + 1, wheel + 9)]
        root = rows[0][2]
        assert root["branch_value"] == emotes.R_WHEEL_BIT | emotes.R_WHEEL_CALL and root["var_values"][emotes.R_DOWN] is True
        assert [a.netid for a in root["var_values"][emotes.R_SLOTS].items] == [emotes.table()[k]["number"] for k in emotes.FIRST_SLOTS]
        assert len(root["var_values"][emotes.R_KEYS].items) == 8 and root["var_values"][emotes.R_EDITED] == -1.0
        assert rows[1][2]["parent"] == emotes.ROOT_AT and all(row[2]["parent"] == wheel for row in rows[2:])
        assert rows[2][2]["var_values"] == {} and rows[5][2]["var_values"] == {emotes.S_INDEX: 3.0}
        assert not emotes.feed_click(3, wheel + 9, 0, "Selected") and not emotes.feed_click(3, wheel + 1, 1, "Selected")
        assert emotes.feed_click(3, wheel + 8, 0, "Selected") and e.selected == 7
        assert emotes.feed_click(3, wheel + 4, 0, "Selected") and emotes.feed_click(3, wheel + 8, 0, "Deselected") and e.selected == 3
        assert e.parts(3)[0][2]["var_values"][emotes.R_INDEX] == 3.0
        e.feed_input([])                                     # B let go
        assert e.wheel == 0 and e.playing == "Point"
        rows = rows_of(e)
        assert emotes.WHEEL not in rows and rows[emotes.ROOT][1]["branch_value"] == emotes.R_PLAYING | emotes.R_PLAY_CALL
        e.stop()
        e.feed_input([29])                                   # opened and let go over nothing: nothing plays
        again = e.wheel
        assert again and again != wheel
        e.feed_input([])
        assert e.wheel == 0 and e.playing is None
        e.feed_input([29])
        assert emotes.feed_click(3, e.wheel + 1, 0, "PlayEmoteImmediatelyRequested") and e.playing == "Wave" and e.wheel == 0
    finally:
        leave()


def test_it_can_be_written_for_the_game():
    """Every value fits the recorded kind of its member (one that does not is left out, and would be missing here), and the
    message is written whole, also with the wheel's list of copies."""
    from ds.world import script_state
    e, server = join("wheel")
    try:
        e.play("Dance")
        e.world.step(1.0)
        e.stop()                                             # the outro: the root's own widget handle
        e.playing, e.at = "SitDown", e._next()               # and an emote at the same time
        e.wheel, e.selected = e._next(), 2
        rows = e.parts(3)
        for at, script, state in rows:
            fitting = script_state.fitting_values(state, script)
            assert set(fitting) >= set(state["var_values"]), (script, set(state["var_values"]) - set(fitting))
        body = [(1, 976, {}), (2, 279, {})]
        out = emotes.with_parts(body, 3)
        assert [row[1] for row in out] == [976, 279, emotes.ROOT, emotes.PLAY, emotes.WHEEL] + [emotes.SLOT] * 8
        bits = producer.encode_ds_payload(rows, 2).num_bits
        assert 4000 < bits < 6000, bits                      # more than server.ROOM_FOR_GROWTH: see ROOM in emotes.py
        assert emotes.with_parts([(1, emotes.ROOT, {})], 3) == [(1, emotes.ROOT, {})]     # somebody else put 119 there
    finally:
        leave()


def test_no_room_no_wheel():
    """With little room left in a message the wheel stays away and B plays the last emote; with none nothing begins."""
    e, server = join("wheel")
    try:
        server.world.room_bits = 1000                        # an emote fits, the wheel does not
        before = server.panels.version
        e.feed_input([29])
        assert e.wheel == 0 and e.playing == "Wave" and server.panels.version == before + 1
        e.stop()
        server.world.room_bits = 100
        e.feed_input([])
        e.feed_input([29])
        assert e.wheel == 0 and e.playing is None and "Not now" in emotes.command("point") and e.last == "Wave"
        server.world.room_bits = 5000
        e.feed_input([])
        e.feed_input([29])
        assert e.wheel and e.playing is None
    finally:
        leave()


def test_a_new_game_ends_the_old_join():
    e, server = join()
    try:
        e.play("Wave")
        server.world.things = {}                             # sim.new_game
        assert emotes.with_parts([(1, 976, {})], 3) == [(1, 976, {})] and "off" in emotes.command("wave")
        server.world.step(10.0)                              # its end comes due: nothing happens
        assert e.playing == "Wave"
    finally:
        leave()


def test_the_weapon_is_back_after_leaving_in_the_middle():
    """He leaves while an emote plays and joins again: the emote is over, and the weapon it put away is in the hand."""
    from types import SimpleNamespace
    e, server = join()
    anim = SimpleNamespace(wanted=3)
    anim.select = lambda slot: setattr(anim, "wanted", slot)
    server.body_anim = anim
    try:
        e.play("Wave")
        assert anim.wanted == 0 and e.put_away == 3
        again = emotes.joined(server)
        assert again is not e and again.playing is None and anim.wanted == 3 and not again.put_away
        anim.wanted = 0                                      # bare hands of his own: they stay bare
        emotes.joined(server)
        assert anim.wanted == 0
    finally:
        leave()


def test_the_weapon_goes_away_and_comes_back():
    """READ Proxy4 [29][30]: bare hands, unless the emote uses the weapon."""
    from types import SimpleNamespace
    e, server = join()
    anim = SimpleNamespace(wanted=3)
    anim.select = lambda slot: setattr(anim, "wanted", slot)
    server.body_anim = anim
    try:
        e.play("Wave")
        assert anim.wanted == 0
        e.play("Dance")                                      # one emote after the other: still the same weapon to bring back
        assert anim.wanted == 0
        e.stop()
        assert anim.wanted == 3
        e.play("WeaponInspect")
        assert anim.wanted == 3 and emotes.table()["WeaponInspect"]["own_weapon"]
        e.stop()
        anim.wanted = 0
        e.play("Wave")
        e.stop()
        assert anim.wanted == 0, "nothing in the hand before, nothing after"
        anim.wanted = 3
        e.play("Wave")
        server.world.health = SimpleNamespace(current=0.0, down=True)
        e.stop("down")
        assert anim.wanted == 0, "not into the hand of somebody who lies there"
    finally:
        leave()


def test_the_view_from_outside():
    """Script 225 while an emote is seen from outside, the 0.4 s after it, and as it was again."""
    from types import SimpleNamespace
    e, server = join()
    told = []
    server.body_tracker = SimpleNamespace(feed_view=told.append)
    first = {"var_members": emotes.CAMERA_MEMBERS, "branch_value": emotes.FIRST_PERSON_BIT | 5, "var_values": {36: False, 7: 1.0}}
    see = lambda state, net=emotes.CAMERA: emotes.body_state(server, net, state)
    try:
        assert see(first) is first and not emotes.outside(server)
        e.play("Wave")
        assert see(first) is first and not emotes.outside(server), "a wave is seen through the own eyes"
        e.play("Dance")
        out = see(first)
        assert emotes.outside(server) and out["branch_value"] == 5 and out["var_values"] == {36: True, 7: 1.0} and told == [False]
        assert first["branch_value"] == emotes.FIRST_PERSON_BIT | 5, "the state it was given is not changed"
        assert see(out) is out and see(first, 12) is first
        server.world.step(1.0)
        e.stop()
        assert emotes.outside(server) and see(out) is out, "0.4 s more"
        server.world.step(0.5)
        assert not emotes.outside(server) and see(out) == first and told == [False, True]
        assert see(first) is first
        e.play("Dance")
        started = {**first, "branch_value": 5}               # run_third_person.bat: outside all the time
        assert see(started) is started
        e.stop()
        server.world.step(0.5)
        assert see(started) is started, "and it stays outside"
        server.riding = SimpleNamespace(mounted=True)
        e.play("Dance")
        assert not emotes.outside(server) and see(first) is first, "the saddle has its own view"
        server.riding = None
        assert see(first) is not first
        server.world.health = SimpleNamespace(current=0.0, down=True)
        assert not emotes.outside(server) and see(out) is out, "who lies there is seen from outside: downed.py's"
        assert not emotes.outside(Server()), "another server's player"
    finally:
        leave()
    assert see(first) is first and not emotes.outside(server)


def test_not_while_down_and_not_on_a_ladder():
    from types import SimpleNamespace
    from ds.world import ladders
    e, server = join()
    kept = ladders._now
    try:
        server.world.health = SimpleNamespace(current=30.0, down=True)
        assert e.play("Wave") == "Not now." and e.playing is None
        server.world.health.down = False
        e.play("Wave")
        assert e.playing == "Wave"
        server.world.health.down = True
        e.feed_input([], blocked=True)
        assert e.playing is None
        server.world.health.down = False
        ladders._now = SimpleNamespace(server=server, climbing=True)
        assert e.play("Wave") == "Not now." and e.playing is None
        ladders._now.climbing = False
        e.play("Dance")
        ladders._now.climbing = True
        e.feed_input([])
        assert e.playing is None, "getting on a ladder ends it"
    finally:
        ladders._now = kept
        leave()


START_FILE = {"ALTA_POSE": "1", "ALTA_DOWNED_QUIET": "1", "ALTA_WALK_SPEED": "425", "ALTA_WORLD_START": "1",
              "ALTA_WEAPON": "pistol_single_action", "ALTA_WEAPON_ITEM": "1", "ALTA_GIVE_COMMANDS": "1"}


def _views(settings, act):
    """Every state of script 225 that went out, in the list `act` gets first."""
    from tests.test_weapons import _run
    seen, real = [], producer.encode_ds_data

    def spy(instances, *args, **more):
        for _n, net, state in instances:
            if net == emotes.CAMERA and state.get("var_members") == emotes.CAMERA_MEMBERS:
                seen.append((bool(state["branch_value"] & emotes.FIRST_PERSON_BIT), (state.get("var_values") or {}).get(36)))
        return real(instances, *args, **more)
    producer.encode_ds_data = spy
    try:
        return _run({**START_FILE, **settings}, lambda *a: act(seen, *a))
    finally:
        producer.encode_ds_data = real
        leave()


def test_in_the_server_with_the_start_files_settings():
    """A dance with a pistol in the hand and ALTA_POSE=1: the pistol goes away, the view goes outside, the server's standing pose
    does not go out over it; after it everything is back. A death and a fall into the wounded state end it."""
    from tests.test_clicks import play, prod_of

    def act(seen, server, game, clock):
        play(server, game, clock, seconds=1.0)
        anim, slot = server.body_anim, server.body_anim.slot
        assert slot and seen[-1][0] is True, (slot, seen[-3:])
        server._command("/emote dance")
        e = emotes._now
        assert e.playing == "Dance"
        play(server, game, clock, seconds=1.5)
        assert server.body_anim.slot == 0 and seen[-1] == (False, True), (server.body_anim.slot, seen[-3:])
        assert not getattr(anim, "posing", False), "no pose over the emote"
        play(server, game, clock, [72])
        assert e.playing is None
        play(server, game, clock, seconds=1.5)
        assert server.body_anim.slot == slot and seen[-1] == (True, False), (server.body_anim.slot, seen[-3:])
        server._command("/emote dance")
        play(server, game, clock, seconds=1.0)
        assert seen[-1] == (False, True)
        server.world.hurt(1000.0, "test")
        play(server, game, clock, seconds=0.5)
        assert e.playing is None and not e.outside(), (e.playing, server.health.current, server.health.down, e._held)
        assert "Not now" in server._command("/emote wave")
        prod = prod_of(server, game)
        assert not prod.failures and not prod._crowded, (prod.failures, prod._crowded)
    _views({"ALTA_EMOTES": "play"}, act)
    _views({"ALTA_EMOTES": "play", "ALTA_DOWNED": "1"}, act)


def test_the_light_goes_by_the_view_of_the_emote():
    """ALTA_DAYNIGHT=light with a dance: bit 60 "first person, says the script" is on exactly while bit 59 "first person" is, in EVERY
    message. emotes.py takes 59 away after downed.py; whoever asks for it before that tells the light the view of one message ago."""
    from ds.world import daynight
    from tests.test_clicks import play
    told, real = [], producer.encode_ds_data

    def spy(instances, *args, **more):
        told.extend(state["branch_value"] >> 59 & 3 for _n, net, state in instances
                    if net == emotes.CAMERA and state.get("var_members") == emotes.CAMERA_MEMBERS)
        return real(instances, *args, **more)

    def act(seen, server, game, clock):
        play(server, game, clock, seconds=1.0)
        for word in ("/emote dance", "/emote stop"):
            server._command(word)
            play(server, game, clock, seconds=1.5)
        assert daynight._said() == "light" and (False, True) in seen and seen[-1][0]
    producer.encode_ds_data = spy
    try:
        _views({"ALTA_EMOTES": "play", "ALTA_DAYNIGHT": "light"}, act)
    finally:
        producer.encode_ds_data = real
    assert set(told) == {0, 3}, set(told)


def test_switched_off_the_view_is_never_touched():
    from tests.test_clicks import play

    def act(seen, server, game, clock):
        play(server, game, clock, seconds=1.0)
        assert "off" in server._command("/emote dance").lower() and emotes._live() is None
        slot = server.body_anim.slot
        play(server, game, clock, [61], seconds=1.0)
        assert server.body_anim.slot == slot and seen and all(first for first, _ in seen), set(seen)
    _views({}, act)


def test_in_the_server():
    """The whole server without a game: the numpad plays, the body's scripts go out with 119 and its part, B shows the wheel
    when a message has room for it, and nothing is left out of a message."""
    from tests.test_clicks import play, prod_of
    from tests.test_weapons import _run
    seen, real = [], producer.encode_ds_data
    ours = (emotes.ROOT, emotes.PLAY, emotes.WHEEL, emotes.SLOT)

    def spy(instances, *args, **more):
        if any(row[1] == 976 for row in instances):
            seen.append([row[1] for row in instances if row[1] in ours])
        return real(instances, *args, **more)

    def act(server, game, clock):
        play(server, game, clock, seconds=0.5)
        e = emotes._now
        assert e is not None and e.level == "wheel" and seen and seen[-1] == [emotes.ROOT], seen[-3:]
        play(server, game, clock, [61])                      # numpad 2
        play(server, game, clock, seconds=0.3)
        assert e.playing == "ThumbsUp" and seen[-1] == [emotes.ROOT, emotes.PLAY], seen[-3:]
        play(server, game, clock, seconds=61 / 30)
        assert e.playing is None and seen[-1] == [emotes.ROOT], seen[-3:]
        assert "Dance" in server._command("/emote dance") and e.playing == "Dance"
        play(server, game, clock, seconds=1.0)
        play(server, game, clock, [72])                      # W ends what is seen from outside
        assert e.playing is None
        play(server, game, clock, seconds=1.0)
        play(server, game, clock, [29], seconds=0.3)         # B held
        if e.wheel:
            assert seen[-1] == [emotes.ROOT, emotes.WHEEL] + [emotes.SLOT] * 8, seen[-1]
            body = server.body_entity_id or 3
            assert server.panels.feed_click(body, e.wheel + 4, 0, "Selected") and e.selected == 3
            print("   the wheel had room: free", server.world.room_bits - server.world.used_bits(), "bits")
        else:
            assert e.playing == "Wave"
            print("   no room for the wheel beside this body: B played the last emote")
        play(server, game, clock, seconds=0.3)               # B let go
        assert e.wheel == 0 and e.playing in ("Point", "Wave")
        play(server, game, clock, seconds=0.5)
        prod = prod_of(server, game)
        assert not prod.failures and not prod._crowded, (prod.failures, prod._crowded)

    producer.encode_ds_data = spy
    try:
        _run({"ALTA_EMOTES": "wheel", "ALTA_WORLD_START": "1", "ALTA_GIVE_COMMANDS": "1"}, act)
    finally:
        producer.encode_ds_data = real
        leave()


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
    print("all passed")
