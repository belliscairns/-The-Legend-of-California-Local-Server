"""/test npcs (ds/world/lineup.py). Needs data/ (the people), like the other tests of the things of the game.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_lineup.py [part of a name]"""
import json
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import bandits as B, bandit_fight as F, events, lineup as L, people  # noqa: E402
from test_commands import at_work, game, step  # noqa: E402


def row(ds):
    return [ds.world.things[n] for n in ds.world.test_things if n in ds.world.things]


def test_everybody_is_in_a_list():
    keys = [k for rows in (L.NPCS, L.UNSENT) for k, _ in rows]
    assert len(keys) == len(set(keys)) and set(keys) == set(people.table()["people"]) - {"target_dummy"}
    print("every person of the game stands in the row or is named as left out: OK")


def test_the_row():
    with at_work():
        ds, c = game()
        c.look(0.0, 90.0)
        said = c.answer("/test npcs")
        men = row(ds)
        assert [people.name_of(t.key) for t in men] == [k for k, _ in L.NPCS], said
        assert said.startswith(f"{len(L.NPCS)} people stand ") and "1 Outlander, bow" in said and "Sangre Elite, sniper" in said, said
        assert max(map(len, said.split("\n"))) <= 300
        assert all(math.dist(a.place[:2], b.place[:2]) >= 180 for a in men for b in men if a is not b)
        assert all(t.entity.ds_data for t in men), "each has its body"
        c.answer("/test npcs")
        assert len(row(ds)) == len(ds.world.things) == len(L.NPCS), "said again: a new row, not a second one"
        assert c.answer("/test off") == f"The {len(L.NPCS)} test things are gone" and not ds.world.things
        for wrong in ("/test nobody", "/test npcs 9", "/test npcs 0", "/test npcs x"):
            assert c.answer(wrong).startswith("Not done"), wrong
    print("/test npcs puts everybody in a row, says who is who, and /test off clears it: OK")


def test_they_only_stand_there():
    for kind in (B.Bandits, F.Fighters):
        with at_work():
            os.environ["ALTA_BANDITS_WALK"] = "1"
            try:
                ds, c = game()
                world, fight = ds.world, ds.combat
                fight.bandits = them = kind(fight, True, random.Random(3))
                world.reports, them.peace_until = 1, 0.0
                c.answer("/test npcs")
                c.answer("/spawn bandit_pistol_t2")
                real = next(t for t in world.things.values() if not L.still(t))
                before = {t.number: (t.place, t.entity.rotation) for t in row(ds)}
                them.peace_until = 0.0
                for t in row(ds):
                    fight.strike(t.number, 1.0)
                    them.heard(t.place)
                health = world.health.current
                world.health.maximum = world.health.current = 1e9
                step(world, 20)
                assert set(them.minds) == {real.number} and them.minds[real.number].alert and them.shots, "the others go on as ever"
                assert before == {t.number: (t.place, t.entity.rotation) for t in row(ds)}, "nobody moved or turned"
                assert health and all(t.health is not None for t in row(ds) if t.kind == "npc" and people.kind_of(t.key) == "npc"), "they can be hit"
            finally:
                del os.environ["ALTA_BANDITS_WALK"]
    print("they do not walk, turn or shoot, not even when hit; a bandit beside them still does: OK")


def test_nothing_counts():
    with at_work():
        ds, c = game()
        told = []
        events.listen(lambda what, facts: told.append(what), "kill")
        c.answer("/test npcs")
        men = [t for t in row(ds) if people.kind_of(t.key) == "npc"]
        for t in men:
            assert ds.combat.strike(t.number, 1e6)
        step(ds.world, 120)
        assert not told and ds.combat.kills == 0 and not ds.loot.boxes, "no kill, no sack"
        assert all(t.number not in ds.world.things for t in men), "the dead are taken away"
        c.answer("/spawn bandit_pistol_t2")
        ds.combat.strike(next(n for n, t in ds.world.things.items() if not L.still(t)), 1e6)
        assert told == ["kill"] and ds.combat.kills == 1
    print("their death counts for no job or challenge and leaves nothing: OK")


