"""Things picked up in lawless land are lawless until they are brought home (24 December 2026).

  ALTA_LAWLESS_ITEMS=1    on; needs ALTA_LAWLESS=1. The marks go on the player's own claim (without ALTA_BUILDING: outside lawless land)
  ALTA_LAWLESS_ITEMS=out  the older rule of the same script: they go as soon as the player is out of lawless land
  ALTA_LAWLESS_ICON=1     the count goes to the game with each stack of the backpack (TEMP_LawlessCount): its tiles draw the lawless
                          sign by themselves. Member 7 of a form that is sent all the time, but NEVER SENT itself: off
  ALTA_LAWLESS_SIGN=1     the game's own sign "Lawless" on the HUD (script 397, DR_Player_PvP). NEVER SENT: off
  Off without them: nothing is marked, refused or sent.

READ (reader/out, the states' numbers):
  - DR_PlayerContainers 47 to 50: while the player is lawless, what comes into his containers is marked; the marks go "at a friendly
    claim, and not lawless". 38 to 42 is the rule before ("this is old"): out of it was enough;
  - DR_Component_CraftingRecipeItem, action 9 "NoLearnInPvP": a recipe with a mark cannot be learned; "already known" is asked first;
  - the filter Lawless = false: the bags of a horse, the slots for weapon mods, fuel of a PRIVATE station, the salvager's input;
  - NO such filter: storage boxes, selling, crafting, putting up. All that goes with marked things;
  - DR_DeathBox 51 to 59: who dies while lawless loses every marked thing: out of the backpack and the bags, the contents of a marked
    bag, then what is worn and in the hands. Not what is in a Smuggler's Satchel (2 slots; it takes no Contraband);
  - a stack is split and used with the marked ones first; Contraband is always lawless; the ragged shirt and trousers never.
OURS: the server follows the marks by looking at what the player has, four times a second and before each question: what comes while he
is lawless is marked, what moves keeps its mark, what goes takes the marked ones first. A thing that was put down, stored or lost at
a death is lawless again when it is picked up. NOT FOLLOWED: things made of marked things, a station's output, thrown weapons that
are picked up outside, letters. Rounds that are in a gun go with the gun.

For others: marked(entity)  clean(key)  no_learning(entity)  icon(entity)  put_down()  clean_went(); all nothing without the switch."""
from __future__ import annotations

import logging
import os

from . import lawless
from .. import switches

log = logging.getLogger("ds.lawless_marks")

SWITCH, ICON, SIGN, PART = "ALTA_LAWLESS_ITEMS", "ALTA_LAWLESS_ICON", "ALTA_LAWLESS_SIGN", "lawless_marks"
NEVER = frozenset(("pants_t0", "shirt_t0"))              # READ: PreventLawless
NO_PLACE = "You can't place lawless items here"          # READ Content: STUI_EValidateStorageOperationReason_DoesNotAcceptLawless
SETTLES = 5.0                                            # OURS: seconds after a join in which things find their places: nothing is new
STEP = 0.25
PVP, PVP_MEMBERS = 397, 7                                # MEASURED (script_state): 26 bits, 7 members
PVP_ACTIVE, PVP_DESIRE, PVP_BITS = 5, 6, 1 << 4 | 1 << 22    # READ: the two conditions "if Active"
PVP_HEADER, PVP_WIDGET, SIGN_NODE, HEADER_NODE = 2, 3, 19, 20    # READ: the sign is state 19, its tooltip's title 20 (hangs on
#                                                          the sign), the tooltip's line 21 (hangs on the title)

_now = None
_item_of: tuple = (0, {})


def _on(name: str) -> bool:
    return switches.on(name)


def _items_of_weapons(items: dict, weapon_of) -> dict:
    """{weapon: its item}, made again only when the list of items has grown: it is asked four times a second."""
    global _item_of
    if _item_of[0] != len(items):
        _item_of = len(items), {weapon_of(k): k for k in list(items) if weapon_of(k)}
    return _item_of[1]


def rule() -> str:
    """"" off, "home" or "out"."""
    word = switches.text(SWITCH).strip().lower()
    return "" if not lawless.on() else "out" if word == "out" else "home" if word in ("1", "on", "yes", "true", "home") else ""


def now() -> "Marks | None":
    return _now if _now is not None and rule() and lawless.now() is not None and _now.here() else None


