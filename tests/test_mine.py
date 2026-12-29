"""The ranch's mine as rules (ds/world/mine.py, ALTA_MINE), in the whole server with the settings of run_everything.bat.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_mine.py"""
import math
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import building, challenges, events, foliage, mine, producer, shop_window as W, stations   # noqa: E402
from tests.test_everything import switches                      # noqa: E402
from tests.test_trade_play import F, Started                    # noqa: E402

KEY = "building_mine_entrance_tier3"
QUIET = {"ALTA_SPAWNS": "", "ALTA_WILDLIFE": "0", "ALTA_LOOT": "0", "ALTA_BEACH": "0", "ALTA_STICKS": "0", "ALTA_ZONES": "0",
         "ALTA_TOWNSFOLK": "0", "ALTA_TIMBER": "0", "ALTA_TOWN_CHESTS": "0", "ALTA_MOUNTS": "0", "ALTA_JOIN_FADE": "0"}


class Told(list):
    def __enter__(self):
        self.f = lambda what, facts: self.append((what, dict(facts)))
        events.listen(self.f)
        return self

    def __exit__(self, *_):
        events.forget(self.f)

    def of(self, what):
        return [f for w, f in self if w == what]


def started(**extra):
    building._data = None                                # it is read once for each run of the server
    producer.ANNOUNCED.clear()
    return Started(**{**switches(), **QUIET, "ALTA_MINE": "1", **extra})


def names():
    return [W.row_name(shown.row) for shown in W._now.rows]


def every_row(g):
    """The names on all pages of the open list."""
    seen = []
    for _ in range(6):
        new = [n for n in names() if n not in seen]
        if not new:
            break
        seen += new
        W._now.more()
    return seen


def right_click(g, name):
    window = W._now
    for _ in range(6):
        if name in names():
            break
        window.more()
    g.play(seconds=1.0)                                  # the window takes no click just after its rows changed
    at = names().index(name)
    assert W.feed_click(3, W._parts["rows"][at], W.R_ROW, W.RIGHT_CLICK), name
    g.play(seconds=0.2)


def give(g, costs):
    for key, n in costs:
        g.server.trade.giver.give(key if isinstance(key, str) else key[0], float(n))
        g.play(seconds=1.0)
    g.play(seconds=0.3)


def face(g, number, off=200.0):
    """The player stands before this thing and looks at it."""
    s = g.server
    x, y, z = s.world.things[number].place
    s.world.player.position = (x - off, y, z)
    s.trade.yaw = s.commands.yaw = 0.0
    g.play(seconds=0.2)


def build(g):
    s = g.server
    s._command("/clearinventory")
    g.play(seconds=0.5)
    give(g, building.data() and s.trade.placing.building.cost(KEY, True))
    said = s._command("/build mine entrance")
    assert said.startswith("Mine Entrance is up"), said
    g.play(seconds=1.5)
    (number,) = s.trade.mine.entrances()
    return number


def test_without_the_switch():
    with started(ALTA_MINE="0") as g, Told() as told:
        s = g.server
        assert mine.of(s.trade) is None and "mine" not in vars(s.gather)
        assert building.first_piece(mine.PLAN) is None and mine.CANDLE not in building.data()["placed"]
        assert not set(mine.OWN) & set(producer.ANNOUNCED)
        assert s._command("/build mine entrance").startswith("Not done")
        s.trade.placing.put_up("processing_station_campfire")
        assert told.of("place") == [{"item": "processing_station_campfire"}]
        t2 = s.challenges.challenges["CRI_Journal_Mine_T2"]
        why = {o.trigger: s.challenges.missing(o) for o in t2.objectives if s.challenges.missing(o)}
        assert "mine_level" in why["CRD_MineLevelUnlocked"] and "mine" in why["CRD_Place"], why
    print("without the switch nothing is there: OK")


def test_the_ore_mesh():
    """ALTA_MINE_ORE: the mesh of the game's own ore nodes (READ DCR_ResourceNode_Coal), told by number, its rocks can be mined.
    Without the switch no such number and the loose rock."""
    for on in ("1", "0"):
        with started(ALTA_MINE_ORE=on) as g:
            s = g.server
            number = build(g)
            face(g, number, 600.0)
            g.play(seconds=2.0)
            rocks = s.trade.mine.rocks
            assert rocks and all(n in s.world.things for n in rocks), rocks
            assert (producer.ANNOUNCED.get(mine.ORE_MESH) == producer.ds_asset_id(mine.OWN[mine.ORE_MESH])) == (on == "1")
            for _, rock in rocks.values():
                assert rock.radius > 0
            assert not s.errors and not s.world_errors, g.faults.lines
    print("the ore's own mesh: OK")


