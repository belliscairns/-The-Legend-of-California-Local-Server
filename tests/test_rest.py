"""Comfort, beds, sleeping and Well Rested (ALTA_REST) in the whole server: the switches of run_everything.bat, taps of 0.13 s and
clicks as the game's own messages. Nothing here opens a port or writes the owner's save. `python tests/test_rest.py [name]`."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import buffs, building, equipment, gathering, loot, rest as R  # noqa: E402
from ds.world.trade import Refused  # noqa: E402
from tests.test_shop_pages_play import Game  # noqa: E402


class Home(Game):
    def __init__(self, **more):
        super().__init__(**{"ALTA_REST": "1", **more})

    def put(self, key, dx, dy):
        """One of these at (dx, dy) from the home's middle. -> its number"""
        s, placing = self.server, self.server.trade.placing
        x, y, z = getattr(self, "home", None) or s.world.player.position
        self.home = (x, y, z)
        before = set(placing.up)
        placing.land, placing.spot = None, lambda *a, **k: (x + dx, y + dy, z)
        try:
            placing.put_up(key)
        except Refused:                                  # its picture has no number and needs ALTA_PLACE_OWN: another one stands for it
            placing.put_up("furniture_piano")
        number, = set(placing.up) - before
        placing.up[number] = key
        self.play(seconds=0.6)
        return number

    def ranch(self):
        """The land of a ranch, as if the sign of the company stood in the middle."""
        s, x = self.server, self.home
        claim = building.Claim("ranch", x, 0.0, None)
        s.trade.placing.building.claims = lambda: [claim]
        s.trade.placing.building.building_at = lambda *a, **k: ["House"]

    def go(self, number):
        s = self.server
        x, y, z = s.world.things[number].place
        s.world.player.position = (x - 150, y, z)
        s.trade.yaw = s.commands.yaw = 0.0
        self.play(seconds=0.1)
        s.world.player.position = (x - 150, y, z)

    health = property(lambda self: self.server.world.health)


def shut(g) -> bool:
    """No window of the shop is open."""
    return (g.window is None or not g.window.open) and g.server.panels.open != "shop"


def away(g):
    """Onto open land, away from the shopkeeper."""
    s = g.server
    x, y, z = s.world.things[g.keeper].place
    s.world.player.position = g.home = (x - 6000.0, y, z)


def test_numbers():
    assert [R.health_of(c) for c in (0, 1, 99.9, 100, 199, 200)] == [0, 5, 5, 10, 10, 20]
    assert [R.luck_of(c) for c in (0, 25, 75, 110, 200, 160)] == [0, 6, 16, 26, 60, 45]
    for bed in R.BEDS:
        assert bed in building.data()["beds"]
    from ds.world.trade import data
    for key in (*R.FURNITURE, *R.HELPERS, *R.BEDS):
        assert key in data()["placed"] or key in building.data()["placed"], key
    # each kind of the sign is known to the game's saved tables, or the switch could not send it
    from ds.world import spawns
    kept, order = dict(buffs.SIGNS), buffs.ORDER
    R._signs()
    assert buffs.ORDER[:len(order)] == order
    try:
        for bed in R.BEDS:
            recipe = buffs.recipe_of("rest_" + bed)
            assert spawns.guid_row(recipe) is not None and spawns.interface_count(recipe.guid_bytes), bed
    finally:
        buffs.SIGNS.clear(), buffs.SIGNS.update(kept)
        buffs.ORDER = order


def test_key_to_sleep_on_open_land():
    with Home() as g:
        away(g)
        bed = g.put("furniture_bedroll", 200, 0)
        me = R.now()
        assert me.mine(bed) and len(building.beds_of(g.server.world)) == 1
        assert me.comfort() == 0 and g.health.maximum == 100
        g.health.current = 40.0
        told, say = [], g.server.trade.say               # the chat forgets a line when it is sent
        g.server.trade.say = lambda text: (told.append(text), say(text))[1]
        g.go(bed), g.tap()
        assert shut(g), "F at a bed opens no window (the owner's note 70 of 28 December 2026)"
        assert me.going and me.left == 0 and g.health.current < 60, "F at one's own bed: the two seconds begin"
        assert told == ["You lie down. Stay by the bed for two seconds. It gives 15 min well rested."], told
        g.play(seconds=2.2)
        assert 895 < me.left <= 900 and me.comfort() == 5, (me.left, me.comfort())
        assert g.health.maximum == 105 == g.health.current, (g.health.current, g.health.maximum)
        assert told[1:] == ["You are well rested for 15 min. Your comfort: 5 of 200, it gives health +5, luck 2%."] and shut(g), told
        assert "Comfort 5 of 200: Well Rested +5." in g.say("/comfort") and "Comfort +5" in g.say("/buff")
        # time runs out: the maximum goes back and cuts the health off
        me.left = 0.3
        g.play(seconds=1.2)
        assert me.left == 0 and g.health.maximum == 100 == g.health.current
        g.fine()


