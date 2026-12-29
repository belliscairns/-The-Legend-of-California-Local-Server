"""The flash and the bang of a bandit's gun (ds/world/gunfire.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_gunfire.py"""
import json
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.unreal.bitio import BitReader, BitWriter  # noqa: E402
from ds.world import bandits as B, gunfire as G, people, producer as P, spawns as S  # noqa: E402
from ds.world.inventory import AssetRef  # noqa: E402
from test_bandits import fight  # noqa: E402
from test_combat import at_ease, only, step  # noqa: E402

ON = {"ALTA_GUNFIRE": "1"}
ONE_EACH = ("bandit_pistol_t2", "bandit_carbine_t3", "bandit_shotgunner", "bandit_bow", "bandit_breech", "bandit_breech_t2",
            "bandit_sapistol")


def bits(w) -> str:
    r = BitReader(w.to_bytes(), w.num_bits)
    return "".join(str(int(r.read_bit())) for _ in range(w.num_bits))


def number(path):
    return people.number_of(path)


def gun_of(data):
    """(variables, actions) of the gun in script data that was written."""
    inst = data.told[2][-1]
    return inst["state"]["var_values"], inst.get("actions")


class Complaints(logging.Handler):
    def __init__(self):
        super().__init__(logging.WARNING)
        self.said = []

    def __enter__(self):
        logging.getLogger().addHandler(self)
        return self.said

    def __exit__(self, *_):
        logging.getLogger().removeHandler(self)

    def emit(self, record):
        self.said.append(record.getMessage())


def test_the_list():
    """The bits, worked out by hand from the reader (148b07e50)."""
    def written(told):
        w = BitWriter()
        G.write_actions(w, told)
        return bits(w)
    one, now, two = "0" + "1000", "111", "0" + "0100"          # small numbers: 1, 0 and 2
    assert written(None) == "0"
    assert written((2, (0, 1))) == "1" + one + now + two + "0" + "1"
    assert written((2, (0,))) == "1" + one + now + one + "0"
    # Unreal's SerializeInt stops when a further bit could not be set: 1 of three is "1", 2 of three is "01".
    assert written((3, (1, 2))) == "1" + one + now + two + "1" + "01"
    assert written((1, (0,))) == "1" + one + now + one           # a script with one action: its place is not written
    print("the list of actions: OK")


def test_off():
    """Without the switch nothing changes: one sending, no new variables."""
    with at_ease():
        world, _, them = fight("bandit_carbine+@1700,0,0,180")
        man = only(world).entity
        assert man.gunfire is None
        first = man.ds_data(5)
        assert first and set(gun_of(first)[0]) == {1} and man.ds_data(6) is None
        step(world, 3.0)
        assert them.shots and man.ds_data(200) is None
    with at_ease(**ON, ALTA_PEOPLE="look"):                       # no gun in his hand
        world, _, _ = fight("bandit_carbine+@1700,0,0,180")
        assert only(world).entity.gunfire is None
    print("off: OK")


def test_every_gun():
    """The variables fit the recorded layouts, and a shot adds the list at the end of the gun's record and nothing else."""
    with at_ease(**ON), Complaints() as said:
        for name in ONE_EACH:
            world, _, _ = fight(f"{name}+@1700,0,0,180")
            man = only(world).entity
            first = man.ds_data(5)
            values, told = gun_of(first)
            kind = people.table()["people"][name]["gun"]
            a = G.GUNS[kind]
            assert told is None and man.ds_data(6) is None
            assert a.flash is None or values[a.flash] == AssetRef(number(G.FLASH)), name
            assert a.sound is None or values[a.sound].netid in (number(G.REVOLVER), number(G.BREECH)), name
            man.gunfire.fire(20, 2, 6, 99.0)
            shot = man.ds_data(20)
            values, told = gun_of(shot)
            assert told == (a.count, a.shot), name
            assert [values[m] for m in (a.rounds, a.most, a.ago) if m is not None] == [
                v for m, v in ((a.rounds, 2.0), (a.most, 6.0), (a.ago, 1.0)) if m is not None], name
            assert man.ds_data(21) is None, name
            # The same data without the shot: the gun is the last script, so its record ends 0 (no list), 0, and 0 ends all.
            man.gunfire.lost()
            quiet = S.encode_ds_payload([{**i, "actions": None} for i in shot.told[2]], 0, 3, 40)
            loud = S.encode_ds_payload(shot.told[2], 0, 3, 40)
            w = BitWriter()
            G.write_actions(w, told)
            assert bits(quiet)[-3:] == "000" and bits(loud) == bits(quiet)[:-3] + bits(w) + "00", name
    assert not said, said
    print("every gun: OK")


