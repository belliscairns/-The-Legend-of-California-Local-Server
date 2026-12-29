"""Outlanders (ds/world/outlanders.py): who they are, where they stand, the arrow that flies, the draw.

The fights are played over the real land with the real bandit_fight.Fighters; the visits with the whole server and the
settings of run_everything.bat. "Test Rider" stands for the player. Standalone: python tests/test_outlanders.py [names]

The last test compares with the folder the swarm began from (emulator_out/swarm12/base): with every switch of this file
off the server sends the same bytes and mans every place with the same men. The folder is looked for beside the swarm's
copies and, after the merge, from the project's folder; --base PATH names another. Without it the comparison is not made
and the test says so; the part that needs no base (nothing is hung on a fight, no place has another tier) always runs."""
import functools
import hashlib
import json
import math
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else HERE
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
# .../swarm12/w1/copy -> .../swarm12/base; after the merge .../alta-local-server -> .../emulator_out/swarm12/base
BASES = ([Path(sys.argv[sys.argv.index("--base") + 1])] if "--base" in sys.argv else
         [HERE.parents[1] / "base", HERE.parent / "emulator_out" / "swarm12" / "base"])
BASE = next((b for b in BASES if (b / "ds").is_dir()), BASES[0])

MINE = ("ALTA_OUTLANDER_PLACES", "ALTA_OUTLANDER_MAP", "ALTA_OUTLANDER_ARROWS", "ALTA_OUTLANDER_DRAW",
        "ALTA_OUTLANDER_STRING")
ALL = {"ALTA_OUTLANDER_PLACES": "1", "ALTA_OUTLANDER_MAP": "1", "ALTA_OUTLANDER_ARROWS": "fly,thud", "ALTA_OUTLANDER_DRAW": "1",
       "ALTA_OUTLANDER_STRING": "word,graph"}
FRAME = 0.016


def leaves_no_setting(test):
    """For a test that starts whole servers. tests/test_persistence.py's One puts the start file's settings into the
    process and leaves them there, and test_camps.started takes ALTA_WORLD_PACKETS away; a fight of a later test was then
    another fight (the checker counted 25 pairs of arrows where the note said 29: the 25 were counted after the
    save-and-load test in the same process)."""
    @functools.wraps(test)
    def one():
        before = dict(os.environ)
        try:
            test()
        finally:
            for k in set(os.environ) - set(before):
                del os.environ[k]
            os.environ.update(before)
    return one


class env:
    """These settings and no other ALTA_OUTLANDER setting for the block; afterwards each of them is as it was."""

    def __init__(self, **values):
        self.values = values

    def __enter__(self):
        self.before = {k: os.environ.get(k) for k in (*MINE, *self.values)}
        for k in MINE:
            os.environ.pop(k, None)
        os.environ.update(self.values)

    def __exit__(self, *_):
        for k, v in self.before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def start_file() -> dict:
    """What run_everything.bat sets of this file's switches (tests/test_camps.py reads the file the same way)."""
    import re
    text = (HERE / "switches/base_switches.bat").read_text(encoding="utf-8")
    return {k: v for k, v in re.findall(r'^set "(ALTA_\w+)=(.*?)"', text, re.M) if k.startswith("ALTA_OUTLANDER")}


def started_without_mine(**more):
    """test_camps.started, the whole server with the start file's settings, but with none of this file's switches unless
    `more` names it. Since 25 December run_everything.bat sets five of them itself, so "the start file's settings" no
    longer means "without the switch": a case that says so has to take them out."""
    from test_camps import started
    g = started(**more)
    for k in MINE:
        if k not in more:
            g.extra.pop(k, None)
    return g


def fight(*men, seed=1, **settings):
    """A fight on the open land: (the Fight of tests/test_bandit_fight.py, what this file hung on it)."""
    from test_bandit_fight import OPEN, Fight
    from ds.world import outlanders as O
    f = Fight(OPEN, *men, seed=seed)
    f.world.health.current = f.world.health.maximum = 1e6
    return f, O.join(f.them)


def arrows_of(f):
    from ds.world import loot
    return [t for t in f.world.things.values() if t.key == loot.BAG_CARRIER]


# --- who they are ----------------------------------------------------------------------------------------------------
def test_who_they_are():
    """The numbers the server fights with are the game's own (READ in its recipes), and the names this file uses exist."""
    from ds.world import bandit_fight, bandits, combat, encounters, outlanders as O, people, sound, spawns, tracer
    row = bandits.table()["bandit_bow"] if "bandit_bow" in bandits.table() else bandits.table()[people.find("bandit_bow", spawns.RECIPES)]
    assert (row["damage"], row["speed"], row["near"], row["far"], row["at_far"]) == (30, 6000, 6000, 8000, 0.5), row
    assert row["pause"] == [1.75, 3.5]
    person = next(p for p in people.table()["by_guid"].values() if p.get("name") == "AIAgent_Bow.Name")
    assert person["health"] == 70 and person["gun"] == "bow" and person["stance"] == "bow"
    look = person["look"]["male"]
    assert look.endswith("ALD_BowEnemy_T1") and "Outlander" in json.dumps(people.table()["looks"][look]), "he wears the Outlanders' own clothes"
    assert bandit_fight.MELEE["bandit_bow"] == 50.0 and combat.LOOT_TABLES["bow"] == "LootTable_BowEnemy"
    assert encounters.MEN[1] == ("bandit_bow",), "who comes in land of danger 1"
    assert combat.GRAVITY == 980 and people.number_of(tracer.ARROWS[O.MESH]) is not None
    for name in (O.DRAW_SOUND, O.THUD):
        assert sound.number_of(name) is not None and sound.number_of(name)[1] is None, name + " is a sound of the game's dictionary"
    assert (O.NAME, O.NAMES, O.TIER, O.DRAW_TIME, O.IN_GROUND) == ("Outlander", "Outlanders", 1, 0.19, 5.0)
    print("health 70, arrow 30 at 60 m a second, half from 60 to 80 m, blow 50, their own loot and clothes: OK")


