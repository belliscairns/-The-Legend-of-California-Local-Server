"""Fishing: the pole in the hand, a cast at water, the bite, the fight, the catch with its rolled size, cutting a fish up.
Off without ALTA_FISHING: then this module is not even asked, no row is added anywhere and the server sends what it sent.

  ALTA_FISHING=chat   the rules only. NOTHING new goes to the game: chat lines, items into the backpack, items out of it
                      (all SEEN before). A pole in the backpack is enough. Play it with "/fish".
  ALTA_FISHING=1      also the pole in the hand: the four poles become rows of weapons.WEAPONS (slot 6), so a right click
                      on a pole in the backpack takes it in the hand like a gun or an axe (weapons.equipper, the same wire
                      forms, with the pole's own mesh, graph, word and card: NOT SEEN in a game yet). With the pole in the
                      hand the mouse works as in the game: hold right to wind up, left casts; left held reels; right pulls.
                      OURS (24 December, evening; the game's power bar, tension bar and key signs are not sent, so nothing would tell
                      how long to hold): a CLICK is enough too. A left click casts at full strength, into the farthest water that way;
                      either button pulls at the bite, for LATE seconds longer than in the game; with something on the hook a left
                      click starts the reel and the next one stops it. Bait in the backpack goes on the hook by itself, the cheapest
                      first ("/fish bait none": fish without). The number on the weapon card is 1 with bait on the hook, else 0.
  ALTA_FISHING_GAME_KEYS=1  only the game's own holds, and its 2 seconds for the bite.
  ALTA_FISHING_BOBBER=1 the bobber flies from the player's eye to where the cast ends (READ [2][23]: the game shows it from the
                      first moment, also when it misses the water), lies on the water and comes in with the line: the form of
                      the shore's finds (loot.placed), with the game's own bobber as mesh, announced as 18700. NOT SEEN in a game
                      yet. Off unless it is set, and switches/never_sent_switches.bat sets it: it goes out at every cast. How high
                      the water stands is INFERRED (the sea: 0; elsewhere the ground), so it may lie a little under or over it.
  ALTA_FISHING_ARMS=1 the arms: HandState says "Casting", "LineOut", "FishingLineIn" as the game's script does [20][46][61]; the words
                      are announced (18701 to 18703). SEEN 26 December 2026 with "Casting": alone it moves nothing, see fishing_cast.py
                      (ALTA_FISHING_CAST), which sends how far the wind-up, the reel and the rest are.
  ALTA_FISHING_SIZE=1 a caught fish carries its length to the game: script 2582 (DR_Fish) as a third script of the item,
                      member 1 "Length". NEVER SENT, off by default; without it only the chat names the size.
  ALTA_FISHING_SEED=7 the same rolls in every run (tests).

All numbers are the game's, in data/fishing.json (made by emulator_out/swarm4/on-screen/items/make_fishing.py, which says
where each comes from). What the rules are, READ in reader/out/DR_Component_AttackType_Fishing.txt unless another file is named:
  the cast     right mouse held winds PowerProgress up in MaxPowerTime (2 s), released it falls three times as fast [153][154];
               left mouse sends the bobber off with ProjectileMaxSpeed x power [129]. Under 10 m: "too close" [109-112];
               not in water: "didn't land in water" [131-134]; neither costs the bait.
  the wait     Rand(9, 18) s x CatchTimeMult, or Rand(2, 4) s after a perfect cast (within a school of fish's 3 m and 10 m
               out) [11][113]; then the fish bites for 2 s [12]; the right mouse in that time hooks it, else it is gone [205-207].
  what bites   the school's table, else LootTable_Fishing_Everywhere_Top, with the habitat and zone of the place the PLAYER
               stands on (the script's own TODO, [194]), day or night, rain, and the bait's stats [195]; nothing valid: a red
               herring [196-198]. The length: DR_Fish.txt part Proxy0, a normal curve round 55 % of the species' longest,
               never under 40 %, LengthMult (bait, hat, gloves) moves the middle towards 90 %.
  the fight    a fish flees unless it is reeled; it fights for Rand(6, 9) s after Rand(2, 6) s / its fight number [69][79];
               reeling raises the tension by 0.08 a second, 0.16 in a fight [103][104], and tension 1 for 0.75 s snaps the
               line [9][10]; reeling in a fight tires the fish by 0.2 a second [173], at 0 it is exhausted for 5 s and comes
               in half again as fast [66][50]; 10 s further out than where it was hooked, or 60 s in all, and it escapes
               [58][60]; within 7.5 m of the player it is caught [88].
  the bait     goes with a caught FISH [183], a snapped line [145], an escape [159], and a bobber that is reeled out of the
               water without a pull [127]. Not with seaweed and the like [188], not with a cast that failed.
  cutting up   DCR_Item_Fish_Base: 1 s, LootTable_ProcessFish_Generic_Top with the fish's rarity, length, size and its own
               Fish_Processing_* numbers: a head, guts, filets, and by species roe, oil, scales, caviar, shark oil, slime.
INFERRED, each one marked where it is used: a chance or count modifier is value x Scalar + FlatAdd, or its curve's value;
a count that is no whole number is rounded by chance; a curve stays level outside its keys (the engine's default); the angle of
the pole curve is in degrees; a cast lands CastDistance metres out at full power (the pole's own shown number: 20, 30, 45, 55 m).
OURS: where a school of fish is (the game asks its shore points, which are not read); the chat lines; "/fish auto".
The server knows water so: the sea is where the ground lies under terrain.LOWEST_GROUND; a river or a lake is where the
game's habitat map (data/habitat_map.bin, bits 6 and 7) marks its strip, which is wider than the water itself.

Events: events.tell("fish", item, count, length, size, rarity, fish (bool), spot (bool), bait, tool, place, zone, water,
night) once per catch; events.tell("cast", tool, bait, distance, spot, place) once per cast that lands in water;
events.tell("gut", item, length, parts) once per fish cut up."""
from __future__ import annotations

import json
import logging
import math
import os
import random
from pathlib import Path

from . import events, hooks
from .. import switches

log = logging.getLogger("ds.fishing")

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "fishing.json"
FIRE, AIM = 0, 1                                         # button bits: IA_PrimaryFire, IA_SecondaryFire (weapons.py)
TICK = 0.1                                               # seconds between two looks (OURS)
BITE_SECONDS, AFTER_PULL, AFTER_CATCH = 2.0, 1.0, 1.0    # READ [12], [32], [68 of the player's part]
SNAP_AFTER, EXHAUSTED_FOR, JUMP_FOR, JUMP_CHANCE = 0.75, 5.0, 2.5, 0.1      # READ [10], [66], [34], [179]
LINE_LONGEST, LOOK_AWAY = 6000.0, 110.0                  # READ [57], [125]
EMPTY_REEL, EMPTY_PULL = 300.0, 700.0                    # units a second: READ [93], [86]
HABITAT_BITS = ("Habitat_Forest", "Habitat_Arid", "Habitat_Wetlands", "Habitat_Snow", "Habitat_Mountain",
                "Habitat_Water_Salt", "Habitat_Water_Fresh_River", "Habitat_Water_Fresh_Lake")   # READ Singletons/AltaHabitat
HOW = "hold the right mouse button to wind up and left click to cast"       # with ALTA_FISHING_GAME_KEYS=1
TAP, LATE = 0.3, 1.0                                     # OURS: a shorter press is a click; so much longer the bite waits for the player
TIGHT, SLACK = 0.6, 0.2                                  # OURS: at this tension he is told to stop, at that to go on (there is no bar)
BOBBER = ("/Game/Alta/Gameplay/WorldObjects/FishingRod/SM_Gameplay_FishingBobber_A.SM_Gameplay_FishingBobber_A", 18700)
ARMS = {"flying": ("Casting", 18701), "waiting": ("LineOut", 18702), "biting": ("LineOut", 18702),
        "pulling": ("FishingLineIn", 18703), "landed": ("FishingLineIn", 18703)}
_ROD = "AAE_Wpn_FishingRod_"                             # READ: the sounds of the script; its loops (_Lp) cannot be stopped here
SOUNDS = {"cast": "AAE_VO_Player_EffortLight", "splash": _ROD + "Bobber_Splash", "perfect": _ROD + "Bobber_PerfectCast",
          "bite": _ROD + "Bobber_Yank", "hook": _ROD + "Yank", "fight": _ROD + "Fight_Start", "tired": _ROD + "Fight_Break",
          "jump": _ROD + "Bobber_FishJump", "snap": _ROD + "Snapped", "caught": _ROD + "Bobber_FishCaught"}      # "bite" is OURS
AUTO_HIGH, AUTO_LOW = 0.7, 0.3                           # OURS: "/fish auto" lets go of the reel at this tension, takes it up at that

_data: dict | None = None
_last: "Fishing | None" = None


class Refused(ValueError):
    """It cannot be done; the player reads why."""


def _on(name: str) -> bool:
    return switches.on(name, other=True)


def mode() -> str:
    """"" (off), "chat" or "hand"."""
    text = switches.text("ALTA_FISHING").strip().lower()
    return "" if text in ("", "0", "off", "no", "false") else "chat" if text == "chat" else "hand"


def clicks() -> bool:
    """Is a click enough? (OURS; ALTA_FISHING_GAME_KEYS=1: only the game's holds.)"""
    return mode() == "hand" and not _on("ALTA_FISHING_GAME_KEYS")


def data() -> dict:
    global _data
    if _data is None:
        _data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return _data