def test_places_against_the_scripts():
    """The places and variables in GUNS are those of the game's own compiled scripts."""
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "script_state.json")
    from ds.world import script_state, sim
    names = {"flash": "MuzzleFlashVFX", "rounds": "AmmoCurrent", "most": "AmmoMax"}
    checked = 0
    with at_ease(**ON):
        number("/x")                                              # loads the dictionary
        assert os.path.exists(root)
        for kind, a in G.GUNS.items():
            known = script_state._variables(sim.ADIC_RECORDS[people.GUNS[kind].script], 0).get("names")
            state = script_state.state_for(sim.ADIC_RECORDS[people.GUNS[kind].script], 0)
            for what in ("flash", "sound", "rounds", "most", "ago"):
                member = getattr(a, what)
                if member is None:
                    continue
                size, sort = state["var_kinds"][member]
                assert (sort == script_state.NUMBER_KIND) == (what in ("rounds", "most", "ago")), (kind, what)
                assert what in ("rounds", "most", "ago") or size == 8, (kind, what)
                if known and what in names:
                    assert known[member] == names[what], (kind, what)
                    checked += 1
    assert checked >= 6
    print("the variables are the right ones: OK")


def test_in_a_fight():
    """He fires: the next message says so once, with the rounds that were in the gun."""
    with at_ease(**ON):
        world, _, them = fight("bandit_shotgunner+@900,0,0,180")
        man, told = only(world).entity, []
        man.ds_data(world.producer.frame_index + 1)
        for _ in range(900):
            before = them.shots
            world.producer.frame_index += 1                       # a message went out
            world.health.current = 100.0                          # two barrels at 9 m are enough for anybody
            step(world, 0.02)
            frame = world.producer.frame_index + 1
            data = man.ds_data(frame)
            assert (data is not None) == (them.shots > before)
            if data:
                values, actions = gun_of(data)
                told.append(values[3])
                assert actions == (2, (0, 1)) and values[4] == 2.0 and data.told[1] == 0
        assert len(told) == them.shots >= 4 and told == ([2.0, 1.0] * len(told))[:len(told)], told     # both barrels, reload
    print("in a fight: OK")


def test_lost_and_late():
    with at_ease(**ON):
        world, _, _ = fight("bandit_pistol_t2+@1700,0,0,180")
        man = only(world).entity
        assert gun_of(man.ds_data(5))[1] is None
        man.gunfire.fire(10, 6, 6, 1.0)
        assert gun_of(man.ds_data(10))[1] and man.ds_data(11) is None
        man.ds_lost()                                             # no room in that message, or it was lost soon after
        assert gun_of(man.ds_data(12))[1] and man.ds_data(13) is None
        man.ds_lost()
        late = man.ds_data(10 + G.STILL_NEW + 1)
        assert late and gun_of(late)[1] is None and gun_of(late)[0][3] == 6.0       # everything again, without an old bang
        assert man.ds_data(60) is None
        # A shot nobody could tell in time is forgotten.
        man.gunfire.fire(70, 5, 6, 1.0)
        assert man.ds_data(70 + G.STILL_NEW + 1) is None
        # He fires before he was ever told about: his first message has it.
        world, _, _ = fight("bandit_pistol_t2+@1700,0,0,180")
        man = only(world).entity
        man.gunfire.fire(5, 6, 6, 1.0)
        assert gun_of(man.ds_data(6))[1] and man.ds_data(7) is None
    print("lost and late: OK")


def test_messages():
    """Four who fire at once, in messages with little room: each shot goes out in time, and nothing is left out."""
    with at_ease(**ON):
        world, _, _ = fight(*(f"{n}+@{900 + 200 * i},{300 * i},0,180" for i, n in enumerate(ONE_EACH[:4])))
        producer = world.producer
        men = [t.entity for t in world.things.values()]
        room = 14000                                              # two of the four at a time; the real one is 12 packets

        def message(frame):
            producer.sent, producer.failures = P.Sent(frame), []
            chosen, _ = producer._fit(list(producer.entities.values()), frame, room)
            assert len(chosen) == len(producer.entities) or frame < 40, frame
            assert not producer.failures, producer.failures
            return [e for e in producer.sent.data if e in men]
        for frame in range(1, 40):
            message(frame)
        for man in men:
            man.gunfire.fire(50, 2, 6, 1.0)
        gone = {}
        for frame in range(50, 50 + G.STILL_NEW):
            for man in message(frame):
                assert man.entity_id not in gone
                gone[man.entity_id] = frame
        assert len(gone) == 4 and len(set(gone.values())) > 1, gone
    print("messages with little room: OK")


def test_all_bandits():
    with at_ease(**ON), Complaints() as said:
        for name in B.table():
            one, = S.parse_spawns(f"{name}+@1700,0,0,180", S.COAST_SPAWN)
            man = S.build_entity(one, 200, 1)
            man.gunfire.fire(9, 1, 1, 0.5)
            data = man.ds_data(9)
            assert gun_of(data)[1] and data.num_bits < 5500, (name, data.num_bits)
    assert not said, said
    print("all bandits: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
    print("all gunfire tests passed")
