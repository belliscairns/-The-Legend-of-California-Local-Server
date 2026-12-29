"""More for the home (ALTA_HOME, a list of words, off without it; 1: all of them). Needs ALTA_REST=1 and ALTA_BUILD_MENU=1.

  beds      the Single Bed can be made and put up (U, Furniture, Beds and seats): 75 lumber, 10 feathers, 30 cloth (READ, its recipe)
  public    a bed stands at each outpost, F rents it: two seconds, full health, Well Rested. 5, 20, 50 or 100 dollars by the danger there
  trophies  F at a trophy plaque hangs up an animal's head, a weapon or a fish; it adds its own comfort to the plaque's 1
  signs     a blank sign in the build menu; F at it, or "/build sign Keep out", gives it words, and who comes near reads them
  comfort   what each thing gives stands in the build menu, a bar and a list of all of it; what a new thing adds is told on the HUD

NO NEW FORM: meshes on script 36 as every placed thing, rows of the list window, the red line, a button with a word of the game's own.
READ: data/outposts.json, stands.bed (which bed, and where in the house); DR_TrophyContainer (one thing in it; ComfortIn + FinalComfort of
what hangs there), the values of the heads and weapons all_DCR.txt; the fish DR_Component_Trophy_Fish (fishing.trophy_comfort).
WIKI: the four prices. INFERRED: which rest each public bed gives, by its make.
STAND-INS: the Single Bed, the blank sign and the fish plaque have a painted picture or none with a number: another bed, the Trading Post's
sign and a mounted bass stand for them (numbers of the game's dictionary). A hung head or weapon is NOT drawn: heads have no mesh with
a number. The sign's words are not on the board either (script 2869 was never sent): they are told.
READ: what a sign costs (20 Timber). OURS: its 40 letters, how near one reads it; a gun with mods is not hung up."""
from __future__ import annotations

import logging
import math

from .. import switches
from . import building
from .trade import Refused, name_of

log = logging.getLogger("ds.home_more")

SWITCH = "ALTA_HOME"
WORDS = ("beds", "public", "trophies", "signs", "comfort")
SINGLE, BLANK = "furniture_bed_single", "sign_wall_blank_01"
HEADS, ARMS, FISH = "furniture_trophy_plaque_animal_head", "furniture_trophy_plaque_weapon_mount", "furniture_trophy_plaque_fish"
STAND_INS = {"beds": {SINGLE: 8115}, "signs": {BLANK: 8745}, "trophies": {FISH: 7923}}
SIGNS = (BLANK, "trading_post_sign", "closed_sign")
SIGN_COST = [["timber_base", 20.0]]                      # READ STUI_CraftingRecipe_Sign_01 (data/trade.json: sign_01)
SIGN_LETTERS = 40
SIGN_WORDS = ("Keep out", "Welcome", "Private land", "Beware of the dog", "Trade here", "Storage", "Home sweet home")
READS, FORGETS = 450.0, 700.0                            # units: one reads it from here; it is told again after one was so far away
MESHES = {"DCR_Outpost_Bed_Bedroll": (8356, "furniture_bedroll"), "DCR_Outpost_Bed_Bedroll_B": (8939, "furniture_bedroll"),
          "DCR_Outpost_Bed_CotBed_A": (7623, "furniture_camp_cot"), "DCR_Outpost_Bed_Iron": (8287, SINGLE),
          "DCR_Outpost_Bed_WoodBed_A1": (8753, SINGLE), "DCR_Outpost_Bed_WoodBed_A5": (8115, SINGLE)}
PRICES = {1: 5.0, 2: 20.0, 3: 50.0, 4: 100.0}
SHOW, HIDE, NEAR = 12_000.0, 15_000.0, 350.0
LOOK, RETRY = 0.5, 10.0
SLEEP = 2.0
HEAD_VALUES = {15: ("albino_bear", "black_panther", "giant_boar", "great_bison", "nightfang", "white_stag"),
               10: ("black_bear", "brown_bear", "cougar", "dire_wolf", "grizzly_bear", "jaguar")}
