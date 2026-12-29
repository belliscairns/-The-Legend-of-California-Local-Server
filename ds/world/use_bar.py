"""The game's bar that fills while a thing out of the backpack is eaten or used (26 December 2026, the owner's note 25: "eating food should
show a bar when eating i think").

  ALTA_USE_BAR=eat,heal,use    (or 1: these three). Off without it: every byte is as before. Needs the HUD.
      eat       food, 1.5 s: "Eating Stew"
      heal      the salve (4 s), the tonic and the horse's food (1.5 s)
      use       what use_items.py uses with a time: a carried chest, a letter box, a bigger backpack. The bar stands in the place of its banner
      bandage   OURS, by its own word only: bandage and poultice (3 s), in the place of the banner "Bandaging..."

WHAT THE GAME DOES (READ, emulator_out/swarm4/game-side/reader/out/DR_Component_Consumable.txt, part EachConsumer): [2] "if UseTime > 0", [5]
plays DRL_UserInterface:ProgressBar on the one who eats, for UseTime seconds, grey (.8 .8 .8 1), with the thing's icon and a text that has its name;
[6] waits UseTime, then it is eaten and the bar goes. So food, salve, tonic, horse food and chests have a bar. READ DR_Bandage.txt: the bandage
has NO bar in the compiled script (ProgressBarString is never read, DurationProgress is only waited for): hence its own word.
The script of that bar (3842) has no recorded shape. What is sent is the bar of hold_bar.py: script 10 and its part, which puts W_ProgressBar into
the HUD's layer for such bars. SEEN (run 20261226-135852, 15:17:59 and 15:24:56, while skinning): the game takes that form and plays on. NOT known
from the log: whether it was drawn, and whether it lies behind the backpack's window, which is open while one eats.
OURS: the words (the game's are a pattern with a place for the name, whose English nobody has read). No icon: script 10 has no place for it.
NEW against hold_bar.py: a text of our own in that place (red_message.py sends such a text inside a record: SEEN), the colour, the instances."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.use_bar")

SWITCH, GAME, OURS = "ALTA_USE_BAR", ("eat", "heal", "use"), ("bandage",)
HUD = 279
ON_BODY, ON_BODY_PART = 21236, 21237                     # script instances; 21220 to 21235 are stable_panel.py's and ask_window.py's
EATING, FIRST, LAST = 27170, 27171, 27199                # announced texts: "Eating" when the others are used up, then one for each text
GREY = {"ProgressBarColorRed": 0.8, "ProgressBarColorGreen": 0.8, "ProgressBarColorBlue": 0.8, "ProgressBarColorAlpha": 1.0}      # READ [5]

_numbers: dict[str, int] = {}                            # text -> its number, for good
_now: "UseBar | None" = None
_ended: dict[int, float] = {}                            # announced number -> the clock when a bar that named it went
_broken = False                                          # it could not be made once: not tried again


def words() -> frozenset:
    said = {w.strip().lower() for w in switches.text(SWITCH).replace("+", ",").split(",")}
    return frozenset(GAME if said & {"1", "on", "yes", "true"} else ()) | frozenset(said & {*GAME, *OURS})


def _number(text: str) -> int:
    if text not in _numbers:
        free = next((n for n in range(FIRST, LAST + 1) if n not in _numbers.values()), None)
        if free is None:
            text, free = "Eating", EATING
        _numbers[text] = free
    return _numbers[text]


class UseBar:
    """One use of one thing."""

    def __init__(self, world, panels, text: str, seconds: float) -> None:
        self.world, self.panels, self.seconds = world, panels, float(seconds)
        self.number = _number(text)
        self.text = next(t for t, n in _numbers.items() if n == self.number)
        self.frame = max(1, world.producer.frame_index)
        self._things = world.things                      # sim.new_game makes a new one: then this join is over

    def here(self) -> bool:
        return self.world.things is self._things and self.world.player is not None

    def rows(self, entity: int) -> list:
        """hold_bar.Bar's two rows with these words, this colour and this place on the body."""
        from . import hold_bar, producer, script_state, sim
        from .chaser import Chaser
        from .inventory import EntityRef, ListOf
        from .red_message import _TextValue
        names = {name: i for i, name in enumerate(script_state.variable_names(sim.ADIC_RECORDS[hold_bar.THING], 2))}
        me = EntityRef(entity)
        values = {"InteractingText": _TextValue(None, producer.Text(self.number)), "Interactors": ListOf(me), "Interactor": me,
                  "RejectInteractors": ListOf(me), "ProgressChaser": Chaser.running(self.frame, 0.0, 1.0), "DurationMax": self.seconds,
                  "HideProgressBar": False, "IsBeingInteractedWith": True, **GREY}
        return [(ON_BODY, hold_bar.THING, dict(hold_bar._shape(hold_bar.THING), branch_value=hold_bar.SHOWS,
                                               var_values={names[k]: v for k, v in values.items()})),
                (ON_BODY_PART, hold_bar.PART_NUMBER, dict(hold_bar._part_shape(), parent=ON_BODY, branch_value=hold_bar.LINKED, var_values={}))]


