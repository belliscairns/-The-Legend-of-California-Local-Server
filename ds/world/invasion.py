"""The Sangre Elite: danger 5, and their invasions of strongholds (ALTA_INVASION=1, off without it).
NOT SEEN in the game yet: offline only (tests/test_invasion.py). It needs ALTA_TOWNSFOLK=1, ALTA_TOWN_CHESTS=1 and ALTA_COMBAT.

  ALTA_INVASION=1     the rules; no new form: the men look like those of danger 4, whose bodies the game was sent before
  ALTA_INVASION=men   also their own bodies, pistol and carbine (numbers 3967 and 4555 of the game's list, NEVER SENT)

READ (reader/out: DR_InvasionManager, DR_CombatPoi, STUI_CombatPOIWorldSettings_Default, all_DCR.txt DCR_AIAgent_Pistol_Tier5 and _Carbine_Tier5):
  * a medium or large stronghold of danger 4 is invaded (3 from the world's 24th day on, 2 from the 48th), where no player is and no other
    event; the next one 4, 2 or 1 hours later; when half of the places or more are taken it is tried again after 5 minutes
  * it lasts 5 hours, then ends as soon as nobody is near, an hour later at the latest
  * the place is of danger 5 so long, and its chest can be looted once in each invasion, by who killed 30 of them (medium) or 50 (large)
  * they do 60 % more damage and take 90 % less
OURS: one at a time; the hours run on while the player is out, as on the game's own server; its days are counted from the first join with the
switch; as everywhere here fewer are enough when fewer stand there; what the place was before (its chest, who was killed) is so again after it;
shotgunners and marksmen of theirs are those of danger 4 with the same rules, for they have no number that is known.
A bunker's men (ALTA_BUNKER_MEN=5) are Sangre Elite too and hit as hard, with this switch.
SAVED with the world, as hours of the real clock."""
from __future__ import annotations

import logging
import math
import time
from dataclasses import replace

from . import outlanders
from .world_events import Event
from .. import switches

log = logging.getLogger("ds.events.invasion")

SWITCH, CHEST = "ALTA_INVASION", "Elite Stronghold Chest"
DAY = 86_400.0
FROM_DAY = ((48.0, 2, 3_600.0), (24.0, 3, 7_200.0), (0.0, 4, 14_400.0))       # READ: from this day on: least danger, pause
LASTS, LONGER, AGAIN = 18_000.0, 3_600.0, 300.0          # READ
NEAR, FROM_HIM = 10_000.0, 25_000.0                      # READ 100 m; OURS: so far away one begins
SIZES = {"medium": 30, "large": 50}                      # READ: how many have to die for the chest
BONUS, TIER = 1.6, 5                                     # READ
ICON = 5938
COMES, LEAVES = "The Sangre Elite hold a stronghold: open your map", "The Sangre Elite have left the stronghold"
HERE = "Sangre Elite: they hit hard and can take a lot"
_clock = time.time                                       # a test has a clock of its own


def level() -> str:
    """"", "rules" or "men"."""
    word = switches.text(SWITCH).strip().lower()
    return "men" if word == "men" else "rules" if switches.is_on(word) else ""


def wanted() -> bool:
    return bool(level())


# --- what combat.py asks -------------------------------------------------------------------------------------------------
def known_as(world, thing) -> str:
    """HOOK combat.py: the spawn key somebody counts as. His own, but for a man of danger 4 who stands for one of the Sangre Elite."""
    return getattr(world, "elites", {}).get(thing.number, thing.key)


def tier_of(world, thing, tier: int) -> int:
    """HOOK combat.py: how tough he is and how good his loot; `tier`: his recipe's."""
    return TIER if thing.number in getattr(world, "elites", {}) else tier


def _theirs(name: str) -> str:
    """"bandit_pistol_t4" -> the key of the same man of theirs."""
    from . import people, spawns
    own = name.rsplit("_t", 1)[0] + "_t5"
    return people.find(own if own in people.table()["people"] else "bandit_carbine_t5", spawns.RECIPES)