HEAD_USUAL = 6
ARM_VALUES = {10: ("skinning_knife_butcher_unique", "axe_legendary_one_shot", "pistol_great_bison_unique", "spear_white_stag_unique"),
              5: ("tomahawk_legendary_throwing_knives",),
              3: ("skinning_knife_t4", "axe_t4", "fishing_pole_t4", "pickaxe_legendary_thrown", "pickaxe_t4", "rifle_bolt_action",
                  "shotgun_pump", "tomahawk_t4"),
              2: ("skinning_knife_t3", "axe_t3", "fishing_pole_t3", "pickaxe_t3", "pistol_double_action", "rifle_lever_action",
                  "recurve_bow", "shotgun_double_barrel", "tomahawk_t3"),
              1: ("skinning_knife_t2", "axe_t2", "fishing_pole_t2", "pickaxe_t2", "pistol_single_action", "powder_pistol", "powder_rifle",
                  "rifle_breech_loader", "rifle_repeater", "tomahawk_t2")}
_arms = {key: value for value, keys in ARM_VALUES.items() for key in keys}
_now: "Home | None" = None


def on(word: str) -> bool:
    if not switches.on(SWITCH, other=True):
        return False
    said = switches.text(SWITCH).strip().lower()
    return said in switches.ON_WORDS or word in {w.strip() for w in said.split(",")}


def now() -> "Home | None":
    return _now if _now is not None and _now.here() else None


def prepare(data: dict) -> None:
    """HOOK building.data: the stand-ins of this section; nothing without its words."""
    for word, rows in STAND_INS.items():
        for key, mesh in rows.items() if on(word) else ():
            row = {k: v for k, v in (data["placed"].get(key) or {}).items() if k != "own"}
            data["placed"][key] = {**row, "mesh": mesh, "stand_in": True}      # over trade.json's own row (building.row)


def worth(plaque: str, key: str, length: float | None = None) -> float | None:
    """What this thing adds on that plaque; None: it does not hang there."""
    if plaque == HEADS and key.startswith("trophy_head_") and key != "trophy_head_base":
        return float(next((v for v, names in HEAD_VALUES.items() if key.removeprefix("trophy_head_") in names), HEAD_USUAL))
    if plaque == ARMS and key in _arms:
        return float(_arms[key])
    if plaque == FISH:
        from . import fishing
        row = fishing.data()["fish"].get(key)
        if row is not None:
            return float(fishing.trophy_comfort(key, length if length else row["max_length"] * 0.55))      # READ: 55 % is the mean
    return None


class Bed:
    """The public bed of one outpost."""

    def __init__(self, place, mesh: int, kind: str, at: tuple, yaw: float) -> None:
        self.place, self.mesh, self.kind, self.at, self.yaw = place, mesh, kind, at, yaw
        self.number: int | None = None
        self.not_before = 0.0


