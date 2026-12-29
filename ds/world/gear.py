"""What one thing is, beside its kind: how good it is, what it was made of, how worn it is. It goes with the thing
(swarm 13, worker 7, 25 December 2026). NOTHING OF THIS WAS SEEN IN THE GAME.

  ALTA_ITEM_QUALITY=1     a thing can be Uncommon, Rare or Epic. Words choose: craft (a recipe of that quality makes one),
                          loot (what a chest, a sack or a shelf rolls). 1 = both
  ALTA_PELT_BONUSES=1     (pelt_bonuses.py) a pelt or a special timber that went into a piece gives what the game's files say
  ALTA_DURABILITY=1       (durability.py) with any of the three this file also carries the wear with a thing that is put into a
                          box, laid down, sold or lost: before, it came back whole
  Off without all three: nothing is kept, nothing is sent. What the player sees of it is the list window (gear_page.py) and
  one line on the HUD at 20 % and at 0. No new form goes to the game.

READ (reader/out: DR_Component_Quality 17, DR_Component_Durability 82, DR_Lib_Repair, DR_Component_WeaponStats, all_DCR):
  - Common 0, Uncommon 1, Rare 2, Epic 3, Legendary 4. Only the 26 things whose recipe names QualitySet_All can have one
    (item_catalog "quality": "All"); 15 named things are always Legendary.
  - durability = Round(base x (1 + Durability_Increase) x (1 + curve)); the repair store = that x 2. A vendor pays for a worn thing
    0.3 + 0.7 x (durability + store) / (both maxima) of its price (script 82, state 23).
  - a repair costs recipe x share x (1 + curve), above Common also x the correction of the tier.
  - an upgrade takes its price, sets the quality and refills the durability and the repair store; the recipe must be known in that
    quality. NO recipe of this build names an upgrade price: the game's own Upgrade tab can raise nothing, and nothing does here.
  - a weapon's quality adds to its damage, a tool's to what it yields, clothing's to its Defense; mod slots = quality + 1, 3 at most.
WHERE THE NUMBERS ARE FROM: see CURVES.
NOT BUILT, though their curves are READ now (C_Quality_*): an axe and a pickaxe of quality hit harder (0.1, 0.25, 0.5 of their own strength), a fishing pole
and a skinning knife bring luck (0.1, 0.2, 0.35), a glider is faster (0.1, 0.25, 0.5) and falls slower (0.05, 0.125, 0.25). Also swing speed (hemlock, yellow pine), sprint, climbing, aiming time (the game's own side moves the player), material on
things that stack (tomahawks), the dire wolf pelt's recovery chance.

A record is {"q": quality, "m": [material, kind of piece], "w": [durability, repair store]}, each only when there is something to say.
It hangs on the thing's number; over a join it is kept by the PLACE (the numbers are dealt anew), and in a box, a sack, a coffin or
the shopkeeper's memory it lies beside the thing."""
from __future__ import annotations

import dataclasses
import logging

from .. import switches

log = logging.getLogger("ds.gear")

SWITCH, PART = "ALTA_ITEM_QUALITY", "gear"
WORDS = ("craft", "loot")
QUALITIES = ("Common", "Uncommon", "Rare", "Epic", "Legendary")
SUFFIX = {"_uncommon": 1, "_rare": 2, "_epic": 3}
BEST = 3                                                 # what can be made; Legendary things are made Legendary or not at all
# What Common, Uncommon, Rare, Epic add. A Legendary thing counts as its recipe's plain numbers (its curve point: UNKNOWN).
CURVES = {
    "durability weapon": (0.0, 0.2, 0.4, 0.6),           # READ (and WIKI)
    "durability tool": (0.0, 0.1, 0.25, 0.5),            # READ (and WIKI)
    # The next five: READ, the points of the game's own curves (curve.py C_Quality_, 25 December 2026, evening)
    "damage shot": (0.0, 0.3, 1.0, 2.0),                 # C_Quality_WeaponDamageScalar_Projectile: guns and bows
    "damage blow": (0.0, 0.2, 0.5, 1.0),                 # C_Quality_WeaponDamageScalar_MeleeThrown
    "yield": (0.0, 0.2, 0.5, 1.0),                       # C_Quality_AxeWoodYieldScalar, _PickaxeMiningYieldScalar: times the tool's own yield
    "repair": (0.0, 0.33, 1.0, 2.0),                     # C_Quality_DurabilityRepairCostScalar
    "saddle": (0.0, 6.0, 12.0, 18.0),                    # C_Quality_SaddleDamageReductionBonus: points of DamageReduction
    "price": (1.0, 1.4, 2.2, 3.25),                      # READ
}
TIER = {1: 4.0, 2: 3.0, 3: 1.5, 4: 1.0}                  # READ: C_Quality_CostScalar_TierCorrection, only above Common
ROOMY = 8.0                                              # a saved wear may be this much over the plain maximum until its record is read
# READ all_DCR: the clothing and saddle recipes with a line for one optional pelt (in every quality).
WITH_PELT = frozenset(("boots_t2", "boots_t3", "boots_t4", "coat_t3", "coat_t4", "hat_t2", "hat_t3", "hat_t4",
                       "horse_equipment_saddle_tier2", "horse_equipment_saddle_tier3", "horse_equipment_saddle_tier4"))
