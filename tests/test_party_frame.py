"""The party frame and the signs of buffs (ds/world/party_frame.py, buffs.py). Offline: what the server writes.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_party_frame.py"""
import os
import sys
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["ALTA_MENUS"] = "0"
os.environ.pop("ALTA_STATIONS", None)                    # campfires burn without fuel

from ds.world import buffs as B, events, party_frame as F, producer as P, spawns  # noqa: E402

BODY = 3


def body():
    hunger = dict(F.shape_of(625), branch_value=1 << 11, var_values={18: 1.0})
    return [(1, 976, dict(F.shape_of(976))), (4, 279, dict(F.shape_of(279), branch_value=1 << 60)), (9, 625, hunger)]


def bits(rows):
    return P.encode_ds_data(rows, 2).num_bits


class World:
    def __init__(self):
        self.clock, self.things, self.plans, self.respawns, self.room_bits = 0.0, {}, [], 0, 100_000
        self.producer = P.WorldStateProducer()
        self.player = NS(position=(0.0, 0.0, 0.0))

    def at(self, when, do):
        self.plans.append((when, do))

    def run(self, seconds):
        end = self.clock + seconds
        while self.clock < end - 1e-9:
            self.clock += 0.1
            self.producer.frame_index += 6
            for e in list(self.producer.entities.values()):          # the game gets all that is there
                if e.leaving:
                    self.producer.entities.pop(e.entity_id)
                    self.producer._shown.discard(e.entity_id)
                    continue
                if e.ds_data(self.producer.frame_index) is not None:
                    self.producer._data_frame[e.entity_id] = self.producer.frame_index
                self.producer._shown.add(e.entity_id)
            due = [p for p in self.plans if p[0] <= self.clock + 1e-9]
            self.plans = [p for p in self.plans if p not in due]
            for _, do in due:
                do()


def server(world=None):
    said = []
    s = NS(begun_play=NS(character_name="Test Rider"), panels=NS(_changed=lambda: said.append(1)), said=said, body_entity_id=3,
           world=world, gameplay=NS(survival=NS(meal="", meal_left=0.0, meal_comfort=0.0, hunger=NS(state=1))),
           health=NS(), trade=None)
    return s


def test_off():
    os.environ.pop(F.SWITCH, None), os.environ.pop(B.SWITCH, None)
    assert F.joined(server()) is None and B.joined(server(World())) is None
    rows = body()
    assert F.with_parts(rows, BODY) is rows and B.with_parts(rows, BODY) is rows
    assert not B.give("bleed") and "off" in B.command("")


def test_frame():
    assert F.fits() == "", F.fits()
    os.environ[F.SWITCH] = "1"
    s = server()
    assert F.joined(s) and s.said, "the body is told again"
    assert P.ANNOUNCED[13600] == "Test Rider"
    rows = F.with_parts(body(), BODY)
    assert [r[0] for r in rows] == sorted(r[0] for r in rows) and {1366, 4050} <= {r[1] for r in rows}
    print("  frame: bits in each telling of the body", bits(rows) - bits(body()))
    P.ANNOUNCED.pop(13600)
    assert len(F.with_parts(body(), BODY)) == 3, "a name the game was not told is never named"
    os.environ.pop(F.SWITCH)


def test_recipes():
    assert B.fits() == "", B.fits()
    for name in B.SIGNS:
        r = B.recipe_of(name)
        assert spawns.guid_row(r) and spawns.interface_count(r.guid_bytes) == 2, name


