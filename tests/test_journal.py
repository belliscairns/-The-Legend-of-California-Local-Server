"""ALTA_JOURNAL (ds/world/journal.py): what the personal journals ask and no event said. `python tests/test_journal.py [name]`"""
import math
import os
import sys
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import challenges, events, journal, mounts  # noqa: E402
from tests.support import run, with_env  # noqa: E402

START = dict(ALTA_CHALLENGES="1", ALTA_MINE="1", ALTA_TOWN_CHESTS="1")


class Place(NS):
    pass


def tracker(on="1", kinds=(), regions=(), found=()):
    """A tracker that listens to nobody, with a world of `kinds` places; events are given to it by hand."""
    places = [Place(key=f"{k}@{i * 100000},0", kind=k, name="The same name", what="poi", tier=2, at=(i * 100000.0, 0.0, 0.0)) for i, k in enumerate(kinds)]
    known = NS(places=places, by_key={p.key: p for p in places}, regions=list(regions), found={"poi": list(found)})
    server = NS(world=NS(outposts=known, player=NS(position=(0.0, 0.0, 0.0)), clock=0.0, at=lambda when, do: None), riding=NS(state=mounts.OFF), stable=None)
    server.challenges = challenges.Challenges()
    made = with_env(lambda: journal.join(server), **START, ALTA_JOURNAL=on)
    return server, server.challenges, made


def kill(t, who, metres, weapon="", **more):
    with_env(lambda: t.on_event("kill", dict(who=who, kind="animal" if who in ("bear_base", "crow") else "person", weapon=weapon, head=False,
                                             place=(metres * 100.0, 0.0, 0.0), number=1, **more)), **START)


def counted(t, title):
    c = next(c for c in t.challenges.values() if c.title == title)
    return [t.progress(o) for o in c.objectives]


def test_off_is_as_before():
    """Without the switch the tracker has no journal, counts what it counted and the life of the world has no new part."""
    server, t, made = tracker(on="", kinds=("Resort",), found=("Resort@0,0",))
    assert made is None and t.journal is None and not getattr(server.world, "_regular", None)
    kill(t, "crow", 60, "pistol_single_action")
    assert counted(t, "Bird Mastery I" if any(c.title == "Bird Mastery I" for c in t.challenges.values()) else "Bird Mastery")[0] == 0
    t.on_event("discover", dict(what="poi", kind="Resort", name="x", place=(0, 0, 0)))
    assert sum(counted(t, "Discover Commerce Strongholds")) == 0


def test_distance():
    server, t, _ = tracker()
    near = [o for o in t.by_event["kill"] if any((c.get("values") or {}).get("Distance") for c in o.conditions)]
    assert len(near) >= 20, len(near)
    kill(t, "crow", 49)
    before = sum(t.counts.get(o.key, 0) for o in near if any("Bird" in str(c) for c in o.conditions))
    kill(t, "crow", 51)
    after = sum(t.counts.get(o.key, 0) for o in near if any("Bird" in str(c) for c in o.conditions))
    assert before == 0 and after == 1, (before, after)


def test_the_30_metres_and_how_far_it_was():
    """Bug 41 of 26 December 2026, "30m kill bug deffo want 30 m": 29.9 m is not enough, 30 is, and the line says how far it was."""
    os.environ["ALTA_HARVEST_FEST"] = "1"
    try:
        server, t, _ = tracker()
        said = []
        t.say_ = said.append
        title = "Get a 30m Kill"
        kill(t, "crow", 29.9, "rifle_hunting")
        assert counted(t, title) == [0] and not any(title in line for line in said), said
        server.world.player.position = (0.0, 0.0, 4100.0)     # up on a rock: the way through the air counts, as in the game (Dist)
        kill(t, "crow", 8, "rifle_hunting")
        assert counted(t, title) == [1] and f"Challenge done: {title} (event), from 41 m" in said, said
        server, t, _ = tracker()
        t.say_ = said.append
        said.clear()
        kill(t, "crow", 30, "rifle_hunting")
        assert f"Challenge done: {title} (event), from 30 m" in said and t.away[0] is None, said
    finally:
        del os.environ["ALTA_HARVEST_FEST"]
    server, t, _ = tracker()
    t.say_ = said.append
    said.clear()
    for _ in range(400):
        kill(t, "bear_base", 60, "rifle_hunting")
    done = [line for line in said if line.startswith("Challenge done")]
    assert done and not any("from" in line.rpartition(")")[2] for line in done), "only a challenge that asks for a distance says one: " + str(done)


