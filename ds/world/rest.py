"""Comfort that counts, beds one sleeps in and claims, and Well Rested (ALTA_REST=1, off without it; 24 December 2026).

READ in the game's files (emulator_out/swarm4/game-side/reader/out):
  home      DR_LandClaim states 9, 89 to 92: what stands on YOUR claim gives its comfort to the claim, and the claim to who lives
            there, WHEREVER THEY ARE. One need not stand near it. Of each kind only the best one counts, and only the best few in all:
            a tent 4, a ranch 5, 10 at company tier 3, 15 at tier 4 (all_STUI.txt 52220, 52280). The type curves are not used.
  furniture ComfortIn (all_DCR.txt), in a house or tent only. A coffee table 125 units from an armchair or couch adds 3, a piano
            bench 3 to the nearest piano, a nightstand 10 minutes to the nearest bed (DR_Component_RemoteBonusProvider, Unique:
            one of each kind for one target).
  player    DR_Player_Comfort: what is on the player (fire 20, Hearty Food 10, the cooked meal's own, Well Rested, a horse with the
            trait) plus the claims, held between 0 and 200, then x 0.8 with an injury.
  gives     STUI_ComfortStatEffectList_Main: max health +5 above 0, +10 from 100, +20 at 200. Lucky Gathering and Gold Scavenging, a
            chance in percent that a find is doubled: the two curves were not in our files, their points are the WIKI's (LUCK).
  bed       DR_Bed: a bed that is nobody's is claimed first; then one sleeps in it: 2 s, full health, Well Rested by the bed's kind.
            Only sleeping gives it: not time in comfort, not being away. One at a time, a new one takes the old one's place.
            It stands still while the player is away (PauseWhileOffline). A claimed bed is a place to wake up, several may be.
            Whose it is at once (DR_Component_Placeable states 21 to 23): on open land or a tent's claim the player's who put it up;
            on a ranch, which is the company's, nobody's.
  NOT       clothes: no piece of clothing has comfort. Hunger: DR_Hunger has two numbers for it (-0.25, -1) that no state uses.
  no window READ DR_Bed states 11 and 16: a bed is a button and nothing more. "Claim Bed" (Duration 0) at one that is nobody's, then
            "Sleep" (Duration 2) for its owner alone. So F does it here, and no page of the shop's window opens (the owner's note 70 of
            28 December 2026: the page had a button Buy, and six presses of it did nothing). What the page told is a line of the chat.
OURS: F starts the two seconds and they run by themselves (the game's key stays latched, READ DR_PlayerBody_Interact); who walks off
or is hurt in them does not sleep; the claims are kept by the bed's place; a bed that is taken down is no longer claimed, and Well
Rested stays; F claims at once, where the game asks "are you sure" first (DR_Bed RootScript_Proxy3: its question is not sent here).
NOT here: sitting at a fire, which banks its time; the public beds of the outposts; the sound and the dark of falling asleep
(bed_sleep.py); the owner's name before the bed's ("DR_Bed.OwnedBedFormatedName").

  ALTA_REST=1        all of that. Nothing new in form: the largest health (always sent; another value than 100 comes
                     from the worn coat's code too) and the short banner of hud_status.py (SEEN). NOT SEEN yet: how the bar looks at 105.
  ALTA_REST_SIGN=1   also the buff's own sign on the HUD (needs ALTA_BUFFS). The form is that of the other signs, SEEN; these five
                     recipes were NEVER SENT. Off by itself, also with ALTA_BUFFS=1.
  ALTA_REST_SIGN=bedroll   the smallest step: only that bed's sign (or campcot, single, double, poster).
  ALTA_BED_PROMPT=1  the button at a bed says the game's own words (needs ALTA_PROMPTS): "Claim Bed" at one that is nobody's, "Sleep"
                     with the game's 2 seconds at one's own, and the bed's name. The form is that of every button (SEEN); the word
                     "Claim Bed" and 2 seconds at a bed were NEVER SENT. Off by itself: F does the same without it.
Saved: Well Rested and Hearty Food with the character, the claimed beds with the world. Chat: /comfort."""
from __future__ import annotations

import logging
import math
import os