def test_refusals():
    with Home() as g:
        away(g)
        bed = g.put("furniture_bedroll", 200, 0)
        me = R.now()
        g.go(bed)
        me.sleep(bed)
        g.server.world.player.position = (g.home[0] - 3000, *g.home[1:])
        g.play(seconds=2.3)
        assert me.left == 0, "who walks off does not sleep"
        assert "go to the bed first" in g.say("/comfort sleep")
        g.go(bed)
        me.sleep(bed)
        g.health.current -= 20
        g.play(seconds=2.3)
        assert me.left == 0 and g.health.current < 100, "nor who is hurt"
        me.sleep(bed)
        g.server.trade.placing.take(bed)
        g.play(seconds=2.3)
        assert me.left == 0 and not building.beds_of(g.server.world), "nor in a bed that is gone; it is no place to wake up"
        assert "you have no bed" in g.say("/comfort sleep")
        g.fine()


def test_ranch_bed_is_claimed_first():
    with Home() as g:
        away(g)
        bed = g.put("furniture_bed_double", 200, 0)
        g.ranch()
        me = R.now()
        assert not me.mine(bed) and not building.beds_of(g.server.world), "nobody's bed is no place to wake up"
        assert "claim this bed first" in g.say("/comfort sleep")
        g.go(bed), g.tap()
        assert shut(g), "F claims it: no window, and nothing to click"
        assert me.mine(bed) and len(building.beds_of(g.server.world)) == 1 and me.dump_beds()
        stand = g.put("furniture_nightstand", 200, 100)
        assert me.length(bed) == 3600 + 600
        g.server.trade.placing.take(stand)
        assert me.length(bed) == 3600
        me.rested("furniture_bed_double", 3600)
        assert "no bed to wake up in" in g.server.trade.placing.take(bed)
        assert not me.claimed and me.left > 0, "the claim goes with the bed, the rest stays"
        g.fine()


def test_home_comfort_and_its_limits():
    with Home() as g:
        away(g)
        for n, key in enumerate(("furniture_couch", "furniture_couch", "furniture_piano", "furniture_rug_bear", "furniture_bench",
                                 "furniture_wardrobe", "furniture_mounted_trophy_02", "furniture_rocking_chair")):
            g.put(key, 300 * n, 0)
        me = R.now()
        assert me.comfort() == 0, "without a claim nothing counts"
        g.ranch()
        assert me.comfort() == 12 + 10 + 8 + 8 + 4, me.homes()        # the best five kinds, one couch
        g.put("furniture_coffee_table_small", 0, 120), g.put("furniture_coffee_table_small", 0, -120)
        assert me.comfort() == 45, "one table of a kind helps the couch"
        kept, g.server.tiers = getattr(g.server, "tiers", None), type("T", (), {"tier": 3})()
        assert me.comfort() == 12 + 11 + 10 + 8 + 4 + 4 + 2
        g.server.tiers = kept
        g.server.world.player.position = (g.home[0] - 90000, *g.home[1:])
        assert me.comfort() == 45, "wherever the player is"
        g.play(seconds=1.0)
        assert g.health.maximum == 105
        g.server.trade.placing.building.building_at = lambda *a, **k: []
        assert me.comfort() == 0, "outside a house it gives none"
        # injury, the upper limit, and the two steps of the health
        me.sources = lambda: [("much", 250.0)]
        assert me.comfort() == 200 and me.stats() == {R.LUCKY: 60, R.GOLD: 60}
        g.play(seconds=1.0)
        assert g.health.maximum == 120
        g.health.injury.until = 1e12
        assert me.comfort() == 160
        g.play(seconds=1.0)
        assert g.health.maximum == 110
        g.fine()


def test_worn_health_and_comfort_agree():
    with Home() as g:
        me, worn = R.now(), equipment.now()
        real = worn.stats
        worn.stats = lambda: {**real(), "Health_ModHealthMax_Absolute": 25.0}
        me.rested("furniture_bedroll", 900)
        assert g.health.maximum == 130
        for fit in worn.listeners:
            fit()
        assert g.health.maximum == 130, "the coat's own reckoning gives the same"