def test_the_candle_has_a_number_of_the_games_own():
    """ALTA_MINE_CANDLE: the mesh that DCR_Item_Candle names, by its number in the game's dictionary. The ore has none."""
    for word, mesh in (("0", mine.LANTERN), ("1", 653)):
        with started(ALTA_MINE_CANDLE=word) as g:
            assert building.data()["placed"][mine.CANDLE]["mesh"] == mesh, word
            assert mine.CANDLE_MESH not in producer.ANNOUNCED
            given = g.server.trade.placing.put_up(mine.CANDLE)
            assert given.startswith("Candle is up"), given
    from ds.world import weapons
    assert weapons.asset_number(mine.OWN[mine.CANDLE_MESH].split(".")[0]) == 653
    assert weapons.asset_number(mine.OWN[mine.ORE_MESH].split(".")[0]) is None
    print("the candle's own mesh: OK")


def test_build_dig_and_mine():
    with started() as g, Told() as told:
        s = g.server
        number = build(g)
        part = s.trade.mine
        assert not [f for f in told.of("mine_level") if f["level"] != 1] and len(told.of("mine_level")) == 1
        assert told.of("build")[0]["type"] == "Mine"
        assert sorted(k for k, _ in part.rocks.values()) == ["gold", "iron", "lead", "rock_t2"]
        # F opens the page; without the materials it refuses and takes nothing
        face(g, number)
        g.play(F, seconds=0.15)
        g.play(seconds=0.2)
        assert s.panels.open == "shop" and W._now.page is not None, (s.panels.open, g.faults.lines)
        assert len(names()) >= 10, names()               # there is room for the page beside the mine and its rocks
        rows = every_row(g)
        assert "Level 1 of 10 is open" in rows and "- 15 Gunpowder (you have 0)" in rows and "- Iron Ore: 100% left" in rows, rows
        give(g, mine.cost(2)[:-1])                       # the nails are missing
        before = g.bag()
        W._now.fill()
        right_click(g, "Dig level 2")
        assert g.bag() == before and part.level == 1 and "Nails" in W._now.note, (W._now.note, g.bag())
        # with them it is dug once and paid once, twice up to level 3
        give(g, mine.cost(2)[-1:])
        W._now.fill()
        right_click(g, "Dig level 2")
        assert part.level == 2 and not set(g.bag()) & {k for k, _ in mine.cost(2)}, g.bag()
        give(g, mine.cost(3))
        W._now.fill()
        right_click(g, "Dig level 3")
        assert part.level == 3 and [f["level"] for f in told.of("mine_level")] == [1, 2, 3], told.of("mine_level")
        W._now.hide()
        assert {s.world.things[n].entity.prompt.kind for n in part.rocks} == {"vein"}
        assert s.world.things[number].entity.prompt.kind == "mine"
        # the pickaxe takes ore out of the rock that is hit, and stations.py does not dig with the same swing
        s.trade.giver.give("pickaxe_t2", 1.0)
        rock = next(n for n, (k, _) in part.rocks.items() if k == "iron")
        face(g, rock, 170.0)
        g.play(seconds=1.5)
        dig, thing = part.digging(), part.rocks[rock][1]
        s.combat.pitch, s.combat.yaw = -10.0, 0.0         # a real swing: from the hand's blow to the rock
        some = part.left("iron")
        s.body_anim.on_blow("pickaxe_t2")
        g.play(seconds=1.5)
        assert part.left("iron") < some and not dig.dug, (part.gone, dig.dug, g.faults.lines)
        dig.rest.clear()
        x, y, z = s.world.things[rock].place
        eye = (x - 150.0, y, z + 60.0)
        s.gather._aim = lambda: (eye, foliage.facing(0.0, 0.0))
        full = part.left("iron")
        told.clear()
        had = g.bag().get("iron_ore", 0)
        tool = {"tier": 2, "damage": 1.5, "stats": {}}
        for _ in range(20):
            s.gather._land("pickaxe_t2", tool)
            assert dig.worked_at == s.world.clock
            g.play(seconds=0.6)
        size = 32 * 1.5 ** 2 * 3 * .15                   # READ: box, strength 3, iron 0.15
        assert abs(full - part.left("iron") - 20 * size) < 1e-6
        want = math.floor(20 * size * .07 * 1.15 + 1e-6)
        assert sum(f["count"] for f in told.of("gather")) == want == g.bag().get("iron_ore", 0) - had, (want, g.bag())
        assert all(f["mine"] == "Ranch" and f["source"] == "vein" for f in told.of("gather"))
        # a look into the air and an axe hit nothing
        s.gather._aim = lambda: (eye, foliage.facing(80.0, 0.0))
        assert not part.hit("pickaxe_t2") and not part.hit("axe_t1")
        # until it is used up: it is gone, and back later
        s.gather._aim = lambda: (eye, foliage.facing(0.0, 0.0))
        part.gone["iron"][0] = mine.full(3)["iron"] - 40.0
        for _ in range(2):
            s.gather._land("pickaxe_t2", tool)
            g.play(seconds=0.6)
        assert rock not in part.rocks and rock not in s.world.things and part.left("iron") == 0
        g.play(seconds=2.0)
        assert not [k for k, _ in part.rocks.values() if k == "iron"]
        part.gone["iron"][1] = s.world.clock + 1.0
        g.play(seconds=2.5)
        assert [k for k, _ in part.rocks.values()].count("iron") == 1 and part.left("iron") == mine.full(3)["iron"]
        # F at a rock opens the same page
        face(g, next(n for n, (k, _) in part.rocks.items() if k == "iron"), 200.0)
        g.play(F, seconds=0.15)
        g.play(seconds=0.2)
        assert s.panels.open == "shop" and "Level 3 of 10 is open" in every_row(g), (s.panels.open, g.faults.lines)
        assert not s.world_errors and not s.errors and not g.faults.lines, g.faults.lines
    print("build, open the page, refuse, dig to level 3, mine a rock, restock: OK")


