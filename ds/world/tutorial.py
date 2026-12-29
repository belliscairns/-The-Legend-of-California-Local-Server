"""The tutorial: the game's own eleven tips, told in the chat box, from the beach to the end of tier 1 (23 December 2026).

  ALTA_TUTORIAL=1      on. Off without it: nothing here runs, nobody listens, and every byte to the game is as before.

What the game does (READ: reader/out/DR_TutorialTips.txt, script 2886 on the player's body; the tips are the CRI_ assets named
by STUI_TutorialTipsList, printed into data/tutorial.json):
- AllTips is the list in the game's order. CurrentTip is the first one that is not in CompletedTips. Only CompletedTips is saved.
- Every tip that is not completed counts at the same time (one Criteria State each), but only the current one is shown. A tip
  that is fulfilled while it is not the current one is completed at once and without a word; the current one two seconds later.
- A tip is a list of objectives. Those marked optional are the steps that lead to the one that counts ("Gather Wood", "Craft a
  Spear" for "Equip a Spear"). INFERRED from the mark's name: the tip is complete when all that are NOT optional are.
- The whole thing runs only while the player's setting DSS_ShowTutorial is on: with it off nothing is counted. /tutorial off.
- While tips are left and the player stands in an area whose tier is not 1, the tip is hidden and "Head Back to Safety" is
  shown, with a marker at the nearest point of a tier 1 area: of the five nearest tier 1 areas, the border on the straight
  line to each one's middle (found by halving seven times), and from there 3000 units further in when that is still tier 1.

What this module does with it (layer A, the server's own): it listens to ds/world/events.py and looks twice a second at the
open window and at the player's place, counts every tip the game's way, and says in the chat what the game would show.
Nothing is sent to the game but chat lines. It hands out nothing: when a tip is done it tells events.tell("tutorial", ...).
Ours, not the game's: the warning comes for every area that is harder than the tier the player has reached (the game: any
area that is not tier 1), it also comes when all tips are done, and the way back is told as a distance and a direction.
Which event stands for which trigger of the game is written in data/tutorial.json under "server" (INFERRED, all of them).

Chat (the lines for ds/world/commands.py are in the note, project-status/swarm-findings/progression-2026-12-23/tutorial.md):
  /tip                the current tip and how far it is
  /tutorial           how many tips are done;  /tutorial off | on | skip | reset
Saving: state() -> a plain dict, restore(dict). Whoever saves calls them; this module writes no file."""
from __future__ import annotations

import json
import logging
import math
import os
import re
import textwrap
from pathlib import Path

from . import events
from .. import switches

log = logging.getLogger("ds.tutorial")

FILE = Path(__file__).resolve().parents[2] / "data" / "tutorial.json"
KEYS_FILE = Path(__file__).resolve().parent / "input_actions.json"
VERSION = 1                                              # of state()
ENDING, FADING = 2.0, 1.0                                # READ: EachTip states 7 and 8, "Delays for UI": 1 s with every tick, 1 s fading out
FAR_FROM_DEBRIS = 60.0                                   # OURS: metres; with none nearer the first tip says the way to it
LOOK = 0.5                                               # seconds from one look at the window and the place to the next
FIRST = 8.0                                              # seconds after the join until the first tip is said: after the chat's own first line
SETTLED = 3.0                                            # seconds in a harder (or again an easy) area before it is told: a border is walked along, too
INWARD = 3000.0                                          # READ: DR_TutorialTips InwardDistance, units
HALVINGS, NEAREST = 7, 5                                 # READ: the loop of state 21, and its Take(5)
METRE = 100.0
WAYS = ("east", "south-east", "south", "south-west", "west", "north-west", "north", "north-east")   # as commands.WAYS (SEEN there)
HEARD = ("kill", "craft", "gather", "skin", "place", "buy", "loot", "equip", "eat", "challenge", "tier")
ENTERS = "CRD_ItemEntersInventory"
ACTION = re.compile(r'\s*<action id="+([A-Za-z_]+)"+\s*/>')
_live: "Tutorial | None" = None                          # the one of this join; the next join takes over what it counted


def wanted() -> bool:
    """ALTA_TUTORIAL, read each time it is asked."""
    return switches.on("ALTA_TUTORIAL")


def data(path=None) -> dict:
    return json.loads(Path(path or FILE).read_text(encoding="utf-8"))