# --- what others ask: never raises, nothing without the switch ----------------------------------------------------------
def _ask(default, do):
    part = now()
    if part is None:
        return default
    try:
        part.look()
        return do(part)
    except Exception:  # noqa: BLE001 - a fault here must not stop what the player does
        log.exception("[LAWLESS] a question about the marks failed")
        return default


def marked(entity: int) -> float:
    """How many of this stack are lawless."""
    return _ask(0.0, lambda part: part.of(entity))


def red(text: str) -> str:
    from . import red_message
    red_message.say(text)
    return text


def refused(ours: str) -> str:
    """What takes nothing lawless says so: in the game's one sentence for it (ALTA_LAWLESS_RULES=words), else in ours."""
    return red(NO_PLACE if lawless.rule("words") else ours)


def no_learning(entity: int) -> str:
    """HOOK learning.Learning.learn, after "already known": the refusal, or ""."""
    return red("Recipes cannot be learned while they are lawless") if marked(entity) > 0 else ""


def no_use(entity: int, where: str) -> str:
    """HOOK weapon_mods.add, salvage.put: the refusal, or ""."""
    return refused(f"Lawless things do not go into {where}") if marked(entity) > 0 else ""


def clean(key: str, there: float) -> float:
    """HOOK horses.stow, stations.add_fuel: how many of the `there` things of this kind in the backpack are not lawless."""
    return _ask(there, lambda part: max(0.0, there - sum(part.of(row[2]) for row in part.held() if row[0] == "bag" and row[3] == key)))


def no_bag(key: str, count: float) -> str:
    """HOOK horses.stow: the refusal, or ""."""
    bag = getattr(now() and _now.world, "bag", None)
    if bag is None:
        return ""
    there = sum(row[2] for row in bag.slots.values() if row[1] == key)
    return refused("Lawless things do not go into the bags of a horse") if there >= count > clean(key, there) else ""


def clean_went() -> None:
    """HOOK after clean(): what has just gone were clean ones."""
    if now() is not None:
        try:
            _now.look(clean_first=True)
        except Exception:  # noqa: BLE001
            log.exception("[LAWLESS] the marks could not follow")


def put_down() -> None:
    """HOOK item_moves.drop, storage.put: what has just gone is lawless again when it comes back."""
    if now() is not None:
        try:
            _now.look(remember=True)
        except Exception:  # noqa: BLE001
            log.exception("[LAWLESS] the marks could not follow")


def icon(entity: int) -> dict:
    """HOOK inventory.Bag._container_values: more members of the stack. No look here: a message is being written."""
    if not _on(ICON) or (part := now()) is None:
        return {}
    n = part.of(entity)
    return {"TEMP_LawlessCount": float(n)} if n > 0 else {}