from . import events
from .trade import Refused, name_of
from .. import switches

log = logging.getLogger("ds.rest")

SWITCH, SIGN, PROMPT = "ALTA_REST", "ALTA_REST_SIGN", "ALTA_BED_PROMPT"
CLAIM, SLEEPS = "bed_claim", "bed_sleep"                 # prompts.KINDS: the button of a bed that is nobody's, of one's own
BUTTONS = (CLAIM, SLEEPS, "bed")                         # "bed": home_more.py's, the word Sleep for every bed
# bed -> (seconds, comfort, the buff's recipe in Systems/Sleep, its Guid). READ all_DCR.txt
BEDS = {
    "furniture_bedroll": (900.0, 5.0, "Bedroll", "2de0a6136bee3440aedde4aa5dc26e9c"),
    "furniture_camp_cot": (1200.0, 15.0, "CampCot", "ac7ee109e6df554981caaf5c161bf1d1"),
    "furniture_bed_single": (2700.0, 10.0, "Single", "fb593b9e10c983448123070d786ea676"),
    "furniture_bed_double": (3600.0, 15.0, "Double", "d4c1fc3826279f44baa151d5a9c19fb4"),
    "furniture_bed_poster": (3600.0, 25.0, "Poster", "c68712bea7cf1a4b876f2077d0edcb94"),
}
# READ ComfortIn; everything else that can be put up has 0
FURNITURE = {
    "furniture_armchair": 6, "furniture_bench": 2, "furniture_couch": 8, "furniture_rocking_chair": 4, "furniture_rug_bear": 10,
    "furniture_wardrobe": 4, "furniture_piano": 12, "furniture_mounted_trophy_01": 4, "furniture_mounted_trophy_02": 8,
    "furniture_trophy_plaque_animal_head": 1, "furniture_trophy_plaque_fish": 1, "furniture_trophy_plaque_weapon_mount": 1,
    "furniture_picture_frame_01": 6, "furniture_picture_frame_02": 12, "furniture_picture_frame_03": 8,
    "furniture_picture_frame_04": 9, "furniture_picture_frame_05": 7,
}
# what helps -> (what it helps, how much, how near, only the nearest one)
HELPERS = {
    "furniture_coffee_table_large": (("furniture_armchair", "furniture_couch"), 3, 125.0, False),
    "furniture_coffee_table_small": (("furniture_armchair", "furniture_couch"), 3, 125.0, False),
    "furniture_piano_bench": (("furniture_piano",), 3, 120.0, True),
    "furniture_nightstand": (tuple(BEDS), 10, 125.0, True),
}
HELP_HEIGHT = 200.0
ROOMS = frozenset(("House", "Camp"))                     # the buildings furniture gives comfort in
COUNTED = {"tent": (4,), "ranch": (5, 5, 10, 15, 15)}    # by company tier - 1
MOST = 200.0
HEALTH = ((200.0, 20.0), (100.0, 10.0))                  # from so much comfort on; below: 5, at 0: none
LUCK = ((0, 0), (0, 1), (25, 6), (50, 11), (75, 16), (95, 20), (125, 32), (150, 41), (175, 51), (200, 60))      # WIKI, straight between
LUCKY, GOLD = "LuckyGathering", "GoldScavenging"
SLEEP = 2.0
LIE_DOWN = "You lie down: stay by the bed"                # OURS, on the HUD where the picture does not go dark
LOOK, SETTLE = 0.5, 5.0                                  # OURS, seconds: between two looks; after a join, see fit()
_now: "Rest | None" = None


def _on(name: str) -> bool:
    return switches.on(name, other=True)


def sign_for(bed: str) -> bool:
    """ALTA_REST_SIGN: 1 is every bed; a bed's own word (bedroll, campcot, single, double, poster) is that one alone."""
    if not _on(SIGN):
        return False
    words = {w.strip().lower() for w in switches.text(SIGN).split(",")} & {row[2].lower() for row in BEDS.values()}
    return not words or bed in BEDS and BEDS[bed][2].lower() in words


def enabled() -> bool:
    return _on(SWITCH)


def health_of(comfort: float) -> float:
    return next((more for least, more in HEALTH if comfort >= least), 5.0 if comfort > 0 else 0.0)