def test_down_and_up_again():
    with started() as g, Told() as told:
        s = g.server
        number, part = build(g), s.trade.mine
        part.level = part.told = 3
        part.gone["gold"] = [100.0, s.world.clock + 500]
        face(g, number)
        s.trade.placing.take(number)
        g.play(seconds=1.5)
        assert not part.rocks and not part.entrances()
        assert s._command("/mine dig").startswith("Not done")
        told.clear()
        build(g)
        assert part.level == 3 and not told.of("mine_level") and part.left("gold") == mine.full(3)["gold"] - 100
        assert not g.faults.lines, g.faults.lines
    print("taken down and put up again: the levels stay, nothing is told twice: OK")


def test_save_restart_and_rejoin():
    """A real saved game: the player leaves and comes again into the kept world, then the server is started anew."""
    from tests.test_world_start import Clock, One
    kept = dict(os.environ)
    env = {**switches(), **QUIET, "ALTA_MINE": "1", "ALTA_SAVE_WORLD": "1"}
    try:
        with Clock() as clock:
            building._data = None
            v = One("mine", clock, **{k: x for k, x in env.items() if k != "ALTA_SAVE"}).join()
            g = SimpleNamespace(server=v.s, play=lambda seconds=0.3: v.play(None, seconds))
            number, part = build(g), v.s.trade.mine
            place = v.world.things[number].place
            part.level = part.told = 4
            part.gone["lead"] = [50.0, v.world.clock + 900]
            v.play(None, 2.0)
            v.leave()
            with Told() as told:
                v.join(None)                             # the kept world
                v.play(None, 2.0)
                now = v.s.trade.mine
                assert (now.level, now.told, now.gone["lead"][0]) == (4, 4, 50.0) and v.s.gather.mine is now
                assert sorted(k for k, _ in now.rocks.values()) == sorted(mine.full(4)), now.rocks
                v.leave()
                building._data = None
                v = One("mine", clock, **{k: x for k, x in env.items() if k != "ALTA_SAVE"}).join(None)      # a restart
                v.play(None, 2.0)
                part = v.s.trade.mine
                assert (part.level, part.told, part.gone["lead"][0]) == (4, 4, 50.0), part.dump()
                (number,) = part.entrances()
                assert math.dist(v.world.things[number].place, place) < 1 and not told.of("mine_level")
                assert len(part.rocks) == len(mine.full(4))
            for bad in (None, {"gone": 3}, {"level": "x"}):
                try:
                    part.load(bad)
                except (ValueError, TypeError):
                    pass
                else:
                    raise AssertionError(bad)
            assert part.level == 4
            v.leave()
    finally:
        os.environ.clear()
        os.environ.update(kept)
    print("left and back in the kept world, and after a restart: OK")


