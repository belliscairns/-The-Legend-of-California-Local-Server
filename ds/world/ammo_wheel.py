"""Choosing the kind of ammunition with R (swarm 14, worker 13, 25 December 2026). OFF BY DEFAULT. NOTHING HERE WAS IN A GAME.

  ALTA_AMMO_KEY=1      R held: choose a kind. The mouse wheel (or the left button) goes to the next kind; the line under the
                       compass says which; R let go loads it. R tapped reloads as before, when it is let go. No new form
                       for the game: the server's own keys and the line that is there already (red_message.py).
  ALTA_AMMO_WHEEL=1    that, and the game's own wheel is shown while R is held; the mouse chooses. Try it only after
                       ALTA_EMOTES=wheel (the same wheel) was seen to work.
Both need ALTA_AMMO=1.

HOW THE GAME DOES IT (READ DR_Lib_PlayerWeapons.txt, all of it on the player's body):
- Part Proxy2, "Reload": [2] R (IA_Reload) goes down; [3] with something loaded or anything that fits; [4] after 0.25 s [5]
  ShowAmmoSelectorInterface (part Proxy3) stays as long as R is down. On R up: another kind than the selected one empties the
  gun into the backpack and loads the new kind; "Unload" empties it; else a plain reload. So the game reloads when R goes UP.
- Proxy3: the wheel WBP_MultiSelectionWheel at AWS_HUD_MultiSelector with one WBP_MultiSelectionWheel_Ammo for each kind
  that is carried or loaded, by tier, and "Unload" straight down. Its widgets say Selected, Deselected and
  SelectAmmoImmediatelyRequested (a click), and that is all the game tells: there is no message "this kind" on release.

THE WHEEL AS IT IS SENT: root 716 (recorded: 6 bits, 2 variables), Proxy3 and one EachAvailableAmmo for each kind (recorded
layouts, their numbers announced), the lists as entities (mail_window.entity_copies). NOT SENT: the record of the chosen kind
(STU_DCRWithEntityID: its type was never read), so no slot of a kind lights up by the server's word; the line says the kind. The
number beside a kind comes from the player's storage on the game's side and may be 0. UNKNOWN: whether R still reaches the server
while the wheel has the focus. If not, the hold ends at once and R only reloads.

OURS: the mouse wheel and the left button; a bow is never unloaded alone (it would take the next arrow by itself at once)."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.ammo_wheel")

KEY_SWITCH, WHEEL_SWITCH = "ALTA_AMMO_KEY", "ALTA_AMMO_WHEEL"
HOLD = 0.25                                              # READ Proxy2 [4]
UNLOAD = "unload"
FIRST_WORD, LAST_WORD = 27340, 27369                     # the numbers of our lines: not out of red_message's own 49
# --- the game's wheel ---
_PATH = "/Game/Alta/Gameplay/Core/ScriptLibraries/DR_Lib_PlayerWeapons.DR_Lib_PlayerWeapons:RootScript"
ROOT, WHEEL, SLOT = 716, 27330, 27331
PATHS = {ROOT: _PATH + "_Compiled", WHEEL: _PATH + "_Proxy3_Compiled", SLOT: _PATH + "_EachAvailableAmmo_Compiled"}
SHAPES = {ROOT: (6, 2), WHEEL: (8, 7), SLOT: (2, 4)}     # branch bits, variables (MEASURED, data/script_state.json)
ROOT_AT, WHEEL_AT, SLOT_AT = 21270, 21271, 21272         # instances on the body; at most 4 kinds fit a gun: up to 21275
W_AVAILABLE, W_ALL, W_MAIN, W_RETICLE, W_WEAPON, W_UNLOAD = 1, 2, 3, 4, 5, 6
W_EACH_STATE, W_UNLOAD_STATE, W_MAIN_STATE, W_RETICLE_STATE, W_NODES = 3, 4, 5, 6, 14
W_IN, W_SOME = 1 << 0, 1 << 1                            # the link of a started part; [2] there is a kind
S_IN_GUN, S_ENTITY, S_IN, S_WIDGET_STATE = 1, 3, 1 << 0, 2
SELECTED, DESELECTED, NOW = "Selected", "Deselected", "SelectAmmoImmediatelyRequested"
HUD = 279


def on() -> bool:
    return switches.on(KEY_SWITCH) or switches.on(WHEEL_SWITCH)


class Pick:
    """R is down with a gun in the hand."""

    def __init__(self, anim, clock: float) -> None:
        self.slot, self.since = anim.slot, clock
        self.kinds: list[str] = []                       # empty until the hold is long enough; then the choices, UNLOAD last
        self.mark = 0
        self.moved = False                               # the player chose; else R only reloads

    @property
    def open(self) -> bool:
        return bool(self.kinds)


def _can(anim) -> bool:
    key = anim.slots.get(anim.slot, "")
    return bool(anim.held and anim.held.rounds and anim.ready and not anim.reload and anim._counts_ammo(key))


def choices(anim) -> list:
    """READ Proxy3 [1]: the kinds that are carried, and the one that is loaded, by tier; then Unload."""
    from .weapons import FITS
    inside = _inside(anim)
    kinds = [kind for kind in FITS.get(anim.slots.get(anim.slot, ""), ()) if anim.spare(kind) or kind == inside]
    return kinds + [UNLOAD] if inside and not anim.held.loads_itself else kinds


def _inside(anim) -> str:
    return anim.loaded.get(anim.slot, "") if anim.rounds.get(anim.slot) else ""


# --- the keys ------------------------------------------------------------------------------------------------------------
def keys(anim, held, pressed, buttons, in_window: bool):
    """HOOK: weapons.WeaponAnimation.feed_input. -> (pressed, buttons) for the rest of it; the same two while it is off."""
    if not on():
        return pressed, buttons
    try:
        return _keys(anim, held, pressed, buttons, in_window)
    except Exception:  # noqa: BLE001 - a key must not end the player's input
        log.exception("[AMMO] the key could not be answered")
        anim.ammo_pick = None
        return pressed, buttons


def _keys(anim, held, pressed, buttons, in_window: bool):
    from .weapons import FIRE, NEXT_SLOT, PREVIOUS_SLOT, RELOAD
    pick, now = getattr(anim, "ammo_pick", None), anim.clock()
    if pick is not None and (in_window or anim.slot != pick.slot or anim.wanted != pick.slot or anim.reload):
        return _drop(anim, pressed, buttons)             # a window, another weapon: nothing is chosen
    if pick is None:
        if in_window or RELOAD not in pressed or not _can(anim) or not choices(anim):
            return pressed, buttons                      # as before: also "no ammunition" is said at once
        anim.ammo_pick = pick = Pick(anim, now)
        pressed = pressed - {RELOAD}
    if RELOAD not in held:
        anim.ammo_pick = None
        _changed(anim)
        if FIRE in held:
            anim._trigger_used = True                    # the button chose: it does not shoot as well
        _let_go(anim, pick)
        return pressed, buttons
    if not pick.open and now - pick.since >= HOLD:
        pick.kinds = choices(anim)
        want = _inside(anim) or anim.ammo_for(anim.slot)[0]
        pick.mark = pick.kinds.index(want) if want in pick.kinds else 0
        _say(anim, pick)
        _changed(anim)
    if pick.open:
        step = (NEXT_SLOT in pressed) + (FIRE in pressed) - (PREVIOUS_SLOT in pressed)
        if step and len(pick.kinds) > 1:
            pick.mark, pick.moved = (pick.mark + step) % len(pick.kinds), True
            _say(anim, pick)
            _changed(anim)
        return pressed - {NEXT_SLOT, PREVIOUS_SLOT, FIRE}, [b for b in buttons if b != FIRE]
    return pressed, buttons


def _drop(anim, pressed, buttons):
    anim.ammo_pick = None
    _changed(anim)
    return pressed, buttons


def _let_go(anim, pick: Pick) -> None:
    if not pick.open or not pick.moved:
        anim._start_reload(asked=True)
        return
    take(anim, pick.kinds[pick.mark])


def take(anim, kind: str) -> bool:
    """READ Proxy2 after R up: another kind empties the gun first; Unload only empties it."""
    inside = _inside(anim)
    if kind != UNLOAD and not anim.spare(kind) and kind != inside:
        anim._start_reload(asked=True)                   # it left the backpack while R was down
        return False
    if inside and kind != inside and not unload(anim):
        return False
    if kind != UNLOAD:
        anim.ammo_choice[anim.slots[anim.slot]] = kind
        if anim.spare(kind) or kind != inside:
            anim._start_reload(asked=True)
    log.info("[AMMO] %s: %s", anim.slots[anim.slot], kind)
    return True


def unload(anim) -> bool:
    """The rounds in the gun go back into the backpack. No room, or no backpack to give to: they stay in the gun."""
    give, kind, count = getattr(anim, "give_rounds", None), _inside(anim), anim.rounds.get(anim.slot, 0)
    if not kind:
        return True
    try:
        if give is None:
            raise ValueError("there is no backpack to put them in")
        give(kind, count)                                # raises before anything has moved when there is no room
    except Exception as ex:  # noqa: BLE001
        log.info("[AMMO] %d %s stay in the gun: %s", count, kind, ex)
        _line("No room for the rounds in the gun")
        return False
    anim.rounds[anim.slot] = 0
    anim.loaded.pop(anim.slot, None)
    return True


# --- the line ------------------------------------------------------------------------------------------------------------
def words(kind: str) -> str:
    from .weapons import _name
    return "Let R go: unload" if kind == UNLOAD else f"Let R go: {_name(kind)}"


def _say(anim, pick: Pick) -> None:
    if len(pick.kinds) == 1:
        _line(f"Only {words(pick.kinds[0])[10:]}")
    else:
        _line(words(pick.kinds[pick.mark]))


def _line(text: str) -> None:
    from . import producer, red_message
    from .hud_status import plain
    text = plain(text)
    if text not in red_message._numbers:                 # one of our own numbers, so that the red lines keep theirs
        used = set(red_message._numbers.values())
        free = next((n for n in range(FIRST_WORD, LAST_WORD + 1) if n not in used and n not in producer.ANNOUNCED), None)
        if free is not None:
            red_message._numbers[text] = free
    if red_message._now is not None:
        red_message._now.told.pop(text, None)            # the same kind again is told again
    red_message.say(text)


# --- the game's wheel ----------------------------------------------------------------------------------------------------
def _changed(anim) -> None:
    show = getattr(anim, "ammo_shown", None)
    if show is not None:
        show.look()


def _shape(number: int) -> dict | None:
    from . import producer, script_state
    return script_state.state_for(producer.ds_asset_id(PATHS[number]), producer.DS_SYNC_SIMULATED)


def why_not() -> str:
    from . import producer, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    if len(sim.ADIC_RECORDS) <= ROOT or sim.ADIC_RECORDS[ROOT] != producer.ds_asset_id(PATHS[ROOT]):
        return f"number {ROOT} is another script"
    for number, want in SHAPES.items():
        shape = _shape(number)
        if not shape or (shape.get("branch_bits"), shape.get("var_members")) != want:
            return f"script {number} has another layout"
    return ""


class Shown:
    """The wheel of one join: on the body only while R is held."""

    def __init__(self, server, anim) -> None:
        self.server, self.world, self.anim = server, server.world, anim
        self.up: tuple | None = None                     # (the kinds, an item of the backpack for each, the gun's own item)
        self.failed = False
        self.shut = 0.0                                  # when it was up last

    def over(self) -> None:
        self.up = None
        self._announced(False)

    def look(self) -> None:
        pick = getattr(self.anim, "ammo_pick", None)
        want = self._things(pick) if pick is not None and pick.open and not self.failed else None
        if want is not None and self.up is None and not self._room(want):
            want = None
        if want is None and self.up is None:
            return
        self.up = want
        if want is not None and not self._announced(True):
            self.up, self.failed = None, True
            log.warning("[AMMO] no wheel: an announced number is taken")
        self.server.panels.version += 1
        if self.up is None:
            self.shut = at = self.world.clock
            self.world.at(at + 5.0, lambda: self.up is None and self.shut == at and self._announced(False))

    def _things(self, pick: Pick) -> tuple | None:
        """The kinds that lie in the backpack: a slot names a thing of the game. A kind that is only in the gun has none."""
        items = {}
        for _at, (entity, key, _count) in sorted(self.anim.bag.slots.items()):
            items.setdefault(key, entity)
        kinds = [k for k in pick.kinds if k in items][:4]
        return (kinds, [items[k] for k in kinds], self.anim.entity.get(pick.slot, 0)) if kinds else None

    @staticmethod
    def _announced(yes: bool) -> bool:
        from . import producer
        for number in (WHEEL, SLOT):
            what = producer.ds_asset_id(PATHS[number])
            if yes and producer.ANNOUNCED.setdefault(number, what) != what:
                return False
            if not yes and producer.ANNOUNCED.get(number) == what:
                del producer.ANNOUNCED[number]
        return True

    def bits(self, up: tuple) -> int:
        from . import producer
        return producer.encode_ds_payload(self.parts(3, up), 2).num_bits + 2 * 112

    def _room(self, up: tuple) -> bool:
        room, used = getattr(self.world, "room_bits", None), getattr(self.world, "used_bits", None)
        ok = room is None or not callable(used) or self.bits(up) <= room - used()
        if not ok:
            log.info("[AMMO] no wheel: the messages have no room for it; the line says the kind")
        return ok

    def parts(self, body: int, up: tuple | None = None) -> list:
        from .inventory import EntityRef, ListOf
        from .mail_window import entity_copies
        from .producer import DS_NODES, NodeHandle
        kinds, items, gun = up or self.up
        pick, inside = getattr(self.anim, "ammo_pick", None), _inside(self.anim)
        DS_NODES.setdefault(WHEEL, W_NODES)              # so that the server's own reader can read the list back
        listed = ListOf(*(EntityRef(e) for e in items))
        values = {W_AVAILABLE: listed, W_ALL: listed, W_MAIN: NodeHandle(body, WHEEL_AT, W_MAIN_STATE),
                  W_RETICLE: NodeHandle(body, WHEEL_AT, W_RETICLE_STATE)}
        if gun:
            values[W_WEAPON] = EntityRef(gun)
        if pick is not None and pick.open and pick.kinds[pick.mark] == UNLOAD:
            values[W_UNLOAD] = True
        copies = [(SLOT_AT + n, entity) for n, entity in enumerate(items)]
        out = [(ROOT_AT, ROOT, dict(_shape(ROOT), branch_value=0)),
               (WHEEL_AT, WHEEL, dict(_shape(WHEEL), parent=ROOT_AT, branch_value=W_IN | W_SOME, nodes=W_NODES,
                                      custom_data={W_EACH_STATE: entity_copies(copies)}, var_values=values))]
        for (at, entity), kind in zip(copies, kinds):
            told = {S_ENTITY: EntityRef(entity)}
            if kind == inside:
                told[S_IN_GUN] = float(self.anim.rounds.get(self.anim.slot, 0))
            out.append((at, SLOT, dict(_shape(SLOT), parent=WHEEL_AT, branch_value=S_IN, var_values=told)))
        return out

    def click(self, instance: int, state: int, event: str) -> bool:
        """An event of a slot's widget (READ EachAvailableAmmo [5] to [9], Proxy3 [9] to [13])."""
        anim, pick = self.anim, getattr(self.anim, "ammo_pick", None)
        if self.up is None or pick is None or event not in (SELECTED, DESELECTED, NOW):
            return False
        n = instance - SLOT_AT
        if instance == WHEEL_AT and state == W_UNLOAD_STATE:
            kind = UNLOAD
        elif state == S_WIDGET_STATE and 0 <= n < len(self.up[0]):
            kind = self.up[0][n]
        else:
            return False
        if kind not in pick.kinds:
            return True                                  # Unload with nothing to unload
        if event == DESELECTED:
            if pick.kinds[pick.mark] == kind:
                pick.moved = False                       # nothing is chosen: R only reloads
            return True
        pick.mark, pick.moved = pick.kinds.index(kind), True
        if event == NOW:
            anim.ammo_pick = None
            from .weapons import FIRE
            if FIRE in anim._buttons:
                anim._trigger_used = True                # the click chose: it does not shoot as well
            take(anim, kind)
        else:
            _say(anim, pick)
        self.look()
        return True