def begin(changed, world, word: str, text: str, seconds: float) -> bool:
    """HOOK item_moves.use, healing.Healing.use, use_items.Users.use: so many seconds of using begin now. `changed`: the panels' own
    (PanelState._changed). -> True: the bar comes, no banner is needed. Never raises."""
    global _now, _broken
    if seconds <= 0 or word not in words() or _broken:
        return False
    try:
        from . import hold_bar, producer
        panels = getattr(changed, "__self__", None)
        if not hasattr(panels, "version") or world.player is None:
            return False
        why = hold_bar.fits()
        if why:
            _broken = True
            log.warning("[USE BAR] left out: %s", why)
            return False
        room = world.room_bits
        if room is not None and world.used_bits() + hold_bar.BITS + 8 * len(text) > room:
            return False                                 # no room: it is eaten without a bar
        if _now is not None:
            end()
        bar = UseBar(world, panels, text, seconds)
        want = {hold_bar.PART_NUMBER: producer.ds_asset_id(hold_bar.PATH), bar.number: bar.text}
        if any(producer.ANNOUNCED.get(n, v) != v for n, v in want.items()):
            return False                                 # one of the numbers means something else
        producer.ANNOUNCED.update(want)
        _now = bar
        panels.version += 1
        world.at(world.clock + bar.seconds, lambda: end(bar))
        log.info("[USE BAR] %s, %g s", bar.text, seconds)
        return True
    except Exception as ex:  # noqa: BLE001 - it is eaten without a bar
        _broken = True
        end()
        log.error("[USE BAR] no bar: %s: %s", type(ex).__name__, ex)
        return False


def end(bar: UseBar | None = None) -> None:
    """The bar goes: the time is over, or the use was broken off (HOOK healing.Healing.stop, without an argument)."""
    global _now
    bar = bar or _now
    if bar is None or _now is not bar:
        return
    from . import hold_bar
    _now = None
    _ended[bar.number] = _ended[hold_bar.PART_NUMBER] = bar.world.clock
    bar.panels.version += 1
    bar.world.at(bar.world.clock + hold_bar.FORGET, lambda: _unname(bar))


def _unname(gone: UseBar) -> None:
    """Every announced number goes out in every message: these stop a while after the last bar that named them. The part's number is
    hold_bar.py's too: whichever bar went last takes it out."""
    from . import hold_bar, producer
    if not needs(gone.number, gone.world.clock) and producer.ANNOUNCED.get(gone.number) == gone.text:
        del producer.ANNOUNCED[gone.number]
    other = hold_bar._last is not None and gone.world.clock < hold_bar._last.ended + hold_bar.FORGET - 1e-6
    if (hold_bar._now is None and not other and not needs(hold_bar.PART_NUMBER, gone.world.clock)
            and producer.ANNOUNCED.get(hold_bar.PART_NUMBER) == producer.ds_asset_id(hold_bar.PATH)):
        del producer.ANNOUNCED[hold_bar.PART_NUMBER]


def needs(number: int, clock: float) -> bool:
    """A bar names this number, or did until a moment ago: a message that names it may still be on its way."""
    from . import hold_bar
    if _now is not None and number in (_now.number, hold_bar.PART_NUMBER):
        return True
    return 0.0 <= clock - _ended.get(number, -1e9) < hold_bar.FORGET - 1e-6


def with_parts(instances: list, entity: int) -> list:
    """HOOK ds/server.py, beside hold_bar.with_parts: the body's scripts with the bar's two while it shows, else the same list."""
    if _now is None or not _now.here():
        return instances
    try:
        from . import hold_bar, producer
        if (producer.ANNOUNCED.get(_now.number) != _now.text or hold_bar.PART_NUMBER not in producer.ANNOUNCED
                or not any(row[1] == HUD for row in instances) or any(row[0] in (ON_BODY, ON_BODY_PART) for row in instances)):
            return instances                             # a number the game was never told crashes it
        return sorted([*instances, *_now.rows(entity)], key=lambda row: row[0])
    except Exception as ex:  # noqa: BLE001 - the body comes first
        log.error("[USE BAR] could not be written: %s: %s", type(ex).__name__, ex)
        return instances
