"""The review of "everything saves" (PLAN.md stage 1): every test here TRIES TO LOSE A SAVE.

Offline: no port, no game. Every file is in a throwaway folder. Standalone, from alta-local-server:
    PYTHONPATH=. PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python tests/test_world_review.py [part of a name]

  R1  a part whose dump raises (an old part of the character; the camp): the player's own save is still written
  R2  damaged parts of the world in the file: the join works, the player is saved, what cannot be read stays
  R3  a file as the server of before the split wrote it: it loads, and nothing of it is dropped at the next save
  R4  everything switched off for one run: what was saved is still in the file after
  R5  no goodbye (the game crashed) and a second join; the world beside the older copy of the player
  R6  a leave while a craft job runs, with the world saved
  R7  nothing twice: the horse's bags beside a chest, the chest of a camp of bandits
  R8  no number of a thing and no time of the clock anywhere in the file
"""
import json
import logging
import os
import shutil
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_world_save import (ALL, BOW, CAMP, HAT, LIVING, MOD, PISTOL, RECIPE, TWIN, Faults, _camp, _camp_is_back,  # noqa: E402
                                   _everything, _seen, _slot_of, bag, given, new_process, numbers_of, rewrite, say, up)
from tests.test_world_start import FOLDER, START, Clock, One, P  # noqa: E402

logging.getLogger().setLevel(logging.CRITICAL)


def parts(v):
    data = v.file
    return data["world"]["parts"], data["progression"]["parts"]


def _fails(register, name):
    """The part's dump raises from now on, as a fault in its module would."""
    register._parts[name] = (lambda: 1 / 0, register._parts[name][1])


# --- R1: a dump that raises ------------------------------------------------------------------------------------------------
def test_r1_an_old_part_of_the_character_that_cannot_be_dumped_costs_only_itself():
    with Clock() as clock:
        new_process()
        v = One("r1", clock, **ALL).join()
        given(v, "stone 5")
        v.leave()
        was_world, was_mine = parts(v)
        v.join()
        given(v, "stone 9")
        assert v.s.learning.learn_recipes([RECIPE], source="test") == [RECIPE]
        mine = v.s.keeper.progress
        for name in ("survival", "tiers", "jobs"):                             # three of the fifteen old ones
            _fails(mine, name)
        v.play(None, 12.0)                                                     # a save by the clock, too
        assert not v.s.keeper.stopped, v.s.keeper.stopped
        v.leave()
        world, now = parts(v)
        assert not v.s.keeper.stopped, "one part that fails never stops the player's own save"
        assert sum(n for _s, key, n, *_ in v.file["players"]["1"]["bag"] if key == "stone") == bag(v)["stone"] >= 14
        for name in ("survival", "tiers", "jobs"):
            assert now[name] == was_mine[name], (name, "its last value stays")
        assert now["learning"]["known"][""] == {RECIPE: 0}, "the other parts are saved as they are now"
        assert mine.failed_dumps == {"survival", "tiers", "jobs"}
        w = One("r1", clock, **ALL).join()                                     # and the file is one that loads
        assert bag(w)["stone"] == bag(v)["stone"] and w.s.learning.book("") == {RECIPE: 0} and not w.s.keeper.stopped
        w.leave()
        new_process()


def test_r1_a_camp_that_cannot_be_noted_costs_only_itself():
    with Clock() as clock:
        v = One("r1camp", clock, **CAMP).join()
        _camp(v)
        v.leave()
        camp = v.file["local_world"]["camp"]
        v.join()
        given(v, "stone 3")
        v.s.keeper.objects.snapshot = lambda: 1 / 0
        v.play(None, 11.0)
        v.leave()
        assert not v.s.keeper.stopped and v.s.keeper.unnoted == {"local_world"}
        assert v.file["local_world"]["camp"] == camp and bag(v)["stone"] == 16
        assert sum(n for _s, key, n, *_ in v.file["players"]["1"]["bag"] if key == "stone") == 16
        w = One("r1camp", clock, **CAMP).join()
        _camp_is_back_with(w, 16)
        w.leave()


def test_r1_a_thrown_thing_that_cannot_be_counted_costs_only_itself():
    with Clock() as clock:
        v = One("r1throw", clock, ALTA_SAVE_WORLD="1", ALTA_TRADE="1", ALTA_THROW="1", ALTA_COMBAT="1").join()
        assert v.s.throwing is not None
        given(v, "stone 4")
        v.s.throwing.outside = lambda: 1 / 0
        v.play(None, 11.0)
        v.leave()
        assert not v.s.keeper.stopped, v.s.keeper.stopped
        assert sum(n for _s, key, n, *_ in v.file["players"]["1"]["bag"] if key == "stone") == bag(v)["stone"]