class Home:
    def __init__(self, server) -> None:
        self.server, self.world, self.trade = server, server.world, server.trade
        self.placing, self.b = self.trade.placing, self.trade.placing.building
        self._game = self.world.things
        kept = getattr(self.world, "_home_more", None)   # a kept world without a saved game
        if kept is None:
            kept = self.world._home_more = {"trophies": {}, "signs": {}}
        self.trophies, self.signs = kept["trophies"], kept["signs"]
        self.beds: dict[str, Bed] = {}
        self.going: dict | None = None
        self.read: set = set()                           # signs that were told since one came near
        self._warned: set = set()

    def here(self) -> bool:
        return self.world.things is self._game

    def spot(self, number: int) -> str:
        x, y = self.world.things[number].place[:2]
        return f"{self.placing.up[number]}@{round(x)},{round(y)}"

    def _reach(self, number: int, keys) -> str:
        """-> the thing's key. Refused: it is gone, or one stands elsewhere."""
        key = self.placing.up.get(number)
        if key not in keys or number not in self.world.things:
            raise Refused("it is not there any more")
        if math.dist(self.world.things[number].place[:2], self.world.player.position[:2]) > 500.0:
            raise Refused("go there first")
        return key

    # -- trophies --
    def hung(self, number: int) -> dict | None:
        return self.trophies.get(self.spot(number)) if on("trophies") and self.placing.up.get(number) in (HEADS, ARMS, FISH) else None

    def trophy(self, number: int) -> float:
        row = self.hung(number)
        return float(worth(self.placing.up[number], row["key"], row.get("length")) or 0.0) if row else 0.0

    def _length(self, entity: int, key: str) -> float | None:
        known = getattr(getattr(self.server, "fishing", None), "lengths", {}).get(entity)
        return known[1] if known and known[0] == key else None

    def fitting(self, number: int) -> list[tuple]:
        """[(slot, item, its worth, length)] of the backpack, the best first; what is locked or in the hand is left out."""
        bag, plaque = self.trade.bag, self.placing.up[number]
        held = set(bag.in_hands()) if callable(getattr(bag, "in_hands", None)) else set()
        out = []
        for slot, (entity, key, _count) in bag.slots.items():
            length = self._length(entity, key)
            value = worth(plaque, key, length)
            if value is not None and entity not in held and slot not in bag.locked:
                out.append((slot, key, value, length))
        return sorted(out, key=lambda r: (-r[2], name_of(r[1]), r[0]))

    def hang(self, number: int, slot: int, key: str) -> str:
        from . import loot
        from .trade import take_out
        self.trade.awake()
        plaque = self._reach(number, (HEADS, ARMS, FISH))
        if self.hung(number):
            raise Refused("take down what hangs there first")
        bag = self.trade.bag
        entity, there, _count = bag.slots.get(slot) or (None, None, 0)
        if there != key or not any(r[0] == slot for r in self.fitting(number)):
            raise Refused("it is not in your backpack any more")
        if any(getattr(getattr(self.server, "weapon_mods", None), "on", {}).get(entity) or ()):
            raise Refused("take its mods off first")
        row, keeper = {"key": key}, loot.wear_keeper(self.world)
        state = keeper.state.get(entity) if keeper is not None else None
        if state is not None and state["key"] == key:
            row["now"], row["life"] = float(state["now"]), float(state["life"])
        length = self._length(entity, key)
        if length is not None:
            row["length"] = float(length)
        take_out(bag, {slot: 1})
        self.trophies[self.spot(number)] = row
        self.trade.changed()
        log.info("[HOME] %s hangs on %s (entity %d)", key, plaque, number)
        return f"{name_of(key)} hangs there now: {1 + self.trophy(number):+g} comfort."

    def give_back(self, row: dict) -> str:
        """The trophy into the backpack, as worn or as long as it was; else to the player's feet."""
        from . import loot
        giver = self.trade.giver
        before = {r[0] for r in getattr(giver, "waiting", ())}
        said = self.trade.hand_over({row["key"]: 1})
        new = [r[0] for r in getattr(giver, "waiting", ()) if r[0] not in before and r[1] == row["key"]]
        keeper = loot.wear_keeper(self.world)
        for entity in new[:1]:
            if "now" in row and keeper is not None:
                keeper.track(entity, row["key"])
                if entity in keeper.state:
                    keeper.state[entity].update(now=row["now"], life=row["life"])
            lengths = getattr(getattr(self.server, "fishing", None), "lengths", None)
            if "length" in row and lengths is not None:
                lengths[entity] = (row["key"], row["length"])
        return said

    def unhang(self, number: int) -> str:
        self.trade.awake()
        self._reach(number, (HEADS, ARMS, FISH))
        row = self.trophies.pop(self.spot(number), None)
        if row is None:
            raise Refused("nothing hangs there")
        said = self.give_back(row)
        return f"{name_of(row['key'])} is taken down." + (f" {said}" if said else "")

    # -- signs --
    def words(self, number: int) -> str:
        return self.signs.get(self.spot(number), "")

    def write(self, number: int, text: str) -> str:
        from .company import plain
        self._reach(number, SIGNS)
        from . import word_filter                        # ALTA_WORD_FILTER; the same text without it
        text = word_filter.clean(plain(text))[:SIGN_LETTERS].strip()
        if text:
            self.signs[self.spot(number)] = text
        else:
            self.signs.pop(self.spot(number), None)
        self.read.discard(number)
        return f'The sign says "{text}" now.' if text else "The sign is blank again."

    def near_sign(self) -> int:
        here = self.world.player.position[:2]
        far, number = min(((math.dist(here, self.world.things[n].place[:2]), n) for n, k in self.placing.up.items()
                           if k in SIGNS and n in self.world.things), default=(math.inf, 0))
        if far > 500.0:
            raise Refused("stand at a sign of yours first")
        return number

    def _read(self) -> None:
        here = self.world.player.position
        for number, key in list(self.placing.up.items()):
            if key not in SIGNS or number not in self.world.things:
                continue
            far = math.dist(here[:2], self.world.things[number].place[:2])
            if far > FORGETS:
                self.read.discard(number)
            elif far <= READS and number not in self.read and self.words(number):
                self.read.add(number)
                from . import red_message
                red_message.say(f"Sign: {self.words(number)}")

    # -- public beds --
    def find_beds(self) -> None:
        from .townsfolk import _turned
        outposts = getattr(self.world, "outposts", None)
        for place in outposts.outposts() if outposts is not None else ():
            stand = (outposts.kinds.get(place.kind) or {}).get("stands", {}).get("bed")
            if not stand or stand["recipe"] not in MESHES:
                continue
            at, yaw = _turned(place, *stand["at"])
            if place.source != "read":                   # no house of the game's stands there: on the bare ground
                at = (at[0], at[1], self.placing._ground(*at[:2]))
            mesh, kind = MESHES[stand["recipe"]]
            self.beds[place.key] = Bed(place, mesh, kind, tuple(round(v, 1) for v in at), yaw)

    def bed(self, number) -> Bed | None:
        return next((b for b in self.beds.values() if b.number is not None and b.number == number and number in self.world.things), None)

    def _show_beds(self) -> None:
        from . import build_solid, loot, prompts, world_events
        x, y = self.world.player.position[:2]
        for bed in self.beds.values():
            far = math.dist(bed.at[:2], (x, y))
            if bed.number is not None and bed.number not in self.world.things:
                bed.number = None
            if bed.number is not None and (far > HIDE or world_events.shut(self.world, bed.place.key)):
                number, bed.number = bed.number, None
                self.world._public_beds.discard(number)
                self.world.remove_thing(number)
            elif bed.number is None and far <= SHOW and self.world.clock >= bed.not_before and not world_events.shut(self.world, bed.place.key):
                try:
                    part = build_solid.piece(loot.placed(bed.mesh), bed.mesh)
                    bed.number = self.world.add_thing(loot._spawn(loot.BAG_CARRIER, part, bed.at, round(bed.yaw % 360.0, 1))).number
                except (Refused, ValueError) as ex:      # no room in the message now
                    bed.not_before = self.world.clock + RETRY
                    log.info("[HOME] no public bed at %s now: %s", bed.place.name, ex)
                    continue
                self.world._public_beds.add(bed.number)
                prompts.show(self.world, bed.number, "bed")

    @staticmethod
    def price(bed: Bed) -> float:
        return PRICES.get(int(bed.place.tier or 1), PRICES[1])

    def _at_bed(self, bed: Bed) -> None:
        self.trade.awake()
        if self.bed(bed.number) is not bed:
            raise Refused("this bed is not there any more")
        if math.dist(self.world.player.position[:2], bed.at[:2]) > NEAR + 50.0:
            raise Refused("go to the bed first")

    def _can_pay(self, bed: Bed) -> None:
        from .purse import CURRENCY
        have = self.trade.purse().amounts.get(CURRENCY["cash"], 0.0)
        if have + 1e-6 < self.price(bed):
            raise Refused(f"that costs ${self.price(bed):.0f} and you have ${have:.0f}")

    def rent(self, bed: Bed) -> str:
        """Paid when the two seconds are over: who walks off or is hurt pays nothing."""
        from . import rest
        self._at_bed(bed)
        if rest.now() is None:
            raise Refused("sleeping is off (ALTA_REST=1)")
        if self.going is not None or rest.now().going is not None:
            raise Refused("you are falling asleep already")
        self._can_pay(bed)
        self.going = going = {"bed": bed, "health": self.world.health.current}
        self.world.at(self.world.clock + SLEEP, lambda: self._slept(going))
        return "You lie down. Stay by the bed for two seconds."

    def _slept(self, going: dict) -> None:
        from . import rest
        if self.going is not going:
            return
        self.going = None
        me = rest.now()
        if not self.here() or now() is not self or me is None:
            return
        bed, health = going["bed"], self.world.health
        try:
            self._at_bed(bed)
            if health.current < going["health"] - 1e-6:
                raise Refused("you were hurt")
            self.trade.shops._pay(self.price(bed), "cash")
        except Refused as ex:
            self._tell(f"You did not sleep: {ex}")
            return
        if health.current < health.maximum:
            health.current = health.maximum
            health.version += 1
        me.rested(bed.kind, rest.BEDS[bed.kind][0])
        self._tell(f"You are well rested for {me.left / 60:.0f} min")

    def _tell(self, text: str) -> None:
        from . import red_message, shop_pages, shop_window
        window = shop_window.current(self.trade) if shop_pages.enabled() else None
        if window is not None and window.open and type(window.page).__name__ == "PublicBed":
            window._say(text, done=False)
            window.fill()
            return
        red_message.say(text)
        self.trade.say(text + ".")

    # -- all the time --
    def dress(self) -> None:
        """A button for beds, plaques and signs of one's own that have none."""
        from . import prompts
        if not prompts.on():
            return
        from .rest import BEDS
        for number, key in list(self.placing.up.items()):
            kind = "bed" if key in BEDS and on("beds") else "plaque" if key in (HEADS, ARMS, FISH) and on("trophies") else "sign" if key in SIGNS and on("signs") else None
            if kind is not None and number in self.world.things and prompts.shown(self.world, number) is None:
                prompts.show(self.world, number, kind)

    def look(self) -> None:
        if not self.here() or now() is not self or self.world.player is None:
            return
        for what, do in (("public", self._show_beds), ("signs", self._read), ("", self.dress)):
            if what and not on(what):
                continue
            try:
                do()
            except Exception as ex:  # noqa: BLE001 - said once: the player comes first
                if str(ex) not in self._warned:
                    self._warned.add(str(ex))
                    log.warning("[HOME] a look failed: %s: %s", type(ex).__name__, ex)
        self.world.at(self.world.clock + LOOK, self.look)

    # -- saved with the world --
    def refunded(self) -> bool:
        """What stands is not saved, the player gets it back (persistence.Keeper._outside): so do the trophies."""
        keeper = getattr(self.server, "keeper", None)
        objects = getattr(keeper, "objects", None)
        return objects is None or getattr(objects, "placing", None) is not self.placing

    def dump(self) -> dict:
        return {"trophies": {} if self.refunded() else {k: dict(v) for k, v in self.trophies.items()}, "signs": dict(self.signs)}

    def load(self, saved) -> None:
        if not isinstance(saved, dict):
            raise ValueError("no home")
        trophies = {}
        for spot, row in dict(saved.get("trophies") or {}).items():
            clean = {"key": str(row["key"]), **{k: float(row[k]) for k in ("now", "life", "length") if k in row}}
            if not all(math.isfinite(v) for v in clean.values() if isinstance(v, float)):
                raise ValueError("a trophy that cannot be read")
            trophies[str(spot)] = clean
        signs = {str(k): str(v)[:SIGN_LETTERS] for k, v in dict(saved.get("signs") or {}).items()}
        self.trophies.clear(), self.trophies.update(trophies)
        self.signs.clear(), self.signs.update(signs)