def test_the_words_of_the_switches():
    from ds.world import outlanders as O
    with env():
        assert not O.places() and not O.on_map() and O.arrow_parts() == set() and not O.draws() and not O.fights()
        assert O.string_parts() == set()
    for word, want in (("1", {"fly"}), ("fly", {"fly"}), ("fly,thud", {"fly", "thud"}), ("thud", set()), ("0", set()), ("nonsense", set())):
        with env(ALTA_OUTLANDER_ARROWS=word):
            assert O.arrow_parts() == want, word
    for word, want in (("1", {"word"}), ("word", {"word"}), ("word,graph", {"word", "graph"}), ("graph", set()), ("0", set()), ("x", set())):
        with env(ALTA_OUTLANDER_STRING=word):
            assert O.string_parts() == want and O.fights() == bool(want), word
    print("a thud alone is nothing, the bit alone is nothing: OK")


# --- where they stand ------------------------------------------------------------------------------------------------
def places_622():
    from ds.world import outposts, zones
    from ds.world.outposts import Outposts
    start = (-282_037.53, -89_212.23, 14.8)
    return Outposts(outposts.table(), zones.Zones.load(start), start).places


def test_their_places():
    """World 622: six strongholds and eleven hideouts are theirs. Without the switch gun men of other factions stand in
    them; with it bow men only, in the numbers of a tier 1 place. No other place changes."""
    from ds.world import hideouts, outlanders as O, townsfolk
    rows, places = townsfolk.layouts(), places_622()
    theirs = [p for p in places if O.home(p)]
    sizes = [rows[p.kind].get("size", "micro") for p in theirs]
    assert (sizes.count("medium"), sizes.count("small"), sizes.count("micro")) == (1, 5, 11), sizes
    assert not any(O.home(p) for p in places if p.what == "outpost")
    with env(ALTA_HIDEOUTS="1"):
        before = {p.key: [(q.what, q.key, q.at, q.yaw) for q in townsfolk.posts_of(p, None)] for p in places}
    with env(ALTA_HIDEOUTS="1"):
        assert all(O.tier(p) == p.tier and O.map_tier(p) == p.tier for p in places)
        strangers = sum(q[1] != "bandit_bow" for p in theirs for q in before[p.key] if q[0] == "guard")
        assert strangers > 50 and all(p.tier > 1 for p in theirs), "today the land there has danger 3 and 4"
    with env(ALTA_OUTLANDER_PLACES="1", ALTA_HIDEOUTS="1"):
        men = 0
        for p in places:
            after = [(q.what, q.key, q.at, q.yaw) for q in townsfolk.posts_of(p, None)]
            if not O.home(p):
                assert after == before[p.key], p.key
                continue
            guards = [q for q in after if q[0] == "guard"]
            size = rows[p.kind].get("size", "micro")
            assert guards and all(q[1] == "bandit_bow" for q in guards), p.name
            assert len(guards) <= max(townsfolk.VISITORS[size], hideouts.MEN_EASY[1]), (p.name, len(guards))
            men += len(guards)
        assert O.map_tier(theirs[0]) == theirs[0].tier, "the map has its own switch"
    with env(ALTA_OUTLANDER_MAP="1"):
        from ds.world import map_places
        assert all(O.map_tier(p) == 1 for p in theirs) and 1 in map_places.TIERS
        assert all(O.map_tier(p) == p.tier and O.tier(p) == p.tier for p in places if not O.home(p))
        assert O.tier(theirs[0]) == theirs[0].tier
    print(f"17 places of theirs in world 622: {strangers} men of other factions today, {men} Outlanders with the switch: OK")


def test_the_diamond_of_their_place():
    """ALTA_OUTLANDER_MAP, the form itself (tests/test_map_places.py's own harness): the diamond of a found place of theirs
    names the thing that says its size and danger 1; without the switch that of the land's danger, as before."""
    import test_map_places as T
    from ds.world import map_places as M, outlanders as O
    names = {}
    for word in ("", "1"):
        with env(**({"ALTA_OUTLANDER_MAP": word} if word else {})):
            ds, world, known = T.fresh(ALTA_MAP_PLACES="places")
            made = M.joined(ds)
            theirs = next(p for p in known.places if p.kind == "PrimitiveCaveCamp")
            other = next(p for p in known.places if not O.home(p) and p.what != "outpost" and p.tier == theirs.tier
                         and made.sizes.get(p.kind) == made.sizes.get(theirs.kind))
            assert theirs.tier == 4 and O.home(theirs)
            for place in (theirs, other):
                known.found["poi"].append(place.key)
                T.Run(ds, place.at).go(6)
                number, state, key = made.marks[place.key]
                info = world.producer.entities[T.values(world.producer.entities[number], M.STRONGHOLD)[4].entity_id]
                names[word, place is theirs] = (state, key, T.values(info, M.INFO)[2].netid, T.values(info, M.INFO)[1].netid)
        for name in T.NAMES:
            os.environ.pop(name, None)
    size = M.SIZE_NUMBER["small"]
    assert names["", True] == names["", False] == ("found", ("small", 4), M.TIERS[4], size), names
    assert names["1", False] == names["", False], "no other place changes"
    assert names["1", True] == ("found", ("small", 1), M.TIERS[1], size), names
    print("the diamond of Cave Camp names danger 1 with the switch and danger 4 without; another stronghold beside it keeps its own: OK")