RATE, RELOAD = "Weapon_RateOfFireMulti", "Weapon_ReloadSpeedMulti"

_now: "Gear | None" = None


class Refused(ValueError):
    """It cannot be done; nothing was changed."""


def words() -> frozenset:
    said = switches.text(SWITCH).strip().lower()
    if said in ("", *switches.OFF_WORDS):
        return frozenset()
    if said in switches.ON_WORDS:
        return frozenset(WORDS)
    return frozenset(w for w in said.replace("+", ",").replace(" ", ",").split(",") if w in WORDS)


def now() -> "Gear | None":
    return _now if _now is not None and _now.here() else None


def _safe(default, do, *args):
    """What others ask: nothing without the switches, and a fault here never stops what the player does."""
    part = now()
    if part is None:
        return default
    try:
        return do(part, *args)
    except Exception:  # noqa: BLE001
        log.exception("[GEAR] a question failed")
        return default


# --- facts of a kind of thing ---------------------------------------------------------------------------------------------
def _row(key: str) -> dict:
    from . import item_catalog
    return item_catalog.rows().get(key) or {}


def can_vary(key: str) -> bool:
    return _row(key).get("quality") == "All"


def tier_of(key: str) -> int:
    try:
        return min(4, max(1, int(_row(key).get("tier") or 1)))
    except (TypeError, ValueError):
        return 1


def _tool(key: str) -> bool:
    return key.startswith(("axe_", "pickaxe_", "fishing_pole", "skinning_knife", "glider"))


def _curve(name: str, quality: int) -> float:
    row = CURVES[name]
    return row[quality] if 0 <= quality < len(row) else row[0]


def kinds_of(key: str) -> tuple:
    """The game's words for the kind of piece (RequiredItemTypes of a material)."""
    if key.startswith(("hat_", "coat_", "boots_")):
        return (key.split("_")[0].capitalize(),)
    if key.startswith("horse_equipment_saddle"):
        return ("Saddle",)
    if key.startswith("pickaxe"):
        return "Tool_Pickaxe", "Tool"
    if key.startswith("axe"):
        return "Tool_Axe", "Tool"
    if key.startswith(("fishing_pole", "skinning_knife")):
        return ("Tool",)
    for word, kind in (("pistol", "Pistol"), ("shotgun", "Shotgun"), ("rifle", "Rifle")):
        if word in key and not key.startswith("ammo"):
            return (kind,)
    return ("Bow",) if key.endswith("_bow") else ()


def _single(key: str) -> bool:
    from . import inventory
    return key in inventory.ITEMS and (inventory.ITEMS[key].get("max_stack") or _row(key).get("stack") or 1) <= 1


def quality_of_recipe(name: str, item: str) -> int:
    return next((q for end, q in SUFFIX.items() if name.endswith(end)), 0) if can_vary(item) else 0


def recipe_for(key: str, quality: int) -> str | None:
    """The recipe that makes this thing in this quality."""
    from . import crafting
    all_ = crafting.recipes()
    if quality:
        end = next(e for e, q in SUFFIX.items() if q == quality)
        return next((name for name, r in all_.items() if r["item"] == key and name.endswith(end)), None)
    better = recipe_for(key, 1)
    plain = better.removesuffix("_uncommon") if better else None
    return plain if plain in all_ else next((n for n, r in all_.items() if r["item"] == key and not n.endswith(tuple(SUFFIX))), None)


