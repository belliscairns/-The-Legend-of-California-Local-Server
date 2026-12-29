"""What the personal journals ask and no event said: from how far, on horseback, in a mine, at what kind of place.

Off unless ALTA_JOURNAL is set. challenges.py counts nothing on a guess, so every objective whose fact was missing stayed at
nothing for ever. This module adds the facts, for the challenges only (jobs, tips and everybody else hear what they always
heard). It sends NOTHING to the game.

  ALTA_JOURNAL=1                 all of the parts below, or some of them by name: ALTA_JOURNAL=distance,mounted
    distance   a kill says from how many metres it was made ("Kill a bear from 50 m", "with a shotgun within 5 m")
    mounted    a kill says whether the player sat in the saddle ("Cavalry Combat")
    mine       a kill says whether it was made at an enemy's mine ("Pickaxe Mastery"; needs ALTA_MINE)
    place      a place that is found and a chest that is opened say what kind of place it is ("Discover Mining Strongholds",
               "Commerce Strongholds"). FOUND 25 December 2026: outposts.py says kind="Resort", the game's condition asks for
               Combat_Resort and Combat_Micro, so not one stronghold and not one hideout was ever counted
    region     "Discover Subzones" counts the game's own 90 regions (map_places.py, ALTA_MAP_PLACES), not the server's 56
               areas: the third one asks for 90 and could never be done
    stars      "The Winner's Circle": the player owns a horse with five stars in all four things
    tier       a new company tier says on the HUD how many recipes it opens (learning.py and the crafting window follow it already)
  What was found before the switch was on is counted when the game joins: the finds are in the save (outposts.py).

READ (emulator_out/swarm4/game-side/reader/out):
  * the distance of CRD_Damage is Dist(who did it, who was hit) when the hit lands, in metres (DR_Component_Damageable [13],
    FN_CriteriaCondition_Distance_Compare); here it is taken at the kill, for only killing blows are asked for
  * the place's facts are those where the victim stands (DR_HealthDeathReive_Common [124] to [127])
  * the types of places: STUI_TPoiType_Combat_<the name of its level>, and every hideout is a Combat_Micro
  * CoastalBattery is Combat_Battery (names.txt: LevelData/CoastalBattery/STUI_TPoiType_Combat_Battery)
  * Mount_MaxStars is told for a mount whose stars are all full, "Own a 20 Star Horse" (DR_Horse.txt)
MEASURED: the world 622 has 38 outposts, 300 hideouts, 78 strongholds and 90 regions: each of these challenges can be done.
OURS: what is marked as impossible below (never()), so that the journal does not promise it."""
from __future__ import annotations

import json
import logging
import math
import re

from . import regular
from .. import switches

log = logging.getLogger("ds.journal")

SWITCH = "ALTA_JOURNAL"
PARTS = ("distance", "mounted", "mine", "place", "region", "stars", "tier")
EVERY = 1.0                                              # seconds between two looks at the regions and the horse
SPELLED = {"CoastalBattery": "Battery"}                  # READ: the type is not called as the level is
SUBZONE = "STUI_TDiscoveryType_Zone_Sub"
STARS = "STUI_ECustomCriteriaId_Mount_MaxStars"
_PLACE = re.compile(r"^([A-Za-z_]+)@-?\d+,-?\d+/")       # town_chests.py: "Resort@1200,-300/main"


def parts() -> frozenset:
    """Which parts are on."""
    word = switches.text(SWITCH).strip().lower()
    if not word or not switches.is_on(word, other=True):
        return frozenset()
    if switches.is_on(word):
        return frozenset(PARTS)
    chosen = {w.strip() for w in word.replace("+", ",").split(",") if w.strip()}
    for wrong in sorted(chosen - set(PARTS)):
        log.warning("[JOURNAL] %s has no part %r; there are %s", SWITCH, wrong, ", ".join(PARTS))
    return frozenset(chosen & set(PARTS))


def _sizes() -> dict:
    from .challenges import DATA
    try:
        rows = json.loads((DATA / "settlements.json").read_text(encoding="utf-8"))["places"]
        return {kind: row.get("size") for kind, row in rows.items()}
    except (OSError, ValueError, KeyError) as ex:
        log.warning("[JOURNAL] the kinds of places are not known: %s: %s", type(ex).__name__, ex)
        return {}


