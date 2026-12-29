"""The game's challenges, counted by the server: company goals in four tiers, personal challenges, achievements.

Off unless ALTA_CHALLENGES=1. With the switch off nothing here is loaded, nothing listens and nothing is said.
This module sends NOTHING to the game itself: no record, no script, no number. What it has to say are chat lines, said
through the function it is given (the same way trade.py says things), and one small line through red_message.py (below).
It hands out no reward, climbs no tier, sends no mail and writes no file: it COUNTS and it TELLS. rewards.py, tiers.py
and mail.py (the other team) listen.

WHAT THE OWNER SEES WITH HIS START FILES (run_server.bat and the files in the folder switches, read on 28 December 2026):
  * NOT the chat lines of this module. base_switches.bat sets ALTA_CHAT_MESSAGES=0, and no later file changes it, so
    "Objective done: ..." and "Challenge done: ..., from 41 m" only reach the log (events.txt), or the chat box after he
    types /debuginfo.
  * A finished challenge: "<title> - Challenge Completed", from hud_status.py (ALTA_HUD_STATUS has banner), which hears
    the event this module tells. With ALTA_SMALL_LINES=1 (swarm17_switches.bat) it is a small line under the compass,
    without it the big message in the middle of the screen. It names no metres.
  * The metres of a kill from far off (the owner's note 41. GUESS: that he did not know how far his kill was): one
    small line under the compass, through red_message.say, which his files switch on (ALTA_RED_LINE=own; not red with
    ALTA_CALM_LINES=1). There are two such lines, both OURS, the words and that it is told at all: the game names no
    distance. NOT SEEN in the game.
      "Kill from 41 m"   for a kill that counts for a goal that asks for a kill from so many metres and is not reached
          yet. A weapon's three masteries read one count (READ data/challenges.json: 1, 5 and 10 kills from 30 m for the
          Taylor and Shaw revolver, 5, 10 and 25 for the double action), so it is said until the last of them has its
          kills: at most 10 times for that revolver, 25 for the other.
      "Kill from 27 m: not far enough, it takes 30 m"   for a kill that had everything such a goal asks but the metres,
          and at least NEARLY of those. Only while that goal has NO kill from far enough yet: after the first one that
          counted for it he has read "Kill from .. m" and knows the distance, and no kill from too near says anything
          for that goal again, in this join or a later one (the count is in the save, progress_save.py). With the
          revolver that is his first kill from 30 m; without this rule the line came at nearly every kill of a gunfight
          (20 to 30 m) until the tenth. Until that first kill EVERY kill in the band says it: there is no other limit.
    None for any other kill, and none for the goals of 5 m or less (there would be one for every blow with a knife).
    It needs the metres, which journal.py gives (ALTA_JOURNAL=1, in his files). Without ALTA_RED_LINE=own it is not
    said: the only other way would be the big message.
    WHEN HE DOES NOT READ IT, though the log has "[CHALLENGE] Kill from ..":
      - Another line is told at the same kill, AFTER this one, in the same place. So it is with the count of the
        guards left at a stronghold whose chest is still locked ("Defeat 2 more Outlanders", "Stronghold Chest
        unlocked": treasure.py with ALTA_TREASURE_COUNT=1, in his files): the count stays its 8 s and the metres are
        NOT SHOWN at all. Two lines in one place in one moment would mean that the metres flash for about 0.3 s and go
        (so it was before 28 December 2026, in tests/test_small_lines.py's stand-in for the game's screen); so they
        are told as a line that gives way (red_message.say, soft=True), and the log says "[RED] a newer line took its
        place before it was sent, it is not shown: Kill from ..". Any other part that tells a line at the kill after
        this module wins the same way. A finished challenge's own line stands in the other place, so the two stay
        side by side: READ only (the game's handler picks the place by the type's EmphasizeDuplicates,
        banner_rules.py), and so it is in the stand-in. NEVER SEEN in the game: the owner's run has no line in that
        other place.
      - A second kill from the same whole metre while the first line still stands (8 s): the same words standing
        there are no new message (the rule of red_message.py), so nothing on the screen changes.
      - Any line that comes later in that place pushes it out, as it does every line there.
    THE OTHER WAY ROUND THE METRES DO NOT GIVE WAY. They give way only to a line that comes AFTER them, before the next
    message to the game is written. A line that was told just BEFORE the metres in the same place is pushed out by
    the metres, as by every new line: that line flashes for about 0.3 s, and the metres, words of ours, stay their
    8 s. MEASURED offline only, in the stand-in for the game's screen with all of the owner's start files (a probe of
    the recheck, run again on 28 December 2026): "Out of ammo", "All the bandits here are dead", "Job done: ..",
    "Items have been dropped" and the hint "Log dropped", each told in the same moment before a kill from 25 m, stood
    0.3 s, and "Kill from 25 m: not far enough, it takes 30 m" stood 8.0 s. NOT SEEN in the game. How it can come
    about in play (READ, not played): gameplay.py counts a gun's wear before the shot and gear.py then says "<gun> is
    almost worn out" or "<gun> is broken: repair it"; the kill follows after the bullet's flight. At the kill itself
    nothing is told before the metres: with his start files this module is the first that hears of a kill.

    tracker = challenges.from_env(say=..., zones=..., where=...)      # None with the switch off
    events.tell("kill", who="bandit_bow", kind="person", weapon="axe_t1", head=False, tier=1)   # combat.py does this
    -> chat "Objective done: Axe Eliminations (The Lumberjack)", "Challenge done: The Lumberjack (Tier 1)"
    -> events.tell("challenge", name="CRI_Journal_Wood_T1", set="company", tier=1, state="done", title=..., reward=...)

Where the rules come from (READ = in the game's own files, the file is named; INFERRED = worked out):
  * The table data/challenges.json is READ from the game's files by emulator_out/swarm4/progression/extract_challenges.py:
    55 company challenges with 288 objectives in the sets of tier 1 to 4 (10, 17, 14, 14), 170 personal ones, 13 achievements.
  * An objective is one of three kinds (READ: enum ECriteriaObjectiveType in the class dump). "Trigger": something happens
    and its conditions hold. "ObjectiveProgress": a threshold on the count of an objective of a tracker, and a tracker
    counts for ever from the first day (READ: STU_ChallengeSetGroup.Trackers, the authors' note). "CriteriaComplete": another
    challenge is done.
  * A condition compares exactly as the game's own functions do (READ: reader/out/all_FN.txt, FN_CriteriaCondition_*_Compare):
    a named recipe matches itself and what is built on it (only itself with ExactMatch), `Types` must ALL be among the
    thing's tags, a tier is compared with the operator the condition names.
  * A challenge is done when all its objectives are (READ: no challenge in the files sets ObjectiveCount or marks an objective
    optional; that an unset ObjectiveCount means "all" is INFERRED).
  * The game's server counts the sets of ALL tiers from the first day: DR_Component_ChallengeManager makes one
    DR_ChallengeSetWrapper per set with no question about the tier (READ: its part RootScript_2_EachChallengeSet). "IsLocked:
    Tier < RequiredTier" stands only in the part that draws the window. So this module counts every tier too; the listing
    shows the player's own tier first.
  * The number of an objective that says none is 1 (INFERRED: such an objective reads "Place a Makeshift Workbench", and no
    objective in the files writes 1 out).
  * What comes in as how many: crafting, mining, a catch and an item coming into the backpack add the size of the stack
    (READ: OverrideCount at the "Criteria Trigger Event Action" in DR_Component_CraftingManager, DR_Lib_Mining,
    DR_Component_AttackType_Fishing, DR_PlayerContainers); everything else adds one.
What is OURS: the chat lines, the chat commands, which of the server's events feeds which of the game's triggers (FEEDS),
and counting only what can be checked: a condition whose fact the event does not carry is NOT met, so nothing is counted
on a guess. Such objectives stay in the list, marked "cannot be counted yet"."""
from __future__ import annotations