# --- comfort, seen -----------------------------------------------------------------------------------------------------
def trophy(rest, number: int) -> float:
    """HOOK rest.Rest.homes: what hangs on this plaque; 0 without."""
    me = now()
    return me.trophy(number) if me is not None and me.world is rest.world and on("trophies") else 0.0


def bar(value: float, most: float) -> str:
    full = max(0, min(10, round(10 * value / most)))
    return "[" + "|" * full + "." * (10 - full) + "]"


def rows(page) -> list:
    """HOOK build_menu.Main.lines, at the top: the bar."""
    from . import rest
    if rest.now() is None or not on("comfort"):
        return []
    from .build_menu import Main
    comfort = rest.now().comfort()
    line = page.to(f"Comfort {bar(comfort, rest.MOST)} {comfort:.0f} of {rest.MOST:.0f}", lambda: _comfort()(page.menu, page.number, page))
    line.short = f"Comfort {bar(comfort, rest.MOST)} >"
    return [line] if isinstance(page, Main) else []


def choice(key: str, out: list) -> list:
    """HOOK build_menu.Choice.lines: what this one gives, before what it costs."""
    from . import rest
    from .shop_pages import Line
    if not on("comfort"):
        return out
    more = []
    if key in rest.FURNITURE:
        more.append(Line(f"- Comfort {rest.FURNITURE[key]:+g} in a house" + (", more with a trophy" if key in (HEADS, ARMS, FISH) else "")))
    elif key in rest.HELPERS:
        targets, value, _far, _one = rest.HELPERS[key]
        more.append(Line(f"- Next to a {name_of(targets[0]).lower()}: {value:+g} " + ("minutes" if targets[0] in rest.BEDS else "comfort")))
    elif key in rest.BEDS:
        seconds, value, _name, _guid = rest.BEDS[key]
        more.append(Line(f"- Sleep: {seconds / 60:.0f} min well rested, {value:+g} comfort"))
    return [out[0], *more, *out[1:]] if more else out