def test_pages():
    with at_work():
        ds, c = game()
        ds.world.room_bits = ds.world.used_bits() + L.SPARE + 6 * L.ONE
        said, seen = c.answer("/test npcs"), []
        assert "page 1 of 3" in said and "/test npcs 2 shows the next" in said, said
        for page in "123":
            c.answer("/test npcs " + page)
            seen += [people.name_of(t.key) for t in row(ds)]
        assert seen == [k for k, _ in L.NPCS]
        ds.world.room_bits = 0
        assert "no room" in c.answer("/test npcs")
    print("too many for the messages: they come in rows, nobody is left out: OK")


def test_who():
    with at_work():
        ds, c = game()
        c.answer("/test npcs")
        for t in row(ds):
            x, y = (a - b for a, b in zip(t.place[:2], ds.world.player.position))
            c.look(0.0, math.degrees(math.atan2(y, x)))
            assert people.name_of(t.key) in c.answer("/test who"), t.key
    print("/test who names the one that is looked at: OK")


def test_with_the_start_files():
    """The whole server, all features on: the row has room, no fault, and nothing of it is in the save."""
    from tests.test_rejoin import Clock
    from tests.test_trial_area import ALL, started
    for files in (("switches/base_switches.bat",), ALL):
        with Clock() as clock:
            v = started(clock, folder="data", files=files)
            clean = v.world.used_bits()
            said = v.say("/test npcs")
            print("  ", files[-1], "room", v.world.thing_room, "used before", clean, "after", v.world.used_bits(), said.split("\n")[0])
            v.play(None, 6.0)
            assert said.startswith("16 people stand"), said
            men = [n for n, t in v.world.things.items() if L.still(t)]
            assert len(men) == 16 and not set(men) & set(v.s.combat.bandits.minds)
            for n in men[:5]:
                v.s.combat.strike(n, 1e6)
            v.play(None, 6.0)
            v.leave()
            text = json.dumps(v.file)
            assert not any(word in text for word in ("carbine_tier4", "shotgunner_tier4", "wandering_vendor@")), "in the save"
            assert not v.file["local_world"].get("containers")
            assert not v.s.world_errors and not v.s.errors
    print("the start files: room for all, no fault, nothing saved: OK")


def whole(v, text):
    """The whole answer: the stand-in game's say() gives the first line only."""
    return v.s.commands.answer(text)


def test_animals_stay_and_can_be_skinned():
    """The whole server: near him they neither run, turn on him nor walk, also when hit; a wild one beside them does."""
    from tests.test_rejoin import Clock
    from tests.test_trial_area import ALL, started
    with Clock() as clock:
        v = started(clock, folder="data", files=ALL)
        told = []
        events.listen(lambda what, facts: told.append(what), "kill", "skin")
        seen = []
        for page in "12":
            said = whole(v, "/test animals " + page)
            assert said.startswith("12 animals stand") and "Left out, never tried in the game: Elk bull" in said, said
            beasts = [v.world.things[n] for n in v.world.test_things]
            seen += [t.lineup[0] for t in beasts]
            frame = lambda: max(1, v.world.producer.frame_index + 1)               # noqa: E731
            at = {t.number: t.entity.animal.at(frame())[:2] for t in beasts}
            health = v.world.health.current
            for t in beasts:
                v.s.combat.strike(t.number, 1.0)
            v.play(None, 20.0)
            for t in beasts:
                assert t.number in v.world.things, t.lineup
                place, yaw = t.entity.animal.at(frame())[:2]
                assert math.dist(place[:2], at[t.number][0][:2]) < 120, (t.lineup, place, at[t.number])
                assert t.entity.animal.mind is None, t.lineup
            assert v.world.health.current == health
        assert seen == [k for k, _ in L.ANIMALS]
        whole(v, "/test animals")
        beasts = [v.world.things[n] for n in v.world.test_things]
        for t in beasts:
            assert v.s.combat.strike(t.number, 1e6), t.lineup
        v.play(None, 3.0)
        for t in beasts:
            assert t.entity.animal.dead and v.s.gather._animal(t.number), t.lineup
        v.s.gather.skin(beasts[0].number)
        assert not told, told
        v.leave()
        assert not v.s.world_errors and not v.s.errors
    print("the animals stay where they are, die and can be skinned, and nothing counts: OK")