import json
import logging
import math
import os
import re
from pathlib import Path

from . import events, lawless
from .. import switches

log = logging.getLogger("ds.challenges")

SWITCH = "ALTA_CHALLENGES"
NEARLY = 2 / 3                                           # OURS: a kill from so much of the metres a goal asks "nearly counts" (30 m: from 20 m)
DATA = Path(__file__).resolve().parents[2] / "data"
VERSION = 1

# The game's trigger -> (the events of events.py that feed it, does the event's `count` add up).  OURS.
FEEDS = {
    "CRD_Eliminate": (("kill",), False),
    "CRD_Damage": (("kill",), False),                     # only an objective that asks for the killing blow (all in the files do)
    "CRD_Craft": (("craft",), True),
    "CRD_ItemEntersInventory": (("gather", "loot", "craft", "buy"), True),
    "CRD_Mine": (("gather",), True),                      # only with a source out of ROCK
    "CRD_Skin": (("skin",), False),                       # harvesting.py with ALTA_HARVESTING_SKIN=1: who, types, tier, tool
    "CRD_Place": (("place",), False),
    "CRD_Equip": (("equip",), False),
    "CRD_Discover": (("discover",), False),
    "CRD_CompleteJob": (("job",), False),                 # only state "done"
    # events that a switch or a part of its own tells (see TOLD); one that arrives is counted whatever the lists say
    "CRD_Fell": (("fell",), False),                       # thing (the tree), tool
    "CRD_Interact": (("open", "loot", "harvest"), False), # thing (the chest, the plant, the stash), id; "loot" only if it carries both
    "CRD_Consume": (("consume", "eat"), False),          # item; "consume" is a fed horse, "eat" the player's own meal
    "CRD_Learn": (("learn",), False),                     # item (what the recipe makes)
    "CRD_Fishing_Catch": (("fish",), True),               # item, count, tool, bait, school
    "CRD_Fishing_Cast": (("cast",), False),               # school, distance
    "CRD_Mount_Purchase": (("mount_bought", "buy"), False),   # type ("mule", "horse"); a "buy" whose item is one of the two
    "CRD_Mount_LevelUp": (("mount_level",), False),       # type, level
    "CRD_Build": (("build",), False),                     # type ("House", "Lumbermill", ...)
    "CRD_Upgrade": (("upgrade",), False),                 # item
    "CRD_MineLevelUnlocked": (("mine_level",), False),    # level (mine.py, ALTA_MINE)
    "CRD_Custom": (("custom",), True),                    # id
}
ROCK = ("rock", "ore", "vein", "mine")
# The facts each event carries: event -> facts, as its teller sends them or as _as_told() names them (READ: every
# `events.tell(` under ds/, 24 December 2026). The tier of who was killed comes from its recipe (Things).
AGREED = {"kill": {"who", "kind", "weapon", "head", "tier", "place"}, "craft": {"item", "count"},
          "skin": {"who", "types", "tier", "tool", "place"},
          "gather": {"item", "count", "tool", "source"}, "place": {"item"}, "discover": {"what", "name", "poi_type", "zone_tier", "tier"},
          "buy": {"item", "count", "price", "type"}, "sell": {"item", "count", "price"}, "loot": {"item", "count", "source"},
          "equip": {"item", "slot"}, "job": {"name", "state", "reward", "tier", "kind", "id", "place"},
          "open": {"what", "tier", "id"}, "harvest": {"what", "id", "place"}, "fell": {"what", "tool", "id"},
          "build": {"item", "type"}, "learn": {"item", "recipe", "quality", "source", "count"},
          "fish": {"item", "count", "tool", "bait", "school", "place", "zone", "night"},
          "cast": {"tool", "bait", "school", "distance", "place"},
          "eat": {"item", "count"}, "consume": {"item", "count"}, "mount_level": {"type", "level"}, "upgrade": {"item", "level", "place"},
          "mine_level": {"level", "mine"}}
MINE_FACTS = {"gather": {"mine", "poi_type"}, "place": {"mine"}}         # with ALTA_MINE these say in which mine it was (mine.py)
# Which events have a teller in the server's code on that day. Some want their part's switch: build ALTA_BUILDING, fish and
# cast ALTA_FISHING, upgrade ALTA_UPGRADES, learn ALTA_LEARN, consume and mount_level ALTA_HORSES, mine_level ALTA_MINE.
# NOT told by anybody: mount_bought, custom. An event that does arrive in a run counts from then on, whatever this list says.
TOLD = set(AGREED)
# ... and the switch without which nobody tells it: the listing then says so.
TELLER = {"open": "ALTA_TOWN_CHESTS", "build": "ALTA_BUILDING", "fish": "ALTA_FISHING", "cast": "ALTA_FISHING", "learn": "ALTA_LEARN", "upgrade": "ALTA_UPGRADES",
          "consume": "ALTA_HORSES", "mount_level": "ALTA_HORSES", "mine_level": "ALTA_MINE"}
# Things an objective asks for that never stand in this server's world, so that the listing does not promise them.
ABSENT = {"DCR_LootContainer_Chest_PvP": "there are no contraband caches (they stand in PvP areas, and this server deals none)"}
DISCOVERY = {"outpost": {"Poi", "Poi_Outpost"}, "area": {"Zone_Sub"}, "subzone": {"Zone_Sub"}, "poi": {"Poi"},
             "zone": {"Zone"}}                             # the event's `what` -> the game's discovery types (INFERRED from their names)
COMPARE = {"Equal": lambda a, b: a == b, "NotEqual": lambda a, b: a != b,
           "GreaterThanOrEqual": lambda a, b: a >= b, "LessThanOrEqual": lambda a, b: a <= b,
           "GreaterThan": lambda a, b: a > b, "LessThan": lambda a, b: a < b}
_MARKUP = re.compile(r"<[^>]*>")


def _on(switch: str) -> bool:
    return switches.on(switch, other=True)


def enabled() -> bool:
    return _on(SWITCH)


def _short(name) -> str:
    """/Game/A/B.B -> B"""
    return re.sub(r"^.*[/.]", "", str(name)) if name else ""


def _tail(name, *heads) -> str:
    """STUI_ETier_2 -> 2, STUI_TPoiType_Outpost_General -> Outpost_General"""
    text = _short(name)
    for head in heads:
        if text.startswith(head):
            return text[len(head):]
    return text


