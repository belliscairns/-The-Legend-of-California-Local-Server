"""Which animals live where (ds/world/animal_lands.py, ALTA_ANIMAL_LANDS) and the bodies the game's dictionary has no number for
(ds/world/animal_bodies.py, ALTA_RARE_BODIES). First the rules, then the whole server with a stand-in game.
Standalone: `python tests/test_animal_lands.py [part of a name ...]`."""
import collections
import math
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import animal_bodies as B, animal_lands as L, animals, habitat, producer, spawns, terrain, wildlife  # noqa: E402
from ds.world.sim import Simulation  # noqa: E402
from tests.test_combat import at_ease  # noqa: E402
from tests.test_rejoin import Clock  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402
from tests.test_world_start import KEPT, One  # noqa: E402

NAMES = ("ALTA_ANIMAL_LANDS", "ALTA_RARE_BODIES", "ALTA_RARE_ODDS", "ALTA_HERD_SHARE", "ALTA_HERD_SIZE")
ON = {**dict.fromkeys(NAMES, ""), "ALTA_ANIMALS": "wander", "ALTA_COMBAT_ANIMALS": "1", "ALTA_ANIMAL_FLEE": "1", "ALTA_ANIMAL_ATTACK": "1",
      "ALTA_ANIMAL_GROUND": "1", "ALTA_SMALL_GAME": "1", "ALTA_WILDLIFE": "1", "ALTA_ANIMAL_LANDS": "1",
      "ALTA_FINE_GROUND": "0"}                           # births() draws places all over the map: to the metre each has its tile unpacked, minutes
START = -281_000.0, -90_000.0, 1_000.0


def of_hour(world, night: bool) -> None:
    world.day_shift = next(s for s in range(0, 3_600, 60) if habitat.sky(s).night == night)


def lands(new=False, night=False):
    world = Simulation()
    world.start = START
    of_hour(world, night)
    world.spawn_player()
    said = wildlife.settle(world, "1")
    assert "game's own tables" in said, said
    made = world.animal_lands
    if made.start:
        made.start.new = new
    return world, made


def births(made, tier: int, count: int, born, seed=1):
    """(place, residents) of `count` births at places of this danger, as if the player were far away."""
    rng, out = random.Random(seed), []
    for _ in range(200_000):
        x, y = rng.uniform(-7e5, 7e5), rng.uniform(-7e5, 7e5)
        if not made.ground.usable(x, y) or made.land.facts(x, y).get("tier") != tier:
            continue
        made.prey._at = None
        if hasattr(made, "hunters"):
            made.hunters._at = None
        got = born(x, y, 1.0)
        if got:
            out.append(((x, y), got))
            if len(out) == count:
                return out
    raise AssertionError((tier, len(out)))


def names(got):
    return [r.spawn.recipe for r in got]


# --- off ----------------------------------------------------------------------------------------------------------------------
class Untouched:
    """Nothing of the two modules may run but the questions whether they are on."""
    GUARDED = (L, "settle"), (L, "Lands"), (B, "_all"), (B, "bits")

    def __enter__(self):
        def never(*_, **__):
            raise AssertionError("it is off")
        self.before = [(m, n, getattr(m, n)) for m, n in self.GUARDED]
        for m, n in self.GUARDED:
            setattr(m, n, never)

    def __exit__(self, *_):
        for m, n, what in self.before:
            setattr(m, n, what)


def test_off_nothing_is_used_and_nothing_is_sent():
    for off in ("", "0", "off", "no"):
        with at_ease(**{**ON, "ALTA_ANIMAL_LANDS": off, "ALTA_RARE_BODIES": off}), Untouched():
            told = dict(producer.ANNOUNCED)
            world = Simulation()
            world.start = START
            world.spawn_player()
            said = wildlife.settle(world, "1")
            assert said.startswith("4 doe and 4 elk_cow_tier1 and 4 antelope_tier1 and 1 coyote_tier1"), said
            assert not hasattr(world, "animal_lands") and producer.ANNOUNCED == told
            for name in ("black_panther_rare_spawn", "great_bison_rare_spawn", "dire_wolf_feral_rare_spawn", "snake"):
                assert animals.scripts(spawns.RECIPES[name]) is None, name
            for name in ("bear_albino_rare_spawn", "dire_wolf_tier3", "boar_giant_boar_rare_spawn"):
                assert B.MATERIALS not in animals.scripts(spawns.RECIPES[name])[0][2], name
            B.joined(world)
            assert producer.ANNOUNCED == told
    print("off, the old lists live there, and no body and no number is new: OK")