# --- the keeper -----------------------------------------------------------------------------------------------------------
class Gear:
    """The records of the things of the player of one join."""

    def __init__(self, server, game) -> None:
        self.server, self.world, self.game = server, server.world, game
        self.words, self.wear, self.pelts = words(), game.durability, game.pelts
        self.rec: dict[int, dict] = {}                   # thing -> {"q", "m"}; the wear itself is durability.py's
        self.waiting: list = []                          # rows whose place cannot be asked in this join: written again
        self._reload, self._made = (-1.0, 0.0), {}

    def here(self) -> bool:
        return getattr(self.server, PART, None) is self

    # -- what the player has --
    def held(self) -> list[tuple]:
        """[(where, slot, thing, key, count)] of all he has: the same list the lawless marks go by."""
        from .lawless_marks import Marks
        return Marks.held(self)

    def quality(self, entity: int) -> int:
        """0 to 3; also while the switch is off nobody hears of it."""
        return int(self.rec.get(entity, {}).get("q", 0)) if self.words else 0

    def shown(self, entity: int, key: str) -> str:
        """The word for the quality, "" for a thing that has none."""
        if not self.words:
            return ""
        if _row(key).get("quality") == "LegendaryOnly":
            return QUALITIES[4]
        return QUALITIES[self.quality(entity)] if can_vary(key) else ""

    # -- records --
    def record(self, entity: int, key: str) -> dict:
        """All there is to say of a thing, {} for a plain whole one."""
        out = {k: v for k, v in self.rec.get(entity, {}).items() if v}
        row = self.wear.state.get(entity) if self.wear is not None else None
        if row is not None and row["key"] == key and (
                row["now"] < self.wear.most_of(entity, key) or row["life"] < self.wear.life_of(entity, key)):
            out["w"] = [row["now"], row["life"]]
        return out

    def put(self, entity: int, key: str, rec: dict) -> None:
        """This thing is now what the record says."""
        rec, own = rec if isinstance(rec, dict) else {}, {}
        q, m = rec.get("q"), rec.get("m")
        if isinstance(q, (int, float)) and 0 < int(q) <= BEST and can_vary(key):
            own["q"] = int(q)
        if isinstance(m, (list, tuple)) and len(m) == 2:
            own["m"] = [str(m[0]), str(m[1])]
        self.rec.pop(entity, None)
        if own:
            self.rec[entity] = own
        if self.pelts is not None:
            self.pelts.forget(entity)
            if "m" in own:
                self.pelts.note(entity, *own["m"])
        w = rec.get("w")
        if self.wear is not None:
            if isinstance(w, (list, tuple)) and len(w) == 2:
                self.wear._put(entity, key, float(w[0]), float(w[1]))
                self.wear.trim(entity)
            elif own or entity in self.wear.state:
                self.wear.forget(entity)                 # whole: made again at the next look, with this record's maximum
                self.wear.track(entity, key)

    # -- saving: the character's --
    def dump(self) -> dict:
        rows = []
        for where, slot, entity, key, _count in self.held():
            rec = self.record(entity, key)
            if where != "coming":                        # durability.py saves the wear of everything that has its place
                rec.pop("w", None)
            if rec:
                rows.append([where, slot, key, rec])
        return {"at": rows + [list(row) for row in self.waiting]}

    def load(self, saved) -> None:
        self.rec, self.waiting = {}, []
        rows = saved.get("at") if isinstance(saved, dict) else None
        held, late, done = self.held(), [], set()
        for row in rows or ():
            try:
                where, slot, key, rec = str(row[0]), row[1], str(row[2]), dict(row[3])
            except (TypeError, ValueError, IndexError):
                continue
            entity = next((h[2] for h in held if h[0] == where and str(h[1]) == str(slot) and h[3] == key and h[2] not in done), None)
            if entity is None:
                late.append([where, slot, key, rec])
            else:
                done.add(entity)
                self._back(entity, key, rec)
        for where, slot, key, rec in late:
            if where != "coming" and (self.game.equipment is None and (where == "worn" or where.startswith("pouch:"))
                                      or where == "hand" and not hasattr(getattr(self.server, "body_anim", None), "slots")):
                self.waiting.append([where, slot, key, rec])      # clothing or weapons are switched off this time
                continue
            entity = next((h[2] for h in held if h[3] == key and h[2] not in done), None)
            if entity is None:
                log.warning("[GEAR] what was special about a %s (%s %s) finds no such thing any more", key, where, slot)
                continue
            done.add(entity)                             # it was still on its way into the backpack, or lies in another slot
            self._back(entity, key, rec)
        if self.wear is not None:
            for entity in list(self.wear.state):
                self.wear.trim(entity)

    def _back(self, entity: int, key: str, rec: dict) -> None:
        """A record out of the file; the wear that durability.py has read already stays."""
        wear = self.wear.state.get(entity) if self.wear is not None else None
        self.put(entity, key, rec if "w" in rec or wear is None else {**rec, "w": [wear["now"], wear["life"]]})

    # -- durability.py asks --
    def scale(self, entity: int, key: str) -> tuple[float, float]:
        """(maximum, repair store) as factors on the plain ones. READ script 82 [26], [27]: the store is twice the maximum; the stat
        Repairability_Increase is looked at there and goes into nothing."""
        stats = self.pelts.item_stats(entity) if self.pelts is not None else {}
        q = self.quality(entity)
        curve = _curve("durability tool" if _tool(key) else "durability weapon", q) if q and not _clothes(key) else 0.0
        most = (1.0 + stats.get("Durability_Increase", 0.0)) * (1.0 + curve)
        return most, most

    def cost_scale(self, entity: int, key: str) -> float:
        q = self.quality(entity)
        return (1.0 + _curve("repair", q)) * TIER[tier_of(key)] if q else 1.0

    def low(self, entity: int, key: str) -> None:
        from . import red_message
        from .trade import name_of
        row = self.wear.state.get(entity) or {"now": 0.0}
        red_message.say(f"{name_of(key)} is broken: repair it" if row["now"] <= 0 else f"{name_of(key)} is almost worn out")

    # -- what is worn --
    def pieces(self) -> list:
        worn = self.game.equipment
        return [] if worn is None else [(entity, slot, worn._whole(entity)) for slot, (entity, _k) in worn.worn.items()]

    def worn_stats(self) -> dict:
        return self.pelts.wearer_stats(self.pieces()) if self.pelts is not None else {}

    # -- the weapon in the hand --
    def in_hand(self) -> tuple:
        """(thing, item key) of what is in the hand or on its way there; (None, "")."""
        from . import weapons
        anim = getattr(self.server, "body_anim", None)
        slot = (getattr(anim, "wanted", 0) or getattr(anim, "slot", 0)) if anim is not None else 0
        key = (getattr(anim, "slots", None) or {}).get(slot)
        return ((getattr(anim, "entity", None) or {}).get(slot), weapons.item_of(key)) if key else (None, "")

    def _item(self, entity) -> dict:
        return self.pelts.item_stats(entity) if self.pelts is not None and entity is not None else {}

    def _reloads(self) -> float:
        """Weapon_ReloadSpeedMulti of the worn pieces and, in the saddle, of the lining. Asked twice a second at most."""
        clock = self.world.clock
        if not 0.0 <= clock - self._reload[0] < 0.5:
            more, stable = self.worn_stats().get(RELOAD, 0.0), self.game.stable
            if stable is not None and stable.ridden:
                more += stable.gear_stat("HorseTrait_ReloadSpeedWhileMountedMulti")
            self._reload = (clock, more)
        return self._reload[1]

    def weapon(self, anim, slot, base):
        if self.pelts is None or not base.rounds:
            return base
        stats = self._item(anim.entity.get(slot))
        key = (base, round(stats.get(RATE, 0.0), 4), round(stats.get(RELOAD, 0.0) + self._reloads(), 4))
        if not key[1] and not key[2]:
            return base
        if key not in self._made:
            if len(self._made) > 256:
                self._made.clear()
            fast = max(0.1, 1.0 + key[2])
            self._made[key] = dataclasses.replace(base, rate=base.rate * max(0.1, 1.0 + key[1]), reload=tuple(t / fast for t in base.reload))
        return self._made[key]

    def shot(self, key: str, base):
        entity, held = self.in_hand()
        from . import weapons
        more = _curve("damage shot", self.quality(entity)) if held == weapons.item_of(key) else 0.0
        return dataclasses.replace(base, damage=base.damage * (1.0 + more)) if more else base

    def thrown(self, base):
        stats = self.worn_stats()
        hurt, fast = stats.get("DamageIncrease_Throwing", 0.0), stats.get("ProjectileSpeed_Throwing", 0.0)
        return dataclasses.replace(base, damage=base.damage * (1.0 + hurt), speed=base.speed * (1.0 + fast)) if hurt or fast else base

    def yields(self, stats: dict, tool: str) -> dict:
        """What the tool's quality adds to a tree or a rock. READ (DR_Component_AttackType_Tool_Axe [106], _Pick): Round(100 x curve x the
        tool's own yield) / 100."""
        from . import weapons
        entity, key = self.in_hand()
        more = _curve("yield", self.quality(entity)) if key == weapons.item_of(tool) else 0.0
        if not more:
            return stats
        own = getattr(weapons.TOOLS.get(key), "stats", None) or {}
        names = ("MiningYield",) if key.startswith("pickaxe") else ("Lumberjacking_WoodYield", "Lumberjacking_LogYield")
        return {**stats, **{n: stats.get(n, 0.0) + round(100 * more * own[n]) / 100 for n in names if own.get(n)}}

    def join_fight(self, combat) -> None:
        """A blow with a good tool, with an axe of eucalyptus, with a coyote hat. Hung up once: it asks for the keeper of the
        newest join, so a kept world's fight goes on with the next one."""
        from . import hooks
        state = combat.__dict__.setdefault("_gear_blow", {"how": "", "at": -1.0})

        def begins(how, *_more, **_named):
            state["how"] = how
        # The weapons were given the bare combat.blow (survival.py says so too), so the swing is heard where it begins. 4: before
        # fight_more.py (5), digging (10) and throwing (20), which may keep the blow for themselves; it only notes the word.
        anim = getattr(self.server, "body_anim", None)
        if anim is not None and hasattr(anim, "on_blow"):
            hooks.on(anim, "on_blow").add(begins, order=4, name="gear", kind="before", replace=True)
        blows, reach, hits = hooks.on(combat, "blow"), hooks.on(combat, "in_reach"), hooks.on(combat, "strike")
        if hits.has("gear"):
            return

        def looks(*_more, **_named):                     # combat.blow looks who is in front, and strikes in the same moment
            state["at"] = combat.world.clock

        def strike(go, number, damage, *more, **named):
            part, clock = now(), combat.world.clock
            if part is None or state["at"] != clock or "jerks" not in named or more or not 0 < damage < 1e5:
                return go(number, damage, *more, **named)
            own = getattr(part.game.stable, "number", None)
            factor, boost = (1.0, 1.0) if number == own else _safe((1.0, 1.0), Gear.blow, state["how"])
            landed = go(number, damage * factor * boost, *more, **named)
            if landed and boost != 1.0:
                part.pelts.next_hit(part.pieces(), clock)        # READ: a hit that took health begins the 10 seconds
            return landed
        blows.add(begins, order=30, name="gear", kind="before")          # behind the meal (10)
        reach.add(looks, order=30, name="gear", kind="before")
        # 25: inside the worn stats (20), outside the own animal (30): the game multiplies them all, so the order gives the same.
        hits.add(strike, order=25, name="gear", kind="around")

    def blow(self, how: str) -> tuple[float, float]:
        """(factor of the tool, factor of the hat) of a blow now."""
        from . import weapons
        entity, held = self.in_hand()
        factor = 1.0
        if held and held == weapons.item_of(how):
            factor = (1.0 + _curve("damage blow", self.quality(entity))) * (1.0 + self._item(entity).get("MeleeDamageMulti", 0.0))
        boost = self.pelts.next_hit(self.pieces(), self.world.clock, took_health=False) if self.pelts is not None else 1.0
        return factor, boost

    # -- making --
    def optional(self, item: str) -> list[str]:
        """The pelts that can go into this piece."""
        return [m for m in self.pelts.options(kinds_of(item)[0]) if m.endswith(("_pelt", "_pelt_hq"))] \
            if self.pelts is not None and item in WITH_PELT else []

    def material_in(self, item: str, used: dict) -> list | None:
        if self.pelts is None or not _single(item):
            return None
        return next(([m, kind] for m in used for kind in kinds_of(item) if self.pelts.bonus(m, kind) is not None), None)