def _keys() -> dict:
    """{"IA_Crafting": "K", ...}: the game's own keys (READ by utoc_read.py); empty when the file is not there."""
    try:
        return json.loads(KEYS_FILE.read_text(encoding="utf-8")).get("keys", {})
    except (OSError, ValueError):
        return {}


def plain(text: str, keys: dict | None = None) -> str:
    """A text of the game for the chat: '<action id="Journal"/>' becomes the key's name, or goes when it has none."""
    keys = _keys() if keys is None else keys

    def key(m):
        name = keys.get("IA_" + m[1])
        return f" (key {name})" if name else ""
    return ACTION.sub(key, text).strip()


def _compare(have, rule) -> bool:
    """rule: [">=", 1] or ["==", 1], as the game's STU_CriteriaCondition_Tier. Something whose tier nobody told passes:
    combat.py tells none for a kill, so bandits of every tier count for "Kill Outlanders" (the game: tier 1 alone)."""
    if not rule or have is None:
        return True
    try:
        have = int(have)
    except (TypeError, ValueError):
        return True
    return have >= rule[1] if rule[0] == ">=" else have == rule[1]


class Tutorial:
    """One for each join. `say(text)` puts a line in the chat; `areas` is zones.Zones or None; `catalog` is
    item_catalog.rows() or a dict like it ({key: {"kind", "sort", "tier", "parents"}})."""

    def __init__(self, world=None, panels=None, say=None, areas=None, table: dict | None = None, catalog: dict | None = None) -> None:
        self.world, self.panels, self.areas = world, panels, areas
        self._say = say or (lambda text: None)
        self.table = table if table is not None else data()
        self.tips = self.table["tips"]
        self._catalog = catalog
        self._key_names = _keys()
        self.on = True                                   # the player's setting "show the tutorial"
        self.done: list[str] = []                        # keys of the completed tips, in the order they were completed
        self.counts = {tip["key"]: [0] * len(tip["objectives"]) for tip in self.tips}
        self.reached = 1                                 # the tier the player has reached (told by tiers.py as "tier")
        self.away = False                                # in an area that is harder than that
        self.back: tuple | None = None                   # where the way back leads, while away
        self._pending: tuple | None = None               # (away or not, since when): not told before it has settled
        self._greeted = False
        self._born = getattr(world, "clock", 0.0)
        self.stopped = self._failed = False
        self.ending: tuple | None = None                 # (key of the tip that was just completed, since when): closing()
        self.beach = None                                # beach.Beach, for the way to the nearest debris (progression.py)
        self._had: tuple | None = None                   # (the backpack, how much of each kind was in it at the last look)
        self.ear = self.heard                            # one object: events.forget() finds a listener by "is"

    # -- what is what --
    def rows(self) -> dict:
        if self._catalog is None:
            try:
                from . import item_catalog
                self._catalog = item_catalog.rows()
            except Exception as ex:  # noqa: BLE001 - without the list only the items named by key are known
                log.warning("[TUTORIAL] no list of items: %s: %s", type(ex).__name__, ex)
                self._catalog = {}
        return self._catalog

    def current(self) -> dict | None:
        return next((tip for tip in self.tips if tip["key"] not in self.done), None)

    def _is_done(self, tip: dict, i: int) -> bool:
        return self.counts[tip["key"]][i] >= tip["objectives"][i]["count"]

    def _complete(self, tip: dict) -> bool:
        return all(self._is_done(tip, i) for i, o in enumerate(tip["objectives"]) if not o["optional"])

    def _item_fits(self, rule: dict, key) -> bool:
        if not isinstance(key, str) or not key:
            return False
        row = self.rows().get(key, {})
        if "keys" in rule:                               # the item itself, or one built on it (wood of any tree)
            if key not in rule["keys"] and not set(rule["keys"]) & set(row.get("parents") or ()):
                return False
        if "sort" in rule:
            sort = rule["sort"].replace(" ", "_")
            if row.get("sort") != rule["sort"] if row else not re.search(rf"(^|_){re.escape(sort.rstrip('s'))}", key):
                return False
        if "kind" in rule and (row.get("kind") != rule["kind"] if row else rule["kind"] not in key):
            return False
        return _compare(row.get("tier"), rule.get("tier"))

    def _fits(self, how: dict, what: str, facts: dict) -> int:
        """How much this event adds to an objective: 0 when it is not meant."""
        if what not in how.get("events", ()):
            return 0
        if "challenge" in how:
            want = how["challenge"]
            return int(facts.get("state", "done") == "done" and facts.get("set") == want["set"] and facts.get("tier") == want["tier"])
        if "source" in how and facts.get("source", "body" if what == "skin" and facts.get("who") else None) not in how["source"]:
            return 0
        if "kind" in how and (facts.get("kind") != how["kind"] or not _compare(facts.get("tier"), how.get("tier"))):
            return 0
        if "item" in how:
            if not self._item_fits(how["item"], facts.get("item")):
                return 0
            if what != "equip" and what != "place":
                try:
                    return max(1, int(float(facts.get("count", 1))))
                except (TypeError, ValueError):
                    return 1
        return 1

    # -- counting --
    def heard(self, what: str, facts: dict) -> None:
        """A listener of events.py."""
        if self.stopped:
            return
        if what == "tier":
            try:
                tier = int(facts.get("tier", 0))
            except (TypeError, ValueError):
                return
            if tier > self.reached:
                self.reached = tier
                self._pending = None
                if self.on and tier >= 2:                # the game's own way out: every tier 1 challenge is complete
                    self._credit(lambda how: "challenge" in how, 10 ** 6)
            return
        if self.on:
            self._credit(lambda how: self._fits(how, what, facts), None)

    def _bag(self):
        bag = getattr(self.world, "bag", None)
        return bag if isinstance(getattr(bag, "slots", None), dict) else None

    def _carried(self) -> None:
        """"Gather Wood", "Gather Cloth": the game counts what ENTERS the backpack (READ: CRD_ItemEntersInventory), wherever it
        came from, so the backpack itself is looked at. What was in it at the join is not counted."""
        bag, now = self._bag(), {}
        if bag is None:
            self._had = None
            return
        for _entity, key, count, *_ in list(bag.slots.values()):
            now[key] = now.get(key, 0.0) + float(count)
        from . import extra_count                        # ALTA_CARRY=bag: into the worn extra bag counts as into the backpack
        for _, (_entity, key, count) in extra_count.rows(bag):
            now[key] = now.get(key, 0.0) + float(count)
        before, self._had = self._had, (bag, now)
        if before is None or before[0] is not bag:
            return
        for key, count in now.items():
            more = int(count - before[1].get(key, 0.0))
            if more > 0:
                self._credit(lambda how, key=key, more=more: more if "item" in how and self._item_fits(how["item"], key) else 0,
                             None, only=ENTERS)

    def _credit(self, fits, amount, only: str | None = None) -> None:
        """`only`: the objectives with this trigger alone. Without it those that _carried() counts are left out."""
        was, carried = self.current(), only is None and self._bag() is not None
        for tip in self.tips:
            if tip["key"] in self.done:
                continue
            for i, o in enumerate(tip["objectives"]):
                if self._is_done(tip, i) or (only and o["trigger"] != only) or (carried and o["trigger"] == ENTERS):
                    continue
                add = fits(o["server"])
                if not add:
                    continue
                self.counts[tip["key"]][i] = min(o["count"], self.counts[tip["key"]][i] + (amount or add))
                if self._is_done(tip, i) and tip is was and not self.away and not self._complete(tip):
                    self.say(f"Done: {plain(o['text'], self._key_names)}. {self._left(tip)}".rstrip())
        self._finish(was)

    def _finish(self, was: dict | None) -> None:
        """Every tip that is fulfilled is completed; the current one with a word, and then the next one is said."""
        said = False
        for tip in self.tips:
            if tip["key"] in self.done or not self._complete(tip):
                continue
            self.done.append(tip["key"])
            log.info("[TUTORIAL] tip %s is complete (%d of %d)", tip["key"], len(self.done), len(self.tips))
            if tip is was:
                self.say(f"Tip complete: {plain(tip['name'], self._key_names)}.")
                said = True
                self.ending = (tip["key"], getattr(self.world, "clock", 0.0))
            events.tell("tutorial", name=tip["key"], state="done", left=len(self.tips) - len(self.done))
        if said:
            nxt = self.current()
            self.say(self.line(nxt) if nxt else "That was the last tip: the tutorial is complete.")

    def closing(self) -> tuple | None:
        """For the box on the HUD: (the tip that was just completed, is it fading out), for ENDING seconds; then None."""
        if self.ending is None:
            return None
        key, since = self.ending
        gone = getattr(self.world, "clock", 0.0) - since
        tip = next((t for t in self.tips if t["key"] == key), None)
        if tip is None or not self.on or self.away or not 0 <= gone < ENDING:
            self.ending = None
            return None
        return tip, gone >= FADING

    # -- what the player reads --
    def say(self, text: str) -> None:
        log.info("[TUTORIAL] %s", text)
        self._say(text)

    def _step(self, tip: dict, i: int) -> str:
        o, have = tip["objectives"][i], self.counts[tip["key"]][i]
        text = plain(o["text"], self._key_names)
        return f"{text} {have}/{o['count']}" if o["count"] > 1 else text

    def _left(self, tip: dict) -> str:
        need = [self._step(tip, i) for i, o in enumerate(tip["objectives"]) if not o["optional"] and not self._is_done(tip, i)]
        return ("Still to do: " + ", ".join(need) + ".") if need else ""

    def line(self, tip: dict) -> str:
        """The tip as one line for the chat."""
        number = self.tips.index(tip) + 1
        need = [self._step(tip, i) for i, o in enumerate(tip["objectives"]) if not o["optional"] and not self._is_done(tip, i)]
        steps = [self._step(tip, i) for i, o in enumerate(tip["objectives"]) if o["optional"] and not self._is_done(tip, i)]
        text = f"Tip {number} of {len(self.tips)}, {plain(tip['name'], self._key_names)}: {', '.join(need)}."
        if steps:
            text += f" On the way: {', '.join(steps)}."
        described = next((o["description"] for o in tip["objectives"] if o.get("description")), "")
        return text + (f" {described}" if described else "") + self._way_to_debris(tip)

    def _way_to_debris(self, tip: dict, near: float = FAR_FROM_DEBRIS) -> str:
        """OURS: debris lies on the beach alone, and who comes back far inland cannot know the way (run 011759, 520 m)."""
        player = getattr(self.world, "player", None)
        if player is None or self.beach is None or not any("beach_debris" in o["server"].get("source", ()) for o in tip["objectives"]):
            return ""
        from .beach import KINDS
        x, y = player.position[:2]
        places = [f.place for f in self.beach.finds if KINDS[f.kind][2] and f.back is None]
        nearest = min(places, key=lambda p: math.dist(p[:2], (x, y)), default=None)
        if nearest is None or math.dist(nearest[:2], (x, y)) < near * METRE:
            return ""
        way = WAYS[round(math.degrees(math.atan2(nearest[1] - y, nearest[0] - x)) / 45.0) % 8]
        return f" The nearest debris: {math.dist(nearest[:2], (x, y)) / METRE:.0f} m to the {way} (/shore go brings you there)."

    def tip(self) -> str:
        """/tip"""
        if not self.on:
            return "The tutorial is switched off. /tip on brings the tips back."
        tip = self.current()
        if tip is None:
            return "The tutorial is complete."
        text = self.line(tip) + "\n/tip skip passes this tip, /tip off ends the tips."
        if self.away:
            text = self._warning() + "\n" + text
        return text

    def command(self, rest: str = "") -> str:
        """/tip [off | on | skip | reset]"""
        word = rest.strip().lower()
        if word in ("", "status"):
            names = ", ".join(plain(t["name"], self._key_names) for t in self.tips if t["key"] in self.done) or "none"
            return (f"Tutorial {'on' if self.on else 'off'}: {len(self.done)} of {len(self.tips)} tips complete ({names}). "
                    "/tip shows the current one; /tip off, on, skip, reset.")
        if word == "off":
            self.on = self.by_setting = False
            return "The tutorial is off: no tips, and nothing is counted for them. /tip on brings it back."
        if word == "on":
            self.on, self.by_setting = True, False
            return "The tutorial is on. " + self.tip().split("\n")[0]
        if word == "skip":                               # the game's own cheat Tutorial.Complete: "Completes the current tutorial"
            tip = self.current()
            if tip is None:
                return "The tutorial is complete already."
            self.done.append(tip["key"])
            events.tell("tutorial", name=tip["key"], state="done", left=len(self.tips) - len(self.done), skipped=True)
            self.ending = None                           # passed, not done: no ticks
            self._finish(None)                           # whatever was fulfilled behind it
            nxt = self.current()
            return f"Passed: {plain(tip['name'], self._key_names)}. " + (self.line(nxt) if nxt else "The tutorial is complete.")
        if word == "reset":
            self.done, self.on, self.ending = [], True, None
            self.by_setting = False
            self.counts = {tip["key"]: [0] * len(tip["objectives"]) for tip in self.tips}
            return "The tutorial begins anew. " + self.line(self.current())
        raise ValueError(f"/tip knows off, on, skip and reset, not {word!r}")

    # -- the window and the place --
    def look(self) -> None:
        """Twice a second: what is open, and where the player is."""
        world = self.world
        clock = getattr(world, "clock", 0.0)
        if self.on:
            if self.reached >= 2 and len(self.done) < len(self.tips):
                # Tier 2 is reached and the tips are on: the last tip must not wait for tier 1 challenges that may all be
                # done. heard("tier") does this only at the moment of the event; this also holds after /tip on,
                # /tip reset and restore() (review, 23 December). Ours: the game's own way out is "every challenge
                # of the set Ranch_Tier1 is complete" (READ: DR_TutorialTIp_WatchChallengePanel state 3, OverrideCount 9999).
                self._credit(lambda how: "challenge" in how, 10 ** 6)
            opened = getattr(self.panels, "open", None)
            names = (opened,) if isinstance(opened, str) else tuple(opened or ())            # one window, or several at once
            from . import company_page                   # J: our page stands in the shop window, so "shop" is what is open (SEEN 202258)
            if "shop" in names and company_page.shown(company_page.WINDOW):
                names += (company_page.WINDOW,)
            for name in names:
                self._credit(lambda how, name=name: int(how.get("panel") == name), None)
            self._carried()
            if not self._greeted and clock - self._born >= FIRST:
                self._greeted = True
                tip = self.current()
                if tip is not None and not self.away:
                    self.say(self.line(tip) + " (/tip repeats it, /tip off ends the tips)")
        player = getattr(world, "player", None)
        if player is not None and self.areas is not None:
            self.walked(clock, *player.position[:2])

    def tier_at(self, x: float, y: float) -> int | None:
        return self.areas.tiers.get(self.areas.at(x, y)) if self.areas is not None else None

    def walked(self, clock: float, x: float, y: float) -> None:
        tier = self.tier_at(x, y)
        if tier is None:                                 # the sea, or outside the map: nothing changes
            self._pending = None
            return
        away = tier > self.reached
        if away == self.away:
            self._pending = None
            if away:
                self.back = self.way_back(x, y)
            return
        if self._pending is None or self._pending[0] != away:
            self._pending = (away, clock)
        if clock - self._pending[1] < SETTLED:
            return
        self.away, self._pending = away, None
        self.back = self.way_back(x, y) if away else None
        if not self.on:
            return
        if away:
            self.say(self._warning(tier, x, y))
        else:
            tip = self.current()
            self.say(f"Back in a Tier {tier} area." + (f" {self.line(tip)}" if tip else ""))

    def _warning(self, tier: int | None = None, x: float | None = None, y: float | None = None) -> str:
        back = self.table["return"]
        if x is None and getattr(self.world, "player", None) is not None:
            x, y = self.world.player.position[:2]
        tier = tier if tier is not None or x is None else self.tier_at(x, y)
        if tier is None:                                 # in the sea, or nobody there: no area to name (review, 23 December)
            text = f"{back['name']}: you are beyond the areas of tier {self.reached}, the tier you have reached."
        else:
            text = f"{back['name']}: this area is danger {tier} of 4 and you have reached tier {self.reached}."
        if self.back is not None and x is not None:
            far = math.dist((x, y), self.back[:2])
            way = WAYS[round(math.degrees(math.atan2(self.back[1] - y, self.back[0] - x)) / 45.0) % 8]
            text += f" Return to a Tier {self.reached} area: {far / METRE:.0f} m to the {way}."
        return text

    def way_back(self, x: float, y: float) -> tuple | None:
        """The game's own rule for its marker (state 21 of DR_TutorialTips), with "tier 1" read as "a tier the player has reached"."""
        areas = self.areas

        def easy(px: float, py: float) -> bool:
            tier = areas.tiers.get(areas.at(px, py))
            return tier is not None and tier <= self.reached
        middles = [tuple(areas.areas[a]["middle"][:2]) for a, tier in areas.tiers.items() if tier <= self.reached]
        best = None
        for tx, ty in sorted(middles, key=lambda m: math.dist(m, (x, y)))[:NEAREST]:
            length = math.dist((x, y), (tx, ty))
            if length <= 0 or not easy(tx, ty):
                continue

            def at(share: float) -> tuple:
                return x + (tx - x) * share, y + (ty - y) * share
            low, high = 0.0, 1.0
            for _ in range(HALVINGS):
                middle = (low + high) * 0.5
                if easy(*at(middle)):
                    high = middle
                else:
                    low = middle
            point, inward = at(high), at(min(high + INWARD / length, 1.0))
            if easy(*inward):
                point = inward
            far = math.dist((x, y), point)
            if best is None or far < best[0]:
                best = (far, point)
        if best is not None:
            return best[1]
        start = getattr(self.world, "start", None)       # the game: the place the player first came in at
        return tuple(start[:2]) if start else None

    # -- saving --
    by_setting = False                                   # client_settings.py: the game's own setting switched the tips off

    def state(self) -> dict:
        """What is counted, as a plain dict (JSON)."""
        return {**({"by_setting": True} if self.by_setting else {}), "version": VERSION, "on": self.on, "done": list(self.done), "reached": self.reached,
                "counts": {key: list(row) for key, row in self.counts.items() if any(row) and key not in self.done}}

    def restore(self, kept: dict | None) -> None:
        """Takes back what state() gave. What it does not know (a tip that is gone, a count too many) is left out."""
        if not isinstance(kept, dict):
            return
        known = {tip["key"]: tip for tip in self.tips}
        self.on = bool(kept.get("on", True))
        self.by_setting = kept.get("by_setting") is True and not self.on
        self.done = [key for key in dict.fromkeys(kept.get("done") or ()) if key in known]
        try:
            self.reached = min(4, max(1, int(kept.get("reached", 1))))
        except (TypeError, ValueError):
            self.reached = 1
        self.counts = {key: [0] * len(tip["objectives"]) for key, tip in known.items()}
        for key, row in (kept.get("counts") or {}).items():
            if key in known and isinstance(row, list):
                for i, o in enumerate(known[key]["objectives"][:len(row)]):
                    if isinstance(row[i], (int, float)) and not isinstance(row[i], bool):
                        self.counts[key][i] = int(min(o["count"], max(0, row[i])))
        self.ending = self._had = None
        self.away, self._pending = False, None           # the place is looked at anew
        if len(self.done) or any(any(row) for row in self.counts.values()):
            self._greeted = False                        # they are told where they stand
            log.info("[TUTORIAL] back from the save: %d of %d tips complete", len(self.done), len(self.tips))

    # -- the clock --
    def _tick(self) -> None:
        if self.stopped or _live is not self:
            return
        if not wanted():                                 # switched off while it runs: it is over, for good
            self.stop()
            return
        try:
            self.look()
        except Exception:  # noqa: BLE001 - a fault here must not stop the world, and is not written twice a second
            if not self._failed:
                self._failed = True
                log.exception("[TUTORIAL] a look failed; further ones are not logged")
        self.world.at(self.world.clock + LOOK, self._tick)

    def stop(self) -> None:
        self.stopped = True
        events.forget(self.ear)