def test_the_metres_stand_behind_their_own_goal():
    """Bear Mastery has goals with a distance (50 m or more, 5 m or less) and without: the metres belong to the goal, not to whichever kill came last."""
    server, t, _ = tracker()
    said = []
    t.say_ = said.append
    c = next(c for c in t.challenges.values() if c.title == "Bear Mastery")
    for o in c.objectives:
        if o.text not in ("Bow Kill", "50m Rifle Killing Blow"):
            t.counts[o.key] = 1
    kill(t, "bear_base", 60.7, "rifle_lever_action")
    assert "Objective done: 50m Rifle Killing Blow (Bear Mastery), from 60 m" in said, said
    said.clear()
    kill(t, "bear_base", 12, "wooden_bow")
    assert "Objective done: Bow Kill (Bear Mastery)" in said and "Challenge done: Bear Mastery (personal)" in said, said
    assert not any("from 12 m" in line for line in said), said
    # a kill that counts for a goal reached long ago says nothing about the goal it reaches now
    server, t, _ = tracker()
    t.say_ = said.append
    c = next(c for c in t.challenges.values() if c.title == "Bear Mastery")
    for o in c.objectives:
        if o.text != "Bow Kill":
            t.counts[o.key] = 1
    t._look(quiet=True)
    said.clear()
    t.away = 60.0, {o.key for o in c.objectives if o.asks_far}
    t.counts[next(o.key for o in c.objectives if o.text == "Bow Kill")] = 1
    t._look()
    assert "Challenge done: Bear Mastery (personal)" in said and not any("60 m" in line for line in said), said
    # a goal of many kills: the metres are those of the last one
    c = next(c for c in t.challenges.values() if c.title == "Bird Mastery")
    o = next(o for o in c.objectives if o.asks_far)
    assert o.target > 1
    said.clear()
    for metres in (55, 56, 57, 58, 59):
        kill(t, "crow", metres, "rifle_lever_action")
    assert f"Objective done: {o.text} (Bird Mastery), the last from 59 m" in said, said


def test_mounted():
    server, t, _ = tracker()
    rode = [o for o in t.by_event["kill"] if any(c["kind"] == "PlayerState" for c in o.conditions)]
    assert rode
    kill(t, "bandit_pistol", 5, "pistol_single_action")
    assert not any(t.counts.get(o.key) for o in rode)
    server.riding.state = mounts.MOUNTING
    kill(t, "bandit_pistol", 5, "pistol_single_action")
    assert not any(t.counts.get(o.key) for o in rode), "not in the saddle yet"
    server.riding.state = mounts.RIDING
    kill(t, "bandit_pistol", 5, "pistol_single_action")
    assert any(t.counts.get(o.key) for o in rode)


def test_mine():
    server, t, _ = tracker(kinds=("AbandonedMine",))
    dug = [o for o in t.by_event["kill"] if any((c.get("values") or {}).get("Mine") for c in o.conditions)]
    assert dug
    kill(t, "bandit_pistol", 100_000 / 100, "pickaxe")
    assert not any(t.counts.get(o.key) for o in dug)
    kill(t, "bandit_pistol", 2, "pickaxe")
    assert any(t.counts.get(o.key) for o in dug)