_Pages: dict = {}


def _comfort():
    if "comfort" not in _Pages:
        from .build_menu import BuildPage
        from .shop_pages import Line

        class Comfort(BuildPage):
            name = "Comfort"

            def lines(self) -> list:
                from . import rest
                me = rest.now()
                if me is None:
                    return [Line("Comfort is off")]
                total = me.comfort()
                out = [Line(f"{bar(total, rest.MOST)} {total:.0f} of {rest.MOST:.0f}", short=bar(total, rest.MOST)),
                       Line(f"- It gives {me.effect()}", short="- It gives health and luck")]
                out += [Line(f"- {name}: {value:+.0f}") for name, value in me.sources()]
                for kind, _value, things in me.homes():
                    if not things:
                        out.append(Line(f"- Your {kind}: put furniture in a house"))
                    out += [Line((f"- {name_of(key)} {value:+.0f}" + ("" if counts else ", does not count"))[:44]) for key, value, counts in things]
                if any(not counts for _k, _v, things in me.homes() for _key, _value, counts in things):
                    out.append(Line("- Only the best few kinds of things count"))
                return out
        _Pages["comfort"] = Comfort
    return _Pages["comfort"]


# --- the pages of things -----------------------------------------------------------------------------------------------
def _pages() -> dict:
    if "bed" in _Pages:
        return _Pages
    from .shop_pages import Line, Page

    class PublicBed(Page):
        hint = "Right click: rent it and sleep"

        def title(self) -> str:
            return "Outpost bed"

        def lines(self) -> list:
            from . import rest
            me, r = now(), rest.now()
            bed = me.bed(self.number) if me is not None else None
            if bed is None or r is None:
                raise KeyError(self.number)              # gone: the window closes
            out = [Line(f"Sleep: {rest.BEDS[bed.kind][0] / 60:.0f} min well rested", me.price(bed), "cash", act=lambda: me.rent(bed)),
                   Line("- Full health, two seconds"), Line(f"- Comfort {rest.BEDS[bed.kind][1]:+g} while it lasts")]
            if r.left > 0:
                out.append(Line(f"- Well rested: {5 * math.ceil(r.left / 300)} min left", short="- You are well rested"))
            return out

    class Plaque(Page):
        def title(self) -> str:
            return name_of(self.trade.placing.up[self.number])

        @property
        def hint(self) -> str:
            return "Right click: do it"

        def lines(self) -> list:
            me = now()
            if me is None:
                raise KeyError(self.number)
            row = me.hung(self.number)
            if row:
                return [Line(f"Take down: {name_of(row['key'])}"[:44], act=lambda: me.unhang(self.number)),
                        Line(f"- Comfort {1 + me.trophy(self.number):+.0f} in a house")]
            seen, out = set(), []
            for slot, key, value, length in me.fitting(self.number):
                if (key, value) not in seen:
                    seen.add((key, value))
                    out.append(Line(f"Hang up {name_of(key)}: {value:+.0f}"[:44], act=lambda slot=slot, key=key: me.hang(self.number, slot, key)))
            what = {HEADS: "an animal's head", ARMS: "a weapon or a tool", FISH: "a fish"}[self.trade.placing.up[self.number]]
            return out or [Line(f"Bring {what} in your backpack")]

    class Sign(Page):
        hint = "Right click: the sign says that"

        def title(self) -> str:
            me = now()
            self.trade.placing.up[self.number]           # KeyError: it is gone, and the window closes
            return (me.words(self.number) if me is not None else "") or "Blank sign"

        def lines(self) -> list:
            me = now()
            if me is None:
                raise KeyError(self.number)
            said = me.words(self.number)
            out = [Line(text, act=lambda text=text: me.write(self.number, text), chosen=text == said) for text in SIGN_WORDS]
            return out + ([Line("Wipe it", act=lambda: me.write(self.number, ""))] if said else [])

        def fixed(self) -> list:
            return [Line("- Your own: /build sign and the words")]
    _Pages.update(bed=PublicBed, plaque=Plaque, sign=Sign)
    return _Pages