# --- curves ------------------------------------------------------------------------------------------------------------
def curve(name: str, x: float) -> float:
    """The value of one of the game's float curves. Level outside its keys (INFERRED: the engine's default)."""
    keys = data()["curves"][name]["keys"]
    if x <= keys[0]["t"]:
        return keys[0]["v"]
    for a, b in zip(keys, keys[1:]):
        if x < b["t"]:
            if a["how"] == "constant":
                return a["v"]
            span, part = b["t"] - a["t"], (x - a["t"]) / (b["t"] - a["t"])
            if a["how"] == "linear":
                return a["v"] + (b["v"] - a["v"]) * part
            p1, p2 = a["v"] + a["leave"] * span / 3.0, b["v"] - b["arrive"] * span / 3.0     # the engine's cubic: a Bezier
            q = 1.0 - part
            return q ** 3 * a["v"] + 3 * q * q * part * p1 + 3 * q * part * part * p2 + part ** 3 * b["v"]
    return keys[-1]["v"]


# --- one fish ------------------------------------------------------------------------------------------------------------
def roll_length(key: str, length_mult: float, rng: random.Random) -> float:
    """READ DR_Fish.txt, part Proxy0 (SetSize): roughly 40 % to 120 % of the middle size."""
    s, longest = data()["size"], data()["fish"][key]["max_length"]
    z = curve("C_NormalCurve", rng.random())
    mean = s["LengthTuning_BaseMeanPercentOfMax"] + (length_mult - 1.0) * (
        s["LengthTuning_MaxStatMeanPercentOfMax"] - s["LengthTuning_BaseMeanPercentOfMax"])
    raw = max(mean + z * s["LengthTuning_StdDev"], s["LengthTuning_MinPercentOfMax"]) * longest
    return raw if raw < 10 else float(math.floor(raw))


def size_of(key: str, length: float) -> int:
    """0 (Tiny) to 6 (Monstrous). READ DR_Fish.txt state 10."""
    least, longest = data()["size"]["LengthTuning_MinPercentOfMax"], data()["fish"][key]["max_length"]
    return int(curve("C_Fish_LengthPercentToRelativeSizeMap", (length - least * longest) / ((1.0 - least) * longest)))


def shown_name(key: str, length: float | None = None) -> str:
    """"Large Albacore": the game's own format Script_Fish_NameWithSize, size word first (READ DR_Fish.txt state 16)."""
    d = data()
    row = d["fish"].get(key)
    if row is None:
        return _name(key)
    if length is None:
        return row["name"] or key
    words = d["texts"]
    return (words.get("name_with_size") or "{0} {1}").format(words["sizes"][size_of(key, length)], row["name"] or key)


def sell_factor(key: str, length: float) -> float:
    """What a vendor's price for this fish is multiplied with (READ DR_Fish.txt state 12: ScaleSellPrice by this minus 1)."""
    return curve("C_Fish_RelativeSizeToSellPriceMult", size_of(key, length)) * curve(
        "C_Fish_RarityToSellPriceMult", data()["fish"][key]["rarity_number"])


def trophy_comfort(key: str, length: float, plaque_bonus: float = 0.0) -> int:
    """READ DR_Component_Trophy_Fish.txt state 1."""
    return math.floor((curve("C_Trophy_FishComfort_Rarity", data()["fish"][key]["rarity_number"]) + plaque_bonus)
                      * curve("C_Trophy_FishComfort_SizeMult", size_of(key, length)))


def fish_stats(key: str, length: float) -> dict:
    """The stats of one fish, as the cutting table asks for them."""
    row = data()["fish"][key]
    return {"Fish_Rarity": row["rarity_number"], "Fish_Length": length, "Fish_RelativeSize": size_of(key, length),
            **{f"Fish_Processing_{name}": value for name, value in row["cut"].items()}}


def _name(key: str) -> str:
    try:
        from . import item_catalog
        return item_catalog.rows().get(key, {}).get("name") or key.replace("_", " ")
    except Exception:  # noqa: BLE001 - no item list: the key is readable too
        return key.replace("_", " ")


# --- the game's tables, with what loot.roll leaves out ---------------------------------------------------------------------
def _value(rule: dict, stats: dict) -> float:
    values = [stats.get(name, 0) for name in rule.get("stats", ())] or [0]
    return max(values) if rule.get("how") == "Largest" else sum(values)


def _fits(node: dict, tier: int, stats: dict) -> bool:
    from .loot import allowed
    return allowed(node, tier, stats)


def _modified(rules, stats: dict, tier: int) -> float:
    """INFERRED: each modifier is its curve's value, or value x Scalar + FlatAdd (READ: STU_DataPicker_Modifier starts with
    Scalar 1 and FlatAdd 0); they multiply."""
    out = 1.0
    for rule in rules or ():
        value = tier if rule.get("use_tier") else _value(rule, stats)
        if rule.get("curve"):
            out *= curve(rule["curve"], value) if rule["curve"] in data()["curves"] else 1.0
        else:
            out *= value * rule.get("scalar", 1) + rule.get("add", 0)
    return max(0.0, out)


def _whole(value: float, rng: random.Random) -> int:
    """INFERRED: 1.4 is 1, and 2 in four of ten rolls. The mean is the game's number; how it rounds was not read."""
    low = math.floor(value)
    return low + (1 if rng.random() < value - low else 0)


def roll(table: str, rng: random.Random, tier: int = 1, stats: dict | None = None, _deep: int = 0) -> dict[str, int]:
    """{item: how many} out of one table, with the chance and count modifiers and the lucky-gathering bonus that loot.roll
    leaves out. Same data (data/loot_tables.json), same rules for "all" and "one"."""
    from .loot import DEEPEST
    from .loot import data as loot_data
    node, stats, out = loot_data()["tables"].get(table), stats or {}, {}
    if node is None:
        raise KeyError(f"no loot table {table!r}")
    if _deep > DEEPEST or not _fits(node, tier, stats):
        return out
    picked = []
    for e in node.get("all", ()):
        if _fits(e, tier, stats) and rng.random() * 100 < e["chance"] * _modified(e.get("chance_mods"), stats, tier):
            picked.append(e)
    choice = [(e, e["chance"] * _modified(e.get("chance_mods"), stats, tier)) for e in node.get("one", ()) if _fits(e, tier, stats)]
    choice = [(e, weight) for e, weight in choice if weight > 0]
    if choice:
        picked += rng.choices([e for e, _ in choice], [weight for _, weight in choice])
    for e in picked:
        count = rng.uniform(e["min"], e["max"]) * _modified(e.get("count_mods"), stats, tier)
        if "LuckyGathering" in e.get("crit", ()) and rng.random() * 100 < stats.get("LuckyGathering", 0):
            count *= 2.0                                 # READ: PercentBonus 100; INFERRED: the stat is the chance in percent
        if "item" in e:
            got = [{e["item"]: _whole(count, rng)}]
        elif "table" in e and e.get("scales"):
            got = [{k: _whole(n * count, rng) for k, n in roll(e["table"], rng, tier, stats, _deep + 1).items()}]
        elif "table" in e:
            got = [roll(e["table"], rng, tier, stats, _deep + 1) for _ in range(_whole(count, rng))]
        else:
            got = []
        for part in got:
            for key, n in part.items():
                if n > 0:
                    out[key] = out.get(key, 0) + n
    return out


def cut_up(key: str, length: float, rng: random.Random, tier: int = 1) -> dict[str, int]:
    """What cutting this fish up gives."""
    return roll(data()["cut_table"], rng, tier, fish_stats(key, length))


# --- the place -------------------------------------------------------------------------------------------------------------
class Place:
    """What the server knows of water, habitat and zone. Every part may be missing (None): then that fact is not known."""

    def __init__(self, land=None, marks=None, zones=None) -> None:
        self.land, self.marks, self.zones = land, marks, zones

    @classmethod
    def load(cls, start) -> "Place":
        from . import habitat, terrain, zones
        try:
            marks = habitat.Marks.load(zones.DATA / "habitat_map.bin")
        except Exception as ex:  # noqa: BLE001 - a damaged file
            log.warning("[FISH] no habitat map: %s", ex)
            marks = None
        try:
            areas = zones.Zones.load(start) if start else None
        except Exception as ex:  # noqa: BLE001
            log.warning("[FISH] no zones: %s", ex)
            areas = None
        return cls(terrain.land(), marks, areas)

    def wet(self, x: float, y: float) -> str:
        """"sea", "river", "lake" or "" for dry land. A river or lake is its strip on the habitat map (INFERRED wet)."""
        from .terrain import LOWEST_GROUND
        height = self.land.at(x, y) if self.land is not None else None
        if height is not None and height < LOWEST_GROUND:
            return "sea"
        bits = self.marks.at(x, y) if self.marks is not None else None
        if bits is None:
            return ""
        return "river" if bits & 64 else "lake" if bits & 128 else ""

    def stats(self, x: float, y: float) -> dict:
        """The habitat and zone stats of a place, as the game's ITF_IWorld_AI gives them for a location."""
        out = {}
        bits = self.marks.at(x, y) if self.marks is not None else None
        for n, name in enumerate(HABITAT_BITS):
            if bits is not None and bits >> n & 1:
                out[name] = 1.0
        zone = (self.zones.facts(x, y) if self.zones is not None else {}).get("zone")
        if zone:
            out["Zone_" + "".join(word.title() for word in zone.split("_"))] = 1.0
        return out

    def tier(self, x: float, y: float) -> int:
        return int((self.zones.facts(x, y) if self.zones is not None else {}).get("tier") or 1)


