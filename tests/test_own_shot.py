"""What the player's own shot shows: the bang and the flash (ALTA_GUNFIRE_OWN, own_shot.py) and what flies (ALTA_TRACER, tracer.py).
Offline: the whole server with a stand-in for the game. Nothing here says that the game shows it.
Standalone: `python tests/test_own_shot.py`."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitReader, BitWriter  # noqa: E402
from ds.world import own_shot, producer, spawns, tracer  # noqa: E402
from ds.world.body_anim import FIRE  # noqa: E402
from tests.test_clicks import play  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402
from tests.test_weapons import _Reader, _run  # noqa: E402

PISTOL = {"ALTA_WEAPON": "pistol_single_action", "ALTA_COMBAT": "1"}
BOW = {"ALTA_WEAPON": "wooden_bow", "ALTA_COMBAT": "1"}


class _Game(_Reader):
    """The game's reader with a place in it (FDSParentTransform: Location, Rotation, Socket, Parent, bWorldSpaceRotation)."""

    def read(self, shape):
        if shape[0] == "place":
            if not self.ask():
                return None
            place = tuple(self.read(("number",)) for _ in range(3)) if self.ask() else None
            assert not any(self.ask() for _ in range(4)), "only the Location is said"
            return place
        return super().read(shape)


_UNSET = ("optional", ("number",))
_PARAMETER = ("struct", 314, [("text",), _UNSET, _UNSET, _UNSET, ("optional", ("place",))] + [_UNSET] * 7)


def _read_back(values):
    """DR_OutroVFX's five variables in Remote form (type 19), read the way the game's reader goes through them."""
    w = BitWriter()
    producer.write_variable_scope(w, 19, 5, values=values)
    r = BitReader(w.to_bytes(), w.num_bits)
    assert r.read_bit() == 1
    g = _Game(r)
    assert all(g.ask() for _ in range(4))
    g.tag(producer.TAG_DSTC)
    assert r.read_bits(3) == 7 and r.read_bits(2) == 0 and r.read_bits(8) == 19
    out = [g.read(s) for s in (("list", _PARAMETER), _UNSET, _UNSET, ("handle",), ("asset",))]
    assert g.skip == 0 and g.ask() and r._pos == w.num_bits, "one last yes ends the list, and nothing is left over"
    return out


class _Heard:
    """Every time script data of a DR_OutroVFX or DR_OutroSound is written: (script, actions, its values)."""

    def __enter__(self):
        self.told, self.real, self.announced = [], spawns.encode_ds_data, dict(producer.ANNOUNCED)

        def spy(instances, *args, **more):
            self.told.extend((i["script"], i.get("actions"), dict(i["state"]["var_values"]))
                             for i in instances if i["script"] in (1174, 2530))
            return self.real(instances, *args, **more)
        spawns.encode_ds_data = spy
        return self

    def __exit__(self, *_):
        spawns.encode_ds_data = self.real
        producer.ANNOUNCED.clear()
        producer.ANNOUNCED.update(self.announced)

    def shots(self):
        return [t for t in self.told if t[1]]


def test_the_numbers_are_the_games_own():
    """Every number tracer.py sends is read from the game's files; here they are held against the server's copy of them."""
    from ds.world import people, script_state, sim, weapons
    assert weapons.recorded(2530) is not None
    shape = script_state.state_for(sim.ADIC_RECORDS[2530], producer.DS_SYNC_REMOTE)
    assert shape["var_members"] == 5 and shape["var_type"] == 19
    assert tracer.BEAM["beam"][1:4] == (2530, 5, 4) and (tracer.EFFECT, tracer.PARAMS) == (4, 0)
    assert tracer.BEAM_NUMBER not in {own_shot.PARTS[w][4] for w in own_shot.PARTS} | {50, 51} | set(range(41, 47)) | set(range(52, 77))
    assert people.number_of(tracer.TRACER) == 13 and people.number_of(tracer.ARROWS["wooden_bow"]) == 200
    assert (tracer.PARAMETER, tracer.PARAMETER_MEMBERS, tracer.ID, tracer.POSITION) == (314, 12, 0, 4)
    assert all(n > len(sim.ADIC_RECORDS) and n not in (12300, 12302) and not 12400 <= n < 12432 for n in tracer.WORDS.values())
    assert set(tracer.ARROWS) | {"wooden_bow"} <= set(__import__("ds.world.combat", fromlist=["SHOTS"]).SHOTS)


