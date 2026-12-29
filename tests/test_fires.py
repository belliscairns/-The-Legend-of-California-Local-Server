"""Fires and lamps (ds/world/fires.py) in the whole server: light, flame, sound, F at a lamp, the warmth that sitting stores.
Offline, no port, no save of the owner's. `python tests/test_fires.py [part of a name]`"""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import buffs, emotes, fires as F, loot, producer as P, scenery_life  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_rest import Home, away  # noqa: E402

LAMP = "decoration_lighting_lantern_a"
FIRE = "processing_station_campfire"


class Camp(Home):
    def __init__(self, **more):
        super().__init__(**{"ALTA_BUFFS": "1", "ALTA_EMOTES": "play", **more})

    def __enter__(self):
        super().__enter__()
        away(self)
        return self

    def helpers(self):
        prod = self.server.world.producer
        return {n: prod.entities[n] for n in F.NUMBERS if n in prod.entities and not prod.entities[n].leaving}

    def fuel(self, number):
        """Whatever the stations want: this one burns."""
        st = self.server.trade.stations
        if st is not None and st.fire(number) is not None:
            st.speed = lambda n, real=st.speed: 1.0 if n == number else real(n)


def told(entity):
    data = entity.ds_data(entity.appear_frame + 1)
    entity.ds_lost(True)
    return data.told[2]


def test_a_lamp_lights_and_f_puts_it_out():
    with Camp(ALTA_FIRES="lamp", ALTA_FIRE_LIGHT="light") as g:
        n = g.put(LAMP, 300, 0)
        g.play(seconds=1.5)
        (e,) = g.helpers().values()
        rows = told(e)
        assert [r[1] for r in rows] == [2530, 132, 113] and rows[0][2]["branch_value"] == 0, rows
        assert rows[2][2]["parent"] == 2 and rows[2][2]["branch_value"] == 1 and rows[1][2]["branch_value"] == F.LIGHT_ON
        lamp = rows[2][2]["var_values"][0]
        assert lamp.values[3] == 125.0 and lamp.values[5] == 1250.0 and lamp.values[11] == 4500.0
        assert e.position == g.server.world.things[n].place
        placing, me = g.server.trade.placing, F._now
        assert placing.greeting(n).endswith("F puts it out")
        assert placing.use(n) == "The lamp is out."
        g.play(seconds=1.0)
        assert not g.helpers() and placing.greeting(n).endswith("F lights it")
        saved = me.dump_out()
        assert len(saved) == 1
        # the next join finds it out, and F lights it again
        again = F.joined(g.server)
        again.load_out(saved)
        g.play(seconds=1.0)
        assert not g.helpers()
        assert placing.use(n) == "The lamp is lit."
        g.play(seconds=1.0)
        assert len(g.helpers()) == 1
        placing.use(n)
        placing.take(n)
        g.play(seconds=1.0)
        assert not again.out and not g.helpers()
        assert not g.faults.lines, g.faults.lines


def test_the_real_key_reaches_the_lamp():
    with Camp(ALTA_FIRES="lamp") as g:
        n = g.put(LAMP, 300, 0)
        g.stand_at(n)
        g.tap()
        assert F._now.out == {F._now.spot(n)}
        g.tap()
        assert not F._now.out


def test_a_campfire_has_flame_light_and_sound_while_it_burns():
    with Camp(ALTA_STATIONS="1", ALTA_FIRE_LIGHT="light,flame", ALTA_PLACED_SOUNDS="fire") as g:
        n = g.put(FIRE, 300, 0)
        st, speed = g.server.trade.stations, [0.0]
        st.speed = lambda number: speed[0]
        g.play(seconds=1.0)
        assert not g.helpers(), "without fuel it is dark"
        speed[0] = 1.0
        g.play(seconds=1.5)
        (e,) = g.helpers().values()
        rows = told(e)
        assert rows[0][2]["branch_value"] == F.FLAME_ON and rows[0][2]["var_values"][4].netid == 3671
        assert rows[1][2]["branch_value"] == F.LIGHT_ON | F.SOUND_ON
        assert rows[1][2]["var_values"][2].netid in (23800, 23801) and rows[1][2]["var_values"][2].netid in P.ANNOUNCED
        assert rows[2][2]["var_values"][0].values[3] in (10000.0, 20000.0)
        speed[0] = 0.0
        g.play(seconds=1.0)
        assert not g.helpers() and not {23800, 23801} & set(P.ANNOUNCED), "a number nobody uses takes no room"
        assert not g.faults.lines, g.faults.lines


def test_one_that_stands_takes_no_room_after_it_is_confirmed():
    with Camp(ALTA_FIRE_LIGHT="light") as g:
        g.put(LAMP, 300, 0)
        g.play(seconds=1.5)
        prod = g.server.world.producer
        (number,) = g.helpers()
        prod.arrived(prod.sent)
        for _ in range(3):
            if number in prod._known:
                break
            g.play(seconds=0.1)
            prod.arrived(prod.sent)
        g.play(seconds=0.2)
        assert number not in prod.sent.entities