def luck_of(comfort: float) -> float:
    if comfort <= 0:
        return 0.0
    points = LUCK[1:]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if comfort <= x1:
            return y0 + (y1 - y0) * (comfort - x0) / (x1 - x0)
    return float(points[-1][1])


class Rest:
    def __init__(self, server) -> None:
        self.server, self.world, self.trade = server, server.world, getattr(server, "trade", None)
        self.placing = getattr(self.trade, "placing", None)
        self.building = getattr(self.placing, "building", None)
        self._game = getattr(self.world, "things", None)
        self.kind, self.left, self.of = "", 0.0, 0.0     # Well Rested: the bed's key, seconds left, seconds in all
        # a kept world without a saved game: the claims stay with it
        self.claimed: set[str] = getattr(self.world, "_rest_claimed", None) or set()
        self.world._rest_claimed = self.claimed
        self.going: dict | None = None                   # falling asleep: {"bed", "at", "health"}
        self.since = self.last = self.world.clock
        self._place: tuple | None = None                 # where the player was at the last look
        self.moving = False
        from . import buffs
        self.body = buffs.Buffs(server)                  # only asked what is on the player: shows nothing and plans nothing
        self.body.words = buffs.WORDS
        self._warned: set = set()

    def here(self) -> bool:
        return _now is self and getattr(self.world, "things", None) is self._game

    # -- the home --
    def _put_up(self) -> list:
        if self.placing is None:
            return []
        return [(n, k, self.world.things[n].place) for n, k in list(self.placing.up.items()) if n in self.world.things]

    @staticmethod
    def helped(number: int, key: str, place, things: list) -> float:
        """What the furniture next to this one adds to it (comfort; for a bed: minutes)."""
        total, kinds = 0.0, set()
        for _n, other, at in things:
            targets, more, far, nearest = HELPERS.get(other, ((), 0, 0.0, False))
            if key not in targets or other in kinds or math.dist(at, place) > far or abs(at[2] - place[2]) > HELP_HEIGHT:
                continue
            if nearest and number != min((math.dist(at, p), n) for n, k, p in things if k in targets)[1]:
                continue
            kinds.add(other)
            total += more
        return total

    def tier(self) -> int:
        return max(1, int(getattr(getattr(self.server, "tiers", None), "tier", 1) or 1))

    def homes(self) -> list[tuple[str, float, list]]:
        """[(claim, its comfort, [(thing, comfort, does it count)])], the best thing first."""
        if self.building is None:
            return []
        from . import home_more                          # ALTA_HOME=trophies: what hangs on a plaque adds to it; 0 without
        out, things = [], self._put_up()
        for claim in self.building.claims():
            if claim.kind not in COUNTED:
                continue
            on = [row for row in things if claim.holds(*row[2][:2])]
            best: dict[str, float] = {}
            for number, key, place in on:
                if key in FURNITURE and ROOMS & set(self.building.building_at(*place[:2])):
                    best[key] = max(best.get(key, 0.0), math.floor(FURNITURE[key] + self.helped(number, key, place, on) + home_more.trophy(self, number)))
            most = COUNTED[claim.kind][min(self.tier(), len(COUNTED[claim.kind])) - 1]
            rows = [(key, value, n < most) for n, (key, value) in enumerate(sorted(best.items(), key=lambda kv: (-kv[1], kv[0])))]
            out.append((claim.kind, sum(v for _k, v, counts in rows if counts), rows))
        return out

    # -- the player --
    def _horse(self) -> float:
        """READ DR_Horse: only on its back and only while it moves."""
        game = getattr(self.server, "gameplay", None)
        riding, stable = (getattr(game, n, None) or getattr(self.server, n, None) for n in ("riding", "stable"))
        if getattr(riding, "state", "off") != "Ride" or not self.moving or not hasattr(stable, "gear_stats"):
            return 0.0
        return float(stable.gear_stats().get("HorseTrait_ComfortWhileMounted", 0.0))

    def sources(self) -> list[tuple[str, float]]:
        from . import buffs
        on, survival, out = self.body.wanted(), self.body._survival(), []
        for kind, value, _rows in self.homes():
            out.append(("Your tent" if kind == "tent" else "Your ranch", value))
        if "fire" in on:
            out.append(("Cozy Fire", buffs.COMFORT["fire"]))
        if survival is not None and survival.meal and survival.meal_left > 0:
            out.append(("Your meal", float(survival.meal_comfort or 0.0)))
        elif "food" in on:
            out.append(("Hearty Food", buffs.COMFORT["food"]))
        if self.left > 0:
            out.append(("Well Rested", BEDS[self.kind][1]))
        out.append(("Your horse", self._horse()))
        return [(name, value) for name, value in out if value]

    def injured(self) -> bool:
        return "injury" in self.body.wanted()

    def comfort(self) -> float:
        from . import buffs
        total = min(MOST, max(0.0, sum(value for _name, value in self.sources())))
        return round(total * (1.0 + (buffs.INJURY_COMFORT if self.injured() else 0.0)), 3)

    def stats(self) -> dict[str, float]:
        luck = luck_of(self.comfort())
        return {LUCKY: luck, GOLD: luck} if luck > 0 else {}

    # -- the largest health --
    def fit(self) -> None:
        """READ DR_Component_Health states 27 to 29: a larger maximum raises the health by as much, a smaller one cuts it off.
        OURS: in the first seconds of a join only for who is unhurt, or each join would heal a little."""
        from . import equipment
        health = getattr(self.world, "health", None)
        if health is None:
            return
        base = getattr(self.world, "_equipment_base_health", None) or getattr(self.world, "_rest_base_health", None)
        if base is None:
            base = self.world._rest_base_health = float(health.maximum)
        worn = equipment.now()
        if worn is not None and not getattr(worn, "_rest_counts", False):
            worn._rest_counts, plain = True, worn.max_health      # equipment.fit_health asks the same one, so the two agree
            worn.max_health = lambda base: plain(base + bonus())
        most = max(1.0, worn.max_health(base) if worn is not None else base + bonus())
        was = health.maximum
        if abs(most - was) < 1e-6:
            return
        health.maximum = most
        if most < was:
            health.current = min(health.current, most)
        elif health.current > 0 and (health.current >= was - 1e-6 or self.world.clock - self.since > SETTLE):
            health.current = min(most, health.current + most - was)
        health.version += 1
        log.info("[REST] comfort %g: the largest health is %g", self.comfort(), most)

    # -- beds --
    def _spot(self, number: int) -> str:
        x, y = self.world.things[number].place[:2]
        return f"{self.placing.up[number]}@{round(x)},{round(y)}"

    def is_bed(self, number) -> bool:
        return self.placing is not None and self.placing.up.get(number) in BEDS and number in self.world.things

    def mine(self, number: int) -> bool:
        if self.building is not None:
            claim = self.building.claim_at(*self.world.things[number].place[:2])
            if claim is not None and claim.kind == "ranch":
                return self._spot(number) in self.claimed
        return True

    def beds(self) -> list[tuple]:
        """Where the player may wake up. HOOK: world.beds, which building.beds_of asks."""
        return [tuple(place) for number, key, place in self._put_up() if key in BEDS and self.mine(number)]

    def claim(self, number: int) -> str:
        self.trade.awake()
        self._reach(number)
        if self.mine(number):
            raise Refused("this bed is yours already")
        self.claimed.add(self._spot(number))
        log.info("[REST] the bed %s (entity %d) is claimed", self.placing.up[number], number)
        self.dress()                                     # its button says Sleep from now on
        return "This bed is yours now: you wake up here when you die near it."

    def dress(self) -> None:
        """ALTA_BED_PROMPT: each bed's button says what F does there, in the game's words (READ DR_Bed states 11 and 16), over the bed's
        own name (state 1). Never raises."""
        try:
            from . import prompts
            if self.placing is None or not _on(PROMPT) or not prompts.on():
                return
            held = getattr(getattr(self.server, "_aim", None), "hold", None)
            for number, key in list(self.placing.up.items()):
                if key not in BEDS or number not in self.world.things or held is not None and held[0] == number:
                    continue                             # F is still down there: the press that claimed it must not go on as a sleep
                want, button = SLEEPS if self.mine(number) else CLAIM, prompts.shown(self.world, number)
                if button is None or button.kind != want and button.kind in BUTTONS:
                    name = prompts._file("prompt_names.json").get(name_of(key))
                    prompts.show(self.world, number, want, tuple(name) if name else None)
        except Exception as ex:  # noqa: BLE001 - said once: F works without the button
            if f"button {ex}" not in self._warned:
                self._warned.add(f"button {ex}")
                log.warning("[REST] a bed has no button: %s: %s", type(ex).__name__, ex)

    def _reach(self, number) -> None:
        from .placing import REACH
        if not self.is_bed(number):
            raise Refused("this bed is not there any more")
        if math.dist(self.world.things[number].place[:2], self.world.player.position[:2]) > REACH + 50.0:
            raise Refused("go to the bed first")

    def length(self, number: int) -> float:
        key = self.placing.up[number]
        things = self._put_up()
        if self.building is not None:                    # READ: the provider looks on the land claim only
            claim = self.building.claim_at(*self.world.things[number].place[:2])
            things = [row for row in things if claim is not None and claim.holds(*row[2][:2])]
        return BEDS[key][0] + 60.0 * self.helped(number, key, self.world.things[number].place, things)

    def sleep(self, number: int) -> str:
        self.trade.awake()
        self._reach(number)
        if not self.mine(number):
            raise Refused("claim this bed first")
        if self.going is not None:
            raise Refused("you are falling asleep already")
        health = getattr(self.world, "health", None)
        self.going = going = {"bed": number, "health": getattr(health, "current", 0.0)}
        self.world.at(self.world.clock + SLEEP, lambda: self._slept(going))
        from . import red_message
        red_message.say(LIE_DOWN, calm=True)             # the chat may be off, and for two seconds nothing else would be seen
        return "You lie down. Stay by the bed for two seconds."

    def _slept(self, going: dict) -> None:
        if self.going is not going:
            return
        self.going = None
        if not self.here():
            return
        number, health = going["bed"], getattr(self.world, "health", None)
        try:
            self.trade.awake()
            self._reach(number)
            if health is not None and health.current < going["health"] - 1e-6:
                raise Refused("you were hurt")
        except Refused as ex:
            self.not_slept(str(ex))
            return
        if health is not None and health.current < health.maximum:
            health.current = health.maximum              # READ FullHeal; an injury stays
            health.version += 1
        self.rested(self.placing.up[number], self.length(number))
        from . import red_message
        said = f"Well rested for {self.left / 60:.0f} min"
        red_message.say(f"{said}: comfort {self.comfort():.0f}, {self.effect()}", calm=True)      # 58 letters at most, a line has room for 60
        self.trade.say(f"You are w{said[1:]}. {self.numbers(left=False)}")

    def not_slept(self, why: str) -> None:
        """On the HUD (the chat may be off) and in the chat."""
        from . import red_message
        red_message.say(f"You did not sleep: {why}")
        self.trade.say(f"You did not sleep: {why}.")

    def numbers(self, left: bool = True) -> str:
        """The comfort and Well Rested numbers that stood in the rows of the bed's page, as one line of the chat."""
        said = f"Your comfort: {self.comfort():.0f} of {MOST:.0f}, it gives {self.effect()}."
        return said + (f" Well rested: {math.ceil(self.left / 60)} min left." if left and self.left > 0 else "")

    def rested(self, bed: str, seconds: float) -> None:
        self.kind, self.left, self.of = bed, float(seconds), float(seconds)
        log.info("[REST] Well Rested (%s) for %g s", bed, seconds)
        events.tell("rest", bed=bed, seconds=seconds)
        self.fit()
        self._sign()

    def _sign(self) -> None:
        """ALTA_REST_SIGN: the buff's own sign."""
        from . import buffs
        for bed in BEDS:
            if bed != self.kind or self.left <= 0:
                buffs.take("rest_" + bed)
        if self.left > 0 and sign_for(self.kind):
            buffs.give("rest_" + self.kind, self.left)

    # -- the time --
    def look(self) -> None:
        if not self.here():
            return
        clock = self.world.clock
        try:
            self.step(clock - self.last)
        except Exception as ex:  # noqa: BLE001 - said once: the player comes first
            if str(ex) not in self._warned:
                self._warned.add(str(ex))
                log.warning("[REST] a look failed: %s: %s", type(ex).__name__, ex)
        self.last = clock
        self.world.at(clock + LOOK, self.look)

    def step(self, dt: float) -> None:
        place = tuple(self.world.player.position)
        self.moving, self._place = self._place is not None and math.dist(place, self._place) > 5.0, place
        if self.left > 0:
            self.left = max(0.0, self.left - max(0.0, dt))
            if not self.left:
                self.kind = ""
                self._sign()
                self.trade and self.trade.say("You are no longer well rested.")
        self.fit()
        self.dress()

    # -- what the player reads --
    def effect(self) -> str:
        comfort = self.comfort()
        return f"health {health_of(comfort):+.0f}, luck {luck_of(comfort):.0f}%"

    def status(self) -> str:
        parts = ", ".join(f"{name} {value:+g}" for name, value in self.sources())
        said = f"Comfort {self.comfort():g} of {MOST:g}: {parts or 'nothing gives you any'}" + (", x 0.8 for your injury" if self.injured() else "") + "."
        said += f" It gives {self.effect()} (gathering and gold finds doubled)."
        if self.left > 0:
            said += f" Well Rested for {math.ceil(self.left / 60)} min more."
        for kind, _value, rows in self.homes():
            idle = [name_of(key) for key, _v, counts in rows if not counts]
            if idle:
                said += f" Your {kind} counts its best {len(rows) - len(idle)} things only, not: {', '.join(idle)}."
        return said

    def near_bed(self) -> int:
        at = self.world.player.position[:2]
        number = min((n for n, k, _p in self._put_up() if k in BEDS), default=None, key=lambda n: math.dist(at, self.world.things[n].place[:2]))
        if number is None:
            raise Refused("you have no bed: put one up")
        return number

    def command(self, rest: str) -> str:
        word = rest.strip().lower()
        if word == "sleep":
            return self.sleep(self.near_bed())
        if word == "claim":
            return self.claim(self.near_bed())
        if word:
            raise Refused("/comfort tells what you have, /comfort claim takes the bed next to you, /comfort sleep sleeps in it")
        return self.status()

    # -- saving --
    def dump(self) -> dict:
        food = self.body.given.get("food")
        return {"bed": self.kind, "left": round(self.left, 1), "of": round(self.of, 1),
                "hearty": round(max(0.0, food - self.world.clock), 1) if food is not None else 0.0}

    def load(self, saved) -> None:
        if not isinstance(saved, dict):
            raise ValueError("no rest")
        bed, left, of, hearty = str(saved.get("bed") or ""), *(float(saved.get(k) or 0.0) for k in ("left", "of", "hearty"))
        if not all(map(math.isfinite, (left, of, hearty))):
            raise ValueError("no time")
        if bed in BEDS and left > 0:
            self.kind, self.left, self.of = bed, min(left, 2 * 3600.0), of
        if hearty > 0:
            from . import buffs
            self.body.give("food", min(hearty, 1800.0))
            buffs.give("food", min(hearty, 1800.0))      # its sign, which nobody saved

    def dump_beds(self) -> list:
        return sorted(self.claimed)

    def load_beds(self, saved) -> None:
        if not isinstance(saved, list):
            raise ValueError("no beds")
        self.claimed.clear()
        self.claimed.update(str(k) for k in saved)


