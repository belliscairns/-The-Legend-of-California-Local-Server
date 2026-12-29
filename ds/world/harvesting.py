"""Hunting made useful: a killed animal is a carcass that is skinned once (ALTA_HARVESTING=1, off without it).

  ALTA_HARVESTING=1            a dead animal becomes a carcass; F held near it with a skinning knife skins it
  ALTA_HARVESTING_KNIFE=0      no knife is asked for                 ALTA_HARVESTING_SECONDS=5   how long F is held
  ALTA_HARVESTING_LIFE=300     seconds a carcass lies                ALTA_HARVESTING_SEED=7      the same yields in every run
  ALTA_HARVESTING_SKIN=1       also tells the event "skin" (a NEW kind, not agreed yet: see the notes)
Off: nothing is made, nothing is sent, nothing is listened to; from_env() returns None.
It also stays off while gathering.py skins bodies itself (ALTA_GATHER on without ALTA_GATHER_BODIES=0): one of the two, never both.

READ (the game's own scripts, emulator_out/swarm4/game-side/reader/out):
- DR_AIDeath: a dead animal first becomes lootable (state 5, after IDeath.DelayUntilLootable: 1 second where a recipe says it);
  once that is looted (state 7) and its recipe names IHarvestable.LootTable (state 8), state 9 makes it harvestable:
  Duration 5, OnlyOneInteractor ("Already being skinned"). Without a table the body is destroyed after 1 second (states 11, 15).
  Only the killers and their party may skin it (action 13) for 3 minutes (state 10), then anybody.
- DR_Component_Harvestable: the interaction is ResetOnRelease (state 2: let go and it begins anew), not while swimming; the tool
  is whatever fills an equipment slot of the harvesting type's EquipType (action 38). On completion the table is rolled ONCE for
  the looter (action 17, ITF_IAreaLoot), Harvested is set and SAVED (action 18, state 13), the tool loses 1 durability for each
  thing looted (action 21), CRD_Skin is triggered with the animal (recipe, types, tier), the place and the tool (action 35),
  and the body is destroyed (actions 36, 37).
- STUI_EHarvestingType_Skinning: EquipType STUI_EquipType_Tool_Skin, RequiresEquippedItem true, the looter crouches.
- DR_Component_SkinningKnife: a better knife only adds the stat LuckyGathering_Skinning (state 2, by a quality curve).
- DR_Component_DespawnManager: DespawnDelay or else 5 minutes (state 2), 1 hour at most (state 9); its rules are server only.
- Which table each creature names: data/harvest.json (made by emulator_out/swarm4/gameplay-c/9/make_harvest.py from the recipes).
  What a table gives, by tier and by the knife's stats: data/loot_tables.json, rolled by loot.roll.
So this game SKINS: every animal, the same way, with a skinning knife, in 5 seconds, once.

OURS (not in the files, or not possible yet):
- What does not fit in the backpack stays on the carcass and is taken later with a plain F (in the game the roll goes to
  the looter at once; a full backpack there is ITF_IAreaLoot's affair, which is server only).
- A knife anywhere in the backpack counts: the server keeps no equipment slots apart (as gathering.py).
- The lifetime of 300 seconds is the game's default DespawnDelay; whether a carcass uses another one is not known.
- The carcass is drawn by nothing new: the body combat.py leaves lying is the carcass, and the chat says what to do.
  The game's own prompt and progress bar (script 1042, DR_Component_Harvestable) are NOT sent: see the notes.
- Tool durability is not changed here (another module's): the events carry tool and count for it."""
from __future__ import annotations

import json
import logging
import math
import os
import random
from pathlib import Path

from . import events, prompts
from .. import switches

log = logging.getLogger("ds.harvesting")

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "harvest.json"
KEYS = frozenset((25, 47))                   # button bits of IA_Interact (F) and IA_PickUp, as loot.py
REACH, TOO_HIGH = 250.0, 300.0               # units, as loot.py (OURS there too)
SECONDS = 5.0                                # READ DR_AIDeath state 9: Duration 5
LIFE = 300.0                                 # READ DR_Component_DespawnManager state 2: Minutes(5) when nothing else is said
BETWEEN_GIFTS = 0.3                          # seconds between two kinds of things, as loot.py (each new item is an entity)
SPENT_KEPT = 3600.0                          # OURS: so long a skinned animal's identity is remembered (the game's longest: 1 hour)
KNIFE = "skinning_knife"                     # every knife's key begins so (data/item_catalog.json, STUI_EquipType_Tool_Skin)
SKIN_EVENT = "skin"                          # a NEW kind of event; told only with ALTA_HARVESTING_SKIN=1
_data: dict | None = None