def test_signs():
    os.environ[B.SWITCH] = "1"
    w = World()
    s = server(w)
    b = B.joined(s)
    empty = B.with_parts(body(), BODY)
    print("  signs: bits with none", bits(empty) - bits(body()))
    w.run(1.0)
    assert not w.producer.entities
    s.gameplay.survival.hunger.state = 2
    w.run(0.6)
    e = next(iter(w.producer.entities.values()))
    assert e.entity_id == 9400 and not b.named(), "a thing first, its name later"
    w.run(1.5)
    assert [x.name for x in b.named()] == ["hungry"] and s.said
    one = B.with_parts(body(), BODY)
    print("  signs: bits for one more", bits(one) - bits(empty), "; a record", P.WorldStateProducer.build_record(e, 100).num_bits + 1,
          "; its data once", b.entity(b.signs["hungry"]).ds_data(5).num_bits)
    s.gameplay.survival.hunger.state = 1
    w.run(0.6)
    assert not b.named(), "named no more"
    w.run(1.5)
    assert len(w.producer.entities) == 1 and b.signs["hungry"].gone, "its thing stays for the next time"
    told = len(s.said)
    w.run(2.0)
    assert len(s.said) == told, "and then it is quiet"
    kept = [r[2] for r in B.with_parts(body(), BODY) if r[1] == B.ONE]
    assert len(kept) == 1 and kept[0]["branch_value"] == B.LINKED and not kept[0]["var_values"], "its copy stays, switched off"
    # a meal: the ring turns to its time
    s.gameplay.survival.meal, s.gameplay.survival.meal_left = "cooked_meal_stew", 1200.0
    w.run(2.0)
    hunger = next(r[2] for r in B.with_parts(body(), BODY) if r[1] == 625)
    assert hunger["branch_value"] == 1 << 11 | 1 << 1 and 18 not in hunger["var_values"] and 9 in hunger["var_values"]
    s.gameplay.survival.meal = ""
    # a campfire 3 m away, 10 s after waking up, a hearty food
    w.things[7] = NS(key="slot_wrench", place=(300.0, 0.0, 0.0))
    s.trade = NS(stations=NS(speed=lambda n: 0.0), placing=NS(up={7: "processing_station_campfire"}))
    s.health.current = 0.0
    w.run(0.6)
    s.health.current = 100.0
    events.tell("eat", item="cooked_food_jerky", count=1)
    w.run(2.5)
    assert {x.name for x in b.named()} == {"food", "fire", "awake"}, [x.name for x in b.named()]
    assert "Cozy Fire" in b.status() and "+30" in b.status(), b.status()
    w.run(10.0)
    assert {x.name for x in b.named()} == {"food", "fire"}
    events.tell("eat", item="cooked_meal_stew", count=1)
    assert "food" not in b.given, "a meal takes the place of the hearty food"
    events.tell("eat", item="no_such_thing", count=1)
    events.tell("eat", item="cooked_food_jerky", count=1)
    w.things.clear()
    s.health.injury = NS(left=lambda: 200.0)
    w.run(2.5)
    assert {x.name for x in b.named()} == {"food", "injury"} and "+8" in b.status(), b.status()
    print("  ", b.status())
    s.world = World()                                    # the next join
    assert not B.joined(s).signs and not b.here()
    os.environ.pop(B.SWITCH)


def test_one_that_fails():
    os.environ[B.SWITCH] = "1"
    w = World()
    b = B.joined(server(w))
    room, real = w.room_bits, B.recipe_of
    assert room == 100_000 - B.EMPTY_ROOM
    B.recipe_of = lambda name: (_ for _ in ()).throw(ValueError("test")) if name == "bleed" else real(name)
    b.give("bleed"), b.give("injury")
    w.run(2.0)
    B.recipe_of = real
    assert [x.name for x in b.named()] == ["injury"], "the others still come"
    assert w.room_bits == room - B.RECORD_ROOM - B.COPY_ROOM
    os.environ.pop(B.SWITCH)


def test_numbers_are_nobody_elses():
    from ds.world import gameplay, give, mail_window
    others = {*gameplay.WORN_IDS, *mail_window.LETTER_IDS, *give.GIVEN_IDS}
    assert not others & set(B.ENTITIES), "worn things had 9400 to 9499"


def test_command():
    os.environ[B.SWITCH] = "bleed"
    w = World()
    b = B.joined(server(w))
    assert "on" in B.command("bleed 5") and "not switched" in B.command("fire") and "There are" in B.command("x")
    assert "seconds" in B.command("bleed much") and "From 0" in B.command("bleed nan")
    w.run(2.0)
    assert [x.name for x in b.named()] == ["bleed"]
    B.command("off")
    w.run(2.0)
    assert not b.named()
    B.give("bleed", 5)
    w.run(2.0)
    assert len(w.producer.entities) == 1 and [x.name for x in b.named()] == ["bleed"], "the same thing again"
    os.environ.pop(B.SWITCH)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