def test_r1_worn_numbers_are_nobody_elses():
    from ds.world import gameplay, give, mail_window
    worn = set(gameplay.WORN_IDS)
    assert len(worn) >= 100 and not worn & set(mail_window.LETTER_IDS) and not worn & set(give.GIVEN_IDS)
    assert min(worn) > 200, "nor a thing of the backpack or of the world"


def _camp_is_back_with(w, stones):
    box = w.s.trade.storage.box(up(w, "storage_box_common_t1"))
    assert box.items() == {"stone": 7.0} and bag(w)["stone"] == stones, (box.items(), bag(w))
    assert w.s.trade.stations.fire(up(w, "processing_station_campfire")) is not None


# --- R2: damaged parts ----------------------------------------------------------------------------------------------------
def test_r2_damaged_parts_of_the_world_stop_nothing_and_stay():
    with Clock() as clock:
        new_process()
        v = One("r2", clock, **ALL).join()
        _everything(v)
        v.leave()
        names = sorted(v.file["world"]["parts"])
        assert set(names) >= {"time", "gathering_sites", "storage", "stations", "harvest", "placed", "shops"}
        for junk in ("broken", 5, [1, 2], None, {"x": [1]}, {"boxes": 3, "fires": 4, "sites": 5, "keepers": 6, "carcasses": 7}):
            rewrite(v, lambda data: data["world"]["parts"].update({name: junk for name in names}))
            new_process()
            faults = Faults()
            logging.getLogger().addHandler(faults)
            try:
                w = One("r2", clock, **ALL).join()
                given(w, "stone 1")
                w.play(None, 1.0)
                assert w.world.reports and not w.s.keeper.stopped, (junk, w.s.keeper.stopped)
                assert not w.s.errors and not w.s.world_errors, (junk, w.s.errors, w.s.world_errors)
                w.leave()
            finally:
                logging.getLogger().removeHandler(faults)
            assert not w.s.keeper.stopped and w.file["players"]["1"]["bag"], junk
            world = w.file["world"]["parts"]
            for name in w.s.keeper.world_parts.failed_loads:
                assert world[name] == junk, (name, junk, "what could not be read is not written over")
            assert set(world) >= set(names), (junk, sorted(set(names) - set(world)))
        # the whole world part is something else: a new world, and the player is as they were
        for junk in ("broken", 7, [], {"parts": "x"}, {"version": 1, "parts": []}):
            rewrite(v, lambda data: data.__setitem__("world", junk))
            new_process()
            w = One("r2", clock, **ALL).join()
            assert w.world.reports and not w.s.keeper.stopped and bag(w).get("stone"), junk
            w.leave()
            assert isinstance(w.file["world"]["parts"], dict) and w.file["players"]["1"]["bag"], junk
        new_process()


def test_r2_a_row_of_the_camp_or_a_chest_that_cannot_be_read_stays_once():
    with Clock() as clock:
        v = One("r2rows", clock, ALTA_LOOT="around", **CAMP).join()
        _camp(v)
        v.leave()
        boxes, camp = len(v.file["local_world"]["containers"]), len(v.file["local_world"]["camp"])
        assert boxes >= 2 and camp == 2

        def damage(data):
            rows = data["local_world"]["containers"]
            rows[0]["holds"] = 7                                               # no dict of things
            rows[1]["place"] = ["x", 1]                                        # no place
            data["local_world"]["camp"][1]["key"] = "no_such_thing"
        rewrite(v, damage)
        w = One("r2rows", clock, ALTA_LOOT="around", **CAMP).join()
        assert not w.s.keeper.stopped and w.world.reports
        assert len(w.s.keeper.objects.pending["containers"]) == 2 and len(w.s.keeper.objects.pending["camp"]) == 1
        assert len(w.s.loot.boxes) == boxes - 2, "a row that cannot be read leaves no box behind"
        w.leave()
        rows = w.file["local_world"]
        assert len(rows["containers"]) == boxes and len(rows["camp"]) == camp, "each row once: as it was, or as it stands"
        assert rows["containers"][0]["holds"] == 7 and rows["camp"][0]["key"] == "no_such_thing"
        x = One("r2rows", clock, ALTA_LOOT="around", **CAMP).join()            # and again: no row more
        x.leave()
        assert len(x.file["local_world"]["containers"]) == boxes and len(x.file["local_world"]["camp"]) == camp