def test_the_switch():
    for said, want in (("", ()), ("0", ()), ("off", ()), ("1", ("beam", "arrow")), ("arrow", ("arrow",)), ("beam", ("beam",)),
                       ("plain", ("plain",)), ("beam,arrow", ("beam", "arrow")), ("nonsense", ())):
        os.environ["ALTA_TRACER"] = said
        try:
            assert tracer.parts() == frozenset(want) and tracer.on() == bool(want), said
        finally:
            del os.environ["ALTA_TRACER"]
    assert not tracer.on()


def test_the_two_places_read_back():
    """The list of two records with a name and a place each, read back member by member."""
    from ds.world.inventory import AssetRef, ListOf
    start, end = (1234.5, -678.25, 90.0), (5000.0, 0.0, -12.5)      # a 0 in a place is "no change", as in every place sent
    values = {tracer.EFFECT: AssetRef(13), tracer.PARAMS: ListOf(tracer.parameter("Beam Start", start),
                                                                tracer.parameter("Beam End", end))}
    params, rotation, scale, attach, effect = _read_back(values)
    assert (rotation, scale, attach, effect) == (None, None, None, 13)
    assert len(params) == 2 and all(len(p) == 12 for p in params)
    for got, word, place in zip(params, ("Beam Start", "Beam End"), (start, end)):
        assert got[0] == tracer.WORDS[word] and got[4] == place and all(v is None for i, v in enumerate(got) if i not in (0, 4))
    assert _read_back({tracer.EFFECT: AssetRef(13)}) == [[], None, None, None, 13], "plain: the effect alone"
    for bad in ((1.0, 2.0), (1.0, 2.0, math.nan)):
        try:
            tracer.ParentTransform(bad)
        except producer.BucketPayloadUnknown:
            continue
        raise AssertionError(bad)


def test_without_the_switch_nothing_of_it():
    with _Heard() as heard:
        def act(server, game, clock):
            play(server, game, clock, seconds=0.5)
            before = sorted(server.world.producer.entities), len(server.world.things)
            play(server, game, clock, [FIRE])
            play(server, game, clock, seconds=1.0)
            assert (sorted(server.world.producer.entities), len(server.world.things)) == before
            assert getattr(server.combat, "tracer", None) is None and getattr(server.combat, "own_shot", None) is None
            assert not heard.told and not set(tracer.WORDS.values()) & set(producer.ANNOUNCED)
        _run(PISTOL, act)
        _run(dict(PISTOL, ALTA_TRACER="0"), act)
        _run(BOW, act)


def test_the_tracer_of_a_gun():
    with _Heard() as heard:
        def act(server, game, clock):
            play(server, game, clock, seconds=0.5)
            assert tracer.BEAM_NUMBER not in server.world.producer.entities, "nothing before the first shot"
            dice = server.combat.rng.getstate()
            play(server, game, clock, [FIRE])
            play(server, game, clock, seconds=1.0)
            assert tracer.BEAM_NUMBER in server.world.producer.entities and not {47, 48} & set(server.world.producer.entities)
            first = [t for t in heard.told if t[0] == 2530]
            assert first[0][1] is None and not first[0][2], "it comes into the world with nothing to say"
            (shot,) = heard.shots()
            assert shot[:2] == (2530, (2, (1,))) and sorted(shot[2]) == [tracer.PARAMS, tracer.EFFECT]
            assert shot[2][tracer.EFFECT].netid == 13 and server.combat.tracer.told == 1
            assert {n: producer.ANNOUNCED.get(n) for n in tracer.WORDS.values()} == {12340: "Beam Start", 12341: "Beam End"}
            start, end = (item.values[tracer.POSITION].value.place for item in shot[2][tracer.PARAMS].items)
            barrel = server.world.producer.entities[tracer.BEAM_NUMBER].position
            assert math.dist(start, barrel) < 1.0 and 60.0 < math.dist(start, server.combat.eye()) < 90.0
            assert 500.0 < math.dist(start, end) <= tracer.FAR + 100.0, "it ends where the shot ends, ahead of the barrel"
            got = _read_back(shot[2])
            assert got[4] == 13 and [p[0] for p in got[0]] == [12340, 12341]
            del heard.told[:]
            play(server, game, clock, [FIRE])
            play(server, game, clock, seconds=0.5)
            assert len(heard.shots()) == 1 and server.combat.tracer.told == 2, "the second one is told at once, by the same thing"
            assert server.combat.rng.getstate() != dice, "the shot itself threw its dice"
        server, _ = _run(dict(PISTOL, ALTA_TRACER="beam"), act)
        assert not server.combat.tracer.arrows