# --- the marks ----------------------------------------------------------------------------------------------------------
class Marks:
    """The marks of the player of one join."""

    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self.marks: dict[int, float] = {}                # item thing -> how many of it are lawless
        self.seen: dict[int, tuple] | None = None        # item thing -> (key, count) at the last look; None: none yet
        self.loose: dict[str, float] = {}                # key -> lawless ones that lie somewhere
        self.rows: list = []                             # out of the file: [where, slot, key, count], until the things have their places
        self.began = self.world.clock
        self.told = self.sign = False

    def here(self) -> bool:
        return getattr(self.server, PART, None) is self

    def held(self) -> list[tuple]:
        """[(where, slot, thing, key, count)] of all the player has."""
        from . import equipment, inventory, weapons
        out, bag, worn, anim = [], self.world.bag, equipment.now(), getattr(self.server, "body_anim", None)
        for slot, (entity, key, count) in (bag.slots.items() if bag is not None else ()):
            out.append(("bag", slot, entity, key, count))
        if worn is not None:
            out += [("worn", slot, entity, key, 1.0) for slot, (entity, key) in worn.worn.items()]
            out += [("pouch:" + slot, n, *stack) for slot, pouch in worn.pouches.items() for n, stack in pouch.slots.items()]
        slots, things = getattr(anim, "slots", None) or {}, getattr(anim, "entity", None) or {}
        if slots:
            item_of = _items_of_weapons(inventory.ITEMS, weapons.weapon_of)
            out += [("hand", n, things[n], item_of.get(key, key), 1.0) for n, key in slots.items() if n in things]
        out += [("coming", n, *row) for n, row in enumerate(getattr(getattr(self.server, "giver", None), "waiting", None) or ())]
        return out

    def of(self, entity: int) -> float:
        """How many are lawless of this thing, as it was at the last look."""
        key, count = (self.seen or {}).get(entity, ("", 0.0))
        return count if key == lawless.TOKEN else min(self.marks.get(entity, 0.0), count)

    # -- following what the player has --
    def look(self, clean_first: bool = False, remember: bool = False) -> float:
        """Compares what he has with the last look. -> how many were newly marked."""
        held = self.held()
        have = {entity: (key, float(count)) for _, _, entity, key, count in held}
        if self.rows:
            self._resolve(held)
        if self.seen is None or self.world.clock - self.began < SETTLES:
            self.seen = have                             # what he brings from before is not new: its marks are in the file
            return 0.0
        before, self.seen = self.seen, have
        gone, came = {}, {}                              # key -> [lawless, clean] that left a stack; [(thing, how many)] that came
        for entity in {*before, *have}:
            key, was = before.get(entity, ("", 0.0))
            new_key, is_ = have.get(entity, ("", 0.0))
            if key and new_key and key != new_key:       # a number that was dealt again
                gone.setdefault(key, [0.0, 0.0])
                gone[key][0] += self.marks.pop(entity, 0.0)
                key, was = new_key, 0.0
            key = key or new_key
            if key == lawless.TOKEN or key in NEVER:
                continue
            if is_ < was:
                bad = min(self.marks.get(entity, 0.0), was)
                off = min(bad, was - is_)                # READ: the marked ones first
                self._set(entity, bad - off)
                row = gone.setdefault(key, [0.0, 0.0])
                row[0], row[1] = row[0] + off, row[1] + was - is_ - off
            elif is_ > was:
                came.setdefault(key, []).append((entity, is_ - was))
        new, active = 0.0, lawless.active()
        for key, rows in came.items():
            pool, more = gone.setdefault(key, [0.0, 0.0]), sum(n for _, n in rows)
            moved_bad = min(pool[0], more)
            moved_clean = min(pool[1], more - moved_bad)
            fresh = more - moved_bad - moved_clean
            again = fresh if active else min(fresh, self.loose.get(key, 0.0))
            self._loose(key, -min(fresh, self.loose.get(key, 0.0)))
            pool[0], pool[1] = pool[0] - moved_bad, pool[1] - moved_clean
            left = moved_bad + again
            new += again
            for entity, n in rows:
                mine = min(left, n)
                self._set(entity, self.marks.get(entity, 0.0) + mine)
                left -= mine
        for key, (bad, _) in gone.items():
            if bad > 0 and clean_first:                  # clean ones went: the marks go to the others of the kind
                for entity, (k, count) in have.items():
                    room = min(bad, count - self.marks.get(entity, 0.0)) if k == key else 0.0
                    if room > 0:
                        self._set(entity, self.marks.get(entity, 0.0) + room)
                        bad -= room
            elif bad > 0 and remember:
                self._loose(key, bad)
        for entity in [e for e in self.marks if e not in have]:
            del self.marks[entity]
        if new:
            log.info("[LAWLESS] %g things are marked, %g in all", new, sum(self.marks.values()))
        return new

    def _set(self, entity: int, count: float) -> None:
        before = self.marks.get(entity, 0.0)
        if count > 0:
            self.marks[entity] = count
        else:
            self.marks.pop(entity, None)
        if before != max(count, 0.0) and _on(ICON):
            self._changed()

    def _loose(self, key: str, more: float) -> None:
        left = self.loose.pop(key, 0.0) + more
        if left > 0:
            self.loose[key] = left

    def _changed(self) -> None:
        if getattr(self.server, "panels", None) is not None:
            self.server.panels.version += 1

    def _resolve(self, held: list) -> None:
        """The marks out of the file to the things: by the place, and what is left when all have settled by the kind."""
        late, wait = self.world.clock - self.began >= SETTLES, []
        for where, slot, key, count in self.rows:
            same = [row for row in held if row[3] == key and (late or (row[0] == where and str(row[1]) == str(slot)))]
            for _, _, entity, _, there in same:
                n = min(count, there - self.marks.get(entity, 0.0))
                if n > 0:
                    self._set(entity, self.marks.get(entity, 0.0) + n)
                    count -= n
            if count > 0 and not late:
                wait.append([where, slot, key, count])
        self.rows = wait

    # -- four times a second --
    def step(self) -> None:
        if not self.here():
            return
        self.world.at(self.world.clock + STEP, self.step)
        if now() is not self or self.world.player is None:
            return
        try:
            new, active = self.look(), lawless.active()
            if active != self.sign:
                self.sign = active
                self.told = self.told and active
                if _on(SIGN):
                    (getattr(self.server.panels, "_changed", None) or self._changed)()
            if new and active and not self.told:
                self.told = True
                self.hint("Lawless: bring it home, or a death here takes it" if self._at_home() is not None else
                          "Lawless: a death here takes it")
            if not active and (self.marks or self.loose) and not lawless.at(self.world.player.position) and self._at_home() is not False:
                # (still in the land and not lawless: the first seconds after a join, no reason to have it for nothing)
                many = sum(self.marks.values())
                self.marks.clear()
                self.loose.clear()
                self._changed()
                if many:
                    log.info("[LAWLESS] %g things are the player's own now", many)
                    self.hint("What you brought is yours now: not lawless any more")
        except Exception:  # noqa: BLE001 - said each time, and the world goes on
            log.exception("[LAWLESS] a look at the marks failed")

    def _at_home(self) -> bool | None:
        """Is the player on his claim? None: that is not asked (the older rule, or nothing can be claimed here)."""
        building = getattr(getattr(getattr(self.server, "trade", None), "placing", None), "building", None)
        if rule() == "out" or building is None:
            return None
        return building.claim_at(*self.world.player.position[:2]) is not None

    @staticmethod
    def hint(text: str) -> None:
        from . import hud_status
        hud_status.hint(text)

    # -- what the player asks --
    def words(self) -> list[tuple[str, float]]:
        """[(name, how many)] of what is marked now, without Contraband."""
        from .trade import name_of
        self.look()
        out: dict[str, float] = {}
        for entity, n in self.marks.items():
            key = self.seen.get(entity, ("",))[0]
            if key and n > 0:
                out[name_of(key)] = out.get(name_of(key), 0.0) + n
        return sorted(out.items())

    def way_out(self) -> str:
        return "Out of lawless land they are yours." if self._at_home() is None else "On your own land they are yours."

    # -- a death --
    def lost(self) -> list:
        """The Parts (lost_gear.py) of all that is marked. Each is taken in its own moment, or stays."""
        if not lawless.active():                         # READ: InLootableByOthers
            return []
        self.look()
        held, out = self.held(), []
        worn_bad = {row[1] for row in held if row[0] == "worn" and self.of(row[2]) > 0}
        for where, slot, entity, key, count in sorted(held, key=lambda r: {"bag": 0, "worn": 2, "hand": 3, "coming": 4}.get(r[0], 1)):
            n = self.of(entity)
            if where.startswith("pouch:"):
                if self._is_satchel(where[6:]) and not (where[6:] in worn_bad and lawless.rule("satchel")):
                    continue                             # READ 54 to 56: a satchel that is lawless itself keeps nothing
                n = count if where[6:] in worn_bad else n        # READ: a marked bag goes with all that is in it
            if n > 0 and where != "coming":
                out += self._parts(where, slot, entity, key, count, min(n, count))
        return out

    @staticmethod
    def _is_satchel(slot: str) -> bool:
        from . import equipment
        worn = equipment.now()
        return worn is not None and worn.worn.get(slot, (0, ""))[1] == lawless.SATCHEL

    def _parts(self, where: str, slot, entity: int, key: str, count: float, n: float) -> list:
        from . import equipment, loot
        from .lost_gear import Part
        extras, wear, state = {}, loot.wear_keeper(self.world), {"gone": False}
        row = wear.state.get(entity) if wear is not None else None
        if row is not None and wear.most(key) > 0:
            extras = {"worn": row["now"] / wear.most(key)}
        from . import gear
        extras = gear.with_extras(entity, key, extras)
        keeper = getattr(self.server, "weapon_mods", None)
        mods = list(getattr(keeper, "on", {}).get(entity, ()))

        def take():
            now_ = next((r for r in self.held() if r[2] == entity), None)
            if now_ is None or now_[:2] != (where, slot) or now_[3:] != (key, count):
                raise ValueError("it is not there any more")
            if where == "bag":
                from .trade import take_out
                take_out(self.world.bag, {slot: n})
            elif where == "worn":
                self._take_off(equipment.now(), slot, entity)
            elif where == "hand":
                self._out_of_the_hand(slot)
            else:
                pouch = equipment.now().pouches[where[6:]]
                if n < count:
                    pouch.slots[slot] = (entity, key, count - n)
                else:
                    del pouch.slots[slot]
                    pouch.locked.discard(slot)
            state["gone"], lay = True, self.loose.get(key, 0.0)
            if n >= count and wear is not None:
                wear.forget(entity)
            if mods:
                self._bare(keeper, entity)
            self.look(remember=True)
            if key == lawless.TOKEN:
                self.loose.pop(key, None)
            else:                                        # also what was clean in a marked bag comes back as lawless
                self.loose[key] = max(self.loose.get(key, 0.0), lay + n)
            self._changed()

        def with_it():
            if not state["gone"]:
                raise ValueError("the weapon stays")
        return [Part(key, n, take, extras), *(Part(mod, 1.0, with_it) for mod in mods)]

    @staticmethod
    def _bare(keeper, entity: int) -> None:
        for index in reversed(range(len(keeper.on.pop(entity)))):
            try:
                keeper._unshow(entity, index)
            except Exception as ex:  # noqa: BLE001 - only the picture of the mod
                log.warning("[LAWLESS] a mod is still shown: %s", ex)

    @staticmethod
    def _take_off(worn, slot: str, entity: int) -> None:
        if slot in worn.pouches and worn.pouches[slot].slots:
            raise ValueError("the bag still holds something")
        del worn.worn[slot]
        if worn.pouches.pop(slot, None) is not None and worn.on_pouch:
            worn.on_pouch(entity, None)
        worn._told()

    def _out_of_the_hand(self, slot: int) -> None:
        anim = self.server.body_anim                     # as throwing.throw_held; the thing leaves the game by itself (Giver._tidy)
        if anim.slot == slot or anim.wanted == slot:
            anim.select(0)
            anim.slot, anim._stow_until = 0, 0.0
        for table in (anim.slots, anim.rounds, getattr(anim, "loaded", {})):
            table.pop(slot, None)
        anim.version += 1

    # -- saving: the character's --
    def dump(self) -> dict:
        self.look()
        rows = [[where, slot, key, self.of(entity)] for where, slot, entity, key, _ in self.held()
                if key != lawless.TOKEN and self.of(entity) > 0]
        return {"at": rows + [list(row) for row in self.rows], "loose": dict(self.loose)}

    def load(self, saved) -> None:
        saved = saved if isinstance(saved, dict) else {}
        self.rows = [[str(where), slot, str(key), float(n)] for where, slot, key, n in saved.get("at") or () if float(n) > 0]
        self.loose = {str(key): float(n) for key, n in (saved.get("loose") or {}).items() if float(n) > 0}


