"""ds/world/animals_near.py (ALTA_ANIMALS_NEAR): how many animals a player meets who walks for ten minutes, and how they come."""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import animals_near as N, combat, wildlife  # noqa: E402
from tests.support import run                             # noqa: E402
from tests.test_animal_lands import ON, lands             # noqa: E402
from tests.test_combat import at_ease                     # noqa: E402


def walk(seconds, speed, near="1", new=True, x=-306_000.0, y=-132_600.0):
    """(world, everybody who was within 150 m, how near each of the births was)."""
    with at_ease(**{**ON, "ALTA_ANIMALS_NEAR": near}):
        world, made = lands(new=new)
        world.room_bits = None
        life, met, births, before = world.life, {}, [], set()
        for n in range(int(seconds / .25)):
            clock = n * .25
            x -= speed * .25
            for manager in life.managers:
                manager.step(clock, x, y)
            now = {r for _, r in life.grid.near(x, y, 15_000.0)}
            for r in now:
                met.setdefault(r, (clock, math.dist(r.where(clock)[0][:2], (x, y))))
            if n:
                births += [(r.spawn.recipe, math.dist(r.where(clock)[0][:2], (x, y)), life.world) for r in now - before
                           if any(r in m.members and m.members[r] == clock for m in life.managers if isinstance(m, N.Near))]
            before = now
        return world, made, met, births


def ground_ones(met):
    return [r.spawn.recipe for r in met if not r.spawn.recipe.endswith("_kettle")]


def test_there_are_many_more():
    _, _, old, _ = walk(600, 300, near="0")
    world, _, new, _ = walk(600, 300)
    a, b = ground_ones(old), ground_ones(new)
    print(f"  ten minutes on foot: {len(a)} animals within 150 m before, {len(b)} now: {sorted(set(b))}")
    assert len(b) >= 12 and len(b) >= 2 * len(a)
    assert any(name == "doe" or name.startswith(("deer", "elk", "antelope")) for name in b), b


def test_standing_still_they_come_but_not_without_end():
    world, _, met, _ = walk(400, 0)
    near = [m for m in world.life.managers if isinstance(m, N.Near)]
    assert len(near) == 3 and len(ground_ones(met)) >= 4
    for m in near:
        assert len({r.mover.herd for r in m.members}) <= N.MOST[m.word]


def test_nobody_is_seen_to_come():
    with at_ease(**{**ON, "ALTA_ANIMALS_NEAR": "1"}):
        world, made = lands(new=True)
        for m in [m for m in world.life.managers if isinstance(m, N.Near)]:
            x, y, count = -306_000.0, -132_600.0, 0
            for n in range(80):
                x -= 2_500.0
                m.members.clear()
                m.births.clear()
                m._next = 0.0
                m.step(1_000.0 * n, x, y)
                for r in m.members:
                    far = math.dist(r.where(1_000.0 * n)[0][:2], (x, y))
                    count += 1
                    if getattr(r.mover, "troop", None):
                        continue                         # the others of a herd stand behind the first
                    if r.mover.herd is next(iter(m.members)).mover.herd and r is not next(iter(m.members)):
                        continue
                    assert far >= m.row["near"] - 1 and (far >= N.CLEAR - 1 or not m._seen((x, y), r.where(1_000.0 * n)[0][:2])), (m.word, far)
            assert count > 5 or m.word == "hunters", (m.word, count)