# --- one cast ----------------------------------------------------------------------------------------------------------------
class Cast:
    def __init__(self, pole: str, at, distance: float, landing: float) -> None:
        self.pole, self.at, self.start = pole, (float(at[0]), float(at[1])), distance
        self.phase = "flying"                            # flying, waiting, biting, pulling, landed
        self.until = landing                             # when the phase ends, where it ends by time
        self.water = ""
        self.spot: dict | None = None
        self.perfect = False
        self.hooked: dict | None = None                  # {"key", "count", "length", "fish": bool, "all": {key: count}}
        self.pulled_at = self.hooked_far = 0.0
        self.tension = self.at_one = 0.0
        self.stamina, self.broken_until, self.breaks = 1.0, 0.0, 0
        self.fighting, self.fight_at, self.fight_until = False, 0.0, 0.0
        self.jump_until = self.jump_look = 0.0
        self.slack = False                               # he was told to stop reeling, and not yet to go on
        self.outside = 0.0                               # the escape timer
        self.give_up = 0.0                               # the overall timeout
        self.told: set = set()
        self.power, self.began = 1.0, landing            # how far it was wound up, and when it left the rod


class Fishing:
    """One for each join. Everything it needs from the server is a small function, so a test can give its own:
    position() -> (x, y, z) | None;  pole() -> key of the pole that fishes | None;  baits() -> {key: count} in the backpack;
    take(key, count) -> bool;  give(key, count) -> the new thing's number | None (raises when it cannot);  say(text);
    buttons() -> the keys that are down;  yaw() -> degrees;  stats() -> more stats (worn gear, a meal);  wear(pole) -> False
    when it is broken;  later(seconds, do)."""

    def __init__(self, clock, place: Place, *, position, pole, baits, take, give, say, later, buttons=None, yaw=None,
                 stats=None, wear=None, rng: random.Random | None = None, night=None) -> None:
        self.clock, self.place, self.rng = clock, place, rng or random.Random()
        self.position, self.pole, self.baits, self.take, self.give, self.say = position, pole, baits, take, give, say
        self.later, self.buttons, self.yaw = later, buttons or (lambda: ()), yaw or (lambda: 0.0)
        self.more_stats, self.wear, self.night = stats or (lambda: {}), wear or (lambda pole: True), night or (lambda: False)
        self.cast: Cast | None = None
        self.power, self.bait, self.rain = 0.0, "", False
        self.wet = lambda: False                         # rain or snow where the bobber lies (weather.py, ALTA_WEATHER)
        self.over: tuple = (None, 0.0, "")               # the last cast, when it ended, and how: "caught", "empty", "snapped" or ""
        self.reeling = self.auto = False
        self.spots: list[dict] = []                      # {"at": (x, y), "left": n}
        self.spot_look, self.lucky_until = None, 0.0     # when the next school may come; the buff after a catch
        self.lengths: dict[int, tuple[str, float]] = {}  # the thing's number -> (fish, length)
        self.caught: list = []                           # (key, length) of this join, newest last
        self.on_size = None                              # on_size(number, key, length): tells the game (ALTA_FISHING_SIZE)
        self.ended = False
        self.no_bait = False                             # the player asked for a hook without bait
        self.presses: set | None = None                  # buttons that went down since the last look (weapons.on_press); None: polled
        self.spill = None                                # spill(key, count): what the backpack does not take lies on the ground
        self.sound = lambda name, place=None: None       # one of SOUNDS
        self.busy = lambda: False                        # a window is open: nothing is said about the keys now
        self.down = lambda: False                        # the player is down or dead
        self.show = lambda cast: None                    # after every look: the bobber, the arms, the number on the card
        self._pressing, self._was, self._down_at, self._told_pole = False, False, 0.0, None
        self._held: frozenset = frozenset()
        self._at = None                                  # the clock at the last look
        self._cutting = False

    # -- for the save: the character's (world start split, step 5e) ---------------------------------------------------------
    def dump(self, bag=None) -> dict:
        """The bait on the hook, what was caught, and how long each fish in the backpack is: by the SLOT it lies in, never
        by its thing's number (that is another one at the next join)."""
        slot_of = {entity: slot for slot, (entity, _key, _count) in (bag.slots.items() if bag is not None else ())}
        return {**({"no_bait": True} if self.no_bait else {}), "version": 1, "bait": self.bait, "caught": [[key, round(float(length), 2)] for key, length in self.caught[-100:]],
                "lengths": [[slot_of[number], key, round(float(length), 2)]
                            for number, (key, length) in sorted(self.lengths.items()) if number in slot_of]}

    def load(self, saved, bag=None) -> None:
        if not isinstance(saved, dict):
            raise ValueError("nothing of the fishing")
        fish = data()["fish"]
        bait = saved.get("bait")
        self.bait = bait if bait in data()["bait"] else ""
        self.no_bait = saved.get("no_bait") is True and not self.bait
        self.caught = [(str(key), float(length)) for key, length in saved.get("caught") or () if key in fish]
        for slot, key, length in saved.get("lengths") or ():
            row = bag.slots.get(int(slot)) if bag is not None else None
            if row is None or row[1] != key or key not in fish:
                continue                                 # another thing lies there now
            self.lengths[row[0]] = (key, float(length))
            if self.on_size is not None:
                try:
                    self.on_size(row[0], key, float(length))
                except Exception as ex:  # noqa: BLE001 - the fish is there all the same
                    log.info("[FISH] the length of a saved %s is not shown: %s", key, ex)

    # -- what is known ---------------------------------------------------------------------------------------------------
    def stats_now(self) -> dict:
        """The stats of pole, bait and player together, as the game adds Self() and Player [5-9]."""
        out: dict = {}
        for name, value in {**self.more_stats()}.items():
            out[name] = out.get(name, 0.0) + value
        if self.bait and self.baits().get(self.bait, 0) > 0:
            for name, value in data()["bait"][self.bait]["stats"].items():
                out[name] = out.get(name, 0.0) + value
        return out

    def catch_stats(self) -> dict:
        """What the table is rolled with [195]: the place the player stands on, the hour, rain, bait and gear."""
        x, y = self.position()[:2]
        out = {**self.place.stats(x, y), **self.stats_now()}
        if self.cast is not None and not any(name.startswith("Habitat_Water_") for name in out):
            # OURS: he stands beside the strip of the map that the bobber lies in; without this only a red herring would bite
            out.update({k: v for k, v in self.place.stats(*self.cast.at).items() if k.startswith("Habitat_Water_")})
        out["Nighttime" if self.night() else "Daytime"] = 1.0
        if self.rain or self.wet():
            out["Precipitation"] = 1.0
        out["LuckyGathering"] = out.get("LuckyGathering_Fishing", 0.0) * 100.0
        return out

    def reach(self, pole: str, power: float = 1.0) -> float:
        """How far out a cast lands. INFERRED: the pole's own shown cast distance in metres at full power, less in step."""
        row = data()["poles"][pole]
        return row["shown"].get("Fishing_DisplayOnly_CastDistance", row["cast_speed"] / 100.0) * 100.0 * max(0.0, min(1.0, power))

    def _bearing(self, to) -> float:
        x, y = self.position()[:2]
        return math.degrees(math.atan2(to[1] - y, to[0] - x))

    def _far(self, to) -> float:
        return math.dist(self.position()[:2], to)

    def _farthest_water(self, pole: str) -> float:
        """OURS, for a click: how far out the farthest water lies that way, within the pole's cast; the whole cast without any."""
        x, y = self.position()[:2]
        way, far = math.radians(self.yaw()), self.reach(pole)
        while far >= data()["fight"]["MinValidCastDistance"]:
            if self.place.wet(x + far * math.cos(way), y + far * math.sin(way)):
                return far
            far -= 50.0
        return self.reach(pole)

    def _load_bait(self) -> None:
        """OURS: the cheapest bait of the backpack goes on the hook when none is there (the game: one loads it like a gun)."""
        if mode() == "hand" and not self.no_bait and not self._bait_now():
            have = self.baits()
            self.bait = next((k for k in data()["bait"] if have.get(k, 0) > 0), self.bait)

    def _need_pole(self) -> str:
        pole = self.pole()
        if pole is None:
            raise Refused("you need a fishing pole" + (" in your hand" if mode() == "hand" else " in your backpack"))
        return pole

    # -- the cast ------------------------------------------------------------------------------------------------------------
    def start_cast(self, power: float, yaw: float | None = None, onto: dict | None = None) -> str:
        pole = self._need_pole()
        if self.cast is not None:
            raise Refused("your line is out already: /fish pull brings it in")
        if self.position() is None:
            raise Refused("you are not in the world")
        if not power > 0:
            raise Refused("wind up first: hold the right mouse button, or say /fish cast 80")
        x, y = self.position()[:2]
        if onto is not None:
            distance, way = self._far(onto["at"]), math.radians(self._bearing(onto["at"]))
            if distance > self.reach(pole):
                raise Refused(f"the school of fish is {distance / 100:.0f} m out, this pole casts {self.reach(pole) / 100:.0f} m")
        else:
            distance, way = self.reach(pole, power), math.radians(self.yaw() if yaw is None else yaw)
        speed = max(1.0, data()["poles"][pole]["cast_speed"] * max(0.05, min(1.0, power)))
        flight = min(3.0, 0.3 + distance / speed)        # OURS: the bobber's flight is not worked out
        self.cast = Cast(pole, (x + distance * math.cos(way), y + distance * math.sin(way)), distance, self.clock() + flight)
        self.cast.power, self.cast.began = max(0.05, min(1.0, power)), self.clock()
        self.power, self.reeling, self._pressing = 0.0, False, False
        self._load_bait()
        self.sound("cast")
        log.info("[FISH] cast with %s: %.0f units out, lands in %.1f s", pole, distance, flight)
        return f"You cast {distance / 100:.0f} m out."

    def _land(self, now: float) -> None:
        c, words = self.cast, data()["texts"]
        c.water = self.place.wet(*c.at)
        if c.water:
            self.sound("splash", c.at)
        if not c.water:
            return self._end(words.get("missed_water", "Your cast didn't land in water") + self._again("Face the water, then "))
        if self._far(c.at) < data()["fight"]["MinValidCastDistance"]:
            return self._end(words.get("too_close", "Your cast was too close") + self._again("Farther out: "))
        if not self.wear(c.pole):                        # READ [159-161]: one point of durability, a broken pole ends it
            return self._end(f"Your {_name(c.pole)} is broken.", lose_bait=True)
        spot = min(self.spots, key=lambda s: math.dist(s["at"], c.at), default=None)
        size = data()["spot"]["size"]
        if spot is not None and math.dist(spot["at"], c.at) <= data()["spot"]["reach"]:
            c.perfect = math.dist(spot["at"], c.at) <= size       # 10 m out is checked above
            if math.dist(spot["at"], c.at) <= size + (data()["spot"]["keeps"] if c.perfect else 0.0):
                c.spot = spot
        if c.perfect:
            self.say(words.get("perfect_cast", "PERFECT CAST!"))
            self.sound("perfect")
        events.tell("cast", tool=c.pole, bait=self._bait_now(), distance=round(self._far(c.at), 1), spot=c.spot is not None,
                    place=(round(c.at[0], 1), round(c.at[1], 1)))
        self._wait(now)
        self.say(f"The bobber sits in the {c.water}" + (", in a school of fish." if c.spot else "."))

    @staticmethod
    def _again(how: str) -> str:
        """OURS: with the game's own keys only, what to do after a cast that failed (the game writes the keys on the screen)."""
        return "" if mode() != "hand" or clicks() else f". {how}{HOW}."

    def _bait_now(self) -> str:
        return self.bait if self.bait and self.baits().get(self.bait, 0) > 0 else ""

    def _wait(self, now: float) -> None:
        c = self.cast
        mult = max(0.0, 1.0 + self.stats_now().get("Fishing_CatchTimeMulti", 0.0))
        low, high = (2.0, 4.0) if c.perfect else (9.0, 18.0)       # READ [11]
        c.phase, c.until = "waiting", now + self.rng.uniform(low, high) * mult

    def _bite(self, now: float) -> None:
        """READ [192-202]: what is on the hook is made when the bite begins."""
        c, d = self.cast, data()
        x, y = self.position()[:2]
        stats = self.catch_stats()
        table = d["spot"]["table"] if c.spot is not None else d["everywhere_table"]
        from . import rest
        got = roll(table, self.rng, self.place.tier(x, y), rest.with_comfort(stats))
        if not got:
            got = {d["backup_fish"]: 1}
        key = next(iter(got))
        is_fish = key in d["fish"]
        length = roll_length(key, 1.0 + stats.get("Fishing_LengthMult", 0.0), self.rng) if is_fish else 0.0
        c.hooked = {"key": key, "count": got[key], "length": length, "fish": is_fish, "all": got}
        c.phase, c.until = "biting", now + BITE_SECONDS + (LATE if clicks() else 0.0)
        self.sound("bite", c.at)
        self.say("A bite! Pull now: right mouse button, or /fish pull.")
        log.info("[FISH] a bite: %s (table %s)", ", ".join(f"{n} {k}" for k, n in got.items()), table)

    def pull(self) -> str:
        """The right mouse button with the line out [162]."""
        c, now = self.cast, self.clock()
        if c is None:
            raise Refused("your line is not out")
        if c.phase == "flying":
            raise Refused("the bobber is still in the air")
        if c.phase in ("pulling", "landed"):
            return "You are pulling already."
        if c.phase != "biting":
            c.hooked = None
        c.phase, c.pulled_at, c.hooked_far = "pulling", now, self._far(c.at)
        c.give_up = now + AFTER_PULL + data()["fight"]["OverallTimeout"]
        self.reeling = self._pressing = False
        self.sound("hook")
        if c.hooked is None:
            return "You pull the line in. Nothing was on it."
        reel = "hold the left mouse button, or /fish reel." if clicks() or mode() != "hand" else "keep the left mouse button down."
        if c.hooked["fish"]:
            row = data()["fish"][c.hooked["key"]]
            if c.spot is not None:                       # READ [182][183]: the school has one fish less
                c.spot["left"] -= 1
                if c.spot["left"] <= 0 and c.spot in self.spots:
                    self.spots.remove(c.spot)
            c.stamina = max(0.0, 1.0 + self.stats_now().get("Fish_StartingStaminaMulti", 0.0))
            c.fight_at = now + AFTER_PULL + self._fight_delay(row)
            c.jump_look = now + AFTER_PULL + self.rng.uniform(0.5, 1.5)
            return f"Something pulls back! Reel it in: {reel}"
        return f"Something hangs on the hook. Reel it in: {reel}"

    def _fight_delay(self, row: dict) -> float:
        low, high = data()["fight"]["BaseFightDelayRange"]
        return max(1.0, self.rng.uniform(low, high) / max(1e-6, row["fights"]))                 # READ [69]

    # -- the end of a cast -------------------------------------------------------------------------------------------------
    def _end(self, line: str = "", lose_bait: bool = False, how: str = "") -> None:
        if lose_bait and self._bait_now():
            self.take(self.bait, 1)
        if self.cast is not None:
            self.over = self.cast, self.clock(), how
        self.cast, self.reeling, self.auto, self._pressing = None, False, False, False
        if line:
            self.say(line)

    def stop(self) -> str:
        """Lets go of everything. As the game's Cancel without RemoveBait: the bait stays."""
        if self.cast is None:
            self.auto = False
            return "Your line is not out."
        self._end()
        return "You bring the line in."

    def _landed(self, now: float) -> None:
        """Within 7.5 m: it is the player's [88][170]."""
        c, d = self.cast, data()
        hooked = c.hooked
        if hooked is None:
            return self._end()
        key, length = hooked["key"], hooked["length"]
        bait = self._bait_now()                          # asked now: the last one is gone from the backpack in a moment
        if hooked["fish"]:                               # READ [183]: the bait goes with a fish, not with seaweed [188]
            if bait:
                self.take(self.bait, 1)
        x, y = self.position()[:2]
        stats, kept = self.place.stats(x, y), []
        for item, count in hooked["all"].items():
            try:
                number = self.give(item, count)
            except Exception as ex:  # noqa: BLE001 - no room, no recorded layout: the player reads it
                if not self._spilled(item, count, ex):
                    continue
                number = None
            kept.append(item)
            if item == key and hooked["fish"]:
                self.caught.append((key, length))
                if number is not None:
                    self.lengths[number] = (key, length)
                    if self.on_size is not None:
                        try:
                            self.on_size(number, key, length)
                        except Exception:  # noqa: BLE001 - the fish is caught all the same
                            log.exception("[FISH] the length did not go to the game")
        self.sound("caught")
        self.lucky_until = now + d["after_catch"]["seconds"]             # READ [172]: more schools for five minutes
        row = d["fish"].get(key)
        if key in kept:
            events.tell("fish", item=key, count=hooked["count"], length=length, size=size_of(key, length) if row else None,
                        rarity=row["rarity"] if row else "", fish=bool(row), spot=c.spot is not None, bait=bait,
                        tool=c.pole, place=(round(x, 1), round(y, 1)),
                        zone=next((k[5:] for k in stats if k.startswith("Zone_")), ""), water=c.water, night=bool(self.night()))
        if row and key in kept:
            unit = f"{length:.1f}" if length < 10 else f"{length:.0f}"
            line = f"Caught: {shown_name(key, length)}, {unit} cm ({d['texts']['rarities'].get(row['rarity'], row['rarity'])})."
            if row["rarity_number"] >= 2:                # READ [179][180]
                line = f"{d['texts'].get('rare_catch', 'RARE CATCH!')} {line}"
        else:
            line = "Caught: " + ", ".join(f"{hooked['all'][k]:g} {_name(k)}" for k in kept) + "." if kept else ""
        log.info("[FISH] %s", line or "nothing was kept")
        self._end(line, how="caught")

    def _spilled(self, item: str, count: float, why) -> bool:
        """READ [182] DropUnaccepted: what the backpack does not take falls to the ground. -> it lies there"""
        try:
            if self.spill is not None:
                self.spill(item, count)
                self.say(f"{count:g} {_name(item)} did not go into your backpack: it lies on the ground.")
                return True
        except Exception as ex:  # noqa: BLE001 - no room for a sack either
            why = f"{why}; {ex}"
        log.warning("[FISH] %g %s is lost: %s", count, item, why)
        self.say(f"{count:g} {_name(item)} did not go into your backpack: {why}")
        return False

    # -- time ----------------------------------------------------------------------------------------------------------------
    def tick(self) -> None:
        """Every TICK seconds, by itself. Never raises: a fault here must not stop the world."""
        if self.ended:
            return
        self.later(TICK, self.tick)
        try:
            now = self.clock()
            dt, self._at = (0.0 if self._at is None else max(0.0, min(1.0, now - self._at))), now
            self._keys(dt)
            self._tell_keys()
            self._school(now)
            if self.cast is not None:
                self._advance(now, dt)
            elif self.auto:
                self._auto_idle()
        except Refused as ex:
            self.auto = False
            self.say(str(ex))
        except Exception:  # noqa: BLE001
            log.exception("[FISH] a step could not be reckoned")
        try:
            self.show(self.cast)
        except Exception:  # noqa: BLE001 - what is shown must not stop the rules
            log.exception("[FISH] the line could not be shown")

    def _keys(self, dt: float) -> None:
        """The mouse with the pole in the hand, as the game reads it [38][51][54][79]."""
        held = frozenset(self.buttons()) & {FIRE, AIM}
        pressed, self._held = held - self._held, held
        if self.presses is not None:                     # a short click may lie between two looks
            pressed, self.presses = frozenset(self.presses), set()
        if mode() != "hand" or self.pole() is None or self.auto:
            return
        c, now, click = self.cast, self.clock(), clicks()
        if c is None:
            seconds = data()["poles"][self.pole()]["power_time"] or 1.0
            self.power = min(1.0, self.power + dt / seconds) if AIM in held else max(0.0, self.power - 3.0 * dt / seconds)
            if FIRE in pressed and self.power > 0:
                self.say(self.start_cast(self.power))
            elif FIRE in pressed and click:
                pole = self.pole()
                self.say(self.start_cast(self._farthest_water(pole) / self.reach(pole)))
            elif FIRE in pressed:                        # READ [22]: without a wind-up nothing happens; OURS: he is told why
                self.say(f"Not wound up yet: {HOW}.")
            return
        if c.phase in ("waiting", "biting"):
            if AIM in pressed and FIRE not in held or click and FIRE in pressed and c.phase == "biting":
                self.say(self.pull())
                return
            if FIRE in pressed:
                self._down_at = now
            self.reeling = FIRE in held and (not click or now - self._down_at >= TAP)
        elif not click:
            self.reeling = FIRE in held
        elif c.phase == "pulling":
            if FIRE in pressed:                          # held: it reels as long as that; a click: until the next click
                self._pressing, self._was, self._down_at, self.reeling = True, self.reeling, now, True
            if self._pressing and FIRE not in held:
                self._pressing = False
                self.reeling = now - self._down_at < TAP and not self._was
                log.info("[FISH] the reel is %s", "on" if self.reeling else "off")

    def _tell_keys(self) -> None:
        """Once each time the pole comes into the hand, when no window is open: how one casts."""
        pole = self.pole() if mode() == "hand" else None
        if pole != self._told_pole and not self.busy():
            self._told_pole = pole
            if pole is not None and self.cast is None:
                self.say(f"Face the water, then {'left click to cast' if clicks() else HOW}. "
                         "Bait from your backpack goes on the hook by itself.")

    def _advance(self, now: float, dt: float) -> None:
        c, f = self.cast, data()["fight"]
        if self.down():                                  # READ [15][98]: the pole is out of the hand then, as below
            return self._end(lose_bait=c.phase != "flying")
        if self.position() is None or self.pole() != c.pole:      # READ [98]: another thing in the hand ends it, the bait goes
            return self._end("You put the pole away.", lose_bait=c.phase != "flying")
        if c.phase == "flying":
            if now >= c.until:
                self._land(now)
            return
        far = self._far(c.at)
        off = abs((self._bearing(c.at) - self.yaw() + 180.0) % 360.0 - 180.0) if far > 1.0 else 0.0
        if far > LINE_LONGEST or (off > LOOK_AWAY and mode() == "hand"):       # READ [57][125]
            self.sound("snap")
            return self._end(data()["texts"].get("line_snap", "Your fishing line snapped"), lose_bait=True, how="snapped")
        if self.auto:
            self._auto(c)
        if c.phase in ("waiting", "biting"):
            if self.reeling:                             # READ [92][93]: the bobber comes in; out of the water the bait is gone [127]
                self._move(c, -EMPTY_REEL * dt)
                if not self.place.wet(*c.at) or self._far(c.at) <= 50.0:
                    return self._end("You reeled the bobber out of the water.", lose_bait=True)
            if c.phase == "waiting" and now >= c.until:
                self._bite(now)
            elif c.phase == "biting" and now >= c.until:  # READ [119][205-207]: not pulled in time
                c.hooked, c.perfect = None, False
                self.say("It got away. The bobber sits still again.")
                self._wait(now)
            return
        if c.phase == "landed":
            if now >= c.until:
                self._landed(now)
            return
        # pulling
        if c.hooked is None:                             # READ [86][87]: an empty hook flies in
            self._move(c, -EMPTY_PULL * data()["poles"][c.pole]["reel"] * self._reel_mult() * dt)
            if self._far(c.at) <= f["RangeToCatch"] or not self.place.wet(*c.at):
                self._end(how="empty")
            return
        if now < c.pulled_at + AFTER_PULL:
            return
        self._fight(c, now, dt, off)

    def _reel_mult(self) -> float:
        return max(0.0, 1.0 + self.stats_now().get("Fishing_ReelInSpeedMulti", 0.0))

    def _move(self, c: Cast, by: float) -> None:
        """The bobber along the line: `by` units further from the player, or nearer when it is under 0."""
        x, y = self.position()[:2]
        far = math.dist((x, y), c.at)
        if far < 1e-6:
            return
        new = max(0.0, far + by)
        c.at = (x + (c.at[0] - x) * new / far, y + (c.at[1] - y) * new / far)

    def _fight(self, c: Cast, now: float, dt: float, off: float) -> None:
        f, pole, hooked, words = data()["fight"], data()["poles"][c.pole], c.hooked, data()["texts"]
        row = data()["fish"].get(hooked["key"])
        length = hooked["length"]
        angle_tension = curve("C_Fishing_PoleAngleTensionMulti", off)          # INFERRED: degrees
        angle = (angle_tension - 1.0) * 0.6666 + 1.0                           # READ [95]
        broken = now < c.broken_until
        jumping = now < c.jump_until
        if row is not None and not broken:
            if c.stamina <= 0.0:                         # READ [65-67]: exhausted for 5 s, 15 s more to land it [153]
                c.broken_until, c.breaks, c.fighting = now + EXHAUSTED_FOR, c.breaks + 1, False
                c.give_up += f["StaminaBreakTimeoutBonus"]
                broken = True
                self.say(f"{words.get('exhausted', 'EXHAUSTED')}! Reel it in.")
                self.sound("tired")
            elif c.fighting and now >= c.fight_until:
                c.fighting, c.fight_at = False, now + self._fight_delay(row)
                c.stamina = max(0.0, 1.0 + self.stats_now().get("Fish_StartingStaminaMulti", 0.0))     # READ [168]
            elif not c.fighting and not jumping and now >= c.fight_at:
                c.fighting, c.fight_until = True, now + self.rng.uniform(*f["FightDuration"])
                self.say("The fish fights! Reeling tires it; let go before the line snaps.")
                self.sound("fight")
        elif row is not None and broken and now + dt >= c.broken_until:
            # READ [167][168]: full again, the fight loop begins anew; [155]: the escape timer is made new (Chaser(0, 0, 10))
            c.stamina = max(0.0, 1.0 + self.stats_now().get("Fish_StartingStaminaMulti", 0.0)) or 1.0
            c.fight_at, c.outside = c.broken_until + self._fight_delay(row), 0.0
        if row is not None and not c.fighting and not broken and not jumping and now >= c.jump_look:   # READ [80][81][179]
            c.jump_look = now + self.rng.uniform(0.5, 1.5)
            if self.rng.random() <= JUMP_CHANCE:
                c.jump_until, jumping = now + JUMP_FOR, True
                # INFERRED from the tree of states: [65]-[81] hang on "not Jumping" [64], so the loop [68] ends with the
                # jump and begins anew after it: the wait until the next fight [69] is rolled again.
                c.fight_at = c.jump_until + self._fight_delay(row)
                self.say("The fish jumps!")
                self.sound("jump")
        # the fish's strength (READ [75][172-175]); a jump holds it still [165]
        if row is not None and c.fighting and not jumping:
            if self.reeling:
                c.stamina = max(0.0, c.stamina - f["StaminaLossWhenReeling"] * angle * dt)
            else:
                c.stamina = min(1.0, c.stamina + f["StaminaGainWhenNotReeling"] * dt)
        # the bobber (READ [39][50][53]); in a jump it flies, here it stays where it is
        if not jumping:
            if self.reeling and not c.fighting:
                speed = pole["reel"] * self._reel_mult() * f["BaseReelSpeed"]
                if broken:
                    speed *= f["BrokenReelSpeedMult"]
                else:
                    speed *= curve("C_Fish_LengthToReelResistance", length) * (row["pull"] if row else 1.0) * angle
                self._move(c, -speed * dt)
            else:
                speed = (f["BaseEscapeSpeedFight"] if c.fighting else f["BaseEscapeSpeed"]) * curve(
                    "C_Fish_LengthToEscapeSpeedMult", length) * (row["escape"] if row else 1.0)
                if c.fighting and self.reeling:
                    speed *= 0.2                         # READ [78]: braced
                if self.place.wet(*c.at) or self._far(c.at) < c.hooked_far:
                    self._move(c, speed * dt)
        # the line (READ [97-107]); only a fish strains it [86 of the player's part]
        if row is not None:
            if self.reeling and c.stamina > 0.0 and not broken:
                if not jumping:
                    rate = (f["BaseTensionGainRateFight"] if c.fighting else f["BaseTensionGainRate"]) * angle_tension * pole[
                        "tension"] * row["tension"] * max(0.0, 1.0 + self.stats_now().get("Fishing_TensionGainMulti", 0.0)) * curve(
                        "C_Fish_LengthToTensionMult", length)
                    c.tension = min(1.0, c.tension + rate * dt)
            else:
                c.tension = max(0.0, c.tension - f["TensionDecayRateNoReel"] * dt)
            if c.tension >= 1.0:
                c.at_one += dt
                if c.at_one >= SNAP_AFTER:               # READ [9][10][145]
                    self.sound("snap")
                    return self._end(words.get("line_snap", "Your fishing line snapped"), lose_bait=True, how="snapped")
            else:
                c.at_one = 0.0
            if c.tension >= (TIGHT if clicks() else 0.75) and "tight" not in c.told:
                c.told.add("tight")
                c.slack = clicks()
                self.say("The line is tight: let go of the reel for a moment.")
            elif c.tension < 0.5:
                c.told.discard("tight")
            if c.slack and not self.reeling and c.tension <= SLACK:
                c.slack = False
                self.say("Reel again: left click, and click again to stop.")
        far = self._far(c.at)
        if far <= f["RangeToCatch"]:                     # READ [88][89], then a second until it is in the hand
            c.phase, c.until = "landed", now + AFTER_CATCH + (f["FishShowDuration"] if row is not None else 0.0)
            return
        if not broken and far > c.hooked_far:            # READ [57][155-157]: ten seconds further out than where it bit
            c.outside += dt
        if c.outside >= 10.0 or now >= c.give_up:        # READ [58-61][158][159]
            self._end(words.get("escaped", "The fish escaped!"), lose_bait=True)

    # -- the server plays (OURS, for a run nobody sits at) -------------------------------------------------------------------
    def _auto_idle(self) -> None:
        spot = min(self.spots, key=lambda s: self._far(s["at"]), default=None)
        pole = self._need_pole()
        if spot is not None and self._far(spot["at"]) <= self.reach(pole):
            self.say(self.start_cast(1.0, onto=spot))
        else:
            self.say(self.start_cast(1.0))
        self.auto = True

    def _auto(self, c: Cast) -> None:
        if c.phase == "biting":
            self.say(self.pull())
        elif c.phase == "pulling":
            if c.tension >= AUTO_HIGH:
                self.reeling = False
            elif c.tension <= AUTO_LOW or not self.reeling and not c.fighting:
                self.reeling = True
        else:
            self.reeling = False

    # -- schools of fish (the numbers READ in DR_Water_Vignette_Spawn_Instigator.txt; WHERE is OURS) -------------------------
    def _school(self, now: float) -> None:
        s = data()["spot"]
        if self.spot_look is None:
            self.spot_look = now + self.rng.uniform(*s["again"])
            return
        if now < self.spot_look or self.position() is None:
            return
        self.spot_look = now + self.rng.uniform(*s["again"])
        self.spots = [spot for spot in self.spots if self._far(spot["at"]) <= s["near_water"]]
        pole = self.pole()
        if pole is None or len(self.spots) >= s["most"]:
            return
        mult = 1.0 + (data()["hand"]["spot_chance_mult"] if mode() != "hand" or pole else 0.0) + (
            data()["after_catch"]["stats"].get("Fishing_SpotSpawnChanceMult", 0.0) if now < self.lucky_until else 0.0)
        if self.rng.random() >= s["chance"] * mult:
            return
        at = self.find_water(s["out"][0], min(s["out"][1], max(s["out"][0] + 200.0, self.reach(pole))))
        if at is None or any(math.dist(at, other["at"]) < s["apart"] for other in self.spots):
            return
        self.add_spot(at)

    def find_water(self, nearest: float, farthest: float, tries: int = 24) -> tuple | None:
        """A wet place in front of the player, a little to either side."""
        x, y = self.position()[:2]
        for n in range(tries):
            far, way = self.rng.uniform(nearest, farthest), math.radians(self.yaw() + self.rng.uniform(-60.0, 60.0) * (n > 0))
            at = (x + far * math.cos(way), y + far * math.sin(way))
            if self.place.wet(*at):
                return at
        return None

    def add_spot(self, at, fish: int | None = None) -> dict:
        low, high = data()["spot"]["fish"]
        spot = {"at": (float(at[0]), float(at[1])), "left": fish or self.rng.randint(int(low), int(high))}
        self.spots.append(spot)
        self.say(f"A school of fish ripples the water {self._where(spot['at'])}.")
        return spot

    def _where(self, at) -> str:
        off = (self._bearing(at) - self.yaw() + 180.0) % 360.0 - 180.0
        side = "straight ahead" if abs(off) < 8 else f"{abs(off):.0f} degrees to the {'left' if off > 0 else 'right'}"
        return f"{self._far(at) / 100:.0f} m out, {side}"

    # -- bait and cutting up ---------------------------------------------------------------------------------------------------
    def set_bait(self, name: str) -> str:
        have, word = self.baits(), "_".join(name.lower().split())
        if word in ("", "none", "off", "no"):
            self.bait, self.no_bait = "", True
            return "You fish without bait: common and frequent fish only, and they take their time."
        key = next((k for k in data()["bait"] if k == word or k.removeprefix("fishing_bait_") == word
                    or word in (data()["bait"][k]["name"] or "").lower().replace(" ", "_")), None)
        if key is None:
            raise Refused("no such bait; there is " + ", ".join(k.removeprefix("fishing_bait_") for k in data()["bait"]))
        if have.get(key, 0) <= 0:
            raise Refused(f"you have no {_name(key)}")
        self.bait, self.no_bait = key, False
        stats = data()["bait"][key]["stats"]
        opens = ("every fish" if stats.get("FishingBait_EnableAllFishRarities") else "scarce and elusive fish too"
                 if stats.get("FishingBait_EnableRareAndSpecialFish") else "scarce fish too" if stats.get("FishingBait_EnableRareFish") else "")
        return f"{_name(key)} is on the hook ({have[key]:g} left)" + (f": {opens}, in a school of fish." if opens else ".")

    def gut(self, key: str, number: int | None, remove, tier: int = 1) -> dict:
        """Cuts one fish up now: `remove()` takes it out of the backpack. -> what it gave."""
        if key not in data()["fish"]:
            raise Refused(f"{_name(key)} is no fish")
        known = self.lengths.pop(number, None) if number is not None else None
        length = known[1] if known and known[0] == key else roll_length(key, 1.0, self.rng)       # a given fish has no size yet
        parts = cut_up(key, length, self.rng, tier)
        if not remove():
            raise Refused(f"there is no {_name(key)} in your backpack")
        kept = {}
        for item, count in parts.items():
            try:
                self.give(item, count)
                kept[item] = count
            except Exception as ex:  # noqa: BLE001
                if self._spilled(item, count, ex):
                    kept[item] = count
        events.tell("gut", item=key, length=length, parts=dict(kept))
        self.say(f"You cut up the {shown_name(key, length)}: " + (", ".join(f"{n:g} {_name(k)}" for k, n in kept.items()) or "nothing") + ".")
        return kept

    # -- words -------------------------------------------------------------------------------------------------------------------
    def bites_here(self) -> str:
        """Which fish the tables can give where the player stands, now."""
        from .loot import data as loot_data
        if self.position() is None:
            raise Refused("you are not in the world")
        stats, tables, d = self.catch_stats(), loot_data()["tables"], data()
        x, y = self.position()[:2]
        tier = self.place.tier(x, y)

        def fish_of(table: str, seen: tuple = ()) -> list:
            node = tables.get(table)
            if node is None or table in seen or not _fits(node, tier, stats):
                return []
            out = []
            for e in node.get("all", []) + node.get("one", []):
                if not _fits(e, tier, stats) or e["chance"] * _modified(e.get("chance_mods"), stats, tier) <= 0:
                    continue
                if e.get("item") in d["fish"]:
                    out.append(e["item"])
                elif "table" in e:
                    out += fish_of(e["table"], seen + (table,))
            return out
        open_water = sorted(set(fish_of(d["everywhere_table"])))
        school = sorted(set(fish_of(d["spot"]["table"])) - set(open_water))
        water = [name.removeprefix("Habitat_Water_").replace("Fresh_", "").lower() for name in stats if name.startswith("Habitat_Water_")]
        where = ", ".join(water) or "no water mark where you stand"
        zone = next((k[5:] for k in stats if k.startswith("Zone_")), "no zone")
        show = lambda keys: ", ".join(d["fish"][k]["name"] or k for k in keys) or "only a red herring"      # noqa: E731
        return (f"Here ({where}; {zone}; {'night' if self.night() else 'day'}{', rain' if self.rain or self.wet() else ''}; bait "
                f"{_name(self._bait_now()) if self._bait_now() else 'none'}): {show(open_water)}."
                + (f" In a school of fish also: {show(school)}." if school else ""))

    def status(self) -> str:
        c, pole = self.cast, self.pole()
        if pole is None:
            return "You have no fishing pole" + (" in your hand." if mode() == "hand" else ".")
        bait = f"{_name(self._bait_now())} ({self.baits().get(self.bait, 0):g})" if self._bait_now() else "no bait"
        head = f"{_name(pole)}, {bait}, casts {self.reach(pole) / 100:.0f} m"
        if c is None:
            schools = "; ".join(f"a school of fish {self._where(s['at'])} ({s['left']} left)" for s in self.spots)
            return f"{head}. Your line is in." + (f" {schools[0].upper()}{schools[1:]}." if schools else "")
        far = f"{self._far(c.at) / 100:.0f} m out"
        if c.phase == "pulling" and c.hooked is not None:
            words = data()["texts"]
            return (f"{head}. On the hook, {far}: {words.get('tension', 'Tension')} {c.tension * 100:.0f} %, "
                    f"{words.get('stamina', 'Fish Stamina')} {c.stamina * 100:.0f} %"
                    f"{', it fights' if c.fighting else ''}{', exhausted' if self.clock() < c.broken_until else ''}"
                    f"{', you reel' if self.reeling else ''}.")
        return f"{head}. The bobber is {far}: {c.phase}."

    def command(self, rest: str, yaw: float | None = None) -> str:
        """The chat's "/fish ...". Raises Refused (a ValueError) with what is wrong."""
        word, _, more = rest.strip().partition(" ")
        word, more = word.lower(), more.strip()
        if word in ("", "status"):
            return self.status()
        if word == "cast":
            if more.lower() == "spot":
                spot = min(self.spots, key=lambda s: self._far(s["at"]), default=None)
                if spot is None:
                    raise Refused("there is no school of fish near you")
                return self.start_cast(1.0, onto=spot)
            try:
                power = float(more or 100) / 100.0
            except ValueError:
                raise Refused("say it like /fish cast 80 (percent of the pole's strength)") from None
            return self.start_cast(max(0.0, min(1.0, power)), yaw)
        if word == "pull":
            return self.pull()
        if word == "reel":
            if self.cast is None:
                raise Refused("your line is not out")
            self.reeling = more.lower() not in ("off", "stop", "no")
            return "You reel." if self.reeling else "You let go of the reel."
        if word in ("stop", "cancel"):
            return self.stop()
        if word == "auto":
            want = more.lower() not in ("off", "stop", "no")
            if want:
                self._need_pole()
            self.auto = want
            return "The server fishes for you until something is caught or lost." if self.auto else "You fish yourself again."
        if word == "bait":
            return self.set_bait(more)
        if word == "here":
            return self.bites_here()
        if word == "rain":
            self.rain = more.lower() not in ("off", "stop", "no")
            if self.wet() and not self.rain:
                return "It really rains or snows here: /weather clear ends it."
            return "The fish take it for rain." if self.rain else "The fish take it for dry weather."
        if word == "spot":
            pole = self._need_pole()
            at = self.find_water(data()["spot"]["out"][0], max(data()["spot"]["out"][0] + 200.0, self.reach(pole)))
            if at is None:
                raise Refused("there is no water in front of you within the pole's cast")
            self.add_spot(at)
            return "For a test: a school of fish was put there."
        if word in ("gut", "cut"):
            return self.gut_from_bag(more)
        raise Refused("say /fish, /fish cast 80, /fish cast spot, /fish pull, /fish reel [off], /fish stop, /fish auto, "
                      "/fish bait basic, /fish gut [name], /fish here, /fish rain [off], /fish spot")

    gut_from_bag = None                                  # set by from_env: (name) -> str; needs the backpack


