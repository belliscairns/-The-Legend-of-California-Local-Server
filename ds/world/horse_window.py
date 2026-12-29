"""The game's own window for a horse or mule that is for sale, opened with F at the animal. OFF BY DEFAULT.

  ALTA_HORSE_WINDOW=1      F at an animal for sale opens the window: its name, its picture, the stars, the traits, the price, and BUY.
                           Each horse for sale has its own coat, stars, traits and price; the bought one is that very animal.

READ (emulator_out/swarm4/game-side/reader/out/DR_Horse_Neutral.txt and DR_HorseOwner.txt):
- The animal for sale carries DR_Horse_Neutral (1095). While somebody has pressed F its part RootScript_Proxy0 (6157) runs on the
  player: the panel STUI_EHorseShopping (2666) in the standard frame, and in it what the player's DR_HorseOwner gives back for
  GetHorseShoppingWidget (its part 6270): WBP_HorseShopping, four rows of stars (4099) with five stars each (1874), one line for
  each trait (5376), the reasons why it cannot be bought (then BUY is grey), and the click BuyClicked.
- The picture and the price are parts that only the game itself runs. The picture asks the ANIMAL for it: its script 118 has to have
  its interface ITF_IHorse and the procedure CreateRenderTarget running (bits 50, 58 and 177). The name comes from the same place:
  "Mule", or the name of the coat (variable MaterialOverride).
- A mule costs 50 and has one star everywhere and no traits; a horse 100 times (1 + the costs of its stars) (horses.py).

What this file does instead (OURS), as shop_window.py does it: all of it is on the PLAYER'S BODY, in Simulated mode, each part started
by another of the same body; the server sees the F and the click itself. The parts are sent only while the window is open.
Not there: the question "are you sure" of the original, the need for stables of one's own, the sound of the purchase, the mane's fur.
An animal beside the one already owned cannot be bought (horses.py keeps one), so then the window says so.

Texts announced: 13800 to 13849."""
from __future__ import annotations

import json
import logging
import math
import os
import random
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.horse_window")

SWITCH, NAME = "ALTA_HORSE_WINDOW", "horse_shop"         # "horse" is taken in windows.py
DATA = Path(__file__).resolve().parents[2] / "data" / "horse_looks.json"
PANEL, HUD, HUD_PANEL_LAYER, SIM = 2666, 279, 25, 2
ROOT, R_PANEL_ENUM, R_COST, R_MULE = 1095, 4, 6, 9
UI, U_VISIBLE, U_PANELS_WIDGET, U_PANEL_WIDGET, U_STATS_WIDGET, U_SRC = 6157, 0, 1, 2, 3, 4
U_LINK, U_OPEN, U_CALL, U_FRAME, X_BUTTON = 1 << 14, 1 << 15, 1 << 29, 3, "OnClosed"
SHOP, SHOP_NODES = 6270, 10
S_STATS, S_REASONS, S_WIDGET, S_GROUP, S_TRAITS, S_HORSE, S_COST, S_SRC = range(8)
S_IN, S_MAIN, S_GROUP_STATE, S_EACH_STAT, S_TRAITS_STATE, S_EACH_TRAIT, BUY = 1 << 0, 3, 5, 6, 8, 9, "BuyClicked"
STAT, STAT_NODES, STAT_ROW, STAT_EACH = 4099, 4, 0, 1    # one row; its widget; its "for each star"
STAR = 1874
TRAIT = 5376
LINK = 1 << 0                                            # of 4099, 1874 and 5376: "started by"
HORSE_STATS, HORSE_STATS_MEMBERS = 463, 4                # the record HorseStats: Speed, Agility, Strength, Health
ROWS, STARS, TRAITS = 4, 5, 3

HORSE, HORSE_LOOK, HORSE_IS_MULE = 118, 24, 55           # DR_Horse as Remote: MaterialOverride, IsMule
HORSE_BITS = 1 << 50 | 1 << 58 | 1 << 177                # ITF_IHorse in and out, the procedure CreateRenderTarget