def test_the_tracer_throws_no_dice():
    """Working out where the tracer ends must not change where the bullets of later shots go."""
    def act(server, game, clock):
        play(server, game, clock, seconds=0.5)
        dice = server.combat.rng.getstate()
        tracer.flight(server.combat, __import__("ds.world.combat", fromlist=["SHOTS"]).SHOTS["pistol_single_action"])
        assert server.combat.rng.getstate() == dice
    _run(PISTOL, act)


def test_plain_is_the_effect_alone():
    with _Heard() as heard:
        def act(server, game, clock):
            play(server, game, clock, seconds=0.5)
            play(server, game, clock, [FIRE])
            play(server, game, clock, seconds=1.0)
            (shot,) = heard.shots()
            assert sorted(shot[2]) == [tracer.EFFECT] and not set(tracer.WORDS.values()) & set(producer.ANNOUNCED)
        _run(dict(PISTOL, ALTA_TRACER="plain"), act)


def test_the_bang_and_the_tracer_together():
    with _Heard() as heard:
        def act(server, game, clock):
            play(server, game, clock, seconds=0.5)
            play(server, game, clock, [FIRE])
            play(server, game, clock, seconds=1.0)
            assert {47, 48, tracer.BEAM_NUMBER} <= set(server.world.producer.entities)
            assert sorted(t[0] for t in heard.shots()) == [1174, 2530, 2530]
            assert server.combat.own_shot.told == 1 and server.combat.tracer.told == 1
        _run(dict(PISTOL, ALTA_TRACER="1", ALTA_GUNFIRE_OWN="1"), act)


def test_a_shot_waits_for_its_helpers():
    """The bang is told when a message has carried the helpers, not after a fixed time, and not at all when they never come."""
    class World:
        clock, plans = 0.0, []

        class producer:                              # noqa: N801
            entities, _data_frame, frame_index = {}, {}, 10

        def at(self, when, do):
            self.plans.append(do)

        def step(self):
            self.clock += 0.25
            due, self.plans = self.plans, []
            for do in due:
                do()
    world, done = World(), []
    own_shot.when_there(world, [47], lambda: done.append(world.clock), "a test")
    world.step()
    assert not done and len(world.plans) == 1, "it is not in the world yet"
    world.producer.entities[47] = type("E", (), {"leaving": False})()
    world.producer._data_frame[47] = 11
    world.step()
    assert not done, "the message that carries it is not out yet"
    world.producer.frame_index = 11
    world.step()
    assert done == [0.75] and not world.plans
    world.producer._data_frame.clear()
    own_shot.when_there(world, [47], lambda: done.append("late"), "a test")
    for _ in range(8):
        world.step()
    assert done == [0.75] and not world.plans, "it gives up after a second"