def _at_thing(window, number: int):
    me = now()
    if me is None or window.trade is not me.trade:
        return None
    key = me.placing.up.get(number)
    if on("public") and me.bed(number) is not None:
        return _pages()["bed"](window, number)
    if on("trophies") and key in (HEADS, ARMS, FISH):
        return _pages()["plaque"](window, number)
    if on("signs") and key in SIGNS:
        return _pages()["sign"](window, number)
    return None


# --- the hooks -----------------------------------------------------------------------------------------------------------
def _hook_placing(placing) -> None:
    if getattr(placing, "_home_hooked", False):
        return
    placing._home_hooked = True
    near, greeting, use, take, put_up, back = placing.near, placing.greeting, placing.use, placing.take, placing.put_up, placing.gives_back

    def _near():
        found, me = near(), now()
        beds = {b.number: b for b in me.beds.values() if b.number is not None} if me is not None and on("public") else {}
        bed = placing.trade.in_front(beds, NEAR) if beds else None
        if bed is not None:
            here, things = me.world.player.position[:2], me.world.things
            if found is None or math.dist(here, things[bed].place[:2]) <= math.dist(here, things[found].place[:2]):
                return bed
        return found

    def _greeting(number: int) -> str:
        me = now()
        bed = me.bed(number) if me is not None else None
        return f"A bed to rent, ${me.price(bed):.0f}: F" if bed is not None else greeting(number)

    def _use(number: int) -> str:
        me = now()
        bed = me.bed(number) if me is not None else None
        if bed is not None:
            from . import shop_pages
            return f"A night costs ${me.price(bed):.0f}." if shop_pages.enabled() else me.rent(bed)
        key = placing.up.get(number)
        if me is not None and on("signs") and key in SIGNS:
            return f'The sign says "{me.words(number)}".' if me.words(number) else "A blank sign: /build sign and the words."
        if me is not None and on("trophies") and key in (HEADS, ARMS, FISH):
            row = me.hung(number)
            return f"{name_of(row['key'])} hangs there." if row else "Nothing hangs there yet."
        return use(number)

    def _take(number: int) -> str:
        me = now()
        if me is None:
            return take(number)
        if me.bed(number) is not None:
            raise Refused("this bed belongs to the outpost")
        spot = me.spot(number) if number in me.world.things and number in placing.up else None
        said = take(number)                              # raises Refused: then nothing changed
        me.signs.pop(spot, None)
        row = me.trophies.pop(spot, None)
        if row is not None:
            more = me.give_back(row)
            said += f" You have {name_of(row['key'])} again." + (f" {more}" if more else "")
        return said

    def _put_up(key: str, *args, **kw) -> str:
        from . import red_message, rest
        me, r = now(), rest.now()
        if me is None or r is None or not on("comfort") or not (key in rest.FURNITURE or key in rest.HELPERS):
            return put_up(key, *args, **kw)
        before, there = r.homes(), set(placing.up)
        said = put_up(key, *args, **kw)
        more = sum(v for _k, v, _t in r.homes()) - sum(v for _k, v, _t in before)
        new = next((n for n in placing.up if n not in there), None)
        if more > 0:
            red_message.say(f"{more:+.0f} comfort")
        elif key in rest.FURNITURE and new is not None and not rest.ROOMS & set(me.b.building_at(*me.world.things[new].place[:2])):
            red_message.say("It gives comfort inside a house only")
        elif key in rest.FURNITURE:
            red_message.say("No more comfort: you have better things")
        return said

    def _back(key: str) -> dict:
        return {k: n for k, n in SIGN_COST} if key == BLANK and on("signs") else back(key)
    placing.near, placing.greeting, placing.use, placing.take, placing.put_up, placing.gives_back = _near, _greeting, _use, _take, _put_up, _back