def test_only_the_nearest_and_the_room_is_given_back():
    with Camp(ALTA_FIRE_LIGHT="light") as g:
        world, me = g.server.world, F._now
        for k in range(15):
            g.put(LAMP, 300 + 150 * k, 0)
        g.play(seconds=6.0)
        up = set(me.pieces.up)
        room = world.room_bits + len(up) * world.THING_BITS
        assert 0 < len(up) <= F.MOST
        far = max(me.placing.up, key=lambda n: world.things[n].place[0])
        assert far not in up
        world.player.position = (g.home[0] + 40000.0, *g.home[1:])
        me.show()
        assert not me.pieces.up and world.room_bits == room


def test_sitting_stores_the_warmth():
    with Camp(ALTA_FIRES="sit") as g:
        n = g.put(FIRE, 300, 0)
        g.fuel(n)
        me, world = F._now, g.server.world
        if emotes._live() is None or buffs._now is None:
            raise AssertionError("the test needs both")
        me.look = lambda: None                           # the test makes its own steps
        g.play(seconds=1.0)
        assert buffs._now.by_fire()
        me.warm(1.0)
        assert me.stored == 0.0, "standing there stores nothing"
        emotes._live().playing = "SitDown"
        me.warm(0.5)
        assert me.stored == 61.0
        for _ in range(10):
            me.warm(1.0)
        assert me.stored == 161.0
        for _ in range(200):
            me.warm(1.0)
        assert me.stored == 1200.0 and me.dump_warm() == 1200.0
        emotes._live().playing = None
        world.player.position = (g.home[0] + 5000.0, *g.home[1:])
        me.warm(1.0)
        assert buffs._now.wanted()["fire"] == world.clock + 1200.0
        g.play(seconds=2.0)
        world.player.position = (g.home[0] + 5000.0, *g.home[1:])
        left = me.dump_warm()
        assert 1190.0 < left < 1199.0
        world.player.position = g.home
        me.warm(0.5)
        assert abs(me.stored - left) < 0.6 and "fire" not in buffs._now.given
        me.stored = 0.0
        me.load_warm(left)
        assert me.stored == left


def test_being_hurt_ends_the_sitting():
    with Camp(ALTA_FIRES="sit") as g:
        n = g.put(FIRE, 300, 0)
        g.fuel(n)
        me = F._now
        me.look = lambda: None
        g.play(seconds=0.6)
        me.warm(0.5)
        emotes._live().playing = "SitDown"
        me.warm(0.5)
        g.server.world.hurt(5.0, "a test", "bite")
        me.warm(0.5)
        assert emotes._live().playing is None and me.stored == 61.0


def test_a_camps_fire_place_warms_and_burns():
    with Camp(ALTA_SCENERY_LIFE="1", ALTA_FIRE_LIGHT="flame") as g:
        world, me = g.server.world, F._now
        x, y, z = world.player.position
        thing = world.add_thing(loot._spawn(loot.BAG_CARRIER, loot.placed(F.CAMP_FIRE_MESH), (x + 200, y, z), 0.0))
        assert F.mesh_of(thing) == F.CAMP_FIRE_MESH
        world.life = SimpleNamespace(managers=[SimpleNamespace(camp=SimpleNamespace(scenery=[thing.number]))], step=lambda: None,
                                     interest=SimpleNamespace(numbers={}))
        me.step(1.0)
        assert "fire" in buffs._now.given and len(me.pieces.up) == 1
        world.life.managers[0].camp = None               # the camp goes
        me.step(1.0)
        assert "fire" not in buffs._now.given and not me.pieces.up
        world.life = None


def test_a_camps_fire_and_the_sitting_by_it():
    """ALTA_SCENERY_LIFE beside ALTA_SIT (both of the usual start): sitting.py took the camp's sign away three times a second."""
    with Camp(ALTA_SCENERY_LIFE="1", ALTA_SIT="1", ALTA_FIRES="lamp,sit") as g:
        s, me = g.server, F._now
        x, y, _ = s.world.player.position
        camp = SimpleNamespace(fires={"a camp": (x + 200, y)})
        s.combat.bandits.camp_life, was = camp, getattr(s.combat.bandits, "camp_life", None)
        g.play(seconds=2.5)
        seen = []
        for _ in range(10):
            g.play(seconds=0.2)
            seen.append(buffs._now.given.get("fire", "none"))
        assert seen == [None] * 10, seen                 # there, without a time, all the while
        s.sitter.sit()
        g.play(seconds=1.6)
        assert s.sitter.since is not None and s.sitter.left >= 61.0
        assert buffs._now.given.get("fire", "none") is None
        s.sitter.stand("a test")
        camp.fires.clear()                               # away from it: the banked time runs down
        g.play(seconds=2.5)
        assert buffs._now.given["fire"] and 50.0 < s.sitter.left < 90.0, (buffs._now.given, s.sitter.left)
        s.sitter.left = 0.5
        g.play(seconds=2.0)
        assert "fire" not in buffs._now.given and me.life.warm is False
        s.combat.bandits.camp_life = was


def test_off_is_nothing():
    with Camp() as g:
        assert F._now is None and not scenery_life.wanted()
        n = g.put(LAMP, 300, 0)
        g.play(seconds=1.5)
        assert not g.helpers() and "F puts it out" not in g.server.trade.placing.greeting(n)
        assert "nothing to do" in g.server.trade.placing.use(n)
        assert not {23800, 23801} & set(P.ANNOUNCED)


if __name__ == "__main__":
    run(globals())