# --- what the game is shown of the line -----------------------------------------------------------------------------------
def _water_height(place: Place, x: float, y: float) -> float:
    """INFERRED: the sea stands at 0; rivers and lakes are not in the height map, there it is the ground."""
    ground = place.land.at(x, y) if place.land is not None else None
    return 0.0 if ground is None or place.wet(x, y) == "sea" else max(0.0, ground)


class _Shown:
    """After every look: the number on the weapon card (bait on the hook), and with their switches the bobber and the arms."""

    def __init__(self, server, fishing: Fishing, anim) -> None:
        from . import fishing_cast
        self.server, self.world, self.fishing, self.anim = server, server.world, fishing, anim
        self.number = self.at = self.thrown = None       # thrown: (the cast in the air, from where)
        self.failed = False
        self.arms = anim.fishing_arms = fishing_cast.Arms(anim, fishing)

    def __call__(self, cast: Cast | None) -> None:
        anim, f = self.anim, self.fishing
        for slot, key in anim.slots.items():
            if key in data()["poles"]:
                anim.rounds[slot] = 1 if f._bait_now() else 0
        self.arms.look(cast)
        anim.fishing_word = self._arms(cast) or self._after()
        if _on("ALTA_FISHING_BOBBER") and not self.failed:
            try:
                self._bobber(cast)
            except Exception as ex:  # noqa: BLE001 - no room in the message, no layout: one fishes without seeing it
                self.failed = True
                log.warning("[FISH] no bobber is shown: %s: %s", type(ex).__name__, ex)
                self._hide()

    @staticmethod
    def _arms(cast: Cast | None) -> tuple | None:
        from . import producer
        phase = cast.phase if cast is not None else None
        if phase == "pulling" and cast.hooked is None:   # READ [19][20], [59][61]: "FishingLineIn" only with something on the hook
            phase = "waiting"
        word = ARMS.get(phase) if _on("ALTA_FISHING_ARMS") else None
        for text, number in ARMS.values():               # an announced text is in every message: only the one in use
            if word is None or number != word[1]:
                producer.ANNOUNCED.pop(number, None)
        if word is None or producer.ANNOUNCED.setdefault(word[1], word[0]) != word[0]:
            return None
        return word

    def _after(self) -> tuple | None:
        """ALTA_FISHING_CAST=arms: the word for the moment in which the arms finish, READ [13], [76], [112]."""
        from . import fishing_cast, producer
        over = fishing_cast.ending(self.fishing) if "arms" in fishing_cast.words() and _on("ALTA_FISHING_ARMS") else None
        for _seconds, (text, number) in fishing_cast.AFTER.values():
            if number not in [mine for _text, mine in ARMS.values()] and (over is None or number != over[1][1]):
                producer.ANNOUNCED.pop(number, None)
        if over is None or producer.ANNOUNCED.setdefault(over[1][1], over[1][0]) != over[1][0]:
            return None
        return over[1]

    def _flown(self, cast: Cast) -> tuple:
        """Where the bobber is in the air now. READ [23][128]: it leaves from the head and falls as everything does. OURS: that it
        comes down where and when the cast ends, which is reckoned without the ground between."""
        from .combat import GRAVITY
        if self.thrown is None or self.thrown[0] is not cast:
            combat = getattr(self.server, "combat", None)
            x, y, z = self.fishing.position()
            self.thrown = cast, combat.eye() if combat is not None else (x, y, z + 60.0)
        a, b = self.thrown[1], (*cast.at, _water_height(self.fishing.place, *cast.at))
        whole = max(0.05, cast.until - cast.began)
        t = max(0.0, min(whole, self.world.clock - cast.began))
        part = t / whole
        return a[0] + (b[0] - a[0]) * part, a[1] + (b[1] - a[1]) * part, a[2] + (b[2] - a[2]) * part + 0.5 * GRAVITY * t * (whole - t)

    def _fly(self, cast: Cast, number: int) -> None:
        """A step of the world at a time, as throwing._fly."""
        if self.number != number or number not in self.world.things or self.fishing.cast is not cast or cast.phase != "flying":
            return
        self.at = self._flown(cast)
        self.world.move_thing(number, self.at)
        self.world.at(self.world.clock, lambda: self._fly(cast, number))

    def _bobber(self, cast: Cast | None) -> None:
        if cast is None or cast.phase == "landed":
            return self._hide()
        from . import fishing_cast, loot, producer
        flies = cast.phase == "flying"
        at = self._flown(cast) if flies else (*cast.at, _water_height(self.fishing.place, *cast.at))
        if self.number is None or self.number not in self.world.things:
            path, number = BOBBER
            lined = fishing_cast.lined_bobber(self.anim, at)
            if lined is not None:
                self.number, self.at = self.world.add_thing(lined).number, at
                return self._fly(cast, self.number) if flies else None
            thing = producer.ds_asset_id(path)
            if producer.ANNOUNCED.setdefault(number, thing) != thing:
                raise ValueError(f"the number {number} is taken")
            self.number, self.at = self.world.add_thing(loot._spawn(loot.BAG_CARRIER, loot.placed(number), at, 0.0)).number, at
            if flies:
                self._fly(cast, self.number)
        elif not flies and math.dist(at, self.at) > 10.0:
            self.world.move_thing(self.number, at)
            self.at = at

    def _hide(self) -> None:
        from . import producer
        if self.number is not None:
            number, self.number = self.number, None
            self.world.remove_thing(number)
        from . import fishing_cast
        for number in (BOBBER[1], fishing_cast.BOBBER_NUMBER):
            producer.ANNOUNCED.pop(number, None)