# --- the hooks -----------------------------------------------------------------------------------------------------------
def joined(server) -> Shown | None:
    """At each join, by name in ds/server.py _join_windows."""
    anim = getattr(server, "body_anim", None)
    old = getattr(server, "ammo_shown", None)
    if old is not None:
        old.over()
    server.ammo_shown = None
    if not on() or anim is None or not hasattr(anim, "ammo_choice"):
        return None
    anim.ammo_pick, anim.ammo_shown = None, None
    giver = getattr(server, "giver", None)
    anim.give_rounds = giver.give if giver is not None else None
    log.info("[AMMO] R held chooses the kind of ammunition")
    if not switches.on(WHEEL_SWITCH) or not getattr(server, "panels", None):
        return None
    why = why_not()
    if why:
        log.warning("[AMMO] no wheel: %s", why)
        return None
    server.ammo_shown = anim.ammo_shown = shown = Shown(server, anim)
    server.panels.ammo_shown = shown                     # the window registry asks feed_click with it
    return shown


def feed_click(panels, instance: int, state: int, event: str) -> bool:
    """HOOK: the click chain of window_registry.py. Never raises."""
    shown = getattr(panels, "ammo_shown", None)
    try:
        return shown is not None and shown.click(instance, state, event)
    except Exception:  # noqa: BLE001
        log.exception("[AMMO] the wheel")
        return False


def with_parts(server, instances: list, body: int) -> list:
    """HOOK: ds/server.py, wire_instances: the same list unless the wheel is up. Never raises."""
    shown = getattr(server, "ammo_shown", None)
    if shown is None or shown.up is None:
        return instances
    try:
        nets = {row[1] for row in instances}
        if HUD not in nets or ROOT in nets:
            return instances
        return sorted([*instances, *shown.parts(body)], key=lambda row: row[0])
    except Exception as ex:  # noqa: BLE001 - the body comes first
        log.error("[AMMO] the wheel is left out: %s: %s", type(ex).__name__, ex)
        shown.up, shown.failed = None, True
        return instances