def _is(name: str, *words: str) -> bool:
    return switches.text(name).strip().lower() in words


def enabled() -> bool:
    return _is("ALTA_HARVESTING", "1", "on", "yes", "true")


def owns_bodies() -> bool:
    """Dead animals are skinned by this module: combat.py leaves no sack beside them (the one condition for the master)."""
    if not enabled():
        return False
    try:
        from . import gathering
        return not gathering.skins()
    except Exception:  # noqa: BLE001 - no gathering module, or it cannot be loaded: then nobody else skins
        return True


def data() -> dict:
    """data/harvest.json; without it the creatures are found by the words combat.py knows."""
    global _data
    if _data is None:
        _data = {"creatures": {}, "knives": {}, "seconds": SECONDS, "despawn": LIFE}
        try:
            _data.update(json.loads(DATA_FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError) as ex:
            log.warning("[HARVEST] no data/harvest.json (%s): make it with emulator_out/swarm4/gameplay-c/9/make_harvest.py",
                        type(ex).__name__)
    return _data


def row_of(creature, spawn_key: str = "") -> dict | None:
    """{"table", "tier", "types", "dcr"} for a creature: its key in data/creatures.json, or its row there (with "dcr"),
    else by the word in its name as combat.CREATURE_LOOT does. None: nothing can be skinned off it."""
    rows = data()["creatures"]
    if isinstance(creature, dict):
        short = str(creature.get("dcr", "")).rsplit(".", 1)[-1]
        found = next((r for r in rows.values() if short and r.get("dcr") == short), None)
        words = (spawn_key + " " + str(creature.get("name") or "")).lower()
        tier = creature.get("tier")
    else:
        found, words, tier = rows.get(str(creature)), (spawn_key + " " + str(creature)).lower(), None
    if found is None:
        try:
            from .combat import CREATURE_LOOT
        except Exception:  # noqa: BLE001
            CREATURE_LOOT = {}
        table = next((t for word, t in CREATURE_LOOT.items() if word in words), None)
        if table is None:
            return None
        found = {"table": table, "types": [], "dcr": ""}
    return {"table": found["table"], "tier": int(tier or found.get("tier") or 1), "types": list(found.get("types") or ()),
            "dcr": found.get("dcr", "")}


def knife_stats(knife: str) -> dict:
    """What the knife adds to the roll (the table's "needs": Skinning_DropsSpecialtyMeat and the like). The numbers are the
    game's, extracted by gathering.py's owner into data/gathering.json "tools"; none when that file is not there."""
    if not knife:
        return {}
    try:
        from . import gathering
        tools = gathering.data().get("tools", {})
    except Exception:  # noqa: BLE001
        return {}
    name = knife.replace("skinning_knife_t1", "knife").replace("skinning_", "")
    return dict((tools.get(knife) or tools.get(name) or {}).get("stats") or {})


class Carcass:
    """One dead animal. `holds` is None until it is skinned; after that only what is still on it."""

    def __init__(self, identity: str, creature: str, name: str, table: str, tier: int, place, ends: float,
                 number: int | None = None, types=(), dcr: str = "") -> None:
        self.identity, self.creature, self.name, self.table, self.tier = identity, creature, name, table, tier
        self.place, self.ends, self.number = tuple(float(v) for v in place), ends, number
        self.types, self.dcr = list(types), dcr
        self.holds: dict[str, int] | None = None
        self.tool = ""                                   # the knife it was skinned with
        self.busy = False                                # its things are on their way to the backpack
        self.why = ""                                    # why the rest stayed

    @property
    def skinned(self) -> bool:
        return self.holds is not None

    def dump(self, now: float) -> dict:
        return {"identity": self.identity, "creature": self.creature, "name": self.name, "table": self.table,
                "tier": self.tier, "place": list(self.place), "left": round(max(0.0, self.ends - now), 2),
                "holds": None if self.holds is None else dict(self.holds), "tool": self.tool, "types": self.types,
                "dcr": self.dcr}

    @classmethod
    def load(cls, d: dict, now: float) -> "Carcass":
        c = cls(str(d["identity"]), str(d.get("creature", "")), str(d.get("name", "animal")), str(d["table"]),
                int(d.get("tier", 1)), d["place"], now + float(d.get("left", 0.0)), None, d.get("types") or (),
                str(d.get("dcr", "")))
        holds = d.get("holds")
        c.holds = None if holds is None else {str(k): int(n) for k, n in holds.items() if int(n) > 0}
        c.tool = str(d.get("tool", ""))
        return c


class Harvester:
    """One for each join. `giver` is give.Giver (None: nothing can be put into the backpack), `say` shows a chat line,
    `roll` is loot.roll unless a test gives its own."""

    def __init__(self, world, giver=None, say=None, rng: random.Random | None = None, seconds: float = SECONDS,
                 life: float = LIFE, needs_knife: bool = True, roll=None, tell_skin: bool = False) -> None:
        self.world, self.giver, self.say = world, giver, say or (lambda text: None)
        self.rng, self.seconds, self.life, self.needs_knife = rng or random.Random(), seconds, life, needs_knife
        self._roll, self.tell_skin = roll, tell_skin
        self.carcasses: dict[str, Carcass] = {}          # lasting identity -> Carcass
        self.spent: dict[str, float] = {}                # identity -> the clock until which it yields nothing again
        self._held: frozenset = frozenset(KEYS)          # a key that is down at the join was not pressed for this
        self._hold: tuple | None = None                  # (identity, the clock when F went down)
        self._told: set[str] = set()

    # -- the clock --
    @property
    def clock(self) -> float:
        return float(getattr(self.world, "clock", 0.0))

    # -- an animal dies --
    @staticmethod
    def identity_of(thing, creature, place) -> str:
        """What stays the same when the animal leaves view and comes back with a new entity number: what the spawner calls
        it (`lasting`, `identity` or `name` of the thing, when it has one), else its kind and where it fell, to the metre."""
        for attr in ("lasting", "identity"):
            own = getattr(thing, attr, None)
            if own:
                return str(own)
        kind = creature if isinstance(creature, str) else str(getattr(thing, "key", "animal"))
        return f"{kind}@{round(place[0] / 100)},{round(place[1] / 100)}"

    def on_animal_died(self, thing, creature, place=None, when: float | None = None, identity: str | None = None) -> Carcass | None:
        """combat.py calls this once when an animal dies. `creature`: its key in data/creatures.json or its row.
        -> the carcass, or None: nothing to skin, or this very animal has a carcass or was skinned already."""
        place = tuple(place if place is not None else thing.place)
        when = self.clock if when is None else float(when)
        spawn_key = str(getattr(thing, "key", "") or "")
        row = row_of(creature, spawn_key)
        if row is None:
            log.info("[HARVEST] %s has no skinning table: no carcass", spawn_key or creature)
            return None
        identity = identity or self.identity_of(thing, creature, place)
        if identity in self.carcasses or self.spent.get(identity, -1.0) > when:
            log.info("[HARVEST] %s died before and is not a second carcass", identity)
            return None
        name = (creature.get("name") if isinstance(creature, dict) else None) or spawn_key or str(creature)
        c = Carcass(identity, creature if isinstance(creature, str) else spawn_key, str(name).replace("_", " "),
                    row["table"], row["tier"], place, when + self.life, getattr(thing, "number", None), row["types"], row["dcr"])
        self.carcasses[identity] = c
        log.info("[HARVEST] carcass %s (table %s, tier %d) lies until %.0f", identity, c.table, c.tier, c.ends)
        return c

    def seen_again(self, identity: str, number: int | None) -> None:
        """The body came back into view with a new entity number (or left it: None). Nothing else changes."""
        c = self.carcasses.get(identity)
        if c is not None:
            c.number = number

    # -- near --
    def near(self, position=None) -> Carcass | None:
        """The nearest carcass in reach that still has something to give."""
        if position is None:
            player = getattr(self.world, "player", None)
            position = getattr(player, "position", None)
        if position is None:
            return None
        x, y, z = position
        best = None
        for c in self.carcasses.values():
            if c.busy or (c.skinned and not c.holds) or prompts.skips(self.world, c.number):
                continue
            far = math.dist((x, y), c.place[:2])
            if far <= REACH and abs(c.place[2] - z) <= TOO_HIGH and (best is None or far < best[0]):
                best = (far, c)
        return best and best[1]

    def knife(self) -> str | None:
        """The best skinning knife in the backpack; "" when none is asked for; None when one is asked for and missing."""
        bag = getattr(self.world, "bag", None)
        knives = sorted(str(row[1]) for row in (bag.slots.values() if bag is not None else ()) if str(row[1]).startswith(KNIFE))
        from . import quick_slots                        # ALTA_KNIFE_PLACE
        knives = sorted(knives + [quick_slots.knife()]) if quick_slots.knife() else knives
        return knives[-1] if knives else None if self.needs_knife else ""

    # -- the key --
    def feed_input(self, buttons, yaw: float | None = None, in_window: bool = False, taken: bool = False) -> bool:
        """Every input command of the game: the keys that are down. `taken`: the key is for something else in reach
        (a chest, a shop). -> True when the key was used for a carcass."""
        held = frozenset(buttons) & KEYS
        pressed, self._held = held - self._held, held
        health = getattr(self.world, "health", None)
        if in_window or taken or getattr(self.world, "player", None) is None or getattr(health, "down", False):
            self._hold = None
            return False
        c = self.near()
        if self._hold is not None and (not held or c is None or c.identity != self._hold[0]):
            self._hold = None                            # READ ResetOnRelease: let go or walk off, and it begins anew
        if c is None:
            return False
        if c.identity not in self._told:
            self._told.add(c.identity)
            self.say(f"Dead {c.name}: hold F for {self.seconds:g} seconds to skin it." if not c.skinned
                     else f"Skinned {c.name}: press F for what is left on it.")
        if not held:
            return False
        if c.skinned:
            if pressed:
                self.take(c)
            return bool(pressed)
        if self._hold is None and pressed:
            if self.knife() is None:
                self.say("You need a skinning knife to skin it.")
                return True
            if self._swims():
                self.say("You cannot skin it while swimming.")       # READ DR_Component_Harvestable state 2
                return True
            self._hold = (c.identity, self.clock)
            self.say(f"Skinning the {c.name}...")
        self.step(self.clock)
        return True

    def _swims(self) -> bool:
        return str(getattr(getattr(self.world, "player", None), "movement_state", "")).startswith("Swim")

    def step(self, clock: float | None = None) -> None:
        """Each step of the world: a hold that is long enough skins; a carcass past its time, or empty, ends."""
        now = self.clock if clock is None else float(clock)
        if self._hold is not None and now - self._hold[1] >= self.seconds:
            identity, self._hold = self._hold[0], None
            c = self.carcasses.get(identity)
            if c is not None and not c.skinned:
                self.harvest(c, now)
        for identity in [i for i, c in self.carcasses.items() if not c.busy and (now >= c.ends or (c.skinned and not c.holds))]:
            self._end(identity, now)
        for identity in [i for i, until in self.spent.items() if until <= now]:
            del self.spent[identity]

    # -- skinning --
    def harvest(self, c: Carcass, now: float | None = None) -> dict:
        """Skins it: the table is rolled exactly once, here. -> what it holds. A second call changes nothing."""
        now = self.clock if now is None else now
        if c.skinned or self.carcasses.get(c.identity) is not c:
            return {}
        knife = self.knife()
        if knife is None:
            self.say("You need a skinning knife to skin it.")
            return {}
        roll = self._roll
        if roll is None:
            from .loot import roll
        try:
            from . import rest
            won = roll(c.table, self.rng, c.tier, rest.with_comfort(knife_stats(knife)))
            from . import meals                              # ALTA_MEALS=skinning
            won = meals.skinned(self.world, won, self.rng)
        except Exception as ex:  # noqa: BLE001 - a table that is not there: the carcass gives nothing, and only once
            log.warning("[HARVEST] %s could not be rolled: %s: %s", c.table, type(ex).__name__, ex)
            won = {}
        c.holds, c.tool = {str(k): int(n) for k, n in won.items() if int(n) > 0}, knife
        log.info("[HARVEST] %s is skinned with %s: %s", c.identity, knife or "bare hands",
                 ", ".join(f"{k}*{n}" for k, n in c.holds.items()) or "nothing")
        if self.tell_skin:                               # what the game's CRD_Skin carries (READ action 35)
            events.tell(SKIN_EVENT, who=c.creature, types=list(c.types), tier=c.tier, tool=knife, place=c.place)
        if not c.holds:
            self.say(f"The {c.name} gave nothing.")
        self.take(c)
        return dict(c.holds)

    def take(self, c: Carcass) -> None:
        """What is on a skinned carcass goes into the backpack, one kind after the other; what has no room stays."""
        if c.busy or not c.holds:
            return
        if self.giver is None:
            log.warning("[HARVEST] nothing can be put into the backpack: there is no giver")
            self.say(f"The {c.name} is skinned, but there is no backpack to put it in.")
            return
        c.busy, c.why = True, ""
        self._hand_over(c, list(c.holds), [])

    def _hand_over(self, c: Carcass, keys: list, got: list) -> None:
        if self.carcasses.get(c.identity) is not c:      # ended meanwhile
            c.busy = False
            return
        if keys:
            key = keys[0]
            count = c.holds.get(key, 0)
            if count > 0:
                try:
                    self.giver.give(key, float(count))
                except Exception as ex:  # noqa: BLE001 - no room, no recorded layout: it stays on the carcass
                    log.warning("[HARVEST] %s stays on %s: %s", key, c.identity, ex)
                    c.why = str(ex)
                else:
                    del c.holds[key]                     # only now: given and taken off are one step
                    got.append(f"{count} {key.replace('_', ' ')}")
                    events.tell("gather", item=key, count=count, tool=c.tool, source="body")
                    events.tell("loot", item=key, count=count, source="body")
            at = getattr(self.world, "at", None)
            if callable(at):
                at(self.clock + BETWEEN_GIFTS, lambda: self._hand_over(c, keys[1:], got))
            else:
                self._hand_over(c, keys[1:], got)
            return
        c.busy = False
        from . import pickup
        if got and not pickup.tells(self.world):         # ALTA_PICKUP: the game's own notice says it
            self.say(f"From the {c.name}: {', '.join(got)}.")
        if c.holds:
            self._told.discard(c.identity)
            left = ", ".join(f"{n} {k.replace('_', ' ')}" for k, n in c.holds.items())
            self.say(f"Still on the {c.name}: {left} ({c.why or 'no room'}). Press F again when there is room.")
        else:
            self._end(c.identity, self.clock)

    def _end(self, identity: str, now: float) -> None:
        """The carcass is gone: empty (READ: a harvested body is destroyed) or past its time. Its identity yields nothing
        again for an hour, whatever dies under that name."""
        c = self.carcasses.pop(identity, None)
        if c is None:
            return
        self.spent[identity] = now + SPENT_KEPT
        self._told.discard(identity)
        things = getattr(self.world, "things", {})
        if c.number is not None and c.number in things:
            try:
                self.world.remove_thing(c.number)
            except Exception as ex:  # noqa: BLE001
                log.warning("[HARVEST] the body %d could not be taken away: %s", c.number, ex)
        log.info("[HARVEST] carcass %s is gone (%s)", identity, "empty" if c.skinned and not c.holds else "its time is over")

    # -- saving --
    def dump(self) -> dict:
        now = self.clock
        return {"version": 1, "carcasses": [c.dump(now) for c in self.carcasses.values()],
                "spent": {i: round(until - now, 2) for i, until in self.spent.items() if until > now}}

    def load(self, saved: dict | None) -> None:
        """What dump() gave, in a new session: times count on from now; entity numbers are not kept."""
        now, saved = self.clock, saved or {}
        self.carcasses, self.spent, self._hold = {}, {}, None
        for d in saved.get("carcasses") or ():
            try:
                c = Carcass.load(d, now)
            except (KeyError, TypeError, ValueError) as ex:
                log.warning("[HARVEST] a saved carcass is left out: %s: %s", type(ex).__name__, ex)
                continue
            self.carcasses[c.identity] = c
        for identity, left in (saved.get("spent") or {}).items():
            try:
                self.spent[str(identity)] = now + float(left)
            except (TypeError, ValueError):
                continue


def from_env(world, giver=None, chat=None) -> Harvester | None:
    """The harvester of this join, or None without ALTA_HARVESTING. Whatever is wrong with it must not keep the player out."""
    if not enabled():
        return None
    if not owns_bodies():
        log.warning("[HARVEST] off: gathering.py skins dead animals already (ALTA_GATHER). Set ALTA_GATHER_BODIES=0 to use this")
        return None
    try:
        seed = switches.text("ALTA_HARVESTING_SEED").strip()
        seconds = float(switches.text("ALTA_HARVESTING_SECONDS") or data().get("seconds") or SECONDS)
        life = float(switches.text("ALTA_HARVESTING_LIFE") or data().get("despawn") or LIFE)
        if not (math.isfinite(seconds) and seconds >= 0 and math.isfinite(life) and life > 0):
            raise ValueError("ALTA_HARVESTING_SECONDS or ALTA_HARVESTING_LIFE is not a time")
        lines = getattr(chat, "lines", None)
        harvester = Harvester(world, giver, lines.append if lines is not None else None, random.Random(seed or None), seconds,
                              life, not _is("ALTA_HARVESTING_KNIFE", "0", "off", "no", "false"),
                              tell_skin=_is("ALTA_HARVESTING_SKIN", "1", "on", "yes", "true"))
        log.info("[HARVEST] on: F held %.1f s, a carcass lies %.0f s, %d creatures with a table", seconds, life,
                 len(data()["creatures"]))
        return harvester
    except Exception as ex:  # noqa: BLE001 - a number that is none
        log.warning("[HARVEST] there is no harvesting: %s: %s", type(ex).__name__, ex)
        return None