# --- the join -----------------------------------------------------------------------------------------------------------------
def pole_rows() -> dict:
    """The poles as rows for weapons.WEAPONS: slot 6, the pole's own mesh, graph, word and card (READ DCR_Tool_FishingPole_Base)."""
    from .weapons import Weapon
    hand, out = data()["hand"], {}
    for key, row in data()["poles"].items():
        out[key] = Weapon(hand["asset_path"] + row["asset"], tuple(row["guid_numbers"]), (6,), hand["word"],
                          hand["mesh_path"] + hand["mesh"], hand["graph_path"] + hand["graph"], hand["draw"], hand["stow"],
                          card=hand["card"].removeprefix("T_WeaponCard_"))
    return out


def install_poles() -> list:
    """Adds the rows; a pole the game's dictionary has no numbers for is left out. -> the keys that can be held."""
    from . import weapons
    held = []
    for key, row in pole_rows().items():
        weapons.WEAPONS.setdefault(key, row)
        why = weapons.why_not(key)
        if why:
            del weapons.WEAPONS[key]
            log.warning("[FISH] %s cannot be taken in the hand: %s", key, why)
        else:
            held.append(key)
    return held


def size_instances(bag, key: str, length: float) -> list:
    """ALTA_FISHING_SIZE: the item's scripts with DR_Fish (2582) as a third one, its member 1 "Length" set. NEVER SENT.
    The bits are the script's two conditions on the rarity (bit 3: above Common, bit 7: above Frequent)."""
    from . import script_state, sim
    out = bag._instances(key)
    netid = sim.name_to_netid("/Game/Alta/Gameplay/Systems/Fishing/DR_Fish.DR_Fish:RootScript_Compiled")
    shape = script_state.state_for(sim.ADIC_RECORDS[netid], bag.mode) if netid is not None else None
    if shape is None or shape.get("var_members") != 5:
        raise ValueError("no recorded shape for the fish script")
    rarity = data()["fish"][key]["rarity_number"]
    out.append({"id": len(out) + 1, "script": netid, "entry": 0, "interfaces": out[0]["interfaces"],
                "state": dict(shape, branch_value=(1 << 3 if rarity > 0 else 0) | (1 << 7 if rarity > 1 else 0),
                              var_values={1: float(length)})})
    return out