class Invasion(Event):
    name, word, exclusive = "sangre elite invasion", "invasion", False

    def __init__(self, hub) -> None:
        super().__init__(hub)
        now = _clock()
        self.born, self.due, self.until = now, now + FROM_DAY[-1][2], 0.0
        self.place = None                                # townsfolk's own outposts.Place
        self.key, self.count, self.was = "", 0, {}       # its key; how many there were; {"gone", "kills"} before it
        self._posts = None                               # the list of posts we made for it
        self._untold, self._here = False, False

    chests = property(lambda self: getattr(self.world, "town_chests", None))
    folk = property(lambda self: getattr(self.world, "townsfolk", None))
    phase = property(lambda self: "on" if self.key else "", lambda self, value: None)
    at_key = property(lambda self: self.key)

    def missing(self) -> str:
        if self.chests is None or self.folk is None or getattr(self.hub.server, "combat", None) is None:
            return "an invasion needs ALTA_TOWNSFOLK=1, ALTA_TOWN_CHESTS=1 and ALTA_COMBAT=1"
        return ""

    def joined(self) -> None:
        self._untold, self._here = bool(self.key), False
        self.world.elites = getattr(self.world, "elites", {})
        if self.key and not self.missing():
            self._take(self._find(self.key), fresh=False)

    # -- which one --
    def _find(self, key: str):
        return next((p for p in self.chests.places if p.key == key), None)

    def _rules(self) -> tuple:
        """(the least danger, the pause) by the age of this world."""
        days = max(0.0, _clock() - self.born) / DAY
        return next((least, pause) for since, least, pause in FROM_DAY if days >= since)

    def _places(self, least: int) -> list:
        busy = {getattr(e, "at_key", "") for e in self.hub.events if e.phase}
        rows = [p for p in self.chests.places if p.what != "outpost" and self.chests.size[p.kind] in SIZES and (outlanders.tier(p) or 1) >= least]
        free = [p for p in rows if p.key not in busy]
        return free if 2 * len(free) > len(rows) else []

    # -- four times a second --
    def step(self, dt: float, x: float, y: float) -> None:
        now = _clock()
        if self.key:
            place = self._find(self.key)
            if place is None or place is not self.place:                 # another join has made the places anew
                if place is None:
                    log.warning("[INVASION] %s is no place of this world", self.key)
                    return self.stop()
                self._take(place, fresh=False)
            self._hold(place, x, y)
            far = math.dist(place.at[:2], (x, y))
            if now >= self.until + LONGER or now >= self.until and far > NEAR + self._radius(place):
                self.hub.tell(LEAVES, loud=True)
                return self.stop()
            if self._untold and self.hub.settled(35.0):
                self._untold = False
                self.hub.tell(COMES, loud=True)
            if not self._here and far <= self._radius(place):
                self._here = True
                self.hub.tell(HERE)
        elif now >= self.due and self.hub.settled(60.0) and self.hub.standing():
            rows = [p for p in self._places(self._rules()[0]) if math.dist(p.at[:2], (x, y)) >= FROM_HIM]
            if rows:
                self._begin(self.rng.choice(rows))
            else:
                self.due = now + AGAIN
        self._elites()

    def _radius(self, place) -> float:
        from . import town_chests
        return town_chests.RADIUS[self.chests.size[place.kind]]

    # -- it begins --
    def _begin(self, place) -> None:
        self.key, self.count, self.until = place.key, self.count + 1, _clock() + LASTS
        self._take(place, fresh=True)
        bunker = next((m for m in self.world.life.managers if type(m).__name__ == "Bunker"), None)
        if bunker is not None and place.key in bunker.used:
            bunker.used.remove(place.key)                # READ: intel lies where they are; it is there anew
        self._untold, self._here = False, False
        self.hub.tell(COMES, loud=True)
        log.info("[INVASION] %d: %s (%s, danger %s) for %.0f hours", self.count, place.name, self.chests.size[place.kind], place.tier, LASTS / 3600)

    def _take(self, place, fresh: bool) -> None:
        """The place is theirs: its people, its chest. `fresh` False: a join in the middle of it, or a save."""
        if place is None:
            return                                       # step() says so
        self.place = place
        object.__setattr__(place, "invaded", TIER)       # HOOK outlanders.tier; a Place is frozen, and this is no part of what it is
        chests = self.chests
        if fresh:
            spot = self._main(place)
            self.was = {"gone": bool(spot is not None and spot.gone), "kills": chests.kills.pop(place.key, 0)}
            self._anew(spot, False)
        chests.needs = self._needs
        if self.folk.posts.get(place.key) is not self._posts or self._posts is None:
            self._people(place)
        self.hub.marks.wanted[self.word] = tuple(place.at), ICON, "Sangre Elite"

    def _main(self, place):
        """The place of its Stronghold Chest; the settlement's chests are thought of now if nobody came near yet."""
        chests = self.chests
        if place.key not in chests.spots:
            chests._make(place, chests.clock())
        return next((s for s in chests.spots[place.key] if s.sort == "main"), None)

    def _anew(self, spot, gone: bool) -> None:
        if spot is None:
            return
        if spot.number is not None:
            self.chests._hide(spot)
        spot.box, spot.n, spot.gone, spot.again = None, spot.n + 1, gone, 0.0

    def _people(self, place) -> None:
        """Who stood there goes, and theirs come: townsfolk.py shows them as it does everybody."""
        from . import hideouts, townsfolk
        folk = self.folk
        self._leave(place.key)
        posts = townsfolk.posts_of(place, folk.ground)   # of danger 4, the highest there
        if level() == "men":
            for post in posts:
                if post.what == "guard":
                    post.key = "bandit_pistol_t5" if "_pistol_" in post.key else "bandit_carbine_t5"
        folk.posts[place.key] = self._posts = posts
        hideouts.note(folk, place.key, self.chests.clock())              # who was dead at the last save still is

    def _leave(self, key: str) -> None:
        dead = self.hub.server.combat.dead
        for post in self.folk.posts.pop(key, ()):
            if post.number not in dead:                  # a body lies its minute, as everywhere
                self.folk._hide(post)

    def _needs(self, place) -> int:
        """HOOK town_chests.TownChests.needs, on that object alone."""
        chests = self.chests
        if place.key != self.key or getattr(chests.server, "combat", None) is None:
            return type(chests).needs(chests, place)
        guards = sum(post.what == "guard" for post in self.folk.posts.get(place.key, ()))
        return min(SIZES[chests.size[place.kind]], guards)

    # -- while it lasts --
    def _hold(self, place, x: float, y: float) -> None:
        if self.folk.posts.get(place.key) is not self._posts:            # the people of this world were made anew
            self._people(place)
        spot = self._main(place)
        if spot is not None and spot.box is not None:
            spot.box.name, spot.box.ident = CHEST, f"{place.key}/{spot.key} invasion {self.count}"     # READ: one more for the challenges

    def _elites(self) -> None:
        """world.elites: {number of a man: the key he counts as}. He stays in it until his body is gone. And they hit harder."""
        elites, things = self.world.elites, self.world.things
        for number in [n for n in elites if n not in things]:
            del elites[number]
        for post in self._posts or () if self.key else ():
            if post.what == "guard" and post.number is not None and post.number in things and post.number not in elites:
                elites[post.number] = _theirs(post.key)
        for number, mind in getattr(getattr(self.hub.server.combat, "bandits", None), "minds", {}).items():
            if getattr(mind, "elite", False) or number not in elites or mind.name.endswith("_t5"):
                continue                                 # a man of tier 5 has the bonus from bandits.dealt
            mind.elite = True
            harder = {"shot": replace(mind.shot, damage=mind.shot.damage * BONUS)}
            if getattr(mind, "blow", None):              # a number of his (bandit_fight.MELEE), no function of combat.py
                harder["blow"] = mind.blow * BONUS
            vars(mind).update(harder)

    # -- it ends --
    def stop(self) -> None:
        place, key = self.place, self.key
        self.hub.marks.wanted.pop(self.word, None)
        self.key, self.place, self._posts = "", None, None
        self.due = _clock() + self._rules()[1]
        if not key or self.missing():
            return
        chests = self.chests
        chests.__dict__.pop("needs", None)
        if self.was.get("kills"):
            chests.kills[key] = int(self.was["kills"])
        else:
            chests.kills.pop(key, None)
        if place is None:
            return
        object.__setattr__(place, "invaded", None)
        self._anew(self._main(place), bool(self.was.get("gone")))
        self._leave(key)                                 # the place's own people are back when townsfolk.py looks next

    # -- the command --
    def start(self, x: float, y: float) -> str:
        """The nearest there is, whatever its danger: /event is for a test."""
        rows = self._places(1)
        if not rows:
            raise ValueError("there is no medium or large stronghold that is free")
        place = min(rows, key=lambda p: math.dist(p.at[:2], (x, y)))
        self._begin(place)
        from .outposts import far, way
        return f"The Sangre Elite hold {place.name}, {far((x, y), place.at)} to the {way((x, y), place.at)}."

    def says(self) -> str:
        now = _clock()
        if not self.key:
            return f"Sangre Elite: the next invasion in {max(0.0, self.due - now) / 60:.0f} minutes."
        name = self.place.name if self.place is not None else self.key
        killed = "" if self.place is None else f" {self.chests.kills.get(self.key, 0)} of {self._needs(self.place)} for the chest are dead."
        return f"Sangre Elite: they hold {name} for {max(0.0, self.until - now) / 60:.0f} more minutes.{killed}"

    # -- saving --
    def dump(self) -> dict:
        out = {"born": round(self.born), "due": round(self.due), "count": self.count}
        if self.key:
            out["now"] = {"key": self.key, "until": round(self.until), "was": dict(self.was)}
        return out

    def load(self, saved: dict) -> None:
        now = _clock()
        self.born = min(now, float(saved.get("born", self.born)))
        self.due = min(now + FROM_DAY[-1][2], float(saved.get("due", self.due)))
        self.count = max(0, int(saved.get("count", 0)))
        one = saved.get("now")
        if isinstance(one, dict):
            self.until, was = min(now + LASTS, float(one["until"])), one.get("was") or {}
            self.was = {"gone": bool(was.get("gone")), "kills": max(0, int(was.get("kills", 0)))}
            self.key, self._untold = str(one["key"]), True               # step() finds the place