# --- the arrow ---------------------------------------------------------------------------------------------------------
def test_the_arrow_flies_an_arc():
    """One Outlander 20 m away: his arrow is a thing in the world that leaves him, rises and falls, and never jumps."""
    from test_combat import at_ease
    from ds.world import outlanders as O, tracer
    with at_ease(), env(ALTA_OUTLANDER_ARROWS="fly"):
        f, band = fight(("bandit_bow", 2000, 0, 180))
        f.world.room_bits = None
        seen, most, ends = {}, 0, []
        for _ in range(round(40 / FRAME)):
            f.go(FRAME)
            now = arrows_of(f)
            most = max(most, len(now))
            for t in now:
                seen.setdefault(t.number, []).append((f.world.clock, t.place, t.entity.rotation, f.them.minds[f.men[0].number].eye()))
            if len(seen) >= 4 and not now:
                break
        assert band is not None and band.flown >= 3 and band.failed == 0, (band and band.flown, f.them.shots)
        assert band.flown == f.them.shots, "one arrow for each shot"
        assert most <= O.MOST
        for number, track in seen.items():
            flying = [row for row in track if row[0] - track[0][0] <= 0.25]
            assert math.dist(track[0][1], track[0][3]) < 250, ("it leaves him, at the height of his eye", math.dist(track[0][1], track[0][3]))
            steps = [math.dist(a[1], b[1]) / max(1e-6, b[0] - a[0]) for a, b in zip(flying, flying[1:]) if b[1] != a[1]]
            assert steps and max(steps) < 6000 * 1.35, max(steps)                    # 60 m a second, never a jump
            pitch = [-row[2][2] for row in track if row[2]]
            assert pitch[0] > pitch[-1], "the tip sinks as it flies"
            yaw = track[0][2][1] - tracer.ARROW_TURN
            eye = track[0][3]
            to_him = math.degrees(math.atan2(f.me[1] - eye[1], f.me[0] - eye[0]))
            assert abs((yaw - to_him + 180) % 360 - 180) < 12, ("it points from him at the player", yaw, to_him)
            ends.append(math.dist(track[-1][1], f.me))
        assert min(ends) < 400, "the arrows end at or near the player"
        from ds.world import loot, people
        one = f.world.bits_of(loot._spawn(loot.BAG_CARRIER, loot.placed(people.number_of(tracer.ARROWS[O.MESH])), (0, 0, 0), 0))
        print(f"  {band.flown} arrows, {band.struck} in the player, {band.fallen} in the ground; one arrow is {one} bits of a message, {O.MOST} at most: {one * O.MOST}")
        assert one * O.MOST < 4000
    print("the arrow leaves him, flies the arc and ends at the player or in the ground: OK")


def test_the_arrow_is_on_his_string_while_he_draws():
    """With "hold" the thing is in the world for the whole draw, close to him, and the same thing flies then."""
    from test_combat import at_ease
    from ds.world import outlanders as O
    with at_ease(), env(ALTA_OUTLANDER_ARROWS="fly,hold", ALTA_OUTLANDER_DRAW="1"):
        f, band = fight(("bandit_bow", 1500, 0, 180))
        f.world.room_bits = None
        seen = {}
        for _ in range(round(30 / FRAME)):
            f.go(FRAME)
            for t in arrows_of(f):
                seen.setdefault(t.number, []).append((f.world.clock, t.place, t.number in band.held.values(), f.them.minds[f.men[0].number].eye()))
        flown = [rows for rows in seen.values() if any(not held for _, _, held, _ in rows)]
        assert band.flown >= 3 and band.failed == 0, (band.flown, band.failed)
        for rows in flown:
            still = [row for row in rows if row[2]]
            assert still and still[-1][0] - still[0][0] >= O.DRAW_TIME - 0.1, "there before it flies"
            assert all(math.dist(row[1], row[3]) < 250 for row in still)
        for t in arrows_of(f):
            band.away(t.number)
        f.them.joined()
        assert not band.held and not arrows_of(f), "the next game begins without them"
    print("the arrow is on his string while he draws: OK")


def test_the_arrow_can_be_dodged_and_goes_again():
    """Who stands is hit and the arrow ends in him for a moment; who walks aside is missed and it stays in the ground for 5 s.
    The dice are not touched: the same fight has the same hits with and without the arrow."""
    from test_combat import at_ease
    from ds.world import outlanders as O
    men = (("bandit_bow", 2000, 0, 180),)
    with at_ease():
        with env():
            plain, none = fight(*men, seed=3)
            plain.go(40)
        with env(ALTA_OUTLANDER_ARROWS="fly,thud"):
            f, band = fight(*men, seed=3)
            f.go(40)
            assert none is None and (f.them.shots, f.them.hits) == (plain.them.shots, plain.them.hits), "the arrow throws no dice"
            assert band.struck == f.them.hits and band.struck + band.fallen <= band.flown and band.struck >= 2
            g, aside = fight(*men, seed=3)
            heard = []
            from ds.world import sound
            real, sound.play = sound.play, lambda world, name, place=None, after=0.0: heard.append((name, place)) or True
            try:
                for n in range(40):
                    g.go(1.0, (0.0, 300.0 if n % 4 < 2 else -300.0))
            finally:
                sound.play = real
            assert aside.fallen >= 3 and aside.struck < band.struck, (aside.fallen, aside.struck, band.struck)
            thuds = [place for name, place in heard if name == O.THUD]
            assert len(thuds) == aside.fallen and all(abs(p[2] - g.ground(p[0], p[1])) < 60 for p in thuds), "it is heard where it falls"
            g.world.health.current = 0.0                 # nobody shoots at who lies there: the last arrows go by themselves
            g.go(O.IN_GROUND + 1.5)
            assert not aside.arrows and not arrows_of(g), "after 5 s in the ground it is gone"
            print(f"  standing: {band.struck} of {band.flown} in the player; walking aside: {aside.struck} of {aside.flown}, {aside.fallen} in the ground")
    print("standing he is hit, walking aside the arrows fall behind him and are gone after 5 s: OK")


def test_no_room_no_arrow_and_the_shot_still_counts():
    """The refusal: when the message has no room for another thing, there is no arrow, and the shot is what it was."""
    from test_combat import at_ease
    with at_ease(), env(ALTA_OUTLANDER_ARROWS="fly"):
        f, band = fight(("bandit_bow", 1500, 0, 180), seed=2)
        f.world.room_bits = 1                            # no room at all
        f.go(25)
        assert f.them.shots >= 3 and band.flown == 0 and band.failed >= 3 and not arrows_of(f)
        assert f.them.hits >= 1, "the arrow that could not be shown still hits"
    print("no room in the message: no arrow, and the fight goes on: OK")


