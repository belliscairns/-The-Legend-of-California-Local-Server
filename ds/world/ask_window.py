"""The game's own question in the middle of the screen: a text, two buttons and, when asked for, a field to type in (25 December 2026).

No switch of its own: it is only sent when one of the two that ask is switched on, both off by default: stable_panel.py
(ALTA_STABLE_PANEL=ask) and job_window.py (ALTA_JOB_ASK=1, Accept with a job running). NOT SEEN IN A GAME YET.

READ emulator_out/swarm4/game-side/reader/out/DR_SharedUIProcedures.txt: every "are you sure" of the game is the procedure ShowDialog of
ITF_IConfirmationDialog on the player: part 6101 with the texts, and for the player its part 7479 with the widget WBP_ConfirmationDialog in
the layer for popups (state 1; it needs no other widget). all_ITF.txt, ITF_UI_IConfirmationDialog: it answers OKPressed with what was typed,
or CancelPressed. The game's dialog takes the keys while it is there (WantsFocus).
HOW IT IS SENT (OURS): both parts on the player's body, in Simulated form, 6101 started by the part that asks (CALLERS) and 7479 by 6101, with
the link of a started part and "it was called" as their only bits, and the caller with the bits of its Power and of its call: the way the shop's
3800 and the horse window's 6270 are sent (PLAYED), and the same form as ranch_panel.py's. Nobody else is a caller: the HUD (279), which
this file named before, has no call of ShowDialog at all (READ), so an answer would go to a script that has no such state.
THE FIELD IS NOT SENT (NAME_HORSE): the only caller of that question is part 6915 on the horse, whose next states read variables of the
horse's own script (^MaxHorseNameChars). It is not on the body and cannot stand there, so ask() says no and /horse name stays the way.
Their texts are the game's own keys, announced while the question is there.
MEASURED (data/script_state.json, Simulated): 6101 = 8 bits, 16 members; 7479 = 7 bits, 1 member.
INFERRED, for a run to show: that no copy note of 6101's "for each" is needed; that what was typed comes with OKPressed as the word in quote marks, as the
chat box's "false" does (SEEN); that no other member is needed.

Numbers: script instances 21234 and 21235 on the body, announced 27110 to 27139."""
from __future__ import annotations

import json
import logging

from .. import switches  # noqa: F401 - the callers' switches are read by them

log = logging.getLogger("ds.ask_window")

ASK, BOX = 6101, 7479
SHAPES = {ASK: (8, 16), BOX: (7, 1)}                     # branch bits, members
ASK_AT, BOX_AT = 21234, 21235
MESSAGE, OK_TEXT, CANCEL_TEXT, FIELD_HINT, FIELD_TITLE, WIDGET, LONGEST, ENTITY, FIELD, WARNING = 0, 1, 2, 3, 4, 9, 10, 11, 12, 13
KINDS = {MESSAGE: (40, "14d394fa0"), OK_TEXT: (40, "14d394fa0"), CANCEL_TEXT: (40, "14d394fa0"), FIELD_HINT: (40, "14d394fa0"),
         FIELD_TITLE: (40, "14d394fa0"), WIDGET: (12, "14d394fa0"), LONGEST: (4, "14d447968"), ENTITY: (4, "14d394fa0"),
         FIELD: (1, "14d447728"), WARNING: (1, "14d447728")}
ASK_BITS, BOX_BITS, BOX_STATE = 1 << 0 | 1 << 1, 1 << 2, 1
OK, CANCELLED = "OKPressed", "CancelPressed"
ESCAPE, CANCEL = 31, 45                                  # button bits, as panels.py
LETTERS = 26.0                                           # READ: MaxStringLength

CONTENT, GAME = "Content", "GameUI"
_S = "DR_PlayerStables_Controller."
#             message, OK, cancel, (hint, title) of the field or None, the warning's look. READ in the script that asks each of them
MAKE_ACTIVE = (CONTENT, _S + "MakeActiveDialog.Message"), (CONTENT, _S + "DeleteHorseDialog.Yes"), (CONTENT, _S + "DeleteHorseDialog.No"), None, True
REMOVE = (CONTENT, _S + "DeleteHorseDialog.Message"), (CONTENT, _S + "DeleteHorseDialog.Yes"), (CONTENT, _S + "DeleteHorseDialog.No"), None, True
NAME_HORSE = ((GAME, "DR_Horse.NameDialog.Message"), (GAME, "General.ConfirmText"), (GAME, "General.CancelText"),
              ((GAME, "DR_Horse.NameDialog.HintText"), (GAME, "DR_Horse.NameDialog.Title")), False)