def test_what_somebody_names_himself_stays():
    with at_ease(**{**ON, "ALTA_SMALL_GAME": ""}):
        world = Simulation()
        world.start = START
        world.spawn_player()
        assert wildlife.settle(world, "doe*8") == "8 doe" and not hasattr(world, "animal_lands")
    print("ALTA_WILDLIFE=doe*8 is still eight does: OK")


# --- where and how many -------------------------------------------------------------------------------------------------------
def test_each_place_has_its_own_animals_in_its_own_strength():
    with at_ease(**ON):
        for night in (False, True):
            world, made = lands(night=night)
            seen = collections.Counter()
            for tier in (1, 2, 3, 4):
                for (x, y), got in births(made, tier, 220, made.some_prey) + births(made, tier, 220, made.some_hunters):
                    facts = made.land.facts(x, y)
                    for name in names(got):
                        kind = L._kind_of(name)
                        seen[kind, tier] += 1
                        assert habitat.fit(kind, facts).score > 0, (name, facts)
                        if name in ("rabbit_base", "dire_wolf_tier4") or name.startswith("fox") or "rare" in name:
                            continue
                        assert name == "doe" and tier == 1 or name.endswith(f"_tier{tier}"), (name, tier)
            kinds = {k for k, _ in seen}
            assert {"deer", "antelope", "elk", "bighorn", "boar", "coyote", "bobcat", "cougar", "jaguar"} <= kinds, kinds
            assert ("bison" in kinds) == ("bear" in kinds) == (not night) and ("wolf" in kinds) == night, (night, kinds)
            assert not any(k in ("bison", "wolf", "bear", "bobcat") and t == 1 for k, t in seen)
            assert not any(k in ("cougar", "jaguar") and t < 3 for k, t in seen)
            assert not night or not any(k == "coyote" and t > 1 for k, t in seen)
    print("each place has the animals of the game's tables, as strong as it is dangerous, by day and by night: OK")


def test_stags_and_bulls():
    with at_ease(**{**ON, "ALTA_ANIMAL_LANDS": "start"}):
        _, made = lands()
        many = collections.Counter(made.one_of("deer", {"tier": 2}) for _ in range(9_000))
        assert 0.30 < many["deer_stag_tier2"] / 9_000 < 0.37 and len(many) == 2, many
        many = collections.Counter(made.one_of("elk", {"tier": 1}) for _ in range(9_000))
        assert 0.37 < many["elk_bull_tier1"] / 9_000 < 0.43, many
        made.start.new = True
        assert {made.one_of("elk", {"tier": 1}) for _ in range(500)} == {"elk_cow_tier1"}
        assert "elk_bull_tier2" in {made.one_of("elk", {"tier": 2}) for _ in range(500)}, "READ: only the bull of danger 1 is not for the new"
    print("a third of the deer are stags, two of five elk are bulls: OK")


def test_packs():
    with at_ease(**{**ON, "ALTA_ANIMAL_LANDS": "kinds"}):
        _, made = lands(night=True)
        assert made.start is None and not made.share and not made.odds
        for kind, tier, sizes in (("wolf", 2, {1}), ("wolf", 3, {1, 2}), ("wolf", 4, {1, 2, 3}), ("coyote", 1, {1}), ("coyote", 3, {1, 2}),
                                  ("coyote", 4, {1, 2, 3, 4}), ("bear", 4, {1}), ("boar", 3, {1})):
            got = [made.party(kind, {"tier": tier}) for _ in range(3_000)]
            plain = {len(p) for p in got if "dire" not in p[0]}
            assert plain == sizes and all(len(set(p)) == 1 for p in got), (kind, tier, plain)
            dire = [len(p) for p in got if "dire" in p[0]]
            assert bool(dire) == (kind == "wolf" and tier > 2) and set(dire) <= {1, 2, 3}, (kind, tier)
            assert not dire or 0.02 < len(dire) / 3_000 < 0.09, len(dire)
    print("wolves and coyotes come in the game's packs, dire wolves 4 and 6 times in a hundred: OK")