def _plain(text) -> str:
    """A text of the game without its marks: <action id="Craft"/> -> [Craft]."""
    text = re.sub(r'<action id="?([\w ]+)"?\s*/>', r"[\1]", (text or {}).get("text", "") if isinstance(text, dict) else (text or ""))
    return _MARKUP.sub("", text).strip()


def _n(value) -> str:
    return f"{value:g}" if isinstance(value, float) else str(value)


class Things:
    """What a thing is in the game's own words: its recipe, what that is built on, its tags, its tier."""

    def __init__(self, table: dict, folder: Path = DATA) -> None:
        self.table, self.keys, self.names = table, {}, {}
        for file, part, field in (("people.json", "people", "dcr"), ("creatures.json", "creatures", "dcr"),
                                  ("item_catalog.json", "rows", "asset")):
            try:
                rows = json.loads((folder / file).read_text(encoding="utf-8")).get(part, {})
            except (OSError, ValueError):
                continue
            for key, row in rows.items():
                recipe = _short(row.get(field))
                if recipe:
                    self.keys.setdefault(key, recipe)
                    if isinstance(row.get("name"), str) and "." not in row["name"]:
                        self.names.setdefault(recipe, row["name"])
        self.keys.setdefault("land_claim_main_base", "DCR_LandClaim_MainBase")      # the ranch: building.py founds it, it is no item
        try:                                             # what the hands hold: "axe", "spear", "pistol_single_action"
            from .weapons import WEAPONS
            for key, weapon in WEAPONS.items():
                self.keys.setdefault(key, _short(weapon.asset))
        except Exception:  # noqa: BLE001 - then a weapon is known by its recipe name only
            pass

    def of(self, name) -> dict:
        """{"dcr", "is", "agent_types", "item_types", "object_types", "tier"} of a server key or a recipe name."""
        if not name:
            return {"dcr": "", "is": []}
        name = str(name)
        recipe = self.keys.get(name) or _short(name)
        return {"dcr": recipe, "is": [], **self.table.get(recipe, {})}

    def name(self, recipe: str) -> str:
        return self.names.get(recipe) or re.sub(r"^DCR_(Item_)?", "", recipe).replace("_", " ")


class Objective:
    __slots__ = ("key", "criteria", "guid", "kind", "trigger", "text", "description", "target", "id_tracked", "conditions", "source", "asks_far",
                 "least")

    def __init__(self, criteria: str, row: dict, tracker: bool) -> None:
        self.criteria, self.guid = criteria, row.get("guid") or ""
        self.key = f"{criteria}|{self.guid}"
        self.kind, self.trigger = row.get("type") or "Trigger", row.get("trigger")
        self.text, self.description = _plain(row.get("text")), _plain(row.get("description"))
        count = row.get("count") or 0
        self.target = None if tracker else (count if count > 0 else 1)      # a tracker has no end
        self.id_tracked = bool(row.get("id_tracked"))
        self.conditions = [c for c in row.get("conditions") or [] if c.get("kind")]
        values = [(c["kind"], c.get("values") or {}) for c in self.conditions]
        ranges = [(v if kind == "Distance" else v.get("Distance") or {}).get("Range") or {} for kind, v in values]          # as _holds() asks it
        self.asks_far = any(ranges)
        self.least = max((float(r["Min"]) for r in ranges if r.get("Min") is not None), default=None)   # metres at least; None: none asked
        src = row.get("source") or {}
        self.source = (src.get("criteria"), src.get("objective")) if src else None


class Challenge:
    __slots__ = ("key", "title", "text", "set", "group", "tier", "index", "needed", "objectives", "reward", "series")

    def __init__(self, key: str, row: dict, tracker: bool = False) -> None:
        self.key, self.title, self.text = key, _plain(row.get("name")) or key, _plain(row.get("description"))
        self.set, self.group, self.tier, self.index = row.get("set"), row.get("group"), row.get("tier"), row.get("index", 0)
        self.objectives = [Objective(key, o, tracker) for o in row.get("objectives") or []]
        self.needed = row.get("objective_count") or len(self.objectives)
        self.reward, self.series = row.get("reward"), row.get("series")