def from_env(world, panels=None) -> Tutorial | None:
    """The tutorial of this join (ALTA_TUTORIAL=1), listening and looking; None without the switch, and then nothing was touched.
    Called by ds/server.py when the world is ready. A join after the first one goes on where the one before stood."""
    global _live
    before, _live = _live, None
    if before is not None:
        before.stop()
    if not wanted():
        return None
    try:
        table = data()
    except (OSError, ValueError, KeyError) as ex:
        log.warning("[TUTORIAL] no tips: data/tutorial.json: %s: %s", type(ex).__name__, ex)
        return None
    lines = getattr(getattr(panels, "chat", None), "lines", None)

    def say(text: str) -> None:
        if lines is not None:
            from .chat import LONGEST
            lines.extend(piece for line in text.split("\n") for piece in textwrap.wrap(line, LONGEST))
    areas = None
    try:
        from . import zones
        player = getattr(world, "player", None)
        start = getattr(world, "start", None) or (player.position if player is not None else None)
        areas = zones.Zones.load(start) if start else None
    except Exception as ex:  # noqa: BLE001 - the tips work without the map of the areas
        log.warning("[TUTORIAL] no warning at the borders: %s: %s", type(ex).__name__, ex)
    made = Tutorial(world, panels, say, areas, table)
    if before is not None:
        made.restore(before.state())
    events.listen(made.ear, *HEARD)
    _live = made
    world.at(world.clock + LOOK, made._tick)
    log.info("[TUTORIAL] on: %d of %d tips complete%s", len(made.done), len(made.tips),
             "" if areas is not None else ", no map of the areas")
    return made