def test_herds_and_their_most():
    with at_ease(**{**ON, "ALTA_HERD_SHARE": "1"}):
        _, made = lands()
        got = births(made, 3, 150, made.some_prey)
        assert max(len(g) for _, g in got) == 5 and sum(len(g) >= 3 for _, g in got) > 100
        made.most = 12
        sizes = {len(made.herd((L.HERDS[5],), {"tier": 3, "height": 500.0, "slope": 1.0, "zone": "modoc", "biome": frozenset(), "night": False}))
                 for _ in range(300)}
        assert sizes == {8, 9, 10, 11, 12}, sizes
        assert made.herd(L.HERDS, {"tier": 1, "height": 500.0, "slope": 1.0, "zone": "modoc", "biome": frozenset(), "waterside": "sea", "night": False}) == []
    for wrong, most in (("", 5), ("nonsense", 5), ("nan", 5), ("0", 1), ("99", 12)):
        with at_ease(**{**ON, "ALTA_HERD_SIZE": wrong}):
            assert lands()[1].most == most, wrong
    print("herds have the game's numbers, but no more than the setting lets them: OK")


# --- a herd walks -------------------------------------------------------------------------------------------------------------
def test_a_herd_stays_together_and_the_next_one_leads():
    with at_ease(**{**ON, "ALTA_HERD_SHARE": "1"}):
        _, made = lands()
        (_, got), = [b for b in births(made, 4, 60, made.some_prey) if len(b[1]) == 5 and "deer" in b[1][0].spawn.recipe][:1]
        movers = [r.mover for r in got]
        assert len({id(m.herd) for m in movers}) == 1 and len({m.troop is movers[0].troop for m in movers}) == 1
        lead, before, far, walked = movers[0], {}, [], 0.0
        for second in range(0, 1_200):
            frame = 1 + round(second / animals.FRAME_SECONDS)
            for m in movers:
                place, yaw, clip, share = m.at(frame)
                assert m.at(frame)[0] == place and 0.0 <= share <= 1.0
                if m in before:
                    step = math.dist(before[m][:2], place[:2])
                    assert step <= 1.05 * m.gait["walk_speed"] + 1.0, "nobody jumps"
                    walked += step * (m is lead)
                before[m] = place
            if second > 60:
                far.append(max(math.dist(before[m][:2], before[lead][:2]) for m in movers))
        far.sort()
        assert walked > 5_000.0, walked
        assert far[len(far) // 2] < 2_000.0 and far[-1] < 7_000.0, (far[len(far) // 2], far[-1])
        frame = 1 + round(1_200 / animals.FRAME_SECONDS)
        lead.die(frame)
        there = before[lead]
        for second in range(1_200, 2_400, 2):
            frame = 1 + round(second / animals.FRAME_SECONDS)
            places = [m.at(frame)[0] for m in movers]
        assert movers[1].leads and not movers[2].leads and places[0] == there
        assert max(math.dist(p[:2], places[1][:2]) for p in places[2:]) < 7_000.0
        assert math.dist(places[1][:2], there[:2]) > 100.0, "it goes on without the dead one"
    print("a herd walks behind its leader, and behind the next one when that is dead: OK")


def test_places_in_the_rows():
    behind = [L.in_row((0.0, 0.0), 0.0, n, 4) for n in range(4)]
    assert [(round(x), round(y)) for x, y in behind] == [(-200, -100), (-200, 100), (-400, -100), (-400, 100)]
    x, y = L.in_row((100.0, 50.0), 90.0, 0, 1)
    assert abs(x - 100.0) < 1e-6 and abs(y + 150.0) < 1e-6
    print("rows of the game, 200 units behind the leader: OK")


# --- the start ----------------------------------------------------------------------------------------------------------------
def test_nobody_dangerous_for_a_new_one():
    with at_ease(**{**ON, "ALTA_HERD_SHARE": "1", "ALTA_RARE_ODDS": "1000"}):
        for night in (False, True):
            _, made = lands(new=True, night=night)
            for tier in (1, 3, 4):
                assert made.some_hunters(*START[:2], 1.0) == []
                for _, got in births(made, tier, 120, made.some_prey):
                    kinds = {L._kind_of(n) for n in names(got)}
                    assert len(got) == 1 and kinds <= {"deer", "elk", "antelope"}, names(got)
    print("near a new character's start: single deer, elk and antelope, nobody that bites or rams: OK")


def test_what_hurts_is_never_born_in_sight():
    with at_ease(**ON):
        world, made = lands()
        x, y = START[:2]
        world.life.managers = made.managers
        made.start.new, made.start.known = False, True
        near = []
        for n in range(1_200):
            before = set(made.prey.members) | set(made.hunters.members)
            world.clock = made.clock = 3.0 + n
            for m in made.managers:
                m.step(world.clock, x, y)
            for r in (set(made.prey.members) | set(made.hunters.members)) - before:
                far = math.dist(r.where(world.clock)[0][:2], (x, y))
                from ds.world import predators
                if predators.nature_of(r.mover.creature) is not None:
                    near.append(far)
            assert len({r.mover.herd for r in made.prey.members}) <= L.PREY
            assert len({r.mover.herd for r in made.hunters.members}) <= made.hunters.count <= 4
        assert near and min(near) > L.SHOW + 1_000.0, near and min(near)
    print("hunters and rammers are born out of sight, and there are never more groups than wanted: OK")


def test_they_go_when_their_hour_is_over():
    with at_ease(**ON):
        world, made = lands(night=True)
        (_, got), = [b for b in births(made, 3, 60, made.some_hunters) if "wolf" in b[1][0].spawn.recipe][:1]
        wolf = got[0]
        world.player.position = (*wolf.mover.home, 0.0)
        assert not made.leaves(wolf, 1.0)
        of_hour(world, False)
        assert not made.leaves(wolf, 1.0), "not before their eyes"
        world.player.position = (wolf.mover.home[0] + 30_000.0, wolf.mover.home[1], 0.0)
        assert made.leaves(wolf, 1.0)
        from types import SimpleNamespace
        wolf.mover.mind = SimpleNamespace(phase="chase")
        assert not made.leaves(wolf, 1.0), "one that is after somebody stays"
    print("a wolf goes by day, but not in sight and not in the middle of a hunt: OK")


# --- a new character, saved ---------------------------------------------------------------------------------------------------
WHOLE = {**{k: v for k, v in ON.items() if v}, "ALTA_LOOT": "0"}


def start_of(one):
    return one.world.animal_lands.start


def test_a_new_character_a_save_and_a_rejoin():
    for kept in ({}, KEPT):
        with Clock() as clock:
            one = One("lands_new" + str(len(kept)), clock, **{**WHOLE, **kept})
            if os.path.exists(one.path):
                os.remove(one.path)
                one = One("lands_new" + str(len(kept)), clock, **{**WHOLE, **kept})
            one.join(seconds=5.0)
            start = start_of(one)
            assert start.new and start.known, "nobody was saved: new"
            assert not one.world.animal_lands.hunters.members
            x, y, z = one.world.start_place()
            assert math.dist(start.first, (x, y)) < 1.0
            one.play((x + 24_000.0, y, z), 3.0)
            assert start.new, "240 m are not enough"
            one.leave()
            assert one.file["progression"]["parts"][L.PART]["new"] is True
            one.join(place=(x + 24_000.0, y, z), seconds=3.0)
            assert start_of(one).new, "they come back to the same rule"
            one.play((x + 26_000.0, y, z), 3.0)
            assert not start_of(one).new
            one.leave()
            assert one.file["progression"]["parts"][L.PART]["new"] is False
            one.join(place=(x, y, z), seconds=3.0)
            assert not start_of(one).new, "over is over, also back at the start"
            one.leave()
            again = One("lands_new" + str(len(kept)), clock, **{**WHOLE, **kept})        # the server is started anew
            again.join(place=(x, y, z), seconds=3.0)
            assert not start_of(again).new
            again.leave()
    print("250 m from the start the rule is over, saved, over a rejoin and a new server: OK")


def test_an_older_save_is_nobody_new():
    with Clock() as clock:
        one = One("lands_old", clock, **{**WHOLE, "ALTA_ANIMAL_LANDS": "0"})
        one.join(seconds=2.0)
        one.leave()
        assert L.PART not in one.file.get("progression", {}).get("parts", {})
        one = One("lands_old", clock, **WHOLE)
        one.join(seconds=3.0)
        assert start_of(one).known and not start_of(one).new
        one.leave()
        assert one.file["progression"]["parts"][L.PART]["new"] is False
        start = L.Start(one.world)
        for wrong in ({}, {"new": 1}, {"new": True, "first": [1.0]}, {"new": True, "first": [math.nan, 1.0]}):
            try:
                start.load(wrong)
            except (ValueError, KeyError):
                assert start.new and start.first is None
                continue
            raise AssertionError(wrong)
    print("a character saved before this existed meets hunters as before: OK")


# --- the rare ones ------------------------------------------------------------------------------------------------------------
def test_the_games_own_odds_and_the_setting():
    with at_ease(**ON):
        assert lands()[1].odds == 1.0
    with at_ease(**{**ON, "ALTA_RARE_ODDS": "0"}):
        _, made = lands()
        assert not any("rare" in n for n in made._made)
    for odds in (20, 200):
        with at_ease(**{**ON, "ALTA_RARE_ODDS": str(odds)}):
            _, made = lands()
            for kind, tier, name, weight, usual in (("deer", 1, "deer_white_stag_rare_spawn", 0.05, 99), ("bear", 3, "bear_albino_rare_spawn", 0.6, 100),
                                                    ("boar", 2, "boar_giant_boar_rare_spawn", 0.075, 100)):
                share = sum(made.one_of(kind, {"tier": tier}) == name for _ in range(20_000)) / 20_000
                meant = odds * weight / (odds * weight + usual)
                assert abs(share - meant) < 0.25 * meant + 0.002, (kind, odds, share, meant)
                assert tier == 1 or all(made.one_of(kind, {"tier": tier - 1}) != name for _ in range(300))
            assert not any("panther" in n or "great" in n or "feral" in n for n in made._made), "no body for them without ALTA_RARE_BODIES"
    print("the rare ones come as often as in the game, times the setting: OK")


def test_the_bodies_nobody_has_a_number_for():
    want = {"great_bison_rare_spawn": 22600, "black_panther_rare_spawn": 22601, "dire_wolf_feral_rare_spawn": 22602}
    told = dict(producer.ANNOUNCED)
    producer.ANNOUNCED.clear()
    try:
        with at_ease(**{**ON, "ALTA_RARE_BODIES": "mesh", "ALTA_RARE_ODDS": "100000"}):
            for name, number in want.items():
                (_, _, values), = animals.scripts(spawns.RECIPES[name])
                path = animals.table()["creatures"][name]["mesh"]
                assert values[animals.MESH].netid == number and producer.ANNOUNCED[number] == producer.ds_asset_id(path), name
                assert B.MATERIALS not in values
            assert animals.scripts(spawns.RECIPES["snake"]) is None and set(producer.ANNOUNCED) == set(want.values())
            _, made = lands()
            made.odds = 10_000.0
            packs = [made.party("bison", {"tier": 4, "night": False}) for _ in range(200)]
            assert {len(p) for p in packs if "great" in p[0]} == {3, 4} and all(p[1:] == ["bison_tier4"] * (len(p) - 1) for p in packs)
            packs = [p for p in (made.party("wolf", {"tier": 3, "night": True}) for _ in range(200)) if "feral" in p[0]]
            assert packs and all(p[1:] == ["wolf_tier4"] * (len(p) - 1) and len(p) in (3, 4) for p in packs)
            assert made.one_of("jaguar", {"tier": 3}) == "black_panther_rare_spawn"
            producer.ANNOUNCED[22601] = 5                          # somebody else has that number
            assert animals.scripts(spawns.RECIPES["black_panther_rare_spawn"]) is None
        producer.ANNOUNCED.clear()
        with at_ease(**{**ON, "ALTA_RARE_BODIES": "mesh, skin,snake"}):
            (_, _, values), = animals.scripts(spawns.RECIPES["bear_albino_rare_spawn"])
            (skin,), number = values[B.MATERIALS].items, 22606
            assert skin.netid == number in producer.ANNOUNCED
            (_, _, values), = animals.scripts(spawns.RECIPES["dire_wolf_tier3"])
            assert values[B.MATERIALS].items[0].netid <= 12_280, "the dire wolf's skin has a number of the game's own"
            assert len(animals.scripts(spawns.RECIPES["boar_giant_boar_rare_spawn"])[0][2][B.MATERIALS].items) == 2
            assert animals.scripts(spawns.RECIPES["snake"]) is not None and B.MATERIALS not in animals.scripts(spawns.RECIPES["doe"])[0][2]
            assert all(B.FIRST <= n <= B.LAST for n, _ in B._all().values()) and len({n for n, _ in B._all().values()}) == len(B._all())
    finally:
        producer.ANNOUNCED.clear()
        producer.ANNOUNCED.update(told)
    print("great bison, panther, Nightfang and snake have a body with a number that is told first: OK")


def test_the_whole_server_with_a_panther():
    for words in ("mesh", "mesh,skin,snake"):
        producer.ANNOUNCED.clear()
        with Started(**{**ON, "ALTA_RARE_BODIES": words, "ALTA_LOOT": "0", "ALTA_SPAWNS": ""}) as g:
            world = g.server.world
            assert {n for n in producer.ANNOUNCED if B.FIRST <= n <= B.LAST} == {n for n, w in B._all().values() if w in words.split(",")}
            for name in ("black_panther_rare_spawn", "great_bison_rare_spawn", "dire_wolf_feral_rare_spawn", "bear_albino_rare_spawn",
                         *(["snake"] if "snake" in words else [])):
                before = set(world.things)
                said = g.say(f"/spawn {name}", 1.0)
                new, = set(world.things) - before
                assert world.things[new].key == name, said
                g.play(seconds=1.0)
                world.remove_thing(new)
                g.play(seconds=0.5)
            assert not g.faults.lines, g.faults.lines
    producer.ANNOUNCED.clear()
    print("they are put in the world and every message is written: OK")


# --- what it costs ------------------------------------------------------------------------------------------------------------
def test_what_it_costs():
    for on in ("", "1"):
        with at_ease(**{**ON, "ALTA_ANIMAL_LANDS": on, "ALTA_HERD_SHARE": "1"}):
            world = Simulation()
            world.start = START
            world.spawn_player()
            world.room_bits = 23_000
            wildlife.settle(world, "1")
            if on:
                world.animal_lands.start.new, world.animal_lands.start.known = False, True
            took, most, x = [], 0, START[0]
            for n in range(2_400):                                 # ten minutes, on foot
                world.clock += 0.25
                x += 100.0
                world.player.position = (x, START[1], START[2])
                t = time.perf_counter()
                world.life.step()
                took.append(1_000 * (time.perf_counter() - t))
                most = max(most, world.used_bits())
                assert most <= world.room_bits
            took.sort()
            print(f"   {'on, every birth a herd' if on else 'off'}: a look takes {sum(took) / len(took):.2f} ms, the longest {took[-1]:.1f} ms; "
                  f"at most {most} bits of a message")
            assert took[len(took) // 2] < 20.0
    print("it stays within the room of the messages: OK")


def main():
    failed = 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (len(sys.argv) < 2 or any(a in name for a in sys.argv[1:])):
            try:
                test()
            except Exception:  # noqa: BLE001
                import traceback
                failed += 1
                traceback.print_exc()
                print("FAIL", name)
    sys.exit(bool(failed))


if __name__ == "__main__":
    if terrain.land() is None:
        sys.exit("no height map here")
    main()