def shop_row() -> dict:
    """The fishing vendor's shelves in the shape of data/trade.json "shops" (shops.Shops reads such a row)."""
    return json.loads(json.dumps(data()["vendor"]["shop"]))


def from_env(server) -> Fishing | None:
    """The fishing of this join, hung on the server as `server.fishing`; None without ALTA_FISHING."""
    global _last
    if _last is not None:
        _last.ended, _last.cast = True, None
        try:
            _last.show(None)                             # a line that was out at the last join: its bobber goes
        except Exception as ex:  # noqa: BLE001 - that world is gone
            log.info("[FISH] nothing left to take in: %s", ex)
    _last = None
    how = mode()
    if not how:
        return None
    data()                                               # a missing file shows now
    world, anim = server.world, getattr(server, "body_anim", None)
    seed = switches.text("ALTA_FISHING_SEED").strip()
    held = install_poles() if how == "hand" else []
    items = getattr(server, "item_moves", None)
    can_hold = bool(held) and hasattr(anim, "slots") and getattr(anim, "items", False) and world.bag is not None
    if can_hold and items is not None:                   # made again, so that it knows the poles
        from . import weapons
        takes = weapons.equipper(anim, world.bag, server.body_entity_id)
        if takes is not None:
            # In front of it as before: clothing (gameplay.py), then what is thrown (throwing.py). Without them a right click on a
            # shirt said "cannot be put on" (MEASURED 24 December 2026). They are hooks of the list now (hooks.py) and stay:
            # only the weapons' part behind them is the new one.
            hooks.under(items, "on_equip", takes)

    def part(name: str):
        """survival, equipment, durability: they belong to gameplay.Gameplay (server.gameplay), made before this."""
        return getattr(getattr(server, "gameplay", None), name, None) or getattr(server, name, None)

    def bag_counts(keys) -> dict:
        out: dict = {}
        for _slot, (_entity, key, count) in sorted(world.bag.slots.items()) if world.bag is not None else ():
            if key in keys:
                out[key] = out.get(key, 0) + count
        return out

    def pole() -> str | None:
        if can_hold:
            key = anim.slots.get(anim.slot) if getattr(anim, "ready", False) else None
            return key if key in data()["poles"] else None
        have = bag_counts(data()["poles"])               # the rules only: the best pole in the backpack
        return max(have, key=lambda k: data()["poles"][k]["tier"], default=None)

    def changed() -> None:
        tell = getattr(getattr(server, "panels", None), "_changed", None)
        if tell is not None:
            tell()
        elif getattr(server, "panels", None) is not None:
            server.panels.version += 1

    def take(key: str, count: float, slot: int | None = None) -> bool:
        bag = world.bag
        if bag is None:
            return False
        for at, (entity, there, amount) in sorted(bag.slots.items()):
            if there == key and (at not in bag.locked or key in data()["bait"]) and amount >= count and slot in (None, at):
                if amount - count > 0:
                    bag.slots[at] = (entity, key, amount - count)
                else:
                    del bag.slots[at]
                    bag.locked.discard(at)
                changed()
                return True
        return False

    def give(key: str, count: float):
        giver = getattr(server, "giver", None)
        if giver is None:
            raise ValueError("nothing can be put into the backpack")
        before = {number for number, _key, _count in giver.waiting}
        giver.give(key, count)
        new = [number for number, there, _count in giver.waiting if there == key and number not in before]
        return new[-1] if new else None

    def say(text: str) -> None:
        lines = getattr(getattr(getattr(server, "panels", None), "chat", None), "lines", None)
        if lines is not None and text:
            import textwrap
            from .chat import LONGEST                    # a chat line holds 300 letters; the others cut theirs too
            lines.extend(textwrap.wrap(text, LONGEST) or [text[:LONGEST]])
        log.info("[FISH] chat: %s", text)

    def more_stats() -> dict:
        out: dict = {}
        worn = getattr(part("equipment"), "worn", None) or {}
        for _slot, (_entity, key) in worn.items():
            for name, value in data()["gear"].get(key, {}).get("stats", {}).items():
                out[name] = out.get(name, 0.0) + value
        survival = part("survival")
        if survival is not None and getattr(survival, "meal", "") and getattr(survival, "meal_left", 0) > 0:
            try:
                from .survival import food               # the Food of data/food.json: .stats is the meal's buff
                for name, value in food(survival.meal).stats.items():
                    if name.startswith(("Fishing_", "Fish_", "LuckyGathering_Fishing")):
                        out[name] = out.get(name, 0.0) + value
            except Exception:  # noqa: BLE001 - the meal's buff is a bonus
                pass
        return out

    def wear(key: str) -> bool:
        wearing = part("durability")
        if wearing is None:
            return True
        try:
            from .durability import Broken
            entity = next((anim.entity[n] for n, k in getattr(anim, "slots", {}).items() if k == key), None) if can_hold else None
            if entity is None:
                entity = next((e for _s, (e, k, _c) in sorted(world.bag.slots.items()) if k == key), None)
            if entity is not None:
                wearing.use(entity, key, "fish")
        except Broken:
            return False
        except Exception as ex:  # noqa: BLE001 - wear must never stop the cast
            log.warning("[FISH] wear of %s not counted: %s", key, ex)
        return True

    def night() -> bool:
        from .habitat import now, sky
        return sky(now(world)).night

    def busy() -> bool:
        return bool(getattr(getattr(server, "panels", None), "in_window", False))

    def down() -> bool:
        health = getattr(world, "health", None)
        return bool(getattr(health, "down", False)) or getattr(health, "current", 1) <= 0

    start = world.start or (world.player.position if world.player else None)
    fishing = Fishing(
        lambda: world.clock, Place.load(start),
        position=lambda: world.player.position if world.player is not None else None, pole=pole,
        baits=lambda: bag_counts(data()["bait"]), take=take, give=give, say=say,
        later=lambda seconds, do: world.at(world.clock + seconds, do),
        buttons=lambda: () if busy() or down() else getattr(anim, "_buttons", ()),
        yaw=lambda: getattr(getattr(server, "commands", None), "yaw", 0.0), stats=more_stats, wear=wear,
        rng=random.Random(seed or None), night=night)

    fishing.busy, fishing.down = busy, down
    if can_hold:
        fishing.presses = set()
        anim.on_press = lambda pressed: None if fishing.ended or fishing.presses is None else fishing.presses.update(pressed)

    def spill(key: str, count: float) -> None:
        loot = getattr(server, "loot", None)
        if loot is None:
            raise ValueError("nothing can lie on the ground (ALTA_LOOT)")
        loot.drop({key: count}, tuple(world.player.position))
    fishing.spill = spill
    if how == "hand":                                    # the rules alone (chat) stay as they were
        from . import sound

        def heard(name: str, at=None) -> None:
            sound.play(world, SOUNDS[name], None if at is None else (*at, _water_height(fishing.place, *at)))
        fishing.sound = heard
        if can_hold:
            fishing.show = _Shown(server, fishing, anim)

    def gut_from_bag(name: str = "", slot: int | None = None) -> str:
        bag = world.bag
        if bag is None:
            raise Refused("there is no backpack")
        if fishing._cutting:
            raise Refused("you are cutting one up already")
        word = "_".join(name.lower().split())
        fish = [(at, entity, key) for at, (entity, key, _c) in sorted(bag.slots.items())
                if key in data()["fish"] and at not in bag.locked and slot in (None, at)
                and (not word or word in key or word in (data()["fish"][key]["name"] or "").lower().replace(" ", "_"))]
        if not fish:
            raise Refused("there is no such fish in your backpack" if word else "there is no fish in your backpack")
        at, entity, key = fish[0]
        fishing._cutting = True

        def done() -> None:
            fishing._cutting = False
            x, y = world.player.position[:2] if world.player is not None else (0.0, 0.0)
            try:
                fishing.gut(key, entity, lambda: take(key, 1, at), fishing.place.tier(x, y))
            except Refused as ex:
                say(str(ex))
            except Exception:  # noqa: BLE001
                log.exception("[FISH] a fish could not be cut up")
        world.at(world.clock + float(data().get("cut_seconds") or 1.0), done)
        return f"You cut up the {_name(key)}..."
    fishing.gut_from_bag = gut_from_bag

    if items is not None:                                # a right click on a fish cuts it up, on bait puts it on the hook
        def use_or_fish(use, bag, slot: int):
            row = bag.slots.get(slot)
            if not fishing.ended and row is not None and row[1] in data()["fish"] and bag is world.bag:
                try:
                    say(gut_from_bag(slot=slot))
                except Refused as ex:                    # "you are cutting one up already", a locked slot
                    say(str(ex))
                return None
            if not fishing.ended and row is not None and row[1] in data()["bait"] and bag is world.bag:
                try:
                    say(fishing.set_bait(row[1]))
                except Refused as ex:
                    say(str(ex))
                return None
            return use(bag, slot)
        # 10: the only hook on a right click's `use` so far. It takes fish and bait out of the player's own backpack and
        # hands everything else on as it came. The Fishing of an older join (ended: it only handed on) gives way.
        hooks.on(items, "use").add(use_or_fish, order=10, name="fishing", kind="around", replace=True)

    if _on("ALTA_FISHING_SIZE") and world.bag is not None:
        def on_size(number: int, key: str, length: float) -> None:
            bag = world.bag
            size_instances(bag, key, length)             # raises now when it cannot be written
            bag.live[number] = lambda: size_instances(bag, key, length)
        fishing.on_size = on_size

    try:                                                 # the vendor's shelves as data; nobody sells from them until a keeper stands
        from . import trade
        trade.data()["shops"].setdefault("fishing_store", shop_row())
    except Exception as ex:  # noqa: BLE001
        log.info("[FISH] the fishing store's shelves were not added: %s", ex)

    fishing.tick()
    _last = fishing
    from . import fishing_more                           # ALTA_FISHING_MORE: the bottle, the chest, words on the HUD
    fishing_more.attach(server, fishing)
    log.info("[FISH] on (%s): %d fish, poles %s; water: %s", how, len(data()["fish"]),
             ", ".join(held) if held else "from the backpack",
             ", ".join(name for name, part in (("the sea by height", fishing.place.land), ("rivers and lakes by the habitat map", fishing.place.marks),
                                               ("zones", fishing.place.zones)) if part is not None) or "NOT KNOWN: every cast misses")
    return fishing