# --- what the other modules call ---------------------------------------------------------------------------------------
def now() -> Rest | None:
    return _now if _now is not None and _now.here() else None


def bonus() -> float:
    """What the comfort adds to the largest health. Never raises."""
    try:
        return health_of(_now.comfort()) if now() is not None else 0.0
    except Exception:  # noqa: BLE001 - the health comes first
        return 0.0


def with_comfort(stats: dict | None) -> dict | None:
    """The stats of a loot roll with what the comfort adds; the very same without the switch. HOOKS: gathering.py, harvesting.py,
    beach.py, fishing.py, loot.py, combat.py, where a table is rolled for the player. Never raises."""
    try:
        more = _now.stats() if now() is not None else None
    except Exception:  # noqa: BLE001
        more = None
    if not more:
        return stats
    out = dict(stats or {})
    for name, value in more.items():
        out[name] = out.get(name, 0) + value
    return out


def lucky(entry: dict, stats: dict, rng) -> int:
    """2 when this pick is doubled, else 1 (READ DR_Lib_Mining actions 7 to 13: Rand(0, 100) < the stat, then PercentBonus 100 more).
    No dice are thrown without the switch or the stat. HOOKS: gathering.roll, loot._picks."""
    if _now is None or not entry.get("crit"):
        return 1
    chance = max(min(100.0, stats.get(name, 0)) for name in entry["crit"])
    return 2 if chance > 0 and rng.random() * 100 < chance else 1