# READ DR_Lib_Jobs RootScript_Proxy0, states 13 and 14: Accept while another job runs. No UseWarningDisplay there.
_J = "DR_Lib_Jobs."
GIVE_UP_JOB = (CONTENT, _J + "CancelCurrentJobDialog.Message"), (CONTENT, _J + "Dialog.Yes"), (CONTENT, _J + "Dialog.No"), None, False
# Who asks: (script, its bits "Power" and "the call"). READ DR_PlayerStables_Controller RootScript_Proxy0, states 15 and 16, 19 and 20.
CALLERS = {MAKE_ACTIVE: (27100, 1 << 0 | 1 << 1), REMOVE: (27100, 1 << 6 | 1 << 7),      # 27100: stable_panel.UI
           GIVE_UP_JOB: (3988, 1 << 0 | 1 << 1)}                                         # job_window.MAIN, with ALTA_JOB_ASK
FIRST = 27110
WORDS = tuple(dict.fromkeys(word for q in (MAKE_ACTIVE, REMOVE, NAME_HORSE, GIVE_UP_JOB) for pair in (*q[:3], *(q[3] or ())) for word in pair))
NUMBERS = {word: n for n, word in enumerate(WORDS, FIRST)}

_now: "Asked | None" = None


class Asked:
    def __init__(self, server, question, done, cancelled) -> None:
        self.server, self.question, self.done, self.cancelled = server, question, done, cancelled
        self.world, self.panels = server.world, server.panels
        self.things, self.over = getattr(self.world, "things", None), self.panels.open       # the window it stands before
        self.bits = 0

    def here(self) -> bool:
        return (self.server.world is self.world and getattr(self.world, "things", None) is self.things
                and self.server.panels is self.panels and self.panels.open == self.over)


def _shape(netid: int) -> dict | None:
    from . import script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    if netid >= len(sim.ADIC_RECORDS) or not isinstance(sim.ADIC_RECORDS[netid], int):
        return None
    return script_state.state_for(sim.ADIC_RECORDS[netid], 2)


def fits() -> bool:
    """The recorded layouts are those this file was written for: a value of another kind crashes the game."""
    for netid, want in SHAPES.items():
        shape = _shape(netid)
        if shape is None or (shape.get("branch_bits"), shape.get("var_members")) != want:
            return False
    kinds = _shape(ASK).get("var_kinds") or []
    return len(kinds) == SHAPES[ASK][1] and all(tuple(kinds[m]) == kind for m, kind in KINDS.items())


def usable(server, question) -> bool:
    return question in CALLERS and getattr(getattr(server, "panels", None), "open", None) is not None and getattr(server, "ds_mode", 2) == 2 and fits()


def _words(question) -> list:
    return [word for pair in (*question[:3], *(question[3] or ())) for word in pair]


def _forget() -> None:
    from . import producer
    for word, number in NUMBERS.items():
        if producer.ANNOUNCED.get(number) == word:
            del producer.ANNOUNCED[number]


def ask(server, question, done, cancelled=None) -> bool:
    """Shows the question over the open window. `done(text)` at OK (text: what was typed, "" without a field). -> False: it cannot be
    shown, nothing was asked."""
    global _now
    from . import producer
    close()
    if not usable(server, question):
        return False
    one = Asked(server, question, done, cancelled)
    told = {NUMBERS[word]: word for word in _words(question)}
    if any(producer.ANNOUNCED.get(n, word) != word for n, word in told.items()):
        log.warning("[ASK] one of the numbers %d to %d means something else: not asked", FIRST, FIRST + len(WORDS) - 1)
        return False
    said = producer.BitWriter()
    producer.write_announced(said, told)
    body = getattr(server, "body_entity_id", None) or 3
    try:
        one.bits = said.num_bits + producer.encode_ds_payload(_parts(one, body, 7), 2).num_bits
    except Exception as ex:  # noqa: BLE001
        log.warning("[ASK] it cannot be written: %s: %s", type(ex).__name__, ex)
        return False
    room = getattr(one.world, "room_bits", None)
    if room is not None:
        if one.world.used_bits(wild=False) + one.bits > room:
            log.info("[ASK] no room for the question (%d bits)", one.bits)
            return False
        one.world.room_bits -= one.bits
    producer.ANNOUNCED.update(told)
    _now = one
    one.panels._changed()
    log.info("[ASK] %s", question[0][1])
    return True