def test_the_prospector():
    """The whole second tier, by the player's own ways where they are ours, the rest told as the server tells it."""
    with started() as g:
        s, c = g.server, g.server.challenges
        t1, t2 = (c.challenges[f"CRI_Journal_Mine_T{n}"] for n in (1, 2))
        assert not [c.missing(o) for o in (*t1.objectives, *t2.objectives) if c.missing(o)]
        assert not [c.missing(o) for o in c.challenges["CRI_Journal_Player_Eureka"].objectives if c.missing(o)]
        number, part = build(g), s.trade.mine
        done = []
        events.listen(done_f := lambda what, facts: done.append(facts), "challenge")
        for item, n in (("stone", 100), ("iron_ore", 500), ("sulfur_ore", 25), ("lead_ore", 250)):
            events.tell("gather", item=item, count=n, tool="pickaxe_t1", source="mine")
        for _ in range(3):
            events.tell("kill", who="bandit_bow", kind="person", weapon="pickaxe_t1", head=False, place=s.world.player.position)
        for level in (2, 3):
            give(g, mine.cost(level))
            part.dig()
        # the candle, from the page's row
        face(g, number, 250.0)
        s._command("/give candle 1")
        g.play(seconds=0.5)
        g.play(F, seconds=0.15)
        g.play(seconds=0.2)
        right_click(g, "Put up a Candle (you have 1)")
        assert not g.bag().get("candle") and mine.CANDLE in s.trade.placing.up.values(), (W._now.note, g.faults.lines)
        waits = {o.text for o in t2.objectives if not c.complete(o)}
        assert waits == {"Mine Silver Ore", "Mine Ore from Enemy Mines"} and t2.key not in c.done, waits
        # silver and ore out of an enemy mine: real digging there
        W._now.hide()
        spot = next(p for p in s.world.outposts.places if p.kind == "AbandonedMine")
        dig = stations.of(s.trade).dig
        s.gather._aim = lambda: (s.combat.eye(), foliage.facing(-60.0, 0.0))            # the pickaxe is aimed at the floor
        # up at the place it is no enemy's mine: that one lies 28 m lower, where the game's lift ends (the owner's note 77)
        s.world.player.position = tuple(spot.at)
        assert dig.aim() is not None and not mine.dig_facts(s.world, *dig.aim())
        point = mine.points()["AbandonedMine"]
        x, y = stations.turned(spot.at, spot.yaw, *point[:2])
        s.world.player.position = (x, y, spot.at[2] + point[2])
        assert dig.why_not(*dig.aim()) == ""
        with Told() as told:
            for _ in range(12):
                dig.hit("pickaxe_t4")
                g.play(seconds=0.6)
            got = told.of("gather")
            assert got and all(f["mine"] == "Enemy" and f["poi_type"] == "Combat_AbandonedMine" for f in got), got[:2]
        dealt = {mine.ground(dig, x + 2000 * i, y + 2000 * j) for i in range(-2, 3) for j in range(-2, 3)}
        assert dealt <= {k for table in mine.ENEMY_TABLES.values() for k in table} and len(dealt) > 1
        events.tell("gather", item="silver_ore", count=500, tool="pickaxe_t2", source="mine", mine="Enemy")
        g.play(seconds=0.5)
        assert t2.key in c.done, [(o.trigger, c.progress(o), o.target) for o in t2.objectives]
        assert [f for f in done if f["name"] == t2.key and f["tier"] == 2], done
        events.forget(done_f)
        assert not g.faults.lines, g.faults.lines
    print("The Prospector, tier 2, completes: OK")


def test_the_numbers_of_the_game():
    for level in range(1, mine.LEVELS):
        assert all(k in stations.SUBSTANCES for k in mine.TABLES[level])
        assert all(k in mine.NAMES for k in mine.full(level))
    assert len(mine.SPOTS) >= len(mine.full(10)) and mine.full(3)["iron"] == 12000 and mine.full(1)["gold"] < 540
    assert [mine.cost(n)[0][0] for n in (2, 4, 5, 7, 8, 10)] == ["gunpowder"] * 4 + ["dynamite"] * 2


if __name__ == "__main__":
    picked = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not picked or any(p in name for p in picked)):
            test()
            print("ok", name, flush=True)