class Challenges:
    """One per server. `say(text)` puts a line into the chat box; `zones` (zones.Zones) and `where()` (the player's place)
    let it know the tier and the region of a place; all three may be missing."""

    def __init__(self, say=None, zones=None, where=None, folder: Path = DATA, table: dict | None = None) -> None:
        self.say_, self.zones, self.where = say, zones, where
        data = table if table is not None else json.loads((folder / "challenges.json").read_text(encoding="utf-8"))
        from . import harvest_fest                       # ALTA_HARVEST_FEST: a group for that set; without it the same table
        self.data = data = harvest_fest.grouped(data)
        self.things = Things(data.get("things", {}), folder)
        self.sets, self.groups = data.get("sets", {}), data.get("groups", {})
        self.challenges = {k: Challenge(k, row) for k, row in data.get("challenges", {}).items() if row.get("group")}
        self.trackers = {k: Challenge(k, row, tracker=True) for k, row in data.get("trackers", {}).items()}
        self.objectives = {o.key: o for c in (*self.challenges.values(), *self.trackers.values()) for o in c.objectives}
        self.by_event: dict[str, list[Objective]] = {}
        for o in self.objectives.values():
            if o.kind == "Trigger":
                for event in FEEDS.get(o.trigger, ((), False))[0]:
                    self.by_event.setdefault(event, []).append(o)
        self.tier = 1
        self.counts: dict[str, float] = {}               # objective key -> how many
        self.seen: dict[str, set] = {}                   # objective key -> the ids already counted (id-tracked ones)
        self.lasting = None                              # lasting(id of an "open") -> a name that is the same at the next join
        self.done: set[str] = set()                      # challenges finished
        self.told: set[str] = set()                      # ... and told to events.py: never twice, not after restore() either
        self.objectives_done: set[str] = set()
        self.heard: set[str] = set()                     # events that did arrive in this run
        self.away = None, frozenset()                    # metres of the event that is counted now, the goals it counts for that ask for one
        self.readers: dict[str, list[Objective]] = {}    # a tracker's objective -> the goals that read its count
        for c in self.challenges.values():
            for o in c.objectives:
                if o.kind == "ObjectiveProgress" and o.source:
                    self.readers.setdefault(f"{o.source[0]}|{o.source[1]}", []).append(o)
        self.listener = None                             # what from_env() gave to events.listen()
        self.unlocks = None                              # personal_rewards.py: /challenges unlocks
        self.journal = None                              # journal.py (ALTA_JOURNAL): the facts no event says

    # ---- saying and telling ------------------------------------------------------------------------------------
    def say(self, text: str) -> None:
        log.info("[CHALLENGE] %s", text)
        if self.say_ is not None:
            try:
                self.say_(text)
            except Exception:  # noqa: BLE001 - a chat fault must not stop the counting
                log.exception("[CHALLENGE] the chat line could not be said")

    def set_name(self, c: Challenge) -> str:
        """"company" or "personal", the two names events.py knows. Achievements are the player's own: "personal"."""
        return "company" if c.group == "company" else "personal"

    def reward_of(self, c: Challenge) -> dict:
        """What the game's data says the challenge gives, as a plain dict; {} for none. Nothing is handed out here."""
        return self._reward(c.reward)

    def _reward(self, reward) -> dict:
        if not reward:
            return {}
        out = {}
        mail = self.data.get("mails", {}).get(reward.get("mail") or "")
        if mail:
            out.update(mail=reward["mail"], subject=_plain(mail.get("subject")), sender=_plain(mail.get("sender")),
                       delivery_seconds=mail.get("delivery_seconds"),
                       items=[{"asset": a.get("asset"), "key": self._key_of(a.get("asset")), "count": a.get("count", 1),
                               **({"payloads": a["payloads"]} if a.get("payloads") else {})} for a in mail.get("attachments") or []])
        if reward.get("unlocks"):
            out["unlocks"] = list(reward["unlocks"])
        return out

    def _key_of(self, recipe):
        if not hasattr(self, "_back"):
            self._back = {}
            for key, r in self.things.keys.items():
                self._back.setdefault(r, key)
        return self._back.get(recipe)

    def set_rewards(self, tier: int) -> list[dict]:
        """The rewards of a company tier as the data names them: [{"threshold": 7, "type": "NextTier", "reward": {...}}, ...]."""
        name = next((s for s in self.groups.get("company", {}).get("sets", []) if self.sets.get(s, {}).get("tier") == tier), None)
        return [{"threshold": w.get("threshold"), "type": w.get("type"), "text": _plain(w.get("description")),
                 "reward": self._reward(w.get("reward"))} for w in self.sets.get(name, {}).get("rewards", [])]

    # ---- the events ----------------------------------------------------------------------------------------------
    def on_event(self, what: str, facts: dict) -> None:
        """The listener. Never raises."""
        try:
            if what == "tier":
                self.tier = max(1, int(facts.get("tier") or 1))
                return
            if what in ("challenge", "reward", "mail"):
                return
            self.heard.add(what)
            facts = lawless.with_place(self._with_place(facts), self.where)          # ALTA_LAWLESS: "pvp"; the same without it
            facts = self._as_told(what, facts)
            if self.journal is not None:
                facts = self.journal.facts(what, facts)
            changed, far, counted, short = False, set(), False, None
            for o in self.by_event.get(what, ()):
                if o.target is not None and o.criteria in self.done:
                    continue
                wanted = what == "kill" and o.least is not None and self._wanted(o)      # before this kill is counted
                first = wanted and not self.counts.get(o.key)                            # ... and no kill counted for it yet
                add = self._adds(o, what, facts)
                if add:
                    self.counts[o.key] = self.counts.get(o.key, 0) + add
                    changed = True
                    if o.asks_far and what == "kill":      # not a cast of the rod
                        far.add(o.key)
                    counted = counted or wanted
                elif first and self._nearly(o, facts):   # only until its first kill from far enough: see the top
                    short = o.least if short is None else min(short, o.least)
            if changed:
                self.away = facts.get("distance"), far
                try:
                    self._look()
                finally:
                    self.away = None, frozenset()
            if counted or short is not None:
                self._tell_far(facts.get("distance"), None if counted else short)
        except Exception:  # noqa: BLE001 - a counting fault must not stop a shot or a craft
            log.exception("[CHALLENGE] the event %s %r was not counted", what, facts)

    @staticmethod
    def _as_told(what: str, facts: dict) -> dict:
        """The facts under the names this module reads, from the names the tellers use today.
        events.tell(what, **facts) cannot carry a fact that is itself called "what" (its first parameter has that name), so
        outposts.py tells a discovery's sort as `sort`, and a tree or a chest comes as `thing`."""
        out = dict(facts)
        if "what" not in out:
            other = out.get("sort", out.get("thing"))
            if other is not None:
                out["what"] = other
        if what == "discover":                           # outposts.py: kind="Outpost_General" (the game's name), tier = the area's
            if "poi_type" not in out and isinstance(out.get("kind"), str):
                out["poi_type"] = out["kind"]
            if "zone_tier" not in out and out.get("tier"):
                out["zone_tier"] = out["tier"]
        elif what == "buy" and str(out.get("item", "")).lower() in ("mule", "horse"):
            out.setdefault("type", str(out["item"]).lower())                  # horses.py tells a bought mule as a "buy"
        elif what in ("fish", "cast"):                   # fishing.py: `spot`, True only for a perfect cast into a school of fish.
            if "spot" in out:                            # READ DR_Component_AttackType_Fishing [114]: the school is set only then
                out.setdefault("school", bool(out["spot"]))
            if what == "fish" and out.get("rarity"):     # READ DR_Fish [4]-[7]: every fish above common is also of the type
                rare = str(out["rarity"]).replace("_", "").lower()               # Uncommon, one above that of the type Rare too
                out.setdefault("item_type", {"common": (), "uncommon": ("Uncommon",)}.get(rare, ("Uncommon", "Rare")))
            if what == "cast" and out.get("distance") is not None:
                out["distance"] = float(out["distance"]) / 100.0              # READ FN_CriteriaCondition_Distance_Compare: metres
        return out

    def _with_place(self, facts: dict) -> dict:
        """Adds zone_tier and zone when the place is known and the event does not say them itself."""
        if self.zones is None or ("zone_tier" in facts and "zone" in facts):
            return facts
        place = facts.get("place")
        if place is None and self.where is not None:
            try:
                place = self.where()
            except Exception:  # noqa: BLE001
                place = None
        if not place:
            return facts
        try:
            here = self.zones.facts(float(place[0]), float(place[1]))
        except Exception:  # noqa: BLE001
            return facts
        out = dict(facts)
        if "tier" in here:
            out.setdefault("zone_tier", here["tier"])
        if "zone" in here:
            out.setdefault("zone", here["zone"])
        return out

    def _adds(self, o: Objective, what: str, facts: dict) -> float:
        """How much this event adds to the objective: 0 when it is not for it."""
        events_, by_count = FEEDS[o.trigger]
        t = o.trigger
        if what == "kill" and facts.get("kind") not in ("person", "animal"):
            return 0                                     # the game counts agents (DR_HealthDeathReive_Common), never a thing
        if t == "CRD_Damage" and not any(c["kind"] == "Damage" and (c.get("values") or {}).get("KillingBlow") for c in o.conditions):
            return 0                                     # damage without a kill: no event says that
        if t == "CRD_Mine" and str(facts.get("source", "")).lower() not in ROCK:
            return 0
        if t == "CRD_Fell" and facts.get("what") == "rock":
            return 0                                     # gathering.py tells a broken rock as "fell" too; READ: only DR_HarvestableTree tells CRD_Fell
        if t == "CRD_Mount_Purchase" and what == "buy" and "type" not in facts:
            return 0                                     # a "buy" of something that is no mount
        if t == "CRD_ItemEntersInventory" and what == "gather" and str(facts.get("source", "")).lower() == "body":
            return 0                                     # harvesting.py tells what a body gave twice, as "gather" and as "loot"
        if t == "CRD_CompleteJob" and facts.get("state") != "done":
            return 0
        if t == "CRD_Interact" and what == "loot" and not ("what" in facts and "id" in facts):
            return 0                                     # one "loot" per item taken would count a chest several times
        if t == "CRD_Discover":                          # ALTA_SUBZONES=count: the 90 regions of the map. Off: None
            from . import subzones
            more = subzones.adds(o.conditions, facts, self.counts.get(o.key, 0))
            if more is not None:
                return more
        for c in o.conditions:
            if not self._holds(c, t, facts):
                return 0
        ident = facts.get("id", facts.get("name") if what == "discover" else None)
        # a stack that comes in adds up whatever id the event carries; only a thing that is opened or found counts once
        if ident is not None and (o.id_tracked or (not by_count and what in ("loot", "open", "discover"))):
            seen = self.seen.setdefault(o.key, set())
            if what == "open" and self.lasting is not None:
                ident = self.lasting(ident)              # a thing's number is another thing's at the next join
            ident = str(ident)
            if ident in seen:
                return 0
            seen.add(ident)
        if not by_count:
            return 1
        try:
            count = float(facts.get("count", 1))
        except (TypeError, ValueError):
            return 0
        return count if count > 0 and count == count else 0

    # ---- the conditions, as the game's FN_CriteriaCondition_*_Compare ----------------------------------------------
    def _holds(self, c: dict, trigger: str, facts: dict) -> bool:
        kind, context, v = c["kind"], (c.get("context") or "Target"), c.get("values") or {}
        if kind == "Item":
            fact = {"Weapon": "weapon", "Tool": "tool", "Bait": "bait"}.get(context, "item")
            if fact not in facts:
                return False
            return self._item(v, facts[fact], facts if fact == "item" else {})
        if kind == "Agent":
            return "who" in facts and self._agent(v, facts)
        if kind == "WorldObject":
            return "what" in facts and self._object(v, facts)
        if kind == "Location":
            return self._location(v, facts)
        if kind == "Damage":
            if v.get("Crit") and not facts.get("head"):
                return False
            if v.get("DamageTypes"):
                have = facts.get("damage_type")
                have = {have} if isinstance(have, str) else set(have or ())
                if not {_tail(x, "STU_TDamageType_", "STUI_TDamageType_") for x in v["DamageTypes"]} <= have:
                    return False
            rng = (v.get("Distance") or {}).get("Range") or {}
            return self._in_range(rng, facts.get("distance")) if rng else True
        if kind == "Distance":
            rng = v.get("Range") or {}
            return self._in_range(rng, facts.get("distance")) if rng else True
        if kind == "Discover":
            if v.get("Types"):
                have = set(DISCOVERY.get(str(facts.get("what", "")).lower(), ()))
                extra = facts.get("discovery_type")
                have |= {extra} if isinstance(extra, str) else set(extra or ())
                if not {_tail(x, "STUI_TDiscoveryType_") for x in v["Types"]} <= have:
                    return False
            return self._tier(v.get("Tier"), facts.get("tier"))
        if kind == "Tier":
            return self._tier(v, facts.get("tier"))
        if kind == "PlayerState":
            return v.get("IsMounted") is None or bool(facts.get("mounted")) == bool(v["IsMounted"])
        if kind == "TimeOfDay":
            if "night" not in facts:
                return not (v.get("Nighttime") or v.get("Daytime"))
            return not ((v.get("Nighttime") and not facts["night"]) or (v.get("Daytime") and facts["night"]))
        if kind == "Mount":
            if v.get("Type") and _tail(v["Type"], "STUI_EMountType_").lower() != str(facts.get("type", "")).lower():
                return False
            bond = v.get("BondLevel") or {}
            if bond.get("Value") is not None:
                op = COMPARE.get(_tail(bond.get("Compairson"), "STUI_EMathCompare_"), COMPARE["Equal"])
                return facts.get("level") is not None and op(float(facts["level"]), float(bond["Value"]))
            return True
        if kind == "Building":
            return not v.get("BuildingType") or _tail(v["BuildingType"], "STUI_TBuildingType_").lower() == str(facts.get("type", "")).lower()
        if kind == "Mine":
            rng = (v.get("Level") or {}).get("Range") or {}
            return self._in_range(rng, facts.get("level")) if rng else True
        if kind == "Fishing":
            if v.get("School") is not None and not facts.get("school"):
                return False
            return v.get("Bait") is None or ("bait" in facts and self._item(v["Bait"] or {}, facts["bait"], {}))
        if kind == "Custom":
            return not v.get("Identifier") or _tail(v["Identifier"], "STUI_ECustomCriteriaId_") == _tail(facts.get("id"), "STUI_ECustomCriteriaId_")
        return False                                     # a kind this module does not know is never met

    @staticmethod
    def _in_range(rng: dict, value) -> bool:
        if value is None:
            return False
        value = float(value)
        return (rng.get("Min") is None or value >= float(rng["Min"])) and (rng.get("Max") is None or value <= float(rng["Max"]))

    @staticmethod
    def _tier(cond, value) -> bool:
        if not cond or not cond.get("Tier"):
            return True
        if value is None:
            return False
        try:
            want, have = int(_tail(cond["Tier"], "STUI_ETier_")), int(value)
        except (TypeError, ValueError):
            return False
        return COMPARE.get(_tail(cond.get("Compairson"), "STUI_EMathCompare_"), COMPARE["Equal"])(have, want)

    @staticmethod
    def _is(thing: dict, recipe, exact) -> bool:
        recipe = _short(recipe)
        return thing["dcr"] == recipe or (not exact and recipe in thing["is"])

    def _item(self, v: dict, key, facts: dict) -> bool:
        thing = self.things.of(key)
        if v.get("Item") and not self._is(thing, v["Item"], v.get("ExactMatch")):
            return False
        if v.get("Unarmed") and key not in ("", None, "fists"):
            return False
        if v.get("Types") and not {_tail(x, "STU_TItemType_", "STUI_TItemType_") for x in v["Types"]} \
                <= {*thing.get("item_types", ()), *facts.get("item_type", ())}:
            return False
        quality = v.get("Quality") or {}
        if quality.get("Quality"):
            order = {"common": 0, "uncommon": 1, "rare": 2, "epic": 3, "legendary": 4}
            want, have = order.get(_tail(quality["Quality"], "STUI_EQuality_").lower()), order.get(str(facts.get("quality", "")).lower())
            if want is None or have is None or not COMPARE.get(_tail(quality.get("Compairson"), "STUI_EMathCompare_"), COMPARE["Equal"])(have, want):
                return False
        return self._tier(v.get("Tier"), facts.get("item_tier", thing.get("tier")))

    def _agent(self, v: dict, facts: dict) -> bool:
        thing = self.things.of(facts.get("who"))
        if v.get("Agent") and not self._is(thing, v["Agent"], v.get("ExactMatch")):
            return False
        if v.get("Types") and not {_tail(x, "STUI_TAgentType_") for x in v["Types"]} <= set(thing.get("agent_types", ())):
            return False
        tier = facts.get("tier")
        return self._tier(v.get("Tier"), thing.get("tier") if tier is None else tier)

    def _object(self, v: dict, facts: dict) -> bool:
        thing = self.things.of(facts.get("what"))
        if v.get("Specific") and not self._is(thing, v["Specific"], not v.get("IncludeDerivedDcrs")):
            return False
        have = set(thing.get("object_types", ()))
        extra = facts.get("object_type")
        have |= {extra} if isinstance(extra, str) else set(extra or ())
        if v.get("Types") and not {_tail(x, "STUI_TWorldObjectType_") for x in v["Types"]} <= have:
            return False
        return self._tier(v.get("Tier"), facts.get("tier", thing.get("tier")))

    def _location(self, v: dict, facts: dict) -> bool:
        if v.get("IsPvP") and not facts.get("pvp"):
            return False
        if v.get("ZoneDefinition"):
            squeeze = lambda s: re.sub(r"[^a-z]", "", str(s).lower())  # noqa: E731
            if squeeze(_tail(v["ZoneDefinition"], "AZD_")) != squeeze(_tail(facts.get("zone", ""), "AZD_")):
                return False
        if not self._tier(v.get("ZoneTier"), facts.get("zone_tier")) or not self._tier(v.get("PoITier"), facts.get("poi_tier")):
            return False
        if v.get("PoiTypes"):
            have = facts.get("poi_type")
            have = {have} if isinstance(have, str) else set(have or ())
            if not {_tail(x, "STUI_TPoiType_") for x in v["PoiTypes"]} <= {_tail(x, "STUI_TPoiType_") for x in have}:
                return False
        mine = v.get("Mine")
        if mine is not None:
            if mine.get("Type") and _tail(mine["Type"], "STUI_EMineType_").lower() != str(facts.get("mine", "")).lower():
                return False
        return True

    # ---- where things stand --------------------------------------------------------------------------------------
    def progress(self, o: Objective) -> float:
        if o.kind == "ObjectiveProgress" and o.source:
            return self.counts.get(f"{o.source[0]}|{o.source[1]}", 0)
        if o.kind == "CriteriaComplete" and o.source:
            return 1 if o.source[0] in self.done else 0
        return self.counts.get(o.key, 0)

    def complete(self, o: Objective) -> bool:
        return o.target is not None and self.progress(o) >= o.target

    def _look(self, quiet: bool = False) -> None:
        """Marks what has become complete; says and tells it unless `quiet` (a restore)."""
        again = True
        while again:
            again = False
            for c in self.challenges.values():
                if c.key in self.done:
                    continue
                ready = 0
                for o in c.objectives:
                    if self.complete(o):
                        ready += 1
                        if o.key not in self.objectives_done:
                            self.objectives_done.add(o.key)
                            if not quiet and len(c.objectives) > 1:
                                self.say(f"Objective done: {o.text or o.trigger} ({c.title}){self._from(o)}")
                if c.objectives and ready >= c.needed:
                    self.done.add(c.key)
                    again = True                         # another challenge may wait for this one
                    if not quiet:
                        self._finished(c)

    def _finished(self, c: Challenge) -> None:
        where = f"Tier {c.tier}" if c.group == "company" else "achievement" if c.group == "achievements" \
            else "event" if c.group == "events" else "personal"
        self.say(f"Challenge done: {c.title} ({where}){self._from(c.objectives[0]) if len(c.objectives) == 1 else ''}")
        if c.key in self.told:
            return
        self.told.add(c.key)
        events.tell("challenge", name=c.key, set=self.set_name(c), tier=c.tier or 1, state="done",
                    title=c.title, group=c.group, reward=self.reward_of(c))

    # ---- the metres of a kill from far off, where the owner reads them (see the top) -----------------------------
    def _wanted(self, o: Objective) -> bool:
        """A goal that asks for a kill from so many metres or more is not reached yet. A tracker counts for ever: one of the goals that read it."""
        if o.target is not None:
            return self.counts.get(o.key, 0) < o.target
        return any(r.criteria not in self.done and not self.complete(r) for r in self.readers.get(o.key, ()))

    def _nearly(self, o: Objective, facts: dict) -> bool:
        """This kill has everything the goal asks but the metres, and at least NEARLY of those. Asks only: nothing is counted or marked."""
        metres = facts.get("distance")
        if metres is None or not o.least * NEARLY <= float(metres) < o.least or facts.get("kind") not in ("person", "animal"):
            return False
        if o.trigger == "CRD_Damage" and not any(c["kind"] == "Damage" and (c.get("values") or {}).get("KillingBlow") for c in o.conditions):
            return False
        as_far = dict(facts, distance=o.least)
        return all(self._holds(c, o.trigger, as_far) for c in o.conditions)

    def _tell_far(self, metres, least) -> None:
        """One line for this kill: how far it was; `least`: the metres the nearest goal it missed asks, None: it counted. Whole metres, never
        rounded up, so 29.9 m is "29 m" and not "30 m". OURS, both texts. Through the small line under the compass only (red_message.lines):
        the chat line is switched off in the owner's files, and the big message is no place for it. As a line that gives way (soft): what
        else is told AFTER it at this kill in the same place stays, and the metres are then not shown. A line told just BEFORE it in
        that place is pushed out by the metres (see the top for both). Never raises."""
        if metres is None:
            return
        text = f"Kill from {math.floor(float(metres))} m" + ("" if least is None else f": not far enough, it takes {least:g} m")
        log.info("[CHALLENGE] %s", text)
        try:
            from . import red_message
            if red_message.lines():
                red_message.say(text, calm=True, soft=True)
        except Exception:  # noqa: BLE001 - a line that fails must not stop the counting
            log.exception("[CHALLENGE] the metres of the kill could not be told")

    def _from(self, o: Objective) -> str:
        """", from 41 m" behind a goal that asks for a distance and was reached by what is counted now; "" behind every other one. OURS: the game
        names no distance, so nobody can tell a kill from 41 m from one that was given by mistake (the owner's bug 41 of 26 December 2026: "30m kill
        bug deffo want 30 m". GUESS: that this is what he meant). MEASURED in that run: it was 41 to 42 m, by the camera the game reported and the
        place of the body; the count was right. Whole metres, never rounded up. A challenge with several goals says it with the goal alone:
        another goal, one without a distance, may be the one that finishes it."""
        metres, goals = self.away
        key = f"{o.source[0]}|{o.source[1]}" if o.kind == "ObjectiveProgress" and o.source else o.key
        if metres is None or key not in goals:
            return ""
        return f", {'the last ' if o.target > 1 else ''}from {math.floor(float(metres))} m"

    # ---- why something is not counted yet ------------------------------------------------------------------------
    def missing(self, o: Objective) -> str:
        """"" when the events of events.py can count this objective today, else what is missing, in a few words."""
        if o.kind != "Trigger":
            src = self.objectives.get(f"{o.source[0]}|{o.source[1]}") if o.source and o.source[1] else None
            return self.missing(src) if src is not None else ""
        feeds = FEEDS.get(o.trigger)
        if feeds is None:
            return f"nothing feeds {o.trigger}"
        says = self.journal.says() if self.journal is not None else {}
        if self.journal is not None and (why := self.journal.never(o)):
            return why
        known = [e for e in feeds[0] if ((e in TOLD or says.get(e)) and (e not in TELLER or _on(TELLER[e]))) or e in self.heard]
        known.sort(key=lambda e: e not in AGREED)
        if not known:
            return f"nobody tells the event \"{feeds[0][0]}\"" + (f" ({TELLER[feeds[0][0]]} is off)" if feeds[0][0] in TELLER else "")
        if o.trigger == "CRD_Damage" and not any(c["kind"] == "Damage" and (c.get("values") or {}).get("KillingBlow") for c in o.conditions):
            return "damage without a kill is not told"
        if not any(e in AGREED for e in known):
            return ""                                    # an event from outside events.py that did arrive: it is taken at its word
        have = set().union(*(AGREED.get(e, set()) | says.get(e, set()) for e in known))
        if _on("ALTA_MINE"):
            have = have.union(*(MINE_FACTS.get(e, set()) for e in known))
        if self.zones is not None:
            have |= {"zone", "zone_tier"}
        if lawless.now() is not None:
            have.add("pvp")
        need = set()
        for c in o.conditions:
            v, kind = c.get("values") or {}, c["kind"]
            if kind == "Item":
                need.add({"Weapon": "weapon", "Tool": "tool", "Bait": "bait"}.get(c.get("context") or "Target", "item"))
                if (v.get("Quality") or {}).get("Quality"):
                    need.add("quality")
            elif kind == "Agent":
                need.add("who")
            elif kind == "WorldObject":
                need.add("what")
                if _short(v.get("Specific")) in ABSENT and "open" in known and lawless.now() is None:
                    return ABSENT[_short(v["Specific"])]
            elif kind == "Location":
                need |= {f for f, k in (("pvp", "IsPvP"), ("zone", "ZoneDefinition"), ("poi_type", "PoiTypes"), ("mine", "Mine")) if v.get(k)}
                need |= {f for f, k in (("zone_tier", "ZoneTier"), ("poi_tier", "PoITier")) if (v.get(k) or {}).get("Tier")}
            elif kind == "Damage":
                need |= {f for f, k in (("damage_type", "DamageTypes"), ("distance", "Distance")) if v.get(k)}
                if _on("ALTA_TRAMPLING") and v.get("DamageTypes") == ["STU_TDamageType_Trample"]:
                    need.discard("damage_type")          # trampling.py says it with the kill
            elif kind in ("Distance",):
                need.add("distance")
            elif kind == "Tier":
                need.add("tier")
            elif kind == "Discover":
                if (v.get("Tier") or {}).get("Tier"):
                    need.add("tier")
            elif kind == "PlayerState":
                need.add("mounted")
            elif kind == "TimeOfDay":
                need.add("night")
            elif kind == "Mount":
                need |= {"type"} | ({"level"} if v.get("BondLevel") else set())
            elif kind in ("Building",):
                need.add("type")
            elif kind == "Mine":
                need.add("level")
            elif kind == "Fishing":
                need.add("school")
            elif kind == "Custom":
                need.add("id")
        lack = sorted(need - have)
        if lack:
            return f"the event \"{known[0]}\" does not say: {', '.join(lack)}"
        return ""

    def countable(self, c: Challenge) -> bool:
        return all(not self.missing(o) for o in c.objectives)

    # ---- the chat commands (the main session wires them) --------------------------------------------------------
    def company(self, tier: int) -> list[Challenge]:
        return sorted((c for c in self.challenges.values() if c.group == "company" and c.tier == tier), key=lambda c: c.index)

    def needed_for_next(self, tier: int):
        return next((w["threshold"] for w in self.set_rewards(tier) if w["type"] == "NextTier"), None)

    def _row(self, number: int, c: Challenge) -> str:
        ready = sum(1 for o in c.objectives if self.complete(o))
        mark = "done" if c.key in self.done else f"{ready}/{len(c.objectives)}"
        return f"{number:2d} [{mark}] {c.title}" + ("" if c.key in self.done or self.countable(c) else " *")

    def listing(self, rest: str = "") -> str:
        """/challenges [1..4 | personal [set] | achievements]: the challenges of the player's tier with how far each is."""
        word = rest.strip().lower()
        if self.unlocks is not None and word.startswith("unlock"):
            return self.unlocks(word)
        if word.startswith(("personal", "achievement")):
            return self._personal(word)
        from . import harvest_fest
        if (fest := harvest_fest.asked(self, word)):
            return fest
        tier = int(word) if word.isascii() and word.isdigit() else self.tier
        rows = self.company(tier)
        if not rows:
            return f"There are no company challenges of tier {tier}. Tiers are 1 to {max((c.tier or 0) for c in self.challenges.values())}."
        done, need = sum(1 for c in rows if c.key in self.done), self.needed_for_next(tier)
        head = f"Tier {tier} company challenges: {done} of {len(rows)} done" + (f", {need} open tier {tier + 1}" if need else "")
        if tier != self.tier:
            head += f" (you are in tier {self.tier})"
        lines = [head] + [self._row(i + 1, c) for i, c in enumerate(rows)]
        if any(line.endswith(" *") for line in lines):
            lines.append("* has an objective that cannot be counted yet. /challenges show <number> shows one.")
        lines += harvest_fest.line(self)
        return "\n".join(lines)

    def _personal(self, word: str) -> str:
        group = "achievements" if word.startswith("achievement") else "personal"
        part = word.split(None, 1)[1] if " " in word else ""
        sets = [s for s in self.groups.get(group, {}).get("sets", []) if s in self.sets]
        named = [(s, _plain(self.sets[s].get("name")) or s) for s in sets]
        chosen = [s for s, n in named if part and part in n.lower()] or (sets if len(sets) == 1 else [])
        if not chosen:
            lines = [f"{group.capitalize()} challenges, by set (/challenges {group} <set>):"]
            for s, n in named:
                rows = [c for c in self.challenges.values() if c.set == s]
                lines.append(f"  {n}: {sum(1 for c in rows if c.key in self.done)} of {len(rows)} done")
            return "\n".join(lines)
        rows = sorted((c for c in self.challenges.values() if c.set == chosen[0]), key=lambda c: c.index)
        head = f"{dict(named)[chosen[0]]}: {sum(1 for c in rows if c.key in self.done)} of {len(rows)} done"
        return "\n".join([head] + [self._row(i + 1, c) for i, c in enumerate(rows)])

    def find(self, text: str) -> Challenge:
        """A challenge by its number in the listing of the player's tier, its name, or a part of either name."""
        text = text.strip()
        if not text:
            raise ValueError("which challenge? /challenges lists them")
        if text.isascii() and text.isdigit():
            rows = self.company(self.tier)
            if not 1 <= int(text) <= len(rows):
                raise ValueError(f"tier {self.tier} has the challenges 1 to {len(rows)}")
            return rows[int(text) - 1]
        low = text.lower()
        order = sorted(self.challenges.values(), key=lambda c: (c.group != "company", abs((c.tier or 9) - self.tier), c.index))
        for test in (lambda c: c.key.lower() == low or c.title.lower() == low,
                     lambda c: low in c.title.lower(), lambda c: low in c.key.lower()):
            hit = next((c for c in order if test(c)), None)
            if hit is not None:
                return hit
        raise ValueError(f"no challenge is called {text!r}")

    def details(self, rest: str) -> str:
        """/challenge <number or name>: one challenge with every objective and what the data says it gives."""
        c = self.find(rest)
        where = f"tier {c.tier}" if c.group == "company" else c.group
        ready = sum(1 for o in c.objectives if self.complete(o))
        lines = [f"{c.title} ({where}): " + ("done" if c.key in self.done else f"{ready} of {len(c.objectives)} objectives")]
        if c.text:
            lines.append(c.text)
        for i, o in enumerate(c.objectives):
            have = min(self.progress(o), o.target)
            why = "" if self.complete(o) else self.missing(o)
            lines.append(f"{i + 1:2d} {o.text or o.trigger} {_n(have)}/{_n(o.target)}" + (f"  (cannot be counted yet: {why})" if why else ""))
        gives = self.reward_of(c)
        if gives:
            items = ", ".join(f"{_n(i['count'])} {self.things.name(i['asset'])}" for i in gives.get("items", []))
            lines.append("Gives: " + "; ".join(x for x in (items, ", ".join(gives.get("unlocks", []))) if x))
        return "\n".join(lines)

    def force(self, rest: str) -> str:
        """/challengedone <challenge> [objective number]: a test helper that completes one objective, or all of them.
        The game has the same cheat ("Force Criteria Objective Complete" in DR_Component_ChallengeManager)."""
        words = rest.split()
        number = int(words.pop()) if len(words) > 1 and words[-1].isascii() and words[-1].isdigit() else None
        c = self.find(" ".join(words))
        if c.key in self.done:
            return f"{c.title} is done already."
        if number is not None and not 1 <= number <= len(c.objectives):
            raise ValueError(f"{c.title} has the objectives 1 to {len(c.objectives)}")
        for o in (c.objectives if number is None else [c.objectives[number - 1]]):
            self._fill(o, set())
        self._look()
        return f"{c.title}: " + ("done." if c.key in self.done else f"objective {number} completed.")

    def _fill(self, o: Objective, on_the_way: set) -> None:
        if o.key in on_the_way:
            return
        on_the_way.add(o.key)
        if o.kind == "ObjectiveProgress" and o.source:
            key = f"{o.source[0]}|{o.source[1]}"
            self.counts[key] = max(self.counts.get(key, 0), o.target or 1)
        elif o.kind == "CriteriaComplete" and o.source:
            other = self.challenges.get(o.source[0])
            for x in (other.objectives if other is not None else ()):
                self._fill(x, on_the_way)
        else:
            self.counts[o.key] = max(self.counts.get(o.key, 0), o.target or 1)

    # ---- saving --------------------------------------------------------------------------------------------------
    def state(self) -> dict:
        """Everything counted, as plain data for a save file."""
        from . import harvest_fest                       # what a save says of the fest stays in it while its switch is off
        return harvest_fest.with_kept(self, {"version": VERSION, "tier": self.tier,
                "counts": {k: v for k, v in sorted(self.counts.items()) if v},
                "seen": {k: sorted(v) for k, v in sorted(self.seen.items()) if v},
                "done": sorted(self.done), "told": sorted(self.told)})

    def restore(self, saved: dict | None) -> None:
        """Takes a state() back. Says nothing and tells nothing: what was done before the save was told then."""
        try:
            saved = saved if isinstance(saved, dict) else {}
            part = lambda name, kind: saved.get(name) if isinstance(saved.get(name), kind) else kind()  # noqa: E731
            number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)  # noqa: E731
            tier = saved.get("tier", 1)
            top = max((c.tier or 1 for c in self.challenges.values()), default=1)
            tier = min(top, max(1, int(tier))) if number(tier) else 1
            counts = {str(k): v if isinstance(v, int) or v != int(v) else int(v) for k, v in part("counts", dict).items()
                      if str(k) in self.objectives and number(v) and v > 0}
            seen = {str(k): {str(i) for i in v} for k, v in part("seen", dict).items()
                    if str(k) in self.objectives and isinstance(v, list)}
            done = {str(k) for k in part("done", list) if str(k) in self.challenges}
            self.tier, self.counts, self.seen, self.done = tier, counts, seen, done      # all of it or none of it
            from . import harvest_fest
            harvest_fest.keep(self, saved)
            self.objectives_done = set()
            self._look(quiet=True)
            # done before the save = told before the save, also in a file from before "told" was written
            self.told = {str(k) for k in part("told", list) if str(k) in self.challenges} | set(self.done)
        except Exception:  # noqa: BLE001 - a bad save must not stop the server
            log.exception("[CHALLENGE] the saved challenges were not taken back")