def small_births(look, full="", steps=80):
    """[(how far from the player, degrees beside his look, can he see that place)] of the small ones born while he looks that way."""
    out = []
    with at_ease(**{**ON, "ALTA_ANIMALS_NEAR": "1", "ALTA_ANIMALS_FULL": full}):
        world, made = lands(new=True)
        m = next(m for m in world.life.managers if isinstance(m, N.Near) and m.word == "small")
        m.looks = lambda: look
        x, y = -306_000.0, -132_600.0
        for n in range(steps):
            x -= 2_500.0
            m.members.clear()
            m.births.clear()
            m._next = 0.0
            m.step(1_000.0 * n, x, y)
            for r in m.members:
                if getattr(r.mover, "troop", None) or r is not next(iter(m.members)):
                    continue                             # the others of a group stand round the first: the place of the birth is his
                there = r.where(1_000.0 * n)[0][:2]
                aside = abs((math.degrees(math.atan2(there[1] - y, there[0] - x)) - look + 180.0) % 360.0 - 180.0)
                out.append((math.dist(there, (x, y)), aside, m._seen((x, y), there)))
    return out


def test_a_small_one_is_born_in_the_games_ring_where_he_does_not_look():
    """The owner's note 72 of 28 December 2026: "small game seems to spawn close but out of range for bow". MEASURED in that session: 22
    rabbits, each born 81 to 119 m from him. READ DCR_SpawnChannel_Small: InnerRadius 2000, OuterRadius 8000."""
    for full in ("", "1"):                               # the owner plays with ALTA_ANIMALS_FULL=1
        for look in (0.0, 135.0, -90.0):
            born = small_births(look, full)
            assert len(born) > 20, (full, look, len(born))
            for far, aside, seen in born:
                assert N.SMALL["near"] - 1 <= far <= N.SMALL["far"] + 1, (full, look, far)       # the game's ring: 20 to 80 m
                assert aside >= N.SIDE or not seen, (full, look, far, aside)                     # OURS: nobody is seen to come
            assert sum(aside >= N.SIDE for _, aside, _ in born) > len(born) / 2, "in open land they come beside and behind him"
            print(f"  full={full or 0} look {look:.0f}: {len(born)} small ones, {min(b[0] for b in born) / 100:.0f} to "
                  f"{max(b[0] for b in born) / 100:.0f} m away, {sum(b[1] < N.SIDE for b in born)} of them in front behind a hill")


def test_the_look_comes_from_the_players_input_and_without_it_all_is_as_before():
    from types import SimpleNamespace
    with at_ease(**{**ON, "ALTA_ANIMALS_NEAR": "1", "ALTA_ANIMALS_FULL": "1"}):
        world, made = lands(new=True)
        small = next(m for m in world.life.managers if isinstance(m, N.Near) and m.word == "small")
        assert small.looks() is None, "no fight in this world: nobody knows where he looks"
        assert all(m.looks is None for m in world.life.managers if isinstance(m, N.Near) and m is not small), "large ones keep their rule"
        before = getattr(world, "_gameplay", None)
        try:
            world._gameplay = SimpleNamespace(server=SimpleNamespace(combat=None))
            assert small.looks() is None
            fight = world._gameplay.server.combat = combat.Combat(world, None)
            assert small.looks() is None, "no input yet: the 0 it begins with is not a look"
            fight.feed_input(0.0, 33.0)
            assert small.looks() == 33.0
            fight.joined(None)
            assert small.looks() is None, "the next game, before its first input"
        finally:
            world._gameplay = before
        # with the look not known a small one is born as before this day: past CLEAR, or behind a hill
        x, y, count = -306_000.0, -132_600.0, 0
        for n in range(60):
            x -= 2_500.0
            small.members.clear()
            small.births.clear()
            small._next = 0.0
            small.step(1_000.0 * n, x, y)
            for r in small.members:
                if getattr(r.mover, "troop", None) or r is not next(iter(small.members)):
                    continue
                there = r.where(1_000.0 * n)[0][:2]
                count += 1
                assert math.dist(there, (x, y)) >= N.CLEAR - 1 or not small._seen((x, y), there)
        assert count > 5
        print(f"  without a look: {count} small ones in 60 looks, each past {N.CLEAR / 100:.0f} m or behind a hill")