# --- the draw --------------------------------------------------------------------------------------------
def shots_and_draws(men, seconds, seed, **settings):
    """[(time, who)] of every arrow loosed and [(time, place)] of every draw that was heard."""
    from ds.world import outlanders as O, sound
    with env(**settings):
        f, band = fight(*men, seed=seed)
        loosed, drawn = [], []
        inner = f.them.fire
        base = inner.base if hasattr(inner, "base") else inner

        def count(mind, feet, now):
            loosed.append((now, mind.thing.number, mind.gun))
            return base(mind, feet, now)
        if hasattr(inner, "base"):
            inner.base = count
        else:
            f.them.fire = count
        real, sound.play = sound.play, lambda world, name, place=None, after=0.0: name != O.DRAW_SOUND or drawn.append(
            (world.clock, name, *min((math.dist(place, t.place), t.number) for t in f.men))) or True
        try:
            f.go(seconds)
        finally:
            sound.play = real
        return f, band, loosed, [d for d in drawn if d[1] == O.DRAW_SOUND]


def test_he_draws_before_he_looses():
    from test_combat import at_ease
    from ds.world import outlanders as O
    with at_ease():
        f, band, loosed, drawn = shots_and_draws((("bandit_bow", 1500, 0, 180),), 40, 1, ALTA_OUTLANDER_DRAW="1")
        assert len(loosed) >= 5 and len(drawn) >= len(loosed), (len(loosed), len(drawn))
        for when, _who, _gun in loosed:
            before = [when - t for t, *_ in drawn if t <= when]
            assert before and O.DRAW_TIME - 0.001 <= min(before) <= O.DRAW_HOLDS, (when, min(before) if before else None)
        assert all(far < 250 for _t, _n, far, _who in drawn), "it is heard from where he stands"
        # the refusal: a gun man is nobody of theirs: he does not draw and is not kept waiting
        f, band, loosed, drawn = shots_and_draws((("bandit_pistol_t2", 1200, 0, 180),), 20, 1, ALTA_OUTLANDER_DRAW="1")
        assert len(loosed) >= 5 and not drawn and band.draws == 0
        plain = shots_and_draws((("bandit_pistol_t2", 1200, 0, 180),), 20, 1)
        assert [round(t, 3) for t, *_ in plain[2]] == [round(t, 3) for t, *_ in loosed], "a gun man shoots when he always did"
    print("the draw is heard before every arrow, from where he stands; a gun man is left alone: OK")


def bow_word(entity, bits=False):
    """(the word his bow's script would tell now, as its number in the game's dictionary; the script's branch bits), as
    his script data for a message is made and as the writer lets it through (script_state.fitting_values leaves out what
    does not fit the recorded kind of a member); with `bits` how many bits the whole of it is."""
    from ds.world import outlanders as O, script_state
    entity.ds_lost(True)
    data = entity.ds_data(10_000)
    row = next(one for one in data.told[2] if one["script"] == O.BOW_SCRIPT)
    value = (script_state.fitting_values(row["state"], O.BOW_SCRIPT) or {}).get(O.HAND_STATE)
    return data.num_bits if bits else (getattr(value, "number", None), row["state"].get("branch_value", 0))


def test_the_word_of_the_bow_hand():
    """ALTA_OUTLANDER_STRING: "ADS" when he begins to draw, "Reload" when he looses, "Idle" 0.75 s later, in the bits of his
    script data; `graph` adds bit 76 and nothing else; without the switch his script data is what it was."""
    from test_combat import at_ease
    from ds.world import body_anim, outlanders as O, people, script_state, sim
    men = (("bandit_bow", 1500, 0, 180),)
    with at_ease():
        with env(ALTA_SOLID="people"):
            plain, none = fight(*men, seed=2)
            before = bow_word(plain.men[0].entity)
            plain.go(20)
            assert none is None and bow_word(plain.men[0].entity) == before == (None, people.GUNS["bow"].branch)
        shape = script_state.state_for(sim.ADIC_RECORDS[O.BOW_SCRIPT], 0)
        assert shape["branch_bits"] == 79 and O.HAND_GRAPH < 1 << shape["branch_bits"], "bit 76 is one of the script's 79"
        assert shape["var_members"] == 4 and shape["var_kinds"][O.HAND_STATE][1] == script_state.TEXT_KIND, "member 0 is a text"
        number = {word: body_anim.dictionary_number(word) for word in (O.DRAWN, O.RELOADS, O.RESTS)}
        assert None not in number.values() and len(set(number.values())) == 3, number
        for word, bit in (("word", 0), ("word,graph", O.HAND_GRAPH)):
            with env(ALTA_SOLID="people", ALTA_OUTLANDER_STRING=word, ALTA_OUTLANDER_DRAW="1"):
                f, band = fight(*men, seed=2)
                entity, seen, costs = f.men[0].entity, [], []
                bare = bow_word(entity, bits=True)
                for _ in range(round(25 / FRAME)):
                    f.go(FRAME)
                    now = band.words.get(f.men[0].number)
                    if not seen or seen[-1][1] != now:
                        told = bow_word(entity)
                        assert told == (number.get(now), people.GUNS["bow"].branch | (bit if now else 0)), (now, told)
                        seen.append((f.world.clock, now))
                        costs.append(bow_word(entity, bits=True))
                words = [word for _, word in seen]
                assert words[:4] == [None, O.DRAWN, O.RELOADS, O.RESTS] and band.failed == 0 and not band.mute, words
                assert all(a != b for a, b in zip(words, words[1:])) and band.told == len(words) - 1 >= 9
                for (t0, a), (t1, b) in zip(seen[1:], seen[2:]):
                    if (a, b) == (O.DRAWN, O.RELOADS):
                        assert O.DRAW_TIME - 0.001 <= t1 - t0 <= O.DRAW_HOLDS, (t0, t1)
                    elif (a, b) == (O.RELOADS, O.RESTS):
                        assert O.RECOVERY - 0.001 <= t1 - t0 <= O.RECOVERY + 2 * FRAME, (t0, t1)
                    else:
                        assert (a, b) == (O.RESTS, O.DRAWN), (a, b)
                assert f.them.shots == words.count(O.RELOADS) >= 3
                assert bare < min(costs[1:]) and max(costs) - bare < 120, ("the word is in the bits, and it is small", bare, costs)
                was = band.told                          # the refusal: a dead man is told nothing more
                entity.stance.play(people.STANDING["bow"][0], 1.0, f.world.producer.frame_index, stays=True)
                band._word(f.mind(), O.DRAWN)
                assert band.told == was
                band.joined()                            # the next game: nobody is left in his draw
                assert not band.words and bow_word(entity)[0] in (None, number[O.RESTS])
            print(f"  {word}: {band.told} words told for {f.them.shots} arrows; his script data is {max(costs)} bits each time, "
                  f"{max(costs) - bare} more than without a word")
        with env(ALTA_OUTLANDER_STRING="word", ALTA_OUTLANDER_DRAW="1"):      # the refusal: his script data is out of reach
            f, band = fight(*men, seed=2)
            f.go(12)
            assert f.them.shots >= 2 and band.told == 0 and band.mute and band.failed == 0 and bow_word(f.men[0].entity)[0] is None
        with env(ALTA_SOLID="people", ALTA_OUTLANDER_STRING="word", ALTA_OUTLANDER_DRAW="1"):
            f, band = fight(("bandit_pistol_t2", 1200, 0, 180), seed=1)   # the refusal: a gun man has no bow string
            f.go(12)
            assert f.them.shots >= 3 and band.told == 0 and not band.words
    print("the game is told ADS, Reload and Idle of his bow hand, and bit 76 only when asked; a dead man and a gun man nothing: OK")