def command(rest: str) -> str:
    if now() is None:
        raise Refused(f"comfort and sleeping are off ({SWITCH}=1)")
    return _now.command(rest)


def _hook(placing) -> None:
    """F and P at a bed, once for each `placing` (a kept world has the same one at every join)."""
    if placing is None or getattr(placing, "_rest_hooked", False):
        return
    placing._rest_hooked, use, take, greeting = True, placing.use, placing.take, placing.greeting

    def bed_use(number: int) -> str:
        """F at a bed. READ DR_Bed: nobody's is claimed (state 16), one's own is slept in (state 11). No window, with pages or without."""
        me = now()
        if me is None or not me.is_bed(number):
            return use(number)
        if me.mine(number):
            said = me.sleep(number)
            return f"{said} It gives {me.length(number) / 60:.0f} min well rested."
        from . import red_message
        said, gives = me.claim(number), f"F sleeps in it: {me.length(number) / 60:.0f} min well rested"
        red_message.say(f"This bed is yours now. {gives}", calm=True)     # the chat may be off
        return f"{said} {gives}. {me.numbers()}"

    def bed_greeting(number: int) -> str:
        """Said once when one comes to it: what F does there (OURS, as placing.greeting)."""
        me = now()
        if me is None or not me.is_bed(number):
            return greeting(number)
        return f"{name_of(placing.up[number])}: F {'sleeps in it' if me.mine(number) else 'makes it yours'}, P takes it down"

    def bed_take(number: int) -> str:
        me = now()
        spot = me._spot(number) if me is not None and me.is_bed(number) else None
        said = take(number)                              # raises Refused: then nothing changed
        if spot is not None:
            me.claimed.discard(spot)
            if not me.beds():
                said += " You have no bed to wake up in now."
        return said
    placing.use, placing.take, placing.greeting = bed_use, bed_take, bed_greeting