STRUCT, NUMBER, BOOL = "14d394fa0", "14d447968", "14d447728"
SHAPES = {                                               # script -> (members, bits, kinds of the members written here), MEASURED
    ROOT: (10, 18, {R_PANEL_ENUM: (8, STRUCT), R_COST: (4, NUMBER), R_MULE: (1, BOOL)}),
    UI: (6, 30, {U_VISIBLE: (16, "14d3e92e0"), U_PANELS_WIDGET: (12, STRUCT), U_PANEL_WIDGET: (12, STRUCT),
                 U_STATS_WIDGET: (12, STRUCT), U_SRC: (4, STRUCT)}),
    SHOP: (8, 9, {S_STATS: (112, STRUCT), S_REASONS: (16, "14d435880"), S_WIDGET: (12, STRUCT), S_GROUP: (12, STRUCT),
                  S_TRAITS: (16, STRUCT), S_HORSE: (4, STRUCT), S_COST: (4, NUMBER), S_SRC: (4, STRUCT)}),
    STAT: (2, 3, {0: (12, STRUCT), 1: (4, NUMBER)}), STAR: (1, 2, {0: (4, NUMBER)}), TRAIT: (1, 2, {0: (8, STRUCT)})}

USE = frozenset((25, 47))                                # F, as trade.py
REACH, IN_VIEW, TOO_HIGH = 350.0, 60.0, 300.0            # as at a shopkeeper
WATCH, FAR = 1.0, 1.5
SAME_GROUND = 100.0                                      # OURS: the land is this near to the animal's own height: it stands on it
TEXT_FIRST = 13800
CONTENT, CANNOT_AFFORD = "Content", "DR_HorseOwner.PreventPurchase.CannotAfford"
OWNS_ONE = "You already own an animal"
TEXTS = (CONTENT, CANNOT_AFFORD, OWNS_ONE)
FULL = "Your stables are full"                            # ALTA_HORSE_RULES=several only
SEEDS = "for sale"


def texts() -> tuple:
    """The announced texts; more with the words needstables and several of ALTA_HORSE_RULES. The last two keep their numbers."""
    from . import horse_rules
    if horse_rules.has("several"):
        return (*TEXTS, horse_rules.NEED_STABLES, FULL)
    return TEXTS + ((horse_rules.NEED_STABLES,) if horse_rules.has("needstables") else ())


_parts: dict = {}                                        # script -> its instance numbers on the body
_now = None


def on() -> bool:
    return switches.on(SWITCH) and not wrong_shape()


def _shape(netid: int) -> dict | None:
    from . import script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    if not 0 <= netid < len(sim.ADIC_RECORDS) or not isinstance(sim.ADIC_RECORDS[netid], int):
        return None
    return script_state.state_for(sim.ADIC_RECORDS[netid], SIM)


@lru_cache(None)
def wrong_shape() -> str:
    """"" when the recorded layouts are the ones this file was written for: a value of another kind crashes the game."""
    for netid, (members, bits, kinds) in SHAPES.items():
        shape = _shape(netid)
        if shape is None or (shape.get("var_members"), shape.get("branch_bits")) != (members, bits) or any(
                tuple(shape["var_kinds"][m]) != kind for m, kind in kinds.items()):
            log.warning("[HORSE WINDOW] script %d has no layout or another one than this was written for: it stays off", netid)
            return f"script {netid}"
    return ""