def test_r2_damaged_parts_of_the_character_stop_nothing_and_stay():
    with Clock() as clock:
        new_process()
        v = One("r2c", clock, **ALL).join()
        _everything(v)
        v.leave()
        names = sorted(v.file["progression"]["parts"])
        had = v.file["players"]["1"]["bag"]
        for junk in ("broken", 5, [1, 2], {"x": [1]}):
            rewrite(v, lambda data: data["progression"]["parts"].update({name: junk for name in names}))
            new_process()
            w = One("r2c", clock, **ALL).join()
            assert w.world.reports and not w.s.keeper.stopped, (junk, w.s.keeper.stopped)
            assert [row[:3] for row in had] == [[n, key, count] for n, (_e, key, count) in sorted(w.world.bag.slots.items())], junk
            w.leave()
            assert not w.s.keeper.stopped and set(w.file["progression"]["parts"]) >= set(names), junk
        new_process()


# --- R3: a file from before the split -----------------------------------------------------------------------------------------
def _as_before_the_split(v):
    """-> (the data as the server of 22 December would have written this game, by its own dump functions)."""
    s = v.s
    old = {"harvest": s.harvest.dump(), "storage": s.trade.storage.dump(), "stations": s.trade.stations.dump(),
           "durability": s.durability.dump(), "equipment": s.equipment.dump(), "horses": s.gameplay.stable.dump()}
    old = json.loads(json.dumps(old))

    def change(data):
        mine = data["progression"]["parts"]
        for name in ("collectibles", "buyback", "fishing", "throwing", "healing", "pins", "challenge_tab"):
            mine.pop(name, None)
        mine.update(old)
        data["world"] = {}
        data["players"]["1"]["hands"].pop("loaded", None)
        data["players"]["1"]["hands"].pop("ammo_choice", None)
    return change, old


def test_r3_a_file_from_before_the_split_loads_and_nothing_of_it_is_dropped():
    with Clock() as clock:
        new_process()
        v = One("r3", clock, **ALL).join()
        _everything(v)
        v.leave()
        v.join()                                                               # the numbers of the things as a join deals them
        was = _seen(v)
        change, old = _as_before_the_split(v)
        assert old["equipment"]["worn"]["hat"][0] is not None and old["durability"]["items"], "by number, as it was"
        assert "fed_day" in old["horses"]["animal"]
        v.leave()
        rewrite(v, change)
        before = v.file
        assert "parts" not in before["world"] and {"harvest", "storage", "stations"} <= set(before["progression"]["parts"])
        new_process()
        w = One("r3", clock, **ALL).join()
        assert w.world.reports and not w.s.keeper.stopped
        now = _seen(w)
        never = {"placed", "standing", "shop", "sold", "pins"}                  # what a file of before never held
        lost = {key: (was[key], now[key]) for key in was if key not in never and now[key] != was[key]}
        assert not lost, lost
        w.leave()
        after = w.file
        assert os.path.exists(w.path + P.BEFORE_SPLIT), "the file as it was lies beside it"
        assert P.read(w.path + P.BEFORE_SPLIT)[1] == before
        world, mine = after["world"]["parts"], after["progression"]["parts"]
        for name in ("harvest", "storage", "stations"):                        # moved, once
            assert name in world and name not in mine, name
        assert len(world["harvest"]["carcasses"]) == 1 and len(world["storage"]["boxes"]) == 1 and len(world["stations"]["fires"]) == 1
        assert mine["collectibles"] == {"found": [HAT]}
        for name in before["progression"]["parts"]:                            # every part of before is somewhere
            assert name in mine or name in world, name
        assert after["local_world"]["camp"] == before["local_world"]["camp"]
        assert len(after["local_world"]["containers"]) == len(before["local_world"]["containers"])
        assert [row[:3] for row in after["players"]["1"]["bag"]] == [row[:3] for row in before["players"]["1"]["bag"]]
        for turn_ in (1, 2):                                                   # and it goes on like any other file
            new_process()
            x = One("r3", clock, **ALL).join()
            again = _seen(x)
            lost = {key: (was[key], again[key]) for key in was if key not in never and again[key] != was[key]}
            assert not lost, (turn_, lost)
            x.leave()
        new_process()