def _clothes(key: str) -> bool:
    return bool(_row(key).get("kind") == "clothing" or key.startswith("horse_equipment"))


# --- what the rest of the server calls: each gives back what it got without the switches ------------------------------------
def weapon(anim, slot, base):
    """HOOK weapon_mods.weapon."""
    return base if _now is None or base is None or not slot else _safe(base, Gear.weapon, anim, slot, base)


def shot(combat, key: str, base):
    """HOOK weapon_mods.shot, before the mods: they know their own shot again by its identity."""
    return base if _now is None or base is None else _safe(base, Gear.shot, key, base)


def thrown(base):
    """HOOK throwing.py: the shot of a thrown thing."""
    return _safe(base, Gear.thrown, base)


def yields(stats: dict, tool: str) -> dict:
    """HOOK gathering.deliver_step."""
    return _safe(stats, Gear.yields, stats, tool)


def quality_of(entity) -> int | None:
    """HOOK weapon_mods: the gun's own quality for its mod slots. None: the server keeps none (then the old setting counts)."""
    return _safe(None, lambda part: part.quality(entity) if part.words else None)


def worth(entity, key: str) -> float:
    """HOOK shops.sell: the factor on what somebody pays (READ): for its quality, and for how worn it is."""
    def do(part):
        q, worn = part.quality(entity), 1.0
        row = part.wear.state.get(entity) if part.wear is not None else None
        if row is not None:
            most, life = part.wear.most_of(entity, key), part.wear.life_of(entity, key)
            worn = 0.3 + 0.7 * (row["now"] + row["life"]) / (most + life) if most + life > 0 else 1.0
        return (_curve("price", q) * TIER[tier_of(key)] if q else 1.0) * worn
    return _safe(1.0, do)