def test_chests_are_full_and_never_saved():
    from tests.test_rejoin import Clock
    from tests.test_trial_area import ALL, started
    for files in (("switches/base_switches.bat",), ALL):
        with Clock() as clock:
            v = started(clock, folder="data", files=files)
            told = []
            events.listen(lambda what, facts: told.append(what), "open")
            said = whole(v, "/test chests")
            most = len(L.CHESTS) - ("Ship's Treasure (its own" in said)      # drawn as a Small Chest with ALTA_MORE_CHESTS only
            assert said.startswith(f"{most} chests and sacks lie") and (files is not ALL or most == len(L.CHESTS)), said
            boxes = v.s.loot.boxes
            for n in list(v.world.test_things):
                v.s.loot.window, giver, v.s.loot.giver = None, v.s.loot.giver, None      # only opened, nothing is taken
                v.s.loot.open(n)
                v.s.loot.giver = giver
                assert boxes[n].holds, boxes[n].name
            v.play(None, 1.0)
            again = whole(v, "/test chests")
            assert again.split("\n")[0] == said.split("\n")[0] and not told
            assert all(boxes[n].holds is None or boxes[n].name == "Sack" for n in v.world.test_things)
            v.s.loot.open(v.world.test_things[0])
            v.leave()
            assert not v.file["local_world"].get("containers"), v.file["local_world"]["containers"]
            assert not v.s.world_errors and not v.s.errors
    print("every chest has something in it, comes back full, and is not in the save: OK")


def test_stations_work_and_leave_nothing():
    from ds.world.crafting import recipes
    from ds.world.trade import data
    from tests.test_rejoin import Clock
    from tests.test_trial_area import ALL, started
    for files in (("switches/base_switches.bat",), ALL):
        with Clock() as clock:
            v = started(clock, folder="data", files=files)
            said = whole(v, "/test stations")
            v.play(None, 3.0)
            print("  ", said.replace("\n", " | "))
            up, trade = v.s.trade.placing.up, v.s.trade
            mine = {up[n]: n for n in v.world.test_things if n in up}
            assert set(mine) | {"horse_tack"} == set(L.STATIONS) and "Horse Tack" in said, said
            have = {}
            rest = [v.s.loot.boxes[n].holds for n in v.world.test_things if n not in up]      # what found no room lies in a sack
            for key, n in [(k, n) for _, k, n in v.world.bag.slots.values()] + [one for holds in rest for one in holds.items()]:
                have[key] = have.get(key, 0) + n
            empty = []
            for key in mine:
                word = (data()["placed"].get(key) or {}).get("station")
                if word and not any(word in r["by"] and all(any(have.get(k, 0) >= n for k in ([ks] if isinstance(ks, str) else ks)) for ks, n in r["costs"])
                                    for r in recipes().values()):
                    empty.append(key)
            assert set(empty) == {"carpenter_bench", "processing_station_saw_pedal_powered", "processing_station_saw_mill"}, empty
            for n in mine.values():
                assert v.s.trade.placing.greeting(n)
            number = mine["processing_station_primitive_furnace"]
            assert trade.stations.fire(number).put("timber_base", 5.0) == 5.0
            assert any(spot in json.dumps(trade.stations.dump()) for spot in v.world.lineup_spots), "there is something to keep out"
            try:
                trade.placing.take(number)
            except Exception as ex:  # noqa: BLE001
                assert "test" in str(ex)
            else:
                raise AssertionError("taken down")
            v.play(None, 2.0)
            v.s.keeper.checkpoint()
            text = json.dumps(v.file)
            assert not v.file["local_world"].get("camp") and not any(spot in text for spot in v.world.lineup_spots)
            assert not any(one[1] in L.STATIONS for one in v.file.get("bag", []) if isinstance(one, list) and len(one) > 1), "nothing is paid back"
            assert whole(v, "/test off").endswith("are gone") and not trade.placing.up
            whole(v, "/test stations")
            v.leave()
            text = json.dumps(v.file)
            assert not v.file["local_world"].get("camp") and not any(spot in text for spot in v.world.lineup_spots)
            v.join()
            v.world.move_body = lambda place: True
            v.play(None, 2.0)
            whole(v, "/test off")
            assert not [t for t in v.world.things.values() if L.still(t)] and not v.s.trade.placing.up
            assert not v.s.world_errors and not v.s.errors
    print("the stations stand with their materials, cannot be taken home and leave nothing in the save: OK")