def _signs() -> None:
    """ALTA_REST_SIGN: five more rows in buffs.py's table, at its end, so that the copies of the others keep their numbers."""
    from . import buffs
    for bed, (seconds, _comfort, name, guid) in BEDS.items():
        buffs.SIGNS.setdefault("rest_" + bed, ("rest", f"Systems/Sleep/DCR_Buff_WellRested_{name}", guid, seconds, "Well Rested"))
    buffs.ORDER = tuple(buffs.SIGNS)
    if buffs._now is not None:
        buffs._now.words = buffs._now.words | {"rest"}


def joined(server) -> Rest | None:
    """Once for each join. HOOK: ds/server.py, by name, after "buffs"."""
    global _now
    if _now is not None:
        events.forget(_now.body.heard)
    _now = None
    if not enabled():
        return None
    from . import progress_save
    me = Rest(server)
    if _on(SIGN):
        _signs()
    _now = me
    events.listen(me.body.heard, "eat")
    _hook(me.placing)
    from . import building
    if me.building is not None and building.on():        # without it no bed is a place to wake up
        me.world.beds = me.beds
    world, mine = progress_save.world_register(server), progress_save.character_register(server)
    progress_save.keep(world, "beds_claimed", me.dump_beds, me.load_beds)
    progress_save.keep(mine, "rest", me.dump, me.load)
    me.fit()
    me._sign()
    me.dress()
    me.world.at(me.world.clock + LOOK, me.look)
    log.info("[REST] on: comfort %g, %d beds to wake up in%s", me.comfort(), len(me.beds()), "" if mine is not None else "; not saved (no saved game)")
    return me