current: Challenges | None = None


def chat_say(chat):
    """A say() that puts lines into the chat box the way trade.py does (chat.Chat.lines, cut to the longest line)."""
    lines = getattr(chat, "lines", None)
    if lines is None:
        return None

    def say(text: str) -> None:
        import textwrap
        from .chat import LONGEST
        lines.extend(piece for line in text.split("\n") for piece in textwrap.wrap(line, LONGEST))
    return say


def from_env(world=None, chat=None, say=None, zones=None, where=None, folder: Path = DATA) -> Challenges | None:
    """None unless ALTA_CHALLENGES is on. When on: reads the table, starts listening. `world` (world.World) gives the player's
    place and, with the files of zones.py, the tier and region of a place; `chat` (chat.Chat) is where the lines go."""
    global current
    if current is not None:                              # the tracker of an earlier joining: it must not count and tell as well
        events.forget(current.listener)
        current = None
    if not enabled():
        return None
    if say is None:
        say = chat_say(chat)
    if where is None and world is not None:
        where = lambda: getattr(getattr(world, "player", None), "position", None)  # noqa: E731
    if zones is None and world is not None:
        try:
            from . import zones as zones_
            start = getattr(world, "start", None) or getattr(getattr(world, "player", None), "position", None)
            zones = zones_.Zones.load(start) if start is not None else None
        except Exception as ex:  # noqa: BLE001 - without it a condition on the zone is simply not met
            log.info("[CHALLENGE] no zones: %s", ex)
    try:
        tracker = Challenges(say, zones, where, folder)
    except (OSError, ValueError) as ex:
        log.warning("[CHALLENGE] off: data/challenges.json was not read (%s). Make it with emulator_out/swarm4/progression/extract_challenges.py --write", ex)
        return None
    if world is not None:
        def lasting(ident):
            """A chest or a box is known by what it is and where it stands: its number is dealt anew at every join."""
            thing = getattr(world, "things", {}).get(ident) if isinstance(ident, int) else None
            return ident if thing is None else f"{thing.key}@{round(thing.place[0])},{round(thing.place[1])}"
        tracker.lasting = lasting
    tracker.listener = tracker.on_event                  # kept: events.forget() looks for this very object
    events.listen(tracker.listener)
    current = tracker
    log.info("[CHALLENGE] on: %d challenges, %d objectives counted through events.py",
             len(tracker.challenges), len(tracker.objectives))
    return tracker


def state() -> dict:
    """For the save file: what the tracker of this server has counted; {} when the switch is off."""
    return current.state() if current is not None else {}


def restore(saved: dict | None) -> None:
    if current is not None:
        current.restore(saved)


def listing(rest: str = "") -> str:
    """What the tracker of this server would answer to /challenges; "" when the switch is off (challenge_window.py asks)."""
    return current.listing(rest) if current is not None else ""