def broken(key: str) -> None:
    """HOOK gameplay._wear, combat._wear: a broken thing was used."""
    def do(_part):
        from . import red_message
        from .trade import name_of
        if not red_message.on():                         # with ALTA_RED_MESSAGES the chat's line is told there already
            red_message.say(f"{name_of(key)} is broken: repair it")
    _safe(None, do)


# making
def with_pelt(recipe: dict, picked) -> dict:
    """HOOK crafting.start: the recipe with one more line for a pelt the click names (READ: optional, one)."""
    def do(part):
        fit = part.optional(recipe["item"])
        named = [k for keys, _ in recipe["costs"] for k in ([keys] if isinstance(keys, str) else keys)]
        pelt = next((k for k in picked if k in fit and k not in named), None)
        return recipe if pelt is None else dict(recipe, costs=[*recipe["costs"], [pelt, 1.0]])
    return _safe(recipe, do) if picked else recipe


def before(trade):
    """HOOK crafting._made, before the piece is handed over: what is there already."""
    from . import overflow
    over = overflow.now()
    return _safe(None, lambda part: ({row[0] for row in trade.giver.waiting},
                                     {n: dict(box.holds or {}) for n, box in (getattr(trade.loot, "boxes", None) or {}).items()},
                                     [] if over is None else list(over.waits)))