# --- the whole server ----------------------------------------------------------------------------------------------------
def hideout_of_theirs(folk):
    from ds.world import outlanders as O, townsfolk
    rows = townsfolk.layouts()
    return next(p for p in folk.outposts.places if O.home(p) and rows.get(p.kind, {}).get("size") == "micro"
                and sum(q.what == "guard" for q in townsfolk.posts_of(p, None)) >= 2)


@leaves_no_setting
def test_a_visit_to_one_of_their_hideouts():
    """The whole server with the start file's settings and every switch of this file: bow men stand in their hideout, they
    draw, loose, the arrows are things of the world, the game is told the word of the bow hand, the place's diamond has
    the colour of danger 1, nothing fails; and the dead stay dead over a rejoin in the kept world."""
    from test_camps import go, guards, kill, started
    from test_map_places import values
    from ds.world import map_places, outlanders as O, progression
    with started(ALTA_WORLD_START="1", **ALL) as g:
        s, w = g.server, g.server.world
        folk = w.townsfolk
        place = hideout_of_theirs(folk)
        assert place.tier > 1 and O.tier(place) == 1
        go(g, place.at[0], place.at[1], 4.0, place.at[2])
        men = guards(folk, place.key)
        shown = [p for p in men if p.number in w.things]
        assert 2 <= len(men) <= 3 and shown and all(p.key == "bandit_bow" for p in men), [(p.key, p.number) for p in men]
        band = getattr(s.combat.bandits, "outlanders", None)
        assert band is not None, "bandit_fight.from_env hung this file on the fight"
        first = w.things[shown[0].number].place
        x, y = first[0] + 1200.0, first[1]
        for _ in range(45):
            go(g, x, y, 1.0, first[2])
            if band.flown >= 2 and band.draws >= 2:
                break
        assert band.flown >= 2 and band.draws >= 2 and band.failed == 0, (band.flown, band.draws, band.failed, s.combat.bandits.shots)
        assert band.told >= 4 and not band.mute, ("ALTA_SOLID of the start file gives the word a way to him", band.told)
        assert not s.world_errors and not [line for line in g.faults.lines if "OUTLANDER" in line or "could not be done" in line], g.faults.lines[-5:]
        # Checker: the map was looked for on the server, where it is not, and so never looked at. It is one of the world's managers.
        marks = next(m for m in w.life.managers if isinstance(m, map_places.MapPlaces))
        assert place.key in folk.outposts.found[place.what] and ("micro", 1) in marks.infos and ("micro", place.tier) not in marks.infos
        for _ in range(8):                               # a diamond waits until the game has what it names: the game's answer
            if place.key in marks.marks:
                break
            w.producer.arrived(w.producer.sent)
            g.play(seconds=0.5)
        number, state, key = marks.marks[place.key]
        info = w.producer.entities[values(w.producer.entities[number], map_places.STRONGHOLD)[4].entity_id]
        assert (state, key) == ("found", ("micro", 1)) and values(info, map_places.INFO)[2].netid == map_places.TIERS[1], "the colour of danger 1"
        assert map_places.TIERS[1] != map_places.TIERS[place.tier] and not s.world_errors
        used = w.used_bits()
        kill(g, shown[0].number)
        g.play(seconds=0.5)
        s.end_join()                                     # the game leaves; the world is kept
        progression.from_env(s)
        s.combat.joined(s.body_anim)                     # the next game is in (server._join_kept_world)
        assert not band.arrows and not band.drawn, "nothing of the fight before is left"
        assert w.townsfolk is folk and sum(p.gone for p in guards(folk, place.key)) == 1, "the dead one is still dead"
        assert getattr(s.combat.bandits, "outlanders", None) is band and s.combat.bandits.fire.names().count("outlander draw") == 1
        print(f"  {len(men)} Outlanders at {place.kind}; {band.flown} arrows, {band.draws} draws, {band.told} words of the bow hand; "
              f"the world used {used} bits of a message")
    print("their hideout is theirs, the fight runs in the whole server, and a rejoin finds it clean: OK")