def test_the_arrow_flies_and_stays():
    stays, tracer.STAYS = tracer.STAYS, 2.0
    try:
        with _Heard() as heard:
            def act(server, game, clock):
                play(server, game, clock, seconds=0.5)
                world, before = server.world, set(server.world.things)
                server.combat.fire("wooden_bow")
                (number,) = set(world.things) - before
                thing, eye = world.things[number], server.combat.eye()
                assert thing.key == "stone" and server.combat.tracer.arrows == [number] and number >= 100
                assert math.dist(thing.place, eye) < 120.0, "it starts at the barrel"
                first = thing.place
                play(server, game, clock, seconds=0.1)
                assert math.dist(thing.place, first) > 300.0, "the server moves it along the flight"
                pitch, yaw, roll = thing.entity.rotation
                assert pitch == 0.0 and abs((yaw - tracer.ARROW_TURN - server.combat.yaw + 180.0) % 360.0 - 180.0) < 1.0
                play(server, game, clock, seconds=1.5)
                rest = thing.place
                way = tracer.flight(server.combat, __import__("ds.world.combat", fromlist=["SHOTS"]).SHOTS["wooden_bow"])
                assert way.seconds < 1.5 and way.hit is None, "the ground stops it"
                play(server, game, clock, seconds=0.3)
                assert thing.place == rest and number in world.things, "it sticks where it came down"
                assert thing.entity.rotation[2] > 0.0, "nose down: the roll of the thing is the arrow's pitch, turned round"
                assert tracer.BEAM_NUMBER not in world.producer.entities and not heard.shots(), "an arrow has no tracer"
                play(server, game, clock, seconds=2.5)
                assert number not in world.things and not server.combat.tracer.arrows, "and is taken away after a while"
            _run(dict(BOW, ALTA_TRACER="arrow"), act)
    finally:
        tracer.STAYS = stays


def test_never_more_arrows_than_four():
    def act(server, game, clock):
        play(server, game, clock, seconds=0.5)
        before = set(server.world.things)
        for _ in range(6):
            server.combat.fire("wooden_bow")
            play(server, game, clock, seconds=0.3)
        arrows = server.combat.tracer.arrows
        assert server.combat.tracer.flown == 6 and len(arrows) == tracer.MOST and set(arrows) == set(server.world.things) - before
    _run(dict(BOW, ALTA_TRACER="1"), act)


def test_the_arrow_points_the_way_it_flies():
    """Unreal's rule for a rotator (pitch, yaw, roll): its Y axis is (-cr*sy, cr*cy, -sr) when the pitch is 0. The mesh's long
    side is that axis (READ: it is turned -90 to lie along the flight), so it has to be the flight's direction."""
    way = tracer.Flight((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.6, 0.48, 0.64), 6000.0, 1.0, None)
    for t in (0.0, 0.5, 1.0):
        pitch, yaw = way.turned(t)
        rot_yaw, roll = math.radians(yaw + tracer.ARROW_TURN), math.radians(-pitch)
        nose = (-math.cos(roll) * math.sin(rot_yaw), math.cos(roll) * math.cos(rot_yaw), -math.sin(roll))
        a, b = way.at(t), way.at(t + 0.001) if t < 1.0 else way.at(t)
        if t < 1.0:
            step = math.dist(a, b)
            assert all(abs(n - (q - p) / step) < 0.01 for n, p, q in zip(nose, a, b)), (t, nose)
    assert way.shown(0.0) == way.barrel and way.shown(1.0) == way.at(1.0) and way.at(5.0) == way.at(1.0)


def test_everything_at_once_with_what_flies():
    """All of run_everything.bat with the bang and what flies: no fault in any message."""
    from tests.test_everything import switches
    with _Heard() as heard, Started(**{**switches(), "ALTA_GUNFIRE_OWN": "1", "ALTA_TRACER": "1", "ALTA_GUN_BARREL": "0"}) as g:
        s = g.server
        g.play(seconds=3.0)
        assert s.combat is not None and not g.faults.lines, g.faults.lines
        g.play(FIRE)
        g.play(seconds=0.8)
        assert g.say("/fire 2", 2.0).startswith("Pulled the trigger"), g.faults.lines
        gun = s.body_anim.slots[s.body_anim.slot]
        assert s.combat.own_shot.told == 3, (gun, g.faults.lines)
        assert (s.combat.tracer.flown if gun in tracer.ARROWS else s.combat.tracer.told) == 3, (gun, g.faults.lines)
        g.play(seconds=20.0)
        assert not g.faults.lines, g.faults.lines
        assert heard.told


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