def _hook_trade(trade) -> None:
    if getattr(trade, "_home_hooked", False):
        return
    trade._home_hooked, outside = True, trade.outside

    def with_trophies(*, refund_placed: bool = True) -> dict:
        out, me = outside(refund_placed=refund_placed), now()
        if refund_placed and me is not None and me.trade is trade:
            spots = {me.spot(n) for n in me.placing.up if n in me.world.things}
            for spot, row in me.trophies.items():
                if spot in spots:
                    out[row["key"]] = out.get(row["key"], 0) + 1
        return out
    trade.outside = with_trophies


def _hook_menu(menu) -> None:
    if menu is None or getattr(menu, "_home_hooked", False):
        return
    menu._home_hooked, command, furniture = True, menu.command, menu.furniture

    def _command(word: str, rest: str):
        if word == "sign" and now() is not None and on("signs"):
            return now().write(now().near_sign(), rest)
        return command(word, rest)

    def _furniture() -> dict:
        out = furniture()
        if on("signs") and menu.can_show(BLANK):
            from .build_menu import Item, words
            out.setdefault("Decoration", []).append(Item(BLANK, SIGN_COST, made=1.0))
            out["Decoration"].sort(key=lambda i: words(i.key).lower())
        return out
    menu.command, menu.furniture = _command, _furniture