@leaves_no_setting
def test_jobs_intel_and_chests_follow_who_lives_there():
    """Checker: ALTA_OUTLANDER_PLACES changed who stands in their places but not what else asks for a place's danger: jobs of
    danger 3 and 4 led to bow men, jobs of danger 1 never to the Outlanders' own places, the bunker's intel lay there, and
    the chests were those of danger 4. The whole server, the start file's settings; one job is played to its end.
    25 December: the start file sets ALTA_OUTLANDER_PLACES itself now, so both cases begin from its settings without
    this file's switches (started_without_mine): the one with the switch adds that one alone, the other is "as before"."""
    from collections import Counter
    from test_camps import go, guards, kill
    from test_town_chests import standing
    from ds.world import outlanders as O, town_chests, townsfolk

    def jobs_of(g, danger, many=12):
        jobs, folk, out = g.server.jobs, g.server.world.townsfolk, []
        jobs.tier, jobs.current, jobs.rest_until = danger, None, -1
        for _ in range(many):
            job = jobs._make("bounty_camp", danger, "test", g.server.world.player.position[:2], [])
            if job:
                place = next(p for p in folk.outposts.places if p.key == job.poi)
                out.append((job, place, Counter(q.key for q in townsfolk.posts_of(place, folk.ground) if q.what == "guard")))
        return out

    seen = {}
    for word in ("1", ""):
        with started_without_mine(ALTA_BANDITS="0", **({"ALTA_OUTLANDER_PLACES": word} if word else {})) as g:
            s, w = g.server, g.server.world
            assert O.places() == bool(word) and not O.on_map() and not O.fights(), "this switch alone, or none of this file's"
            folk, chests = w.townsfolk, w.town_chests
            theirs = [p for p in folk.outposts.places if O.home(p)]
            fort = next(p for p in theirs if p.kind == "PrimitiveFort")
            camp = next(p for p in theirs if p.kind == "PrimitiveCaveCamp")
            assert fort.tier == camp.tier == 4 and len(theirs) == 17
            w.player_moved((fort.at[0] + 9000, fort.at[1], fort.at[2]))
            g.play(seconds=1.0)
            rows = {danger: jobs_of(g, danger) for danger in (1, 3, 4)}
            assert all(len(rows[danger]) >= 8 for danger in rows), {d: len(r) for d, r in rows.items()}
            for danger, name in ((3, "Syndicate"), (4, "LegionSangre")):
                for job, place, men in rows[danger]:
                    assert job.target == name and place.tier == danger
                    assert "bandit_bow" not in men, ("a job of another faction never leads to bow men", word, danger, place.name, men)
            at_theirs = {danger: sum(O.home(place) for _, place, _ in rows[danger]) for danger in rows}
            intel = [p for p in w.bunker.strongholds() if O.home(p)]
            spot = standing(g, camp, "main")
            box = s.loot.boxes[spot.number]
            seen[word] = (at_theirs, len(intel), len(w.bunker.strongholds()), box.tier, sorted(box.stats), chests.needs(camp),
                          Counter(one.sort for one in chests.spots[camp.key]))
            if word:
                assert at_theirs[3] == at_theirs[4] == 0, ("no job of another faction leads to bow men", at_theirs)
                assert at_theirs[1] >= 6, ("near their fort a job of danger 1 names their places", at_theirs)
                for job, place, men in rows[1]:
                    assert job.target == "Outlander" and set(men) == {"bandit_bow"} and 2 <= job.count <= sum(men.values()), (place.name, job.count, men)
                assert not intel and len(w.bunker.strongholds()) >= 3 * 3, "the bunker still has strongholds of danger 4 for its intel"
                assert (box.tier, chests.needs(camp)) == (1, town_chests.UNLOCK[1]["small"]) and "POI_Enemy_Visitor" in box.stats
                job, place, men = next(row for row in rows[1] if O.home(row[1]) and row[0].count <= 3)
                s.jobs.offers = {"test": [job]}
                s.jobs.take(job)
                go(g, place.at[0], place.at[1], 5.0, place.at[2])
                killed = 0
                while s.jobs.current is job and killed < 10:
                    shown = [p for p in guards(folk, place.key) if p.number in w.things]
                    assert shown and all(p.key == "bandit_bow" for p in shown), (place.name, job.done, job.count)
                    kill(g, shown[0].number)
                    killed += 1
                    assert job.done == killed
                    g.play(seconds=1.0)
                assert s.jobs.current is None and killed == job.count and s.jobs.finished == 1 and not s.jobs.mine
                print(f"  near Fort Grizzly: {at_theirs[1]} of {len(rows[1])} jobs of danger 1 name their places, none of danger 3 or 4; "
                      f"the job at {place.name} is done with {killed} Outlanders")
            else:
                assert at_theirs[1] == 0 and at_theirs[4] >= 1, ("as before: their places are of the land's danger", at_theirs)
                assert len(intel) == 6 and (box.tier, chests.needs(camp)) == (4, town_chests.UNLOCK[4]["small"]) and "POI_Enemy_Bandit" in box.stats
            assert not s.world_errors
    assert seen["1"][2] == seen[""][2] - 6 and seen["1"][6] != seen[""][6], seen
    print(f"  Cave Camp's chest: tier {seen['1'][3]} and {seen['1'][5]} guards to defeat with the switch, tier {seen[''][3]} and {seen[''][5]} without; "
          f"strongholds with intel {seen['1'][2]} and {seen[''][2]}")
    print("jobs, the bunker's intel and the chests ask who lives in a place: OK")