def _down(trade, there, item: str):
    """Where a thing of this kind went that found no room since `there`: [put(record)]. ALTA_CARRY=feet lays it into the sack that
    lies there already, or lets it wait when no sack can be made: so not only a NEW sack is looked at."""
    from . import overflow
    out = [lambda rec, box=box: _beside(box, item, rec) for number, box in (getattr(trade.loot, "boxes", None) or {}).items()
           if (box.holds or {}).get(item, 0) > there[1].get(number, {}).get(item, 0)]

    def waits(rec, row):
        row[2] = {**(row[2] or {}), PART: [*(row[2] or {}).get(PART, ()), rec]}
    over = overflow.now()
    return out + [lambda rec, row=row: waits(rec, row) for row in (over.waits if over is not None else ())
                  if row[0] == item and not any(row is old for old in there[2])]


def made(trade, there, name: str, item: str, used: dict) -> None:
    """HOOK crafting._made, after it: the new piece is as good as its recipe and remembers what went into it."""
    def do(part):
        if there is None or not _single(item):
            return
        rec, q, m = {}, quality_of_recipe(name, item) if "craft" in part.words else 0, part.material_in(item, used)
        if q:
            rec["q"] = q
        if m:
            rec["m"] = m
        if not rec:
            return
        for entity, key, _n in trade.giver.waiting:
            if key == item and entity not in there[0]:
                part.put(entity, key, rec)
        for lay in _down(trade, there, item):            # no room: it lies in a sack
            lay(rec)
    _safe(None, do)