# --- R4: switched off for one run ---------------------------------------------------------------------------------------------
def test_r4_everything_switched_off_for_one_run_and_it_is_all_still_there():
    with Clock() as clock:
        new_process()
        v = One("r4", clock, **ALL).join()
        _everything(v)
        v.play(None, 1.0)
        was = _seen(v)
        v.leave()
        before = v.file
        new_process()
        for off in (dict(), dict(ALTA_SAVE_WORLD="1"), dict(ALTA_SAVE_WORLD="1", ALTA_TRADE="1", ALTA_SPAWNS="doe+@500,-1500,0")):
            w = One("r4", clock, **off).join()                                 # another ALTA_SPAWNS, too
            w.play(None, 12.0)
            w.leave()
            assert not w.s.keeper.stopped
            after = w.file
            running = set(w.s.keeper.world_parts._parts)
            for name, value in before["world"]["parts"].items():
                if name not in running and name != "placed":
                    assert after["world"]["parts"].get(name) == value, (off, "world", name)
            placed = after["world"]["parts"]["placed"]
            assert "dead_for" in placed[TWIN] and placed[BOW] == {"health": 40.0}, (off, placed)
            mine = set(w.s.keeper.progress._parts) if w.s.keeper.progress is not None else set()
            for name, value in before["progression"]["parts"].items():
                if name not in mine:
                    assert after["progression"]["parts"].get(name) == value, (off, "character", name)
            rows = lambda camp: sorted(json.dumps(row, sort_keys=True) for row in camp)  # noqa: E731 - what could not be put
            assert rows(after["local_world"]["camp"]) == rows(before["local_world"]["camp"]), off     # up is written first
            assert len(after["local_world"]["containers"]) == len(before["local_world"]["containers"]), off
            new_process()
        x = One("r4", clock, **ALL).join()                                     # everything on again: as it was
        now = _seen(x)
        moved = {"placed"}                                                     # its seconds went on; see below
        lost = {key: (was[key], now[key]) for key in was if key not in moved and now[key] != was[key]}
        assert not lost, lost
        assert now["standing"] == was["standing"] and now["placed"][BOW] == was["placed"][BOW], "the hurt one is hurt"
        assert now["placed"][TWIN] == "dead", "three short visits later the dead one is still dead"
        assert now["fuel"] == was["fuel"] and now["wear"] == was["wear"] and now["animal"][:2] == was["animal"][:2]
        assert now["sites"] == was["sites"]
        x.leave()
        new_process()


# --- R5: no goodbye, a second join, and the world beside the older copy of the player -----------------------------------------
def test_r5_a_crash_and_the_next_join_lose_nothing():
    with Clock() as clock:
        new_process()
        v = One("r5", clock, **ALL).join()
        _everything(v)
        v.play(None, 1.0)
        was = _seen(v)
        for turn_ in (1, 2, 3):
            v.join()                                                           # no leave: the next game is there at once
            now = _seen(v)
            lost = {key: (was[key], now[key]) for key in was if now[key] != was[key]}
            assert not lost, (turn_, lost)
        v.end()
        age = v.file["world"]["parts"]["time"]["age"]
        for n in range(8):                                                     # the game is silent, the server goes on
            clock.now += 1.0
            v.s.send_world_heartbeats()
        v.end()
        assert v.file["world"]["parts"]["time"]["age"] > age, "the world is noted as it is NOW beside the older player"
        w = One("r5", clock, **ALL)                                            # the server was killed, a new one reads the file
        new_process()
        w.join()
        now = _seen(w)
        lost = {key: (was[key], now[key]) for key in was if now[key] != was[key]}
        assert not lost, lost
        w.leave()
        new_process()


# --- R6: a leave while a craft job runs ---------------------------------------------------------------------------------------
def test_r6_a_leave_in_the_middle_of_a_craft_job_gives_the_materials_back_once():
    with Clock() as clock:
        v = One("r6", clock, **CAMP).join()
        _camp(v)
        given(v, "stone 10", "timber_base 10")
        v.play(None, 1.0)
        had = bag(v)
        said = say(v, "/craft axe")
        job = v.s.trade.crafting.job
        assert job is not None and said.startswith("Making"), said
        used = {}
        for part in job.used:
            for key, n in part.items():
                used[key] = used.get(key, 0) + n
        assert used and bag(v) != had
        v.leave()
        for again in (False, True, True):
            w = One("r6", clock, **CAMP) if again else v
            w.join()
            assert bag(w) == had, ("the materials are back, once", again, bag(w), had)
            assert w.s.trade.crafting.job is None and len(w.s.trade.placing.up) == 2, "and what stands is not in the backpack too"
            _camp_is_back_with(w, had["stone"])
            w.play(None, 70.0)
            assert bag(w) == had, "no product of the job of the game before"
            w.leave()