@leaves_no_setting
def test_saved_and_left_in_the_middle_of_a_fight():
    """Checker: the save-and-load test below has no fight. Here the server is left with arrows in the world and started
    again from its file, every switch on: no arrow is saved as a thing, and the fight goes on in the new server."""
    from test_camps import ON, guards
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    from ds.world import loot, outlanders as O
    more = {k: v for k, v in ON.items() if k not in ("ALTA_SPAWNS", "ALTA_LOOT")}
    more.update(ALTA_SAVE_WORLD="1", ALTA_WORLD_START="1", **ALL)

    def stones(world):
        return {n for n, t in world.things.items() if t.key == loot.BAG_CARRIER}
    with Clock() as clock:
        v = One("outlanders-fight", clock, **more).join(seconds=2.0)
        folk = v.world.townsfolk
        place = hideout_of_theirs(folk)
        v.play((place.at[0], place.at[1], place.at[2]), 4.0)
        first = v.world.things[next(p.number for p in guards(folk, place.key) if p.number in v.world.things)].place
        spot = (first[0] + 1200.0, first[1], first[2])
        band = v.s.combat.bandits.outlanders
        for _ in range(240):
            v.world.health.current = 100.0
            v.play(spot, 0.25)
            if band.fallen >= 1 and any(a.fell for a in band.arrows.values()):
                break
        mine = set(band.arrows)
        lay = [v.world.things[n].place for n in mine]
        assert mine and mine <= stones(v.world) and band.failed == 0, "an arrow lies in the ground as he leaves"
        v.leave()
        assert not v.s.world_errors
        w = One("outlanders-fight", clock, **more).join(seconds=0.5)
        again = w.s.combat.bandits.outlanders
        assert again is not band and not again.arrows and not again.drawn and not again.words
        w.play(spot, 0.25)                                 # back where he stood: what lies about there is in the world again
        near = [t.place for n, t in w.world.things.items() if n in stones(w.world) and min(math.dist(t.place, p) for p in lay) < 100.0]
        assert again.flown == 0 and not near, ("no arrow came back out of the file", near)
        for _ in range(60):
            w.world.health.current = 100.0
            w.play(spot, 0.5)
            if again.flown >= 3:
                break
        assert again.flown >= 3 and again.failed == 0 and not w.s.world_errors and not w.s.errors, (again.flown, again.failed)
        assert all(p.key == "bandit_bow" for p in guards(w.world.townsfolk, place.key))
        w.leave()
    for k in MINE:
        os.environ.pop(k, None)
    print(f"  left with {len(mine)} arrow(s) in the world; the new server has none of them and {again.flown} new ones fly")
    print("saved and left in the middle of a fight: no arrow is kept, and the fight goes on after the new start: OK")


@leaves_no_setting
def test_a_second_join_in_the_middle_of_a_flight():
    """Checker: tests/test_world_start.py looks for a left-over arrow by the word "arrow" in a thing's key, and an Outlander's
    arrow is a thing with the key of a stone. Its r2 case here: the game goes while an arrow is in the air, the world runs
    alone for 12 s, the game comes back."""
    import test_world_start as K
    from ds.world import bandits as B, loot
    on = {k: v for k, v in ALL.items() if k not in ("ALTA_OUTLANDER_PLACES", "ALTA_OUTLANDER_MAP")}

    def stones(world):
        return {n for n, t in world.things.items() if t.key == loot.BAG_CARRIER}
    with K.Seeded(), K.Clock() as clock:
        v = K.One("outlanders-r2", clock, ALTA_SPAWNS="bandit_bow+@1700,0,0,180;bandit_bow+@1900,-300,0,180", ALTA_BANDITS="1",
                  ALTA_BANDITS_FIGHT="1", ALTA_SOUNDS="1", ALTA_SOLID="1", **K.KEPT, **on)
        v.join()
        s, world = v.s, v.world
        band = s.combat.bandits.outlanders
        world.health.current = world.health.maximum = 1e6
        before = stones(world)
        for _ in range(900):
            v.play(K.START, 1 / 15)
            if any(not a.fell for a in band.arrows.values()):
                break
        assert any(not a.fell for a in band.arrows.values()) and stones(world) - before == set(band.arrows), "an arrow is in the air"
        v.leave()
        K._alone(v, 12.0)
        assert not band.arrows and stones(world) == before and not s.world_errors, "the world alone: the arrow is gone, nothing is left of it"
        v.join(seconds=0)
        assert s.combat.bandits.outlanders is band and not band.arrows and not band.drawn and not band.words
        world.health.current = world.health.maximum = 1e6
        flown = band.flown
        v.play(K.START, B.ARRIVING + 25.0)
        assert band.flown - flown >= 2 and band.failed == 0 and not s.world_errors and not s.errors, (band.flown - flown, band.failed)
        v.leave()
    for k in MINE:
        os.environ.pop(k, None)
    print(f"  the game left with an arrow in the air and came back: no arrow was left, {band.flown - flown} new ones flew")
    print("a second join in the middle of a flight finds no arrow and no draw of the one before: OK")


@leaves_no_setting
def test_the_file_keeps_their_dead():
    """Save and load: with ALTA_OUTLANDER_PLACES the men of their hideout are other men than before; who of them was killed
    is still dead when the server is started again from its file."""
    from test_camps import ON, clear, guards
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    from ds.world import hideouts as H
    more = {k: v for k, v in ON.items() if k not in ("ALTA_SPAWNS", "ALTA_LOOT")}
    more.update(ALTA_BANDITS="0", ALTA_SAVE_WORLD="1", ALTA_OUTLANDER_PLACES="1")
    with Clock() as clock:
        v = One("outlanders", clock, **more).join(seconds=2.0)
        g = type("G", (), {"server": v.s, "play": staticmethod(lambda seconds=1.0: v.play(None, seconds))})
        folk = v.world.townsfolk
        place = hideout_of_theirs(folk)
        v.play((place.at[0], place.at[1], place.at[2]), 4.0)
        men = guards(folk, place.key)
        assert men and all(p.key == "bandit_bow" for p in men)
        assert clear(g, place) == len(men)
        left = H.dump(folk)["dead"][place.key]
        v.leave()
        w = One("outlanders", clock, **more).join(seconds=0.5)
        again = w.world.townsfolk
        assert again is not folk
        w.play((place.at[0], place.at[1], place.at[2]), 4.0)
        rows = guards(again, place.key)
        assert len(rows) == len(men) and all(p.key == "bandit_bow" and p.gone == 1 and p.number is None for p in rows)
        assert set(H.dump(again)["dead"][place.key]) == set(left)
        w.leave()
    for k in MINE:
        os.environ.pop(k, None)
    print("killed Outlanders are still dead after the server is started again from its file: OK")


