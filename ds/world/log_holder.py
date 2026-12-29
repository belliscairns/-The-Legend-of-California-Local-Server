"""The log holder, and what was wrong with loading the sled (swarm 13, worker 13, 25 December 2026).
ALTA_LOG_CARRY=holder,sled (each word by itself, "1" = both), with ALTA_TIMBER=1. No new form. Off: tests/test_log_holder.py.

  holder  a log holder that was put up takes logs: F puts the carried one in, F with empty hands takes the last one out. 11 logs.
          A saw within 20 m takes them from there (building.logs_near), they are saved, and it is not taken down with logs in it
  sled    three faults: 1. a log that was loaded after others had been taken off lay INSIDE another one (its place came from the
          order of all logs in the world, not from the order of loading), and Shift+F did not take the last one; 2. the button of the
          log in the arms or on the sled stood before that of the sled, so that F did not reach the sled and dropped the log;
          3. logs of a sled that is gone hung in the air and could not be picked up

READ DR_LogHolder.txt (8098, 4701): MaxLogs 11 (DCR_LogHolder), sockets Log01 to Log11; F with a log puts it in, else the LAST one
comes out into the arms; full: DR_LogHolder.LogHolderIsFull; sound Obj_Log_Inserted; the logs are saved; it cannot be moved or
picked up with logs in it (DR_Component_MoveAndPickupValidator_LogHolder).
OURS: where the logs lie: the place of the sockets is not known (three layers above the holder, 4 + 4 + 3), and each log is a thing of
its own, as on the sled, not a mesh at a socket. The holder's own script is not sent. NOT BUILT: the big sled of 40 logs (horse)."""
from __future__ import annotations

from .. import switches

WORDS = ("holder", "sled")
KEY, HOLDS = "log_holder", 11
ACROSS, WIDE, HIGH, LOW = 4, 30.0, 27.0, 28.0            # OURS: logs in a layer, between two, between two layers, the lowest
SOUND = "Play_Obj_Log_Inserted_1P"


def words() -> frozenset:
    said = switches.text("ALTA_LOG_CARRY").strip().lower()
    return frozenset(WORDS) if switches.is_on(said) else frozenset(w.strip() for w in said.split(",")) & frozenset(WORDS)


def is_holder(timber, number) -> bool:
    return "holder" in getattr(timber, "carry_words", ()) and number is not None and timber.p.up.get(number) == KEY


def keys(timber, sled: str) -> tuple:
    """What logs can be put on: the sled, and the holder."""
    return (sled, KEY) if "holder" in timber.carry_words else (sled,)


def most(key: str, sled: int) -> int:
    return HOLDS if key == KEY else sled


def spot(i: int) -> tuple:
    """(to the side, up) of the i-th log in the holder."""
    layer, at = divmod(i, ACROSS)
    count = min(ACROSS, HOLDS - layer * ACROSS)
    return (at - (count - 1) / 2) * WIDE, LOW + layer * HIGH


def loaded(timber, piece) -> None:
    """HOOK timber.put: this log is the last one that was loaded: so it lies on top and comes off first."""
    if timber.carry_words:
        timber.logs.remove(piece)
        timber.logs.append(piece)


def buttons(timber, piece) -> None:
    """HOOK timber.render: a log in the arms or on something shows no button; it must not stand before the sled's."""
    if not timber.carry_words or piece.number is None:
        return
    from . import prompts
    button, live = prompts.shown(timber.w, piece.number), piece is not timber.hand and piece.sled is None
    if button is not None and button.live != live:
        button.set(live)


def lost(timber) -> None:
    """HOOK timber.scan: the logs of a sled that is gone lie on the ground."""
    if not timber.carry_words:
        return
    for piece in timber.logs:
        if piece.sled is not None and piece.sled not in timber.w.things:
            piece.sled, piece.pos = None, timber.ground(piece.pos, 16)
            if piece.number is not None:
                timber.render(piece)


def refuse(timber, number) -> None:
    """HOOK placing.take. Raises Refused for a holder with logs in it."""
    if timber is not None and is_holder(timber, number) and timber.load_of(number):
        from .trade import Refused
        raise Refused("take the logs out first")