def straight_on(speed, seed, seconds=600.0):
    """He goes straight on and looks ahead -> (how many small ground animals he had in his picture within 60 m, the births as
    (how far, degrees beside his way, in plain sight))."""
    way = 75.0
    c, s = math.cos(math.radians(way)), math.sin(math.radians(way))
    with at_ease(**{**ON, "ALTA_ANIMALS_NEAR": "1", "ALTA_ANIMALS_FULL": "1"}):
        world, made = lands(new=False)
        world.room_bits = None
        near = [m for m in world.life.managers if isinstance(m, N.Near)]
        for m in near:
            m.rng = random.Random(f"{seed} {m.word}")
        small = next(m for m in near if m.word == "small")
        small.looks = lambda: way
        known, met, born = set(), set(), []
        for n in range(int(seconds / .25)):
            clock, x, y = n * .25, -306_000.0 + speed * n * .25 * c, -132_600.0 + speed * n * .25 * s
            for m in near:
                m.step(clock, x, y)
            for r in small.members:
                if r not in known and r is next((q for q in small.members if q.mover.herd is r.mover.herd), None):
                    bx, by = next((b[1], b[2]) for b in reversed(small.births) if b[3] == "small")
                    born.append((math.dist((bx, by), (x, y)), small._beside(way, (x, y), (bx, by)), small._seen((x, y), (bx, by))))
                known.add(r)
                if r.spawn.recipe.startswith(("rabbit", "fox", "raccoon", "tortoise")):
                    at = r.where(clock)[0][:2]
                    if math.dist(at, (x, y)) <= 6_000.0 and small._beside(way, (x, y), at) <= 45.0 and small._seen((x, y), at):
                        met.add(r)
    return len(met), born


def test_who_runs_straight_on_meets_small_ones_too():
    """All that is born beside and behind somebody who runs stays behind him: with that alone these four walks met one
    between them (the review of 28 December)."""
    met, born = 0, []
    for seed in range(4):
        count, more = straight_on(600.0, seed)
        met, born = met + count, born + more
    ahead = [b for b in born if b[0] >= N.CLEAR - 1]
    print(f"  four times ten minutes at 6 m/s: {met} small ground animals within 60 m in his picture; {len(born)} births, {len(ahead)} far ahead of him")
    assert met >= 4 and 5 < len(ahead) < len(born), (met, len(ahead), len(born))
    for far, aside, seen in born:
        if far >= N.CLEAR - 1:
            assert far <= N.CLEAR * 1.35 + 1 and aside <= N.WEDGE + 1, (far, aside, "only on his way")
        else:
            assert N.SMALL["near"] - 1 <= far <= N.SMALL["far"] + 1 and (aside >= N.SIDE - 1 or not seen), (far, aside, "nobody is seen to come near him")


def test_no_hunter_for_a_new_one_and_off_is_as_before():
    _, _, met, _ = walk(300, 300)
    assert not any(name.startswith(("coyote", "wolf", "bear", "boar", "cougar", "jaguar", "bobcat")) for name in ground_ones(met))
    with at_ease(**{**ON, "ALTA_ANIMALS_NEAR": ""}):
        world, _ = lands()
        assert not any(isinstance(m, N.Near) for m in world.life.managers)


def test_far_behind_they_are_taken_away():
    with at_ease(**{**ON, "ALTA_ANIMALS_NEAR": "1"}):
        world, _ = lands(new=True)
        m = next(m for m in world.life.managers if isinstance(m, N.Near) and m.word == "large")
        for n in range(400):
            m.step(n * 1.0, -306_000.0, -132_600.0)
        there = list(m.members)
        assert there
        for n in range(400, 440):
            m.step(n * 1.0, -346_000.0, -132_600.0)
        assert not any(r in m.members for r in there) and not {r for _, r in world.life.grid.near(-306_000.0, -132_600.0, 20_000.0)} & set(there)