def close() -> None:
    global _now
    one, _now = _now, None
    if one is None:
        return
    joined = one.server.world is one.world and getattr(one.world, "things", None) is one.things and one.server.panels is one.panels
    if getattr(one.world, "room_bits", None) is not None and getattr(one.world, "things", None) is one.things:
        one.world.room_bits += one.bits
    one.panels._changed()

    def later() -> None:                                 # a message that is on its way again still names them
        if _now is None:
            _forget()
    if joined and callable(getattr(one.world, "at", None)):
        one.world.at(one.world.clock + 1.0, later)
    else:
        later()


def current() -> Asked | None:
    if _now is not None and not _now.here():             # the window under it went, or a new join
        close()
    return _now


def _parts(one: Asked, entity: int, caller: int) -> list:
    from .challenge_window import GameText
    from .inventory import EntityRef
    from .producer import NodeHandle
    message, ok, cancel, field, warning = one.question

    def text(pair):
        return GameText(NUMBERS[pair[0]], NUMBERS[pair[1]])
    values = {MESSAGE: text(message), OK_TEXT: text(ok), CANCEL_TEXT: text(cancel), WIDGET: NodeHandle(entity, BOX_AT, BOX_STATE),
              LONGEST: LETTERS, ENTITY: EntityRef(entity)}
    if warning:
        values[WARNING] = True
    if field:
        values.update({FIELD: True, FIELD_HINT: text(field[0]), FIELD_TITLE: text(field[1])})
    return [(ASK_AT, ASK, dict(_shape(ASK), parent=caller, branch_value=ASK_BITS, var_values=values)),
            (BOX_AT, BOX, dict(_shape(BOX), parent=ASK_AT, branch_value=BOX_BITS, var_values={}))]


def with_parts(instances: list, entity: int) -> list:
    """HOOK: ds/server.py, wire_instances. The same list while nothing is asked. Never raises."""
    one = current()
    if one is None:
        return instances
    try:
        script, calls = CALLERS[one.question]
        caller = next((row for row in instances if row[1] == script), None)
        if caller is None or any(row[0] in (ASK_AT, BOX_AT) or row[1] in (ASK, BOX) for row in instances):
            return instances                             # one question at a time: ranch_panel.py has the same two scripts
        told = [(row[0], row[1], dict(row[2], branch_value=row[2].get("branch_value", 0) | calls)) if row is caller else row for row in instances]
        return sorted([*told, *_parts(one, entity, caller[0])], key=lambda row: row[0])
    except Exception as ex:  # noqa: BLE001
        log.error("[ASK] the question could not be written: %s: %s", type(ex).__name__, ex)
        return instances


def typed(texts) -> str:
    """What was typed. The game sends a word with its quote marks (SEEN, chat.py)."""
    text = str(texts[0]) if texts else ""
    if len(text) >= 2 and text[0] == text[-1] == '"':
        try:
            return str(json.loads(text))
        except ValueError:
            return text[1:-1]
    return text


def _answer(yes: bool, text: str = "") -> None:
    one = current()
    if one is None:
        return
    close()
    if yes:
        one.done(text)
    elif one.cancelled is not None:
        one.cancelled()


def feed_click(entity: int, instance: int, state: int, event: str, texts=()) -> bool:
    """HOOK: window_registry.py, the chain `click`."""
    one = current()
    body = getattr(one.server, "body_entity_id", None) or 3 if one is not None else None
    if one is None or (entity, instance, state) != (body, BOX_AT, BOX_STATE) or event not in (OK, CANCELLED):
        return False
    try:
        _answer(event == OK, typed(texts) if one.question[3] else "")
    except Exception:  # noqa: BLE001
        log.exception("[ASK] the answer")
    return True


def keys(pressed):
    """HOOK: panels.HudPanels.feed_input. While something is asked the keys are the question's: Escape says no, and the window under it
    stays."""
    if current() is None:
        return pressed
    if pressed & {ESCAPE, CANCEL}:
        _answer(False)
    return frozenset()