def test_luck_doubles_and_costs_no_dice_without():
    table = next(k for k, t in loot.data()["tables"].items()
                 if any("LuckyGathering" in e.get("crit", ()) and "item" in e and e["chance"] >= 100 for e in t.get("all", ())))
    R._now, kept = None, R._now
    try:
        def total(stats, n=400):
            dice = random.Random(5)
            return sum(sum(gathering.roll(table, dice, 1, stats).values()) for _ in range(n)), dice.random()
        plain = total({})
        assert total({"LuckyGathering": 60}) == plain, "without the switch: the same things and the same dice"
        assert R.with_comfort(None) is None
        same = {}
        assert R.with_comfort(same) is same

        class Me:
            here = staticmethod(lambda: True)
            stats = staticmethod(lambda: {"LuckyGathering": 60.0})
        R._now = Me()
        assert total({}) == plain, "no comfort: no dice"
        lucky = total(R.with_comfort(None))[0]
        assert 1.3 < lucky / plain[0] < 1.9, (lucky, plain)
        gold = next(k for k, t in loot.data()["tables"].items() if any("GoldScavenging" in e.get("crit", ()) for e in (*t.get("all", ()), *t.get("one", ()))))
        a, b = (sum(sum(loot.roll(gold, random.Random(n), 4, s).values()) for n in range(400)) for s in ({}, {"GoldScavenging": 100}))
        assert b > a, (gold, a, b)
    finally:
        R._now = kept


def test_off_changes_nothing():
    with Home(ALTA_REST="0") as g:
        away(g)
        bed = g.put("furniture_bedroll", 200, 0)
        assert R.now() is None and "/comfort" not in g.server.trade.placing.use(bed)
        assert len(building.beds_of(g.server.world)) == 1 and not hasattr(g.server.trade.placing, "_rest_hooked")
        assert "ALTA_REST=1" in g.say("/comfort")
        g.fine()


def test_sign_is_sent_only_with_its_switch():
    kept, order = dict(buffs.SIGNS), buffs.ORDER
    try:
        with Home() as g:
            R.now().rested("furniture_bedroll", 900)
            g.play(seconds=2.0)
            assert not [n for n in buffs._now.signs if n.startswith("rest_")]
        with Home(ALTA_REST_SIGN="1") as g:
            R.now().rested("furniture_bedroll", 900)
            g.play(seconds=3.0)
            assert buffs._now.signs["rest_furniture_bedroll"].named, "the thing is in the world and the body names it"
            R.now().rested("furniture_bed_double", 3600)
            g.play(seconds=3.0)
            signs = buffs._now.signs
            assert signs["rest_furniture_bedroll"].gone and signs["rest_furniture_bed_double"].named, "a new one replaces the old"
            g.fine()
    finally:
        buffs.SIGNS.clear(), buffs.SIGNS.update(kept)
        buffs.ORDER = order


def test_save_restart_and_kept_world():
    from tests.test_world_save import ALL, given, new_process, say
    from tests.test_world_start import Clock, One
    for name, more, restart in (("rest_kept", {}, False), ("rest_new", {}, True)):
        with Clock() as clock:
            new_process()
            settings = {**ALL, "ALTA_REST": "1", "ALTA_SURVIVAL": "1", **more}
            v = One(name, clock, **settings).join()
            given(v, "building_tent", "furniture_bedroll")
            assert "your claim" in say(v, "/place tent", 1.0)
            x, y, z = v.world.player.position
            v.play((x - 300, y + 600, z), 1.0)
            assert "is up" in say(v, "/place bedroll", 1.0)
            me = R.now()
            assert len(me.beds()) == 1, "on the tent's land it is the player's at once"
            me.claimed.add("furniture_bed_double@1,2")
            assert "lie down" in say(v, "/comfort sleep", 2.6), "slept"
            assert 890 < me.left <= 900 and v.world.health.maximum == 105
            me.body.give("food", 600.0)
            v.play(None, 5.0)
            left, food = me.left, me.dump()["hearty"]
            v.leave()
            parts = v.file
            assert abs(parts["progression"]["parts"]["rest"]["left"] - left) < 3
            assert parts["world"]["parts"]["beds_claimed"] == ["furniture_bed_double@1,2"]
            clock.now += 300.0                           # five minutes with nobody in: the rest stands still
            if restart:
                new_process()
                R._now = None
                v = One(name, clock, **settings)
            v.join()
            now = R.now()
            assert now is not me and now.kind == "furniture_bedroll" and left - 6 < now.left <= left, (left, now.left)
            assert food - 6 < now.dump()["hearty"] <= food and now.comfort() == 15
            assert v.world.health.maximum == 105 and len(building.beds_of(v.world)) == 1, (v.world.health.maximum, now.beds())
            assert now.claimed == {"furniture_bed_double@1,2"}
            if not restart:                              # the hooks sit on the kept `placing` once
                bed = next(n for n, k in v.s.trade.placing.up.items() if k == "furniture_bedroll")
                v.s.trade.placing.take(bed)
                assert not now.beds()
            v.leave()
            new_process()


if __name__ == "__main__":
    for test in [f for n, f in list(globals().items()) if n.startswith("test_") and (len(sys.argv) < 2 or sys.argv[1] in n)]:
        test()
        print(f"{test.__name__}: OK", flush=True)