@lru_cache(None)
def looks_file() -> dict:
    try:
        return json.loads(DATA.read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex:
        log.warning("[HORSE WINDOW] no %s (%s): horses have no coat of their own and no traits", DATA.name, type(ex).__name__)
        return {"looks": {}, "traits": {}}


# ---- what is for sale ----------------------------------------------------------------------------------------------
@dataclass
class Offer:
    """One animal: what the window says of it, and what its owner gets."""
    kind: str
    stats: dict = field(default_factory=dict)
    price: float = 0.0
    look: str = ""
    traits: tuple = ()
    owned: bool = False


def random_look(rng=random) -> str:
    return rng.choice(sorted(looks_file()["looks"]) or [""])


def roll(kind: str, seed) -> Offer:
    """The animal that belongs to this seed, always the same. READ: a horse has one or two good traits and at most one bad one."""
    from . import horses
    rules = horses.load_rules()
    if kind == "mule":
        return Offer("mule", {k: 1 for k in horses.STATS}, float(rules["price"]["mule"][0]))
    rng = random.Random(f"horse {SEEDS} {seed}")
    stats = {k: rng.choices((1, 2, 3, 4, 5), horses.ODDS)[0] for k in horses.STATS}
    price = round(rules["price"]["horse"][0] * (1.0 + sum(horses.COSTS[v - 1] for v in stats.values())), 2)
    look, table, traits, groups = random_look(rng), looks_file()["traits"], [], set()
    for bad, many in ((False, rng.choice((1, 2))), (True, rng.choice((0, 1)))):
        names = sorted(n for n, row in table.items() if bool(row.get("bad")) == bad)
        rng.shuffle(names)
        for name in names:
            group = table[name].get("one_of")
            if many and (group is None or group not in groups):
                traits.append(name)
                groups.add(group)
                many -= 1
    return Offer("horse", stats, price, look, tuple(traits))


def stays_put(entity) -> None:
    """An owned animal stands where its record (horses.Animal.place) says: it does not wander off from it, and on a floor above
    the server's land (a stable's: 2.4 m, MEASURED run 035413) it does not sink to that land."""
    body = getattr(entity, "animal", None)
    if body is None:
        return
    from .terrain import land
    ground = land()

    def height(x, y):
        own = entity.position[2]
        there = ground.at(x, y) if ground is not None else None
        return own if there is None or abs(there - own) > SAME_GROUND else there
    body.roam, body.heights = False, height
    body._settle(entity.position, (entity.rotation or (0.0, 0.0, 0.0))[1], entity.appear_frame)


def dressed(spawn, recipe, entity, ds: dict) -> dict:
    """The script data of a horse or mule with its coat and with what the window asks it for; that of everything else as it is.
    HOOK: spawns.build_entity."""
    if not on() or not recipe.root.endswith("DR_Horse.DR_Horse") or ds.get("mode", 0) != 0:
        return ds
    from .inventory import AssetRef
    out, offer = [], getattr(spawn, "offer", None)
    if offer is None:
        offer = roll("mule" if recipe.dcr.endswith("DCR_Mule") else "horse", entity.entity_id)
    entity.offer = offer
    if offer.owned:
        stays_put(entity)
    coat = looks_file()["looks"].get(offer.look)
    for inst in ds["instances"]:
        if inst["script"] == HORSE:
            state = inst["state"]
            values = dict(state.get("var_values") or {})
            if coat is not None and not values.get(HORSE_IS_MULE):
                values[HORSE_LOOK] = AssetRef(coat)
            inst = dict(inst, state=dict(state, branch_value=state["branch_value"] | HORSE_BITS, var_values=values))
        out.append(inst)
    return dict(ds, instances=out)


# ---- one opening ---------------------------------------------------------------------------------------------------
def announce() -> None:
    from . import producer
    for n, text in enumerate(texts(), TEXT_FIRST):
        producer.ANNOUNCED.setdefault(n, text)


def forget() -> None:
    """An announced text is in every message: only while the window is open."""
    from . import producer
    for n, text in enumerate(texts(), TEXT_FIRST):
        if producer.ANNOUNCED.get(n) == text:
            del producer.ANNOUNCED[n]


def said(text: str):
    from . import producer
    from .challenge_window import GameText
    from .mail_window import PlainText
    if any(producer.ANNOUNCED.get(n) != t for n, t in enumerate(texts(), TEXT_FIRST)):
        return None                                      # a number that means something else is never named
    number = TEXT_FIRST + texts().index(text)
    return PlainText(number) if text == OWNS_ONE else GameText(TEXT_FIRST, number)


class Window:
    def __init__(self, server) -> None:
        self.server, self.world, self.panels = server, server.world, server.panels
        self._game = getattr(self.world, "things", None)
        self.number: int | None = None                   # the animal it is about
        self.offer: Offer | None = None
        self._down, self._round = True, 0                # a key that is down at the join was not pressed for this
        self._box = None                                 # the chest that was in reach at the input before

    stable = property(lambda self: getattr(self.server, "stable", None))
    open = property(lambda self: getattr(self.panels, "open", None) == NAME)

    def here(self) -> bool:
        """Still this join: a kept world (ALTA_WORLD_START) stays the same one, but every join has its own panels."""
        return (self.server.world is self.world and getattr(self.world, "things", None) is self._game
                and self.server.panels is self.panels)

    def fallen(self) -> bool:
        return bool(getattr(getattr(self.server, "health", None), "down", False))

    def for_sale(self, number: int) -> Offer | None:
        thing = self.world.things.get(number)
        offer = getattr(getattr(thing, "entity", None), "offer", None)
        if offer is None or offer.owned or (self.stable is not None and number == self.stable.number):
            return None
        return None if thing.health is not None and thing.health <= 0 else offer

    def in_front(self, yaw: float) -> int | None:
        """The animal for sale F is for; None when a chest or a shopkeeper is nearer to the middle of the view."""
        loot, trade = getattr(self.server, "loot", None), getattr(self.server, "trade", None)
        aimed = getattr(self.world, "aimed", None)       # ALTA_PROMPTS: the one thing that has the button
        if aimed is not None:
            return aimed if self.for_sale(aimed) else None
        if loot is not None and loot.nearest(yaw) is not None:
            return None
        x, y, z = self.world.player.position

        def off(number):
            bx, by, bz = self.world.things[number].place
            far = math.dist((x, y), (bx, by))
            angle = abs((math.degrees(math.atan2(by - y, bx - x)) - yaw + 180) % 360 - 180)
            return angle if far <= REACH and abs(bz - z) <= TOO_HIGH and angle <= IN_VIEW else None
        best = min(((off(n), n) for n in list(self.world.things) if self.for_sale(n) and off(n) is not None), default=None)
        if best is not None and trade is not None:
            keeper = trade.shops.near()
            if keeper in self.world.things and off(keeper) is not None and off(keeper) < best[0]:
                return None
        return best and best[1]

    def feed_input(self, buttons, yaw: float, blocked: bool):
        """Every input. -> the buttons the others get: without the F that opened this window."""
        was, self._down = self._down, bool(USE.intersection(buttons))
        loot = getattr(self.server, "loot", None)
        before, self._box = self._box, loot.nearest(yaw) if loot is not None and self.world.player is not None else None
        if not self._down:
            self._mine = False
            return buttons
        if not was and not blocked and self.world.player is not None and before is None:     # else this press opened a chest
            number = self.in_front(yaw)
            self._mine = number is not None and self.show(number)
        return [b for b in buttons if b not in USE] if getattr(self, "_mine", False) else buttons

    def show(self, number: int) -> bool:
        offer = self.for_sale(number)
        if offer is None or self.panels is None or self.stable is None or SHOP not in _parts:
            return False
        self.number, self.offer = number, offer
        register()
        announce()
        self.panels._show(NAME)
        self._round += 1                                 # one watch for each opening; the one before ends by itself
        if callable(getattr(self.world, "at", None)):
            self.world.at(self.world.clock + WATCH, lambda mine=self._round: self._watch(mine))
        log.info("[HORSE WINDOW] entity %d: %s for %g, %s, traits %s", number, offer.look or offer.kind, offer.price,
                 "/".join(str(v) for v in offer.stats.values()), ", ".join(offer.traits) or "none")
        return True

    def hide(self) -> None:
        if self.open:
            self.panels._show(None)

    def _watch(self, mine: int) -> None:
        """Who walks away or falls, or whose animal is gone, dead or sold, has the window closed."""
        if mine != self._round:
            return
        if self.open and self.here():
            thing, player = self.world.things.get(self.number), self.world.player
            if thing is None or player is None or self.fallen() or self.for_sale(self.number) is not self.offer \
                    or math.dist(player.position[:2], thing.place[:2]) > REACH * FAR:
                self.hide()
        if not self.open or not self.here():
            if _now is None or _now is self or not _now.open:    # the texts are not those of a later join's window
                forget()
            return
        self.world.at(self.world.clock + WATCH, lambda: self._watch(mine))

    def money(self) -> float:
        from .purse import CURRENCY
        try:
            return float(self.stable.purse_of().amounts.get(CURRENCY["cash"], 0.0))
        except Exception:  # noqa: BLE001 - no purse
            return 0.0

    def reasons(self) -> list:
        """Why it cannot be bought; with one of these the game greys the button."""
        out = []
        from . import horse_rules
        if self.stable.animal is not None and not horse_rules.has("several"):
            out.append(OWNS_ONE)
        elif horse_rules.full(self.stable):
            out.append(FULL)
        elif horse_rules.has("needstables") and self.stable.needs_stables(self.offer.kind):
            out.append(horse_rules.NEED_STABLES)
        elif self.money() + 1e-9 < self.offer.price:
            out.append(CANNOT_AFFORD)
        return out

    def buy(self) -> str:
        """What BUY does."""
        thing = self.world.things.get(self.number)
        if not self.open or thing is None or self.fallen() or self.for_sale(self.number) is not self.offer:
            return "It is not for sale any more."
        place, yaw = tuple(thing.place), (thing.entity.rotation or (0.0, 0.0, 0.0))[1]
        before = self.stable.animal
        text = self.stable.buy(self.offer.kind, offer=self.offer, place=place, yaw=yaw)
        if self.stable.animal is not None and self.stable.animal is not before:
            self.world.remove_thing(self.number)         # the owner's own stands in its place
            self.hide()
        self.panels._changed()
        self.stable.say(text)
        return text

    def click(self, entity: int, instance: int, state: int, event: str) -> bool:
        body = getattr(getattr(self.world, "player", None), "entity_id", 0) or 3
        if not self.open or not self.here() or entity != body:
            return False
        if (instance, state, event) == (_parts.get(UI), U_FRAME, X_BUTTON):
            self.hide()
            return True
        if (instance, state, event) == (_parts.get(SHOP), S_MAIN, BUY):
            log.info("[HORSE WINDOW] BUY: %s", self.buy())
            return True
        return False


# ---- what the body's scripts say -----------------------------------------------------------------------------------
def state_of(netid: int, state: dict, entity: int, instances: dict, window) -> dict:
    """The state of one of the six scripts; the parts without a value are not sent (wire_instances in ds/server.py)."""
    from .inventory import AssetRef, EntityRef, ListOf, StructOf
    from .producer import NodeHandle
    if window is None or not window.open or SHOP not in _parts or window.number not in window.world.things:
        return dict(state, branch_value=0, var_values={R_PANEL_ENUM: AssetRef(PANEL)} if netid == ROOT else {})
    offer, table = window.offer, looks_file()["traits"]
    if netid == ROOT:
        values = {R_PANEL_ENUM: AssetRef(PANEL), R_COST: float(offer.price)}
        if offer.kind == "mule":
            values[R_MULE] = True
        return dict(state, branch_value=0, var_values=values)
    if netid == UI:
        values = {U_VISIBLE: ListOf(AssetRef(PANEL)), U_PANEL_WIDGET: NodeHandle(entity, _parts[UI], U_FRAME),
                  U_STATS_WIDGET: NodeHandle(entity, _parts[SHOP], S_MAIN), U_SRC: EntityRef(window.number)}
        if HUD in instances:
            values[U_PANELS_WIDGET] = NodeHandle(entity, instances[HUD], HUD_PANEL_LAYER)
        return dict(state, branch_value=U_LINK | U_OPEN | U_CALL, var_values=values)
    if netid == SHOP:
        from .mail_window import index_copies
        from .purse import copies_list
        from .sim import asset_of
        from .horses import STATS
        me = _parts[SHOP]
        values = {S_STATS: StructOf(HORSE_STATS, HORSE_STATS_MEMBERS, {n: float(offer.stats[k]) for n, k in enumerate(STATS)}),
                  S_WIDGET: NodeHandle(entity, me, S_MAIN), S_GROUP: NodeHandle(entity, me, S_GROUP_STATE),
                  S_TRAITS: NodeHandle(entity, me, S_TRAITS_STATE), S_HORSE: EntityRef(window.number), S_COST: float(offer.price),
                  S_SRC: EntityRef(entity)}
        texts = [t for t in map(said, window.reasons()) if t is not None]
        if texts:
            values[S_REASONS] = ListOf(*texts)
        told = {S_EACH_STAT: index_copies([(n, k) for k, n in enumerate(_parts[STAT])])}
        traits = [(_parts[TRAIT][k], table[t]["number"]) for k, t in enumerate(offer.traits[:TRAITS]) if t in table]
        if traits:
            told[S_EACH_TRAIT] = copies_list(traits, asset_of)
        return dict(state, branch_value=S_IN, var_values=values, nodes=SHOP_NODES, custom_data=told)
    row = state["horse_row"]
    if netid == STAT:
        from .mail_window import index_copies
        stars = _parts[STAR][row * STARS:(row + 1) * STARS]
        return dict(state, branch_value=LINK, var_values={0: NodeHandle(entity, _parts[STAT][row], STAT_ROW), 1: float(row)},
                    nodes=STAT_NODES, custom_data={STAT_EACH: index_copies([(n, k) for k, n in enumerate(stars)])})
    if netid == STAR:
        return dict(state, branch_value=LINK, var_values={0: float(row % STARS)})
    trait = offer.traits[row] if row < len(offer.traits) else None
    return dict(state, branch_value=LINK, var_values={0: AssetRef(table[trait]["number"])} if trait in table else {})


def register() -> None:
    from . import panels, windows
    panels.PANEL_ASSET.setdefault(NAME, PANEL)
    windows.WINDOWS.setdefault(NAME, windows.Window(PANEL, UI, 6, frame=U_FRAME, x=X_BUTTON,
                                                    why_not="it is opened at an animal for sale (horse_window.py)"))


# ---- the hooks -----------------------------------------------------------------------------------------------------
def body_scripts(extra: str) -> str:
    """HOOK: panels.HudPanels.body_scripts."""
    have = {item.strip().partition(":")[0] for item in extra.split(",")}
    return f"{extra},{ROOT}" if on() and str(HUD) in have and str(ROOT) not in have else extra


def with_copies(instances: list) -> list:
    """The body's script instances plus the window's parts, each started by another. HOOK: panels.HudPanels.with_copies."""
    _parts.clear()
    numbers = {netid: number for number, netid, _ in instances}
    if ROOT not in numbers or not on():
        return instances
    out, number = list(instances), max(n for n, _, _ in instances)

    def add(netid: int, parent: int, row: int = 0) -> int:
        nonlocal number
        number += 1                                      # "shop_row": ds/server.py leaves it out while it has no value
        out.append((number, netid, dict(_shape(netid), parent=parent, shop_row=row, horse_row=row)))
        return number
    _parts[ROOT] = numbers[ROOT]
    _parts[UI] = add(UI, numbers[ROOT])
    _parts[SHOP] = add(SHOP, _parts[UI])
    _parts[STAT] = [add(STAT, _parts[SHOP], k) for k in range(ROWS)]
    _parts[STAR] = [add(STAR, _parts[STAT][k // STARS], k) for k in range(ROWS * STARS)]
    _parts[TRAIT] = [add(TRAIT, _parts[SHOP], k) for k in range(TRAITS)]
    return out


def _window():
    return _now if _now is not None and _now.here() else None


def live_state(netid: int, state: dict, entity: int, instances: dict) -> dict | None:
    """HOOK: panels.HudPanels.live_state."""
    if netid not in SHAPES or not on():
        return None
    try:
        return state_of(netid, state, entity, instances, _window())
    except Exception as ex:  # noqa: BLE001
        log.error("[HORSE WINDOW] the state of script %d could not be written: %s: %s", netid, type(ex).__name__, ex)
        return None


def window_of(server) -> Window | None:
    global _now
    if not on() or getattr(server, "world", None) is None:
        return None
    if _now is None or _now.server is not server or not _now.here():
        _now = Window(server)
    return _now


def feed_input(server, buttons, yaw: float, blocked: bool):
    """HOOK: ds/server.py, before trade.feed_input."""
    window = window_of(server)
    if window is None:
        return buttons
    try:
        return window.feed_input(buttons, (yaw + 180.0) % 360.0 - 180.0, blocked)
    except Exception:  # noqa: BLE001 - a fault here must not stop the player's keys
        log.exception("[HORSE WINDOW] a key could not be answered")
        return buttons


def feed_click(entity: int, instance: int, state: int, event: str) -> bool:
    """HOOK: panels.HudPanels.feed_click."""
    window = _window()
    try:
        return window is not None and window.click(entity, instance, state, event)
    except Exception:  # noqa: BLE001
        log.exception("[HORSE WINDOW] the click")
        return False


def command(rest: str) -> str:
    """"/horse window", "/horse window buy", "/horse window close": for test runs, where nobody has a mouse. HOOK: Stable.command."""
    window = _window()
    if window is None:
        return f"The window is off ({SWITCH}=1)."
    word = rest.strip().lower()
    if word == "buy":
        return window.buy() if window.open else "The window is not open."
    if word == "close":
        window.hide()
        return "The window is closed."
    x, y, _z = window.world.player.position
    near = min(((math.dist((x, y), t.place[:2]), n) for n, t in window.world.things.items() if window.for_sale(n)), default=None)
    if near is None or near[0] > REACH * FAR:
        return "No animal for sale is near."
    return "The window is open." if window.show(near[1]) else "The window cannot open."