def test_every_kind_of_place():
    """Each stronghold a journal names stands in the table of places, and finding and robbing one of each finishes them all."""
    sizes = journal._sizes()
    kinds = [k for k, size in sizes.items() if size]
    server, t, made = tracker(kinds=kinds)
    asked = {x[len("STUI_TPoiType_"):] for o in t.objectives.values() for c in o.conditions
             for x in (c.get("values") or {}).get("PoiTypes") or () if "Combat_" in x}
    assert asked <= {made.poi_type(k) for k in kinds}, asked - {made.poi_type(k) for k in kinds}
    for p in server.world.outposts.places:
        for _ in range(2):                               # twice: one place counts once
            t.on_event("discover", dict(what="poi", kind=p.kind, name=p.name, tier=p.tier, place=p.at))
    discover = [c for c in t.challenges.values() if c.title.startswith("Discover") and "Strongholds" in c.title]
    assert len(discover) >= 7 and all(c.key in t.done for c in discover), [c.title for c in discover if c.key not in t.done]
    micro = next(o for o in t.objectives.values() if o.target is None and "Combat_Micro" in str(o.conditions))
    assert t.counts[micro.key] == sum(size == "micro" for size in sizes.values()), "hideouts of one name are different ones"
    for p in server.world.outposts.places:
        t.on_event("open", dict(thing="DCR_LootContainer_Chest_Large_PoI" if "DCR_LootContainer_Chest_Large_PoI" in t.things.table else MAIN(t),
                                id=f"{p.key}/main", tier=4, place=p.at))
    robbed = [c for c in t.challenges.values() if c.group == "personal" and c.title.endswith(" Strongholds") and not c.title.startswith("Discover")]
    assert len(robbed) >= 7 and all(c.key in t.done for c in robbed), [c.title for c in robbed if c.key not in t.done]


def MAIN(t):
    return next(k for k, row in t.things.table.items() if "PoIChest" in (row.get("object_types") or ()))


def test_found_before_the_switch():
    """What the save says was found is counted at the join, and again at the next join only once."""
    kinds = ("Resort", "CaveA", "CaveA")
    found = ("Resort@0,0", "CaveA@100000,0", "CaveA@200000,0")
    server, t, _ = tracker(kinds=kinds, found=found)
    assert sum(counted(t, "Discover Commerce Strongholds")) == 1
    micro = next(o for o in t.objectives.values() if o.target is None and "Combat_Micro" in str(o.conditions))
    assert t.counts[micro.key] == 2
    saved = t.state()
    server.challenges = challenges.Challenges()
    server.challenges.restore(saved)
    with_env(lambda: journal.join(server), **START, ALTA_JOURNAL="1")
    assert server.challenges.state() == saved and list(server.world._regular) == ["journal"]


def test_regions():
    server, t, made = tracker(regions=range(7))
    keys = [o.key for o in made.subzones]
    assert len(keys) == 2                                # the personal journal's and the company's
    t.counts[keys[0]] = 9                                # an old save: nine areas
    t.on_event("discover", dict(what="area", name="x", area=3))
    assert t.counts == {keys[0]: 9}, "with regions the areas do not count any more"
    made.step(0.0, 0, 0)
    assert t.counts == {keys[0]: 9, keys[1]: 7}
    server.world.outposts.regions = list(range(90))
    made.step(5.0, 0, 0)
    assert t.counts == {k: 90 for k in keys}
    assert all(c.key in t.done for c in t.challenges.values() if c.title.startswith("Discover Subzones"))
    server, t, made = tracker()                          # a world whose regions are not known: the areas, as before
    t.on_event("discover", dict(what="area", name="x", area=3))
    assert t.counts == {k: 1 for k in keys}


def test_twenty_stars():
    server, t, made = tracker()
    events.forget()
    events.listen(t.on_event)
    try:
        server.stable = NS(animal=NS(kind="horse", stats=dict(health=5, stamina=5, speed=5, strength=4)))
        made.step(0.0, 0, 0)
        assert "CRI_Achievement_Horse_MaxStars" not in t.done
        server.stable.animal.stats["strength"] = 5
        made.step(5.0, 0, 0)
        made.step(9.0, 0, 0)
        assert "CRI_Achievement_Horse_MaxStars" in t.done
    finally:
        events.forget()


def test_a_new_tier_says_what_it_opens():
    from ds.world import learning, red_message
    server, t, made = tracker("tier")
    server.learning, said, kept = learning.Learning(), [], red_message.say
    red_message.say = said.append
    try:
        made.tier_reached("tier", {"tier": 2})
        with_env(lambda: made.tier_reached("tier", {"tier": 2}), ALTA_CLAIM_RULES="1")
    finally:
        red_message.say = kept
        events.forget()
    assert said[0].startswith("Company tier 2: ") and " more recipes" in said[0] and "ranch" not in said[0] and "ranch" in said[1], said