# --- every switch off: as before -------------------------------------------------------------------------------------------
def _digest_main():
    """In a process of its own, in the folder given by --root: what the server sends in a visit with a fight, and for every
    place who mans it, how many a job counts there and which chests stand there. Uses nothing that the base folder does not have."""
    for k in [k for k in os.environ if k.startswith("ALTA_OUTLANDER")]:
        del os.environ[k]
    import logging
    logging.disable(logging.CRITICAL)
    from ds import normal_start as N
    from ds.world import bounty, hideouts, town_chests, townsfolk
    import test_world_start as K
    for k in [k for k in os.environ if k.startswith("ALTA_OUTLANDER")]:      # whatever an import above left
        del os.environ[k]
    os.environ["ALTA_HIDEOUTS"] = "1"
    if "--on" in sys.argv:                               # only ever asked of this copy: the same visit with every switch on
        os.environ.update(ALL)
    places = places_622()
    rows = townsfolk.layouts()
    sizes = {kind: row.get("size", "micro") for kind, row in rows.items()}       # as town_chests.TownChests has them
    manned = hashlib.sha256(repr([(p.key, p.tier, hideouts.many(p), [(q.what, q.key, q.at, q.yaw) for q in townsfolk.posts_of(p, None)],
                                   bounty.men(p, rows[p.kind]) if p.kind in rows else None,          # what a job counts there
                                   [(one.key, one.sort, one.fixed, one.at, one.yaw, one.once)        # and which chests stand there
                                    for one in town_chests.spots_of(p, sizes[p.kind], "622")] if p.kind in sizes and p.kind in town_chests.layouts() else None)
                                  for p in places]).encode()).hexdigest()[:24]
    settings = {"ALTA_SPAWNS": N.TEST_THINGS, "ALTA_BANDITS": "1", "ALTA_BANDITS_FIGHT": "1", "ALTA_BANDITS_WALK": "1",
                "ALTA_SOUNDS": "1", "ALTA_GUN_BARREL": "1", "ALTA_TRACER": "beam,arrow,impact", "ALTA_OUTPOSTS": "1",
                "ALTA_TOWNSFOLK": "1", "ALTA_HIDEOUTS": "1", "ALTA_MAP_PLACES": "1", **({**ALL} if "--on" in sys.argv else {})}
    with K.Seeded(), K.Clock() as clock:
        v = K.One("outlanders-off", clock, **settings)
        clock.random.seed(3)
        v.join(K.START, 3.0)
        v.world.health.current = v.world.health.maximum = 1e6
        v.play(None, 20.0)
        sent = list(v.s.transport.to(v.game.addr))
        shots = v.s.combat.bandits.shots
        hung = type(v.s.combat.bandits.fire).__name__
        errors = v.s.world_errors
        v.leave()
    h = hashlib.sha256()
    for data in sent:
        h.update(len(data).to_bytes(4, "little") + data)
    print("DIGEST", len(sent), h.hexdigest()[:24], manned, shots, hung, errors)


def _digest(root: Path, *more) -> list:
    out = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--digest", "--root", str(root), *more], capture_output=True, text=True,
                         timeout=105, cwd=str(root), env={**{k: v for k, v in os.environ.items() if not k.startswith("ALTA_OUTLANDER")},
                                                           "PYTHONPATH": str(root), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"})
    line = next((row for row in out.stdout.splitlines() if row.startswith("DIGEST ")), None)
    assert out.returncode == 0 and line, (out.stdout[-600:], out.stderr[-1500:])
    return line.split()[1:]


def test_every_switch_off_is_as_before():
    from test_combat import at_ease
    from ds.world import hooks, outlanders as O
    with at_ease(), env():
        f, band = fight(("bandit_bow", 1500, 0, 180))
        assert band is None and not hasattr(f.them, "outlanders")
        assert not any(isinstance(getattr(f.them, name), hooks.Hooks) for name in ("fire", "directions", "_lands", "joined")), "nothing is hung"
        assert all(O.tier(p) is p.tier and O.map_tier(p) is p.tier for p in places_622())
    mine = _digest(HERE)
    packets, sent, manned, shots, hung, errors = mine
    assert int(packets) > 400 and int(shots) >= 3 and hung == "method" and errors == "0", mine
    on = _digest(HERE, "--on")                           # the comparison bites: with the switches on the visit is another one
    assert on[4] == "Hooks" and on[5] == "0" and on[1] != sent and on[2] != manned and int(on[3]) >= 3, ("every switch on", on)
    if not (BASE / "ds").is_dir():
        print(f"  NOT COMPARED with the base: {BASE} is not there. The visit itself ran: {packets} packets, {shots} shots")
        return
    base = _digest(BASE)
    assert mine == base, ("this copy", mine, "the base", base)
    print(f"  {packets} packets of a visit with {shots} shots at the player: the same bytes as the base ({sent}); "
          f"the same men, the same count for a job and the same chests in all places ({manned}); the base is {BASE}")
    print("with every switch of this file off the server sends what it sent before: OK")


if __name__ == "__main__":
    if "--digest" in sys.argv:
        _digest_main()
        sys.exit(0)
    from tests.support import run
    words = [a for n, a in enumerate(sys.argv) if n and a not in ("--root", "--on", "--base") and sys.argv[n - 1] not in ("--root", "--base")]
    run(globals(), words, end="ALL OK")