def lost(server) -> list | None:
    """HOOK lawless._lost: all that a death takes here; None: the switch is off, the rule from before."""
    part = now()
    return None if part is None or part.server is not server else part.lost()


def joined(server) -> Marks | None:
    """Once for each join (ds/server.py, by name)."""
    global _now
    _now = None
    if not rule() or lawless.now() is None:
        return None
    from . import progress_save
    _now = made = server.lawless_marks = Marks(server)
    kept = progress_save.keep(progress_save.character_register(server), PART, made.dump, made.load)
    server.world.at(server.world.clock + STEP, made.step)
    log.info("[LAWLESS] what is picked up in lawless land is marked (%s)%s", rule(), "" if kept else "; not saved (no saved game)")
    return made


# --- the game's own sign, never sent --------------------------------------------------------------------------------------
# NOT BUILT: the warning before one is lawless (WBP_PvPWarning, states 8 to 12: they need the moving value TransitionChaser).
def body_scripts(extra: str) -> str:
    """HOOK panels.HudPanels.body_scripts: script 397 beside the HUD's, at the end."""
    if not (_on(SIGN) and rule()) or not extra.strip() or str(PVP) in {item.strip().partition(":")[0] for item in extra.split(",")}:
        return extra
    return f"{extra},{PVP}"


def live_state(netid: int, state: dict, entity: int = 0, instances: dict | None = None) -> dict | None:
    """HOOK panels.HudPanels.live_state."""
    if netid != PVP or not (_on(SIGN) and rule()) or state.get("var_members") != PVP_MEMBERS or state.get("branch_bits") != 26:
        return None
    on, values = lawless.active(), dict(state.get("var_values") or {})
    values.update({PVP_ACTIVE: on, PVP_DESIRE: on})
    for member in (PVP_WIDGET, PVP_HEADER):              # gone with the sign
        values.pop(member, None)
    own = (instances or {}).get(PVP)
    if on and entity and own is not None:                # as buffs.py writes the same two (SEEN)
        from .producer import NodeHandle
        values.update({PVP_WIDGET: NodeHandle(entity, own, SIGN_NODE), PVP_HEADER: NodeHandle(entity, own, HEADER_NODE)})
    return dict(state, branch_value=PVP_BITS if on else 0, var_values=values)