def full_walk(speed, seconds=600, seed_at=((-306_000.0, -132_600.0, math.pi), (-250_000.0, -60_000.0, 0.5)), night=False, before=None, **more):
    """(groups of large ones born, of hunters, of small ones, the most at once) over two ways; without ALTA_ANIMALS_FULL too."""
    large = small = most = hunters = 0
    for x, y, way in seed_at:
        with at_ease(**{**ON, "ALTA_ANIMALS_NEAR": "1", "ALTA_ANIMALS_FULL": "1", **more}):
            world, made = lands(new=False, night=night)
            world.room_bits = None
            if before:
                before(world)
            near, seen = [m for m in world.life.managers if isinstance(m, N.Near)], {}
            packs = set()
            for n in range(int(seconds / .25)):
                x, y = x + speed * .25 * math.cos(way), y + speed * .25 * math.sin(way)
                for m in near:
                    m.step(n * .25, x, y)
                    herds = {r.mover.herd for r in m.members}
                    seen.setdefault(m.word, set()).update(herds)
                    most = max(most, len(herds))
                    if hasattr(m, "packs"):
                        here = m.packs & herds
                        packs |= here
                        assert len(here) <= N.PACKS
            large += len(seen["large"]) + len(seen.get("hunters", ()))
            small += len(seen["small"])
            hunters += len(packs)
    return large, hunters, small, most


def test_full_there_are_more_and_hunters_among_them():
    for speed in (0, 500, 1_000):
        old, new = full_walk(speed, ALTA_ANIMALS_FULL="0"), full_walk(speed)
        print(f"  {speed / 100:.0f} m/s: large {old[0]} before, {new[0]} now, {new[1]} of them hunters; small {old[2]}, {new[2]}; at once {new[3]}")
        assert new[0] > old[0] and new[3] <= N.FULL and 0 < new[1] < new[0] / 2, (speed, old, new)


def test_full_a_new_one_meets_no_hunter():
    def fresh(world):
        world.animal_lands.start.new = True
    assert full_walk(500, before=fresh)[1] == 0


def test_the_shares_are_the_games():
    with at_ease(**ON):
        _, made = lands()
        assert abs(made.hunters_share({"tier": 1}) - 1 / 3) < 1e-9 and made.hunters_share({"tier": 3, "night": True}) == 0.5


def test_a_night_of_ancient_trees_has_its_own_hunters():
    from types import SimpleNamespace
    from ds.world import ancient_trees as A
    with at_ease(**{**ON, "ALTA_GROVE_RARES": "1", "ALTA_RARE_BODIES": "mesh,skin"}):
        world, made = lands(night=True)
        made.is_new = lambda: False
        event = A.AncientTrees.__new__(A.AncientTrees)
        event.phase, event.middle = "on", (0.0, 0.0, 0.0)
        world.world_events = SimpleNamespace(events=[event])
        assert made.in_grove(1_000.0, 0.0) and not made.in_grove(A.GROVE + 100.0, 0.0)
        made.land.facts = lambda x, y: {"tier": 2, "night": True, "biome": {"forest"}, "height": 100.0, "slope": 2.0, "zone": "klamath", "waterside": ""}
        born = [made.grove_party(0.0, 0.0) for _ in range(4_000)]
        kinds = {b[0] for b in born if b}
        assert {"bear_tier3", "wolf_tier3", "boar_tier3"} <= kinds and not any(k.startswith(("deer", "elk", "coyote", "doe")) for k in kinds), kinds
        bears = sum(b[0].startswith("bear") for b in born if b)
        assert 0.05 < bears / len(born) < 0.10, bears                # READ 10 of 135 in a wood
        made.odds = 1_000.0
        kinds = {b[0] for b in (made.grove_party(0.0, 0.0) for _ in range(500)) if b}
        assert {"bear_albino_rare_spawn", "boar_giant_boar_rare_spawn", "dire_wolf_feral_rare_spawn"} <= kinds, kinds
        event.phase = "ends"
        assert not made.in_grove(0.0, 0.0)
    with at_ease(**ON):
        assert not made.in_grove(0.0, 0.0)


if __name__ == "__main__":
    run(globals())