# a thing that leaves the player and comes back
def _beside(box, key: str, rec: dict) -> None:
    box.extras.setdefault(key, {}).setdefault(PART, []).append(rec)


def record(entity, key: str) -> dict:
    return _safe({}, lambda part: part.record(entity, key))


def put_back(entity, key: str, rec: dict) -> None:
    """HOOK box_wear.give, shop_sale._give_state: this very thing is again what the record says."""
    if rec:
        _safe(None, Gear.put, entity, key, dict(rec))


def in_sack(loot_, number, key: str, rec: dict) -> None:
    """HOOK item_moves.drop: what was laid down keeps its record in the sack."""
    box = (getattr(loot_, "boxes", None) or {}).get(number)
    if rec and box is not None:
        _beside(box, key, rec)


def next_is(box, key: str, entities: list) -> None:
    """HOOK loot_drag._give: this thing goes out of the box as the entity of its tile, which was the player's own before: its record is the
    next that `came` gives. FOUND 28 December: of a plain and an Epic axe in one chest the one that was clicked first came out Epic."""
    kept = ((getattr(box, "extras", None) or {}).get(key) or {}).get(PART)
    if len(entities) == 1 and isinstance(kept, list) and (mine := record(entities[0], key)) in kept:
        kept.insert(0, kept.pop(kept.index(mine)))


def with_extras(entity, key: str, extras: dict) -> dict:
    """HOOK lawless_marks._parts: what goes into the box of a death."""
    rec = record(entity, key)
    return {**extras, PART: [rec]} if rec else extras


def came(entities, key: str, extras: dict) -> None:
    """HOOK loot.apply_extras: things out of a chest, a sack, a coffin, off a shelf."""
    def do(part):
        kept = extras.get(PART)
        word = str(extras.get("quality") or "")
        for entity in entities:
            if isinstance(kept, list) and kept:
                part.put(entity, key, kept.pop(0))
            elif "loot" in part.words and word in QUALITIES and can_vary(key):
                q = min(BEST, QUALITIES.index(word))
                if q:
                    row = part.wear.state.get(entity) if part.wear is not None else None
                    share = None if row is None else (row["now"] / part.wear.most(key), row["life"] / part.wear.life_of(entity, key))
                    part.put(entity, key, {"q": q})
                    if share is not None:                # as worn as the chest said, of its larger maximum
                        row = part.wear.state[entity]
                        row["now"], row["life"] = max(1.0, round(row["now"] * share[0])), float(round(row["life"] * share[1]))
        if isinstance(kept, list) and not kept:
            extras.pop(PART, None)
    if extras and (PART in extras or "quality" in extras):
        _safe(None, do)


def taken(bag, take: dict) -> list:
    """[[key, record]] of the special ones among the slots that are about to go whole. Ask BEFORE trade.take_out."""
    def do(part):
        rows = []
        for slot, n in take.items():
            entity, key, there = bag.slots[slot]
            rec = part.record(entity, key) if n >= there else {}
            if rec:
                rows.append([key, rec])
        return rows
    return _safe([], do)


def give_back(giver, first: int, kept: list) -> None:
    """The things that came into the backpack since `first` get the records of their kind out of `kept` (which loses them)."""
    def do(part):
        for entity, key, _n in list(giver.waiting)[first:]:
            row = next((r for r in kept if r[0] == key), None)
            if row is not None:
                kept.remove(row)
                part.put(entity, key, row[1])
    if kept:
        _safe(None, do)


def returned(trade, there, kept: list) -> None:
    """The same after trade.hand_over (`there`: before(trade)): what found no room has its record in the new sack."""
    if there is None or not kept:
        return
    new = [w for w in trade.giver.waiting if w[0] not in there[0]]
    give_back(type("New", (), {"waiting": new}), 0, kept)
    for item in {r[0] for r in kept}:
        for lay in _down(trade, there, item)[:1]:
            for row in [r for r in kept if r[0] == item]:
                kept.remove(row)
                lay(row[1])