def test_build():
    from ds.world import building
    from tests.test_rejoin import Clock
    from tests.test_trial_area import ALL, started
    with Clock() as clock:
        v = started(clock, folder="data", files=ALL)
        said, seen, page = whole(v, "/test build"), [], 1
        while True:
            assert "Not placed" not in said, said
            seen += [v.world.things[n].lineup[0] for n in v.world.test_things]
            assert max(map(len, said.split("\n"))) <= 300
            if f"This is page {page} of {page}" in said:
                break
            page += 1
            v.play(None, 0.5)
            said = whole(v, f"/test build {page}")
            assert said[0].isdigit(), said
        rows, left = L.LINEUPS["build"].rows(v.s.commands)
        assert seen == [k for k, _ in rows] and len(set(seen)) == len(seen) and not v.s.trade.placing.up
        assert set(building.data()["kit"]) <= {k for k, _ in rows + left}
        print("  ", len(seen), "on", page, "pages;", len(left), "left out")
        print("  ", whole(v, "/test build left").replace("\n", " | "))
        v.leave()
        assert not v.file["local_world"].get("camp") and not v.s.world_errors and not v.s.errors
    print("every piece and furniture with a picture is shown on some page, and the rest is named: OK")


def test_god():
    from tests.test_rejoin import Clock
    from tests.test_trial_area import ALL, started
    with Clock() as clock:
        v = started(clock, folder="data", files=ALL)
        w = v.world
        w.hurt(30, "a test", "bullet")
        hurt = w.health.current
        assert hurt < w.health.maximum and v.say("/god off") == "God mode was not on."
        assert v.say("/god").startswith("God mode is on") and w.health.current == w.health.maximum
        hunger = v.s.gameplay.survival.hunger if hasattr(v.s, "gameplay") else w._gameplay.survival.hunger
        was = hunger.current
        for kind in ("bullet", "arrow", "bite", "blast", "fire", "fall", "hunger", "drowning", "bleeding", "world"):
            w.hurt(1e4, "a test", kind)
            w.apply_damage(1e4, "a test", kind)
        v.play(None, 30.0)
        assert w.health.current == w.health.maximum and hunger.current == was and w.health.deaths == 0
        hunger.current = 0.0
        v.play(None, 10.0)
        assert w.health.current == w.health.maximum, "starving takes nothing either"
        hunger.current = was
        assert "again" in v.say("/god off")
        v.play(None, 30.0)
        w.hurt(30, "a test", "bullet")
        assert hunger.current < was and w.health.current < w.health.maximum
        v.say("/god")
        v.leave()
        v.join()
        assert not v.world.god, "off after every join"
        v.say("/god")
        v.say("/kill")
        assert v.world.health.current <= 0 and v.say("/god").startswith("Not done: you are down")
        assert not v.s.world_errors and not v.s.errors
    print("/god: nothing takes health, hunger stands still, off again and after a join as ever: OK")


if __name__ == "__main__":
    wanted = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not wanted or any(w in name for w in wanted)):
            test()
    print("all lineup tests passed")
