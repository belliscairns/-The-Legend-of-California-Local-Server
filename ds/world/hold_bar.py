"""Holding F: the game's own seconds without losing a tap, and the game's own bar that fills meanwhile (25 December 2026).

  ALTA_HOLD_COUNTS=1   F counts after the game's own seconds (a plant 0.3, a chest 0.25, a body 0.5, a lost gear box 4), and a tap is enough: what
                       takes longer goes on by itself, as in the game (prompts.Aim._goes_on). Needs ALTA_PROMPTS. ALTA_F_HOLD=1 alone is the strict way that lost the taps.
  ALTA_HOLD_BAR=1      the game's bar while a lost gear box is being opened (needs its button, ALTA_COFFIN_PROMPT, and ALTA_HOLD_COUNTS).
                       Needs ALTA_PROMPTS and the HUD. NOT SEEN IN A GAME YET.
Off: every byte is as before. On: also as before until F is held for SHOW_AFTER seconds.

WHAT THE GAME DOES (READ, emulator_out/swarm4/game-side/reader/out/DR_IInteractableDefault.txt, script 10 of every thing one can use):
state [17] lets ProgressChaser run while F is held, [18] is true at DurationMax, action [36] sets it back when F is let go. State [20] (bit 19)
"if !HideProgressBar && IsBeingInteractedWith && DurationMax > 0" runs [21] for each of the Interactors: the part RootScript_EachInteractor on
the PLAYER, whose one state [0] puts W_ProgressBar into the HUD's place for such bars, with the text, the chaser and the seconds.
HideProgressBar is TRUE for all that is harvested (DR_Component_Harvestable [2]: plants, sticks, skinning), for bodies, doors, horses and
ordinary chests. So the real game shows NO filling bar at a pick-up. It shows one at a lost gear box (DR_DeathBox, 4 s), a bed, a revive.
So it is here: none while an animal is skinned.

HOW IT IS SENT: script 10 and its part on the player's BODY, as the shop window has the shopkeeper's scripts there (shop_window.py, PLAYED), the
part with its parent. NO note of its copy: state [21] is a "for each TARGET", which has no list of copies (shop_window.py, READ; PLAYED
without). The layouts of both are recorded (MEASURED, data/script_state.json: 42 members and 28 bits; none and 1). The part has no number in the dictionary: it is announced, for as long as it is used.
UNKNOWN: whether the HUD's place for the bar is found by the client (Self().HUDPanels.WidgetHandles.ProgressBarLayer). If not, nothing is drawn.

THE TAP (READ, DR_PlayerBody_Interact 45 and 17: "Latching is to handle duration-interacts that you don't have to hold"): a tap begins it and it goes
on by itself until its seconds are over; a hit, Escape or looking away breaks it off. So it is here for all that takes longer than TAP. OURS: what is
over in a moment does its work as the key comes up, 0.1 to 0.4 s too soon, also when he looks elsewhere by then."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.hold_bar")

COUNTS, BAR = "ALTA_HOLD_COUNTS", "ALTA_HOLD_BAR"
TAP = 0.5                                                # seconds: what takes no longer than this is done as the key comes up
SHOW_AFTER, WORTH = 0.2, 0.5                             # no bar for a tap, nor for what is over in a moment
THING, THING_SHAPE = 10, (42, 28)                        # members and bits in Simulated mode
PATH = "/Game/Alta/Gameplay/Core/Interfaces/DR_IInteractableDefault.DR_IInteractableDefault:RootScript_EachInteractor_Compiled"
PART_SHAPE = (0, 1)
SHOWS, LINKED = 1 << 19, 1                               # state [20]; the part's only state
PART_NUMBER, BOX_TEXT = 27000, 27001                     # announced: this file's numbers are 27000 to 27009
ON_BODY, ON_BODY_PART = 21200, 21201                     # script instances
TABLE = "GameUI"
TEXTS = {"box": "DR_DeathBox.ProgressBarText"}      # READ: the game's words for it
COLOURS = {"ProgressBarColorRed": 0.1, "ProgressBarColorGreen": 0.1, "ProgressBarColorBlue": 1.0, "ProgressBarColorAlpha": 1.0}   # READ: its start values
BITS = 1900                                              # what all of it takes of a message at most (MEASURED: tests/test_hold_bar.py)
FORGET = 5.0                                             # seconds after the end: then the numbers are not announced any more

_now: "Bar | None" = None
_last: "Bar | None" = None                               # the one that ended last


def counts() -> bool:
    return switches.on(COUNTS)


def shows() -> bool:
    return switches.on(BAR)


# --- the tap ------------------------------------------------------------------------------------------------------------
def tap(aim):
    """HOOK prompts.Aim._feed, when F is up. -> what the key was for (a thing's number, ("own", thing)) when its press must still
    be handed on; None: nothing was held back, or it takes longer and was broken off."""
    if aim.hold is None or not counts():
        return None
    what, since, passed = aim.hold
    if passed or not (isinstance(what, tuple) or what in aim.world.things):
        return None
    if aim.whole(what) > TAP:                            # it would have gone on by itself
        log.info("[HOLD] broken off after %.1f s", aim.world.clock - since)
        return None
    return what


# --- the bar ------------------------------------------------------------------------------------------------------------
class Bar:
    """One hold that shows its bar."""

    def __init__(self, server, of: tuple, seconds: float, since: float) -> None:
        self.server, self.world, self.of, self.seconds, self.since = server, server.world, of, seconds, since
        self._things = self.world.things                 # sim.new_game makes a new one: then this join is over
        frame = self.world.producer.frame_index
        self.frame = max(0, frame - round((self.world.clock - since) / 0.016))
        self.ended = -1e9                                # the clock when it went: use_bar.py asks

    def here(self) -> bool:
        return self.world.things is self._things and self.world.player is not None

    def rows(self, entity: int) -> list:
        from .challenge_window import GameText
        from .chaser import Chaser
        from .inventory import EntityRef, ListOf
        from . import script_state, sim
        me, key = EntityRef(entity), _key(self.of[0])
        names = {name: i for i, name in enumerate(script_state.variable_names(sim.ADIC_RECORDS[THING], 2))}
        values = {"InteractingText": GameText(3, key), "Interactors": ListOf(me), "Interactor": me, "RejectInteractors": ListOf(me),
                  "ProgressChaser": Chaser.running(self.frame, 0.0, 1.0), "DurationMax": float(self.seconds), "HideProgressBar": False,
                  "IsBeingInteractedWith": True, **COLOURS}
        thing = dict(_shape(THING), branch_value=SHOWS,
                     var_values={names[k]: v for k, v in values.items()})
        return [(ON_BODY, THING, thing), (ON_BODY_PART, PART_NUMBER, dict(_part_shape(), parent=ON_BODY, branch_value=LINKED, var_values={}))]


def _shape(netid: int) -> dict | None:
    from . import script_state, sim
    return script_state.state_for(sim.ADIC_RECORDS[netid], 2)


def _part_shape() -> dict | None:
    from . import producer, script_state
    return script_state.state_for(producer.ds_asset_id(PATH), 2)


def _key(kind: str) -> int:
    from .body_anim import dictionary_number
    own = dictionary_number(TEXTS[kind])
    return BOX_TEXT if own is None else own


def fits() -> str:
    """"" when the recorded layouts are what this file was written for; else what is different."""
    from . import script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    for shape, want in ((_shape(THING), THING_SHAPE), (_part_shape(), PART_SHAPE)):
        if not shape or (shape.get("var_members"), shape.get("branch_bits")) != want:
            return "a script of it has another layout"
    if len(script_state.variable_names(sim.ADIC_RECORDS[THING], 2)) != THING_SHAPE[0] or sim.ADIC_RECORDS[3] != TABLE:
        return "the names or the numbers are others"
    return ""


def _announce(kind: str) -> bool:
    """The game is told the numbers in the same message that uses them first. False: one of them means something else."""
    from . import producer
    want = {PART_NUMBER: producer.ds_asset_id(PATH)}
    if _key(kind) == BOX_TEXT:
        want[BOX_TEXT] = TEXTS[kind]
    if any(producer.ANNOUNCED.get(n, v) != v for n, v in want.items()):
        return False
    producer.ANNOUNCED.update(want)
    return True


def _unname(ended: Bar) -> None:
    """The numbers of the last bar go; one that was shown since has its own turn."""
    from . import producer
    if _now is None and _last is ended and producer.ANNOUNCED.get(PART_NUMBER) == producer.ds_asset_id(PATH):
        from . import use_bar                            # ALTA_USE_BAR: its bar names the same part
        if not use_bar.needs(PART_NUMBER, ended.world.clock):
            del producer.ANNOUNCED[PART_NUMBER]
        if producer.ANNOUNCED.get(BOX_TEXT) == TEXTS["box"]:
            del producer.ANNOUNCED[BOX_TEXT]


def _wanted(aim) -> tuple | None:
    """(what for, its seconds, since when) of a hold that goes on now."""
    if aim.down and aim.hold is not None and not aim.hold[2] and aim.hold[0] == aim.world.aimed:
        from . import coffin, prompts
        button = None if isinstance(aim.hold[0], tuple) else prompts.shown(aim.world, aim.hold[0])
        if button is not None and button.kind == coffin.KIND:
            return ("box", aim.hold[0]), aim.seconds(aim.hold[0]), aim.hold[1]
    return None


_broken = False                                          # it could not be made once: not tried 60 times a second


def follow(aim) -> None:
    """HOOK prompts.Aim.done: after every input. The bar comes and goes with the held key. Never raises."""
    global _now, _broken
    on = shows()
    if not on and _now is None:
        return
    try:
        want = _wanted(aim) if on and aim.world.player is not None else None
        if _now is not None:
            if want is not None and _now.of == want[0] and _now.since == want[2] and _now.here():
                return
            _end(_now)
        if want is None or _broken:
            return
        of, seconds, since = want
        held = aim.world.clock - since
        panels = getattr(aim.server, "panels", None)
        if held < SHOW_AFTER or seconds - held < WORTH or panels is None:
            return
        why = fits()
        if why:
            _broken = True
            log.warning("[HOLD] %s is left out: %s", BAR, why)
            return
        room = aim.world.room_bits
        if room is not None and aim.world.used_bits() + BITS > room:
            return                                       # no room: the hold works without a bar, and breaks off nothing
        if not _announce(of[0]):
            return
        _now = bar = Bar(aim.server, of, seconds, since)
        panels.version += 1
        aim.world.at(since + seconds + 0.5, lambda: _end(bar))      # no input comes any more (the player left): it goes all the same
        log.info("[HOLD] the bar: %s, %.1f s", of[0], seconds)
    except Exception as ex:  # noqa: BLE001 - the keys work without it
        _broken = True
        if _now is not None:
            _end(_now)
        log.error("[HOLD] no bar: %s: %s", type(ex).__name__, ex)


def _end(bar: Bar) -> None:
    global _now, _last
    if _now is not bar:
        return
    _now, _last = None, bar
    bar.ended = bar.world.clock
    panels = getattr(bar.server, "panels", None)
    if panels is not None:
        panels.version += 1
    bar.world.at(bar.world.clock + FORGET, lambda: _unname(bar))


def with_parts(instances: list, entity: int) -> list:
    """The body's script instances with the bar's two while it shows, else the same list. HOOK: ds/server.py, beside
    loot_panel.with_parts. Never raises."""
    if _now is None or not _now.here():
        return instances
    try:
        from . import producer
        if PART_NUMBER not in producer.ANNOUNCED or any(row[0] in (ON_BODY, ON_BODY_PART) for row in instances):
            return instances                             # a number the game was never told crashes it
        return sorted([*instances, *_now.rows(entity)], key=lambda row: row[0])
    except Exception as ex:  # noqa: BLE001
        log.error("[HOLD] the bar could not be written: %s: %s", type(ex).__name__, ex)
        return instances