def _trophy_out(me, n: int):
    home = now()
    return home.trophies.pop(home.spot(n), None) if home is not None and me.placing.up.get(n) in (HEADS, ARMS, FISH) else None


def _trophy_in(me, n: int, state) -> None:
    now().trophies[now().spot(n)] = dict(state)


def _sign_out(me, n: int):
    home = now()
    return home.signs.pop(home.spot(n), None) if home is not None and me.placing.up.get(n) in SIGNS else None


def _sign_in(me, n: int, state) -> None:
    now().signs[now().spot(n)] = str(state)


def joined(server) -> None:
    """HOOK: ds/server.py, by name, after rest, build_more and ranch_more."""
    global _now
    _now = None
    placing = getattr(getattr(server, "trade", None), "placing", None)
    if placing is None or placing.building is None or not switches.on(SWITCH, other=True):
        return
    from . import progress_save, prompts, ranch_more, shop_pages
    me = Home(server)
    progress_save.keep(progress_save.world_register(server), "home_more", me.dump, me.load)
    prompts.KINDS.setdefault("bed", prompts.Kind((prompts.GAME, "DR_Bed.InteractPrompt.Sleep"), 0.0, dot=(0.0, 0.0, 60.0)))
    prompts.KINDS.setdefault("plaque", prompts.Kind((prompts.GAME, "DR_StorageBox.InteractPrompt")))
    prompts.KINDS.setdefault("sign", prompts.Kind((prompts.GAME, "DR_Component_SignText.InteractPrompt")))
    _now = me
    _hook_placing(placing)
    _hook_trade(server.trade)
    _hook_menu(placing.building.menu)
    ranch_more.CARRIED.update(trophy=(_trophy_out, _trophy_in), sign=(_sign_out, _sign_in))
    if _at_thing not in shop_pages.THINGS:
        shop_pages.THINGS.insert(0, _at_thing)
    if on("public"):
        me.find_beds()
        for old in getattr(server.world, "_public_beds", ()):     # a kept world: those of the last join
            if old in server.world.things:
                server.world.remove_thing(old)
        server.world._public_beds = set()
    me.look()