def test_what_can_never_be():
    """The listing marks what cannot be done, and only that."""
    _, t, _ = tracker()
    class Lawless:
        pass
    from ds.world import lawless
    kept, lawless._now = lawless._now, Lawless()
    t.zones = object()
    env = {line.split("=", 1)[0]: line.split("=", 1)[1] for line in ALL_ON.split()}
    try:
        lost = with_env(lambda: sorted(c.title for c in t.challenges.values() if c.group == "personal" and not t.countable(c)), **env)
        men = with_env(lambda: t.missing(next(o for o in t.objectives.values() if "SangreElite" in str(o.conditions))), **env, ALTA_BUNKER_MEN="5")
    finally:
        lawless._now = kept
    assert len(lost) == 3 and all("Sangre" in x for x in lost), lost
    assert men == ""


def test_an_invasion_can_be():
    """With the events on, the Sangre Elite, their chest and the strongbox do come: the listing says so, and they count."""
    server, t, _ = tracker()
    elite = [o for o in t.objectives.values() if "SangreElite" in str(o.conditions)]
    chest = [o for o in t.objectives.values() if "PoIChest" in str(o.conditions) and "'STUI_ETier_5'" in str(o.conditions)]
    crate = [o for o in t.objectives.values() if "WorldEvent_PVPCrate" in str(o.conditions)]
    assert elite and chest and crate
    never = lambda rows, **env: with_env(lambda: [t.journal.never(o) for o in rows], **START, **env)  # noqa: E731
    for off in ({}, {"ALTA_INVASION": "", "ALTA_EVENTS": "caches"}):
        assert all(never(elite + chest + crate, **off)), off
    for word in ("1", "men"):
        assert not any(never(elite + chest, ALTA_INVASION=word)) and all(never(crate, ALTA_INVASION=word))
    for word in ("1", "strongbox"):
        assert not any(never(crate, ALTA_EVENTS=word)) and all(never(elite + chest, ALTA_EVENTS=word))
    kill(t, "pistol_tier5", 5)
    assert any(t.counts.get(o.key) for o in elite), "what invasion.known_as says is one of theirs"


ALL_ON = " ".join(f"{k}=1" for k in ("ALTA_CHALLENGES", "ALTA_TOWN_CHESTS", "ALTA_BUILDING", "ALTA_FISHING", "ALTA_LEARN", "ALTA_UPGRADES",
                                     "ALTA_HORSES", "ALTA_MINE", "ALTA_TRAMPLING", "ALTA_LAWLESS", "ALTA_JOURNAL"))


def test_in_the_real_server():
    """The whole server: found places, a shot man far away and a chest, through the parts that tell them."""
    from tests.test_trade_play import Started
    with Started(ALTA_CHALLENGES="1", ALTA_OUTPOSTS="1", ALTA_JOURNAL="1", ALTA_TOWN_CHESTS="1") as g:
        s = g.server
        t = s.challenges
        assert s.journal is t.journal is not None and "journal" in s.world._regular
        poi = next(p for p in s.world.outposts.places if p.what == "poi" and s.journal.poi_type(p.kind) not in (None, "Combat_Micro"))
        s.world.outposts.step(1.0, *poi.at[:2])
        assert any(poi.key in seen for seen in t.seen.values()), poi
        told = []
        t.journal.facts = lambda what, facts, real=t.journal.facts: told.append((what, real(what, facts))) or told[-1][1]
        from dataclasses import replace
        from ds.world import spawns
        x, y, z = s.world.player.position
        spawn, = spawns.parse_spawns("bandit_pistol+")
        thing = s.world.add_thing(replace(spawn, location=(x + 4200.0, y, z), yaw=0.0))
        number = thing.number
        far = math.dist(thing.place, s.world.player.position) / 100.0
        s.combat.strike(number, 10_000.0)
        kills = [f for what, f in told if what == "kill"]
        assert len(kills) == 1 and abs(kills[0]["distance"] - far) < 1.0 and kills[0]["mounted"] is False, kills
        assert not g.faults.lines, g.faults.lines


if __name__ == "__main__":
    run(globals())