# --- R7: nothing twice -----------------------------------------------------------------------------------------------------
def test_r7_the_horses_bags_are_saved_once_also_beside_a_chest():
    with Clock() as clock:
        new_process()
        v = One("r7", clock, **ALL).join()
        _everything(v)
        animal = v.s.gameplay.stable.animal
        animal.bags.append(["stone", 4.0])
        chest = next(n for n, box in v.s.loot.boxes.items() if n in v.world.things)
        animal.place = tuple(v.world.things[chest].place)                      # it stands at a chest
        v.play(None, 1.0)
        v.leave()
        data = v.file
        text = json.dumps(data)
        assert data["progression"]["parts"]["horses"]["animal"]["bags"] == [["stone", 4.0]]
        assert text.count('["stone",4.0]') + text.count('["stone", 4.0]') == 1, "in the horse's own part, and nowhere else"
        boxes = len(data["local_world"]["containers"])
        for again in (False, True):
            if again:
                new_process()
            w = One("r7", clock, **ALL) if again else v
            w.join()
            assert w.s.gameplay.stable.animal.bags == [["stone", 4.0]]
            w.leave()
            assert len(w.file["local_world"]["containers"]) == boxes, "no chest more"
        new_process()


def test_r7_the_chest_of_a_camp_goes_with_the_camp():
    """A camp of bandits is born again round the player (ALTA_ZONES), and its chest with it: an unopened one that was saved
    as a chest of the world would stand there for ever, beside the next camp's (PLAN section 8, row 6)."""
    from ds.world import loot as loots
    from ds.world.local_world import LocalWorld
    with Clock() as clock:
        v = One("r7camp", clock, ALTA_SAVE_WORLD="1", ALTA_TRADE="1", ALTA_LOOT="around").join()
        drops, world = v.s.loot, v.world
        at = world.player.position
        chest = drops.add_box("chest_small", (at[0] + 900.0, at[1], at[2]), 0.0)
        opened = drops.add_box("chest_small", (at[0] + 900.0, at[1] + 400.0, at[2]), 0.0)
        for number in (chest, opened):
            drops.boxes[number].of_camp = True                                 # as encounters.Camps._build marks it
        drops.boxes[opened].holds = {"cloth": 2}                               # the player saw what is in it and left some
        rows = v.s.keeper.objects.snapshot()["containers"]
        places = [tuple(round(c) for c in row["place"][:2]) for row in rows]
        assert (round(at[0] + 900.0), round(at[1])) not in places, "an unopened chest of a camp is the camp's"
        assert (round(at[0] + 900.0), round(at[1] + 400.0)) in places, "one that was opened holds what the player left in it"
        v.leave()
        from ds.world import encounters
        import inspect
        assert "of_camp = True" in inspect.getsource(encounters.Camps._build), "the mark is set where a camp is built"


# --- R8: no number of a thing and no time of the clock in the file -------------------------------------------------------------
def test_r8_no_number_of_a_thing_and_no_time_of_the_clock_in_the_file():
    with Clock() as clock:
        new_process()
        v = One("r8", clock, **ALL).join()
        _everything(v)
        v.play(None, 31.7)                                                     # the clock is well away from every count
        numbers = {n for n in v.world.things} | {e for e, _k, _n in v.world.bag.slots.values()} | {
            e for e, _k in v.s.equipment.worn.values()}
        now = v.world.clock
        v.leave()
        data = v.file
        found = []

        def look(x, path):
            if isinstance(x, dict):
                for k, val in x.items():
                    if str(k).lstrip("-").isdigit() and int(k) in numbers and int(k) >= 100:
                        found.append(("key", path, k))
                    if k in ("entity", "number", "until", "ends", "ready", "fed_day", "salve_ready", "busy_until", "at_clock", "died"):
                        found.append(("name", path, k))
                    look(val, path + [k])
            elif isinstance(x, (list, tuple)):
                for n, val in enumerate(x):
                    look(val, path + [n])
            elif isinstance(x, float) and not isinstance(x, bool) and abs(x - now) < 1.0 and path[-1] not in ("age", "day_seconds") and path[-2:] != ["played", "seconds"]:
                found.append(("the clock itself?", path, x))                  # (in a first game the age and the time played ARE the clock)
        look({k: data[k] for k in ("world", "progression", "local_world")}, [])
        assert not found, found
        new_process()


if __name__ == "__main__":
    import time
    bad = 0
    try:
        for name, test in [(n, t) for n, t in list(globals().items())
                           if n.startswith("test_") and (len(sys.argv) < 2 or any(a in n for a in sys.argv[1:]))]:
            t0 = time.perf_counter()
            try:
                test()
                print(f"ok   {name}  ({time.perf_counter() - t0:.1f} s)", flush=True)
            except Exception:
                bad += 1
                print(f"FAIL {name}", flush=True)
                traceback.print_exc()
    finally:
        shutil.rmtree(FOLDER, ignore_errors=True)
    print(f"failed: {bad}")
    sys.exit(1 if bad else 0)