def rows_of(saved) -> list:
    """The records beside a saved box or shop; what cannot be one is left out."""
    return [[str(r[0]), dict(r[1])] for r in saved if isinstance(r, (list, tuple)) and len(r) == 2 and isinstance(r[1], dict)] \
        if isinstance(saved, list) else []


# a horse's gear
def off_the_bag(bag, key: str) -> dict:
    """HOOK horses.wear, before gameplay.take_item(key, 1): the record of the one it will take."""
    row = next((r for s, r in sorted(bag.slots.items()) if r[1] == key and s not in bag.locked), None) if bag is not None else None
    return record(row[0], key) if row is not None else {}


def on_horse(row: dict, rec: dict) -> None:
    """HOOK horses.wear: the piece keeps on the horse what it is; "now" is its wear, as without this."""
    if rec:
        row[PART] = rec
        if rec.get("w") and row.get("now") is not None:
            row["now"] = float(rec["w"][0])


def off_horse(giver, first: int, row: dict, plain) -> None:
    """HOOK horses.strip and wear: the piece is a thing of the backpack again, as worn as it is."""
    def do(part):
        rec = dict(row.get(PART) or {})
        if row.get("now") is not None and plain:
            life = (rec.get("w") or [0, float(plain) * 2.0])[1]
            rec["w"] = [float(row["now"]), life]
        for entity, key, _n in list(giver.waiting)[first:]:
            if key == row["key"]:
                part.put(entity, key, rec)
                return
    _safe(None, do)


def keeps_wear() -> bool:
    """HOOK horses._cannot_strip: a worn piece may come off, for it stays worn."""
    return _safe(False, lambda part: part.wear is not None)


def saddle_stats(row: dict) -> dict:
    """HOOK horses.gear_stats: what the lining and the quality of a piece on the horse add."""
    def do(part):
        rec, out = row.get(PART) or {}, {}
        if part.pelts is not None and rec.get("m"):
            out.update((part.pelts.bonus(*rec["m"]) or {}).get("wearer_stats") or {})
        if part.words and rec.get("q") and row["key"].startswith("horse_equipment_saddle"):
            out["DamageReduction"] = out.get("DamageReduction", 0.0) + _curve("saddle", int(rec["q"]))
        return out
    return _safe({}, do) if row.get(PART) else {}


# --- the join --------------------------------------------------------------------------------------------------------------
def roomy() -> float:
    """HOOK gameplay.from_env: how far over the plain maximum a saved wear may be until the records are read."""
    return ROOMY if words() or switches.on("ALTA_PELT_BONUSES") else 1.0


def joined(server) -> Gear | None:
    """Once for each join, right after gameplay.from_env (the backpack, the hands and the clothing are there)."""
    global _now
    _now = server.gear = None
    game = getattr(server, "gameplay", None)
    if game is None or not (words() or game.pelts is not None or game.durability is not None):
        if words():
            log.warning("[GEAR] %s needs one of ALTA_EQUIPMENT, ALTA_DURABILITY, ALTA_SURVIVAL: left out", SWITCH)
        return None
    made_ = server.gear = Gear(server, game)
    wear, worn = game.durability, game.equipment
    if wear is not None:
        wear.scale, wear.cost_scale, wear.on_low, wear.on_broken = made_.scale, made_.cost_scale, made_.low, made_.low
    if worn is not None:
        if made_.words:
            worn.quality = made_.quality
        if made_.pelts is not None:
            worn.more = made_.worn_stats
    _now = made_
    from . import progress_save
    kept = progress_save.keep(progress_save.character_register(server), PART, made_.dump, made_.load)
    from . import hooks, loot
    hooks.on(loot, "apply_extras").add(lambda _world, entities, key, extras: came(entities, key, extras),
                                       order=10, name="gear", kind="after", replace=True)
    combat = getattr(server, "combat", None)
    if combat is not None and (made_.words or made_.pelts is not None):
        made_.join_fight(combat)
    log.info("[GEAR] things keep %s%s", ", ".join(w for w, on in (("their quality", made_.words), ("their material", made_.pelts),
                                                                  ("their wear", wear)) if on),
             "" if kept else "; not saved (no saved game)")
    return made_