class Journal:
    """Hangs on one tracker of challenges.py."""

    def __init__(self, server, tracker, on: frozenset) -> None:
        self.server, self.world, self.tracker, self.on = server, server.world, tracker, on
        self.sizes = _sizes()
        self._regions = -1
        self.subzones = [o for o in tracker.objectives.values() if o.kind == "Trigger" and o.trigger == "CRD_Discover"
                         and any(c["kind"] == "Discover" and (c.get("values") or {}).get("Types") == [SUBZONE] for c in o.conditions)]

    # -- the facts --
    def poi_type(self, kind) -> str | None:
        """The game's type of a place from the name of its level; None for a level that is no enemy's place."""
        size = self.sizes.get(kind) if isinstance(kind, str) else None
        if size is None:
            return None
        return "Combat_Micro" if size == "micro" else "Combat_" + SPELLED.get(kind, kind)

    def _has_regions(self) -> bool:
        return "region" in self.on and bool(getattr(getattr(self.world, "outposts", None), "regions", None))

    def facts(self, what: str, facts: dict) -> dict:
        """HOOK challenges.on_event: the event with what it did not say. A fact that is there already is left alone."""
        more: dict = {}
        if what == "kill":
            place = facts.get("place")
            here = getattr(getattr(self.world, "player", None), "position", None)
            if "distance" in self.on and place and here:
                more["distance"] = math.dist(tuple(here)[:3], tuple(place)[:3]) / 100.0
            if "mounted" in self.on:
                from . import mounts
                more["mounted"] = getattr(getattr(self.server, "riding", None), "state", None) == mounts.RIDING
            if "mine" in self.on and place:
                from . import mine
                more.update(mine.dig_facts(self.world, *place[:2]))
        elif what == "discover":
            if "place" in self.on and (kind := self.poi_type(facts.get("kind"))) is not None:
                out = {**facts, "poi_type": kind}        # challenges._as_told put the bare name there
                if facts.get("place"):                   # two hideouts may have one name (ALTA_DISCOVER=names): the place tells them apart
                    out["id"] = "%s@%d,%d" % (facts["kind"], round(facts["place"][0]), round(facts["place"][1]))
                return out
            if facts.get("what") == "area" and self._has_regions():
                return {**facts, "what": "server area"}  # the regions are counted in its place, see step()
        elif what == "open" and "place" in self.on:
            found = _PLACE.match(str(facts.get("id")))
            kind = self.poi_type(found[1]) if found else None
            if kind is not None:
                more["poi_type"] = kind
        return {**more, **facts} if more else facts

    def says(self) -> dict:
        """What the events say with this module, for challenges.missing(): event -> facts."""
        kill = {name for name in ("distance", "mounted", "mine") if name in self.on and (name != "mine" or switches.on("ALTA_MINE", other=True))}
        return {"kill": kill, "discover": {"poi_type"}, "open": {"poi_type"} if "place" in self.on else set(),
                "custom": {"id"} if "stars" in self.on else set()}

    def never(self, o) -> str:
        """Why this server cannot let it happen at all; "" when it can, or when it did happen."""
        if self.tracker.counts.get(o.key):
            return ""
        from . import invasion, lawless_events           # the events that bring a strongbox and the Sangre Elite
        for c in o.conditions:
            v = c.get("values") or {}
            if str(v.get("Specific", "")).endswith("DCR_LootContainer_WorldEvent_PVPCrate") and "strongbox" not in lawless_events.words():
                return "the Outlaw Crate comes with a world event this server does not have"
            types = v.get("Types") or ()
            if "STUI_TWorldObjectType_PoIChest" in types and (v.get("Tier") or {}).get("Tier") == "STUI_ETier_5" and not invasion.wanted():
                return "no chest of tier 5 stands in this world: they come with the invasions"
            if "STUI_TAgentType_SangreElite" in types and not invasion.wanted() and switches.text("ALTA_BUNKER_MEN").strip() != "5":
                return "the Sangre Elite come with the invasions this server does not have (or ALTA_BUNKER_MEN=5)"
        return ""

    # -- what is looked at --
    def step(self, clock: float, x: float, y: float) -> None:
        if "region" in self.on:
            self._look_regions()
        if "stars" in self.on:
            self._look_stars()

    def _look_regions(self) -> None:
        many = len(set(getattr(getattr(self.world, "outposts", None), "regions", None) or ()))
        if many == self._regions:
            return
        self._regions, changed = many, False
        for o in self.subzones:
            if self.tracker.counts.get(o.key, 0) < many:  # never less than what the areas gave before
                self.tracker.counts[o.key], changed = many, True
        if changed:
            self.tracker._look()

    def _look_stars(self) -> None:
        animal = getattr(getattr(self.server, "stable", None), "animal", None)
        stats = getattr(animal, "stats", None) or {}
        if animal is None or not stats or animal.kind != "horse" or min(stats.values()) < 5:
            return
        for o in self.tracker.by_event.get("custom", ()):
            if o.criteria not in self.tracker.done and any((c.get("values") or {}).get("Identifier") == STARS for c in o.conditions):
                from . import events
                events.tell("custom", id=STARS, count=1)
                return

    def tier_reached(self, what: str, facts: dict) -> None:
        """The listener of "tier"."""
        tier, learning = int(facts.get("tier") or 1), getattr(self.server, "learning", None)
        many = sum(1 for row in (learning.recipes() if learning is not None else {}).values() if row.get("tier") == tier)
        ranch = tier == 2 and switches.on("ALTA_CLAIM_RULES")
        if many or ranch:
            from . import red_message
            red_message.say(f"Company tier {tier}: {many} more recipes can be made" + (" and you may found a ranch" if ranch else ""))

    def catch_up(self) -> None:
        """What was found before is counted now, once: the tracker knows by the place whether it has counted one."""
        known = getattr(self.world, "outposts", None)
        if "place" not in self.on or known is None:
            return
        for key in list(known.found.get("poi") or ()):
            place = known.by_key.get(key)
            if place is not None and self.poi_type(place.kind) is not None:
                self.tracker.on_event("discover", {"what": "poi", "name": place.name, "kind": place.kind, "tier": place.tier, "place": place.at})


def join(server) -> Journal | None:
    """Called by progression.from_env at every join, when the saved game is read. None without the switch. Never raises."""
    regular.stop(server.world, "journal")
    tracker, on = getattr(server, "challenges", None), parts()
    if tracker is None or not on:
        return None
    try:
        made = tracker.journal = Journal(server, tracker, on)
        made.catch_up()
        if "tier" in on:
            from . import events
            events.listen(made.tier_reached, "tier")
        regular.every(server.world, "journal", EVERY, made.step)
        log.info("[JOURNAL] on: %s", ", ".join(p for p in PARTS if p in on))
        return made
    except Exception as ex:  # noqa: BLE001 - the player comes first
        tracker.journal = None
        log.warning("[JOURNAL] left out: %s: %s", type(ex).__name__, ex)
        return None
