"""The wedge at the edge of the screen that shows where a hit came from (25 December 2026). NEVER SENT to a game yet.

  ALTA_HURT_MARKS=root     TRY ALONE, 1st: the game's script for damage (26) stands on the body and says nothing
  ALTA_HURT_MARKS=1        2nd: for each hit with a known attacker, one of its parts, which draws the wedge
Off without it: nothing is added and every byte is as before. Only the picture: what a hit costs is hurt_door.py's.

THE GAME (READ, reader/out/DR_Component_Damageable.txt). Script 26 on the body. Its state [19] (bit 31) runs for 1 s after a hit; under it
  [20] (bit 32) makes a copy of part 454 for each record of DamageGroupTotals (member 2). A copy holds the attacker (member 2) and the
  damage (member 3); when the hit does not forbid pictures (bit 1 stays 0) its client part draws WBP_DamageDirection toward the
  attacker's place, larger with the damage (4 x its share of full health, 1 at most), and shakes the view a little.
MEASURED (data/script_state.json): 26 as Simulated: 40 bits, 11 members; 454: 3 bits, 4 members.
READ (record_numbers.txt): STU_DamageGroupTotal is record 273 with 4 members; 1 = TotalDamageTaken, a plain number.
OURS: the record names the damage only. Its member 2, STU_DamageEventInfo, is a record whose number is in no list that this copy has, and a
  wrong number closes the game, so it is left out. The attacker stands in the copy itself, where the game's own script would put him.
  Whether the game takes the copy's members as they come, or works them out again from the record (then: no wedge), only a run can tell.
The list of copies has the form of the red line's (red_message.record_copies, SEEN). Numbers: instances 20640 (script 26), 20641 to 20659."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.hurt_marks")

SWITCH = "ALTA_HURT_MARKS"
HUD, ROOT, EACH = 279, 26, 454
ROOT_SHAPE, EACH_SHAPE = (40, 11), (3, 4)                # bits, members
ROOT_NODES = 28 + 19
SHOWS, FOR_EACH, EACH_STATE = 1 << 31, 1 << 32, 20
TOTALS, LINKED, GROUP, DEALER, DAMAGE = 2, 1, 0, 2, 3
RECORD, RECORD_MEMBERS, R_TAKEN = 273, 4, 1
ON_BODY, ONE_FIRST, ONE_LAST = 20640, 20641, 20659
SECONDS, MOST = 1.0, 3                                   # READ: Wait State 1.0; OURS: so many at once
ORDER = 40
THERE = 60                                               # OURS: messages since he was made; a man who shoots stood there far longer

_now: "HurtMarks | None" = None


def level() -> str:
    text = switches.text(SWITCH).strip().lower()
    return "all" if text in ("1", "on", "yes", "true", "all") else "root" if text == "root" else ""


def fits() -> str:
    from . import sim
    from .hud_status import _kind, _shape
    root, each = _shape(ROOT), _shape(EACH)
    if not root or (root.get("branch_bits"), root.get("var_members")) != ROOT_SHAPE or _kind(root, TOTALS) != (16, "14d401fb8"):
        return f"script {ROOT} has another layout"
    if not each or (each.get("branch_bits"), each.get("var_members")) != EACH_SHAPE or _kind(each, DEALER) != (4, "14d394fa0") \
            or _kind(each, DAMAGE) != (4, "14d447968"):
        return f"script {EACH} has another layout"
    return "" if isinstance(sim.ADIC_RECORDS[EACH], int) else "the numbers of the dictionary are others"


class Mark:
    def __init__(self, instance: int, dealer: int, damage: float) -> None:
        self.instance, self.dealer, self.damage = instance, dealer, damage

    def record(self, raw: bool = False):
        from .inventory import StructOf
        return StructOf(RECORD, RECORD_MEMBERS, {R_TAKEN: float(self.damage)})


class HurtMarks:
    """One for each join."""

    def __init__(self, server) -> None:
        self.server, self.world, self.level = server, server.world, level()
        self._game = getattr(self.world, "things", None)
        self.marks: list[Mark] = []
        self.by: int | None = None                       # who deals the hit that comes now
        self.count = 0

    def here(self) -> bool:
        return _now is self and getattr(self.world, "things", None) is self._game

    def hurt(self, go, *args, **named):
        """HOOK around world.hurt: a hit that took health, from somebody the game has."""
        dealer, self.by = self.by, None
        before = self.world.health.current
        left = go(*args, **named)
        try:
            if self.here() and self.level == "all" and dealer is not None and left < before:
                self.show(dealer, before - left)
        except Exception as ex:  # noqa: BLE001 - the hit is what counts
            log.warning("[HURT MARKS] no wedge: %s: %s", type(ex).__name__, ex)
        return left

    def show(self, dealer: int, damage: float) -> bool:
        prod = self.world.producer
        thing = prod.entities.get(dealer)
        if thing is None or thing.leaving or prod.frame_index < thing.appear_frame + THERE:
            return False                                 # the game does not have him: it could not ask where he stands
        mark = Mark(ONE_FIRST + self.count % (ONE_LAST - ONE_FIRST + 1), dealer, round(damage, 1))
        self.count += 1
        self.marks = [*self.marks, mark][-MOST:]
        self._changed()
        self.world.at(self.world.clock + SECONDS, lambda: self._end(mark))
        return True

    def _end(self, mark: Mark) -> None:
        if self.here() and mark in self.marks:
            self.marks.remove(mark)
            self._changed()

    def _changed(self) -> None:
        panels = getattr(self.server, "panels", None)
        if panels is not None:
            panels.version += 1

    def parts(self) -> list:
        """[(instance, script, state)]: 26, and a copy of 454 for each mark whose man is still there."""
        from .hud_status import _shape
        from .inventory import EntityRef, ListOf
        from .producer import DS_NODES
        from .red_message import record_copies
        DS_NODES.setdefault(ROOT, ROOT_NODES)
        entities = self.world.producer.entities
        marks = sorted((m for m in self.marks if m.dealer in entities and not entities[m.dealer].leaving), key=lambda m: m.instance)
        root = dict(_shape(ROOT), branch_value=0, var_values={})
        if marks:
            root.update(branch_value=SHOWS | FOR_EACH, var_values={TOTALS: ListOf(*(m.record() for m in marks))},
                        nodes=ROOT_NODES, custom_data={EACH_STATE: record_copies(marks)})
        return [(ON_BODY, ROOT, root)] + [
            (m.instance, EACH, dict(_shape(EACH), parent=ON_BODY, branch_value=LINKED,
                                    var_values={GROUP: m.record(), DEALER: EntityRef(m.dealer), DAMAGE: float(m.damage)})) for m in marks]


# --- the hooks -----------------------------------------------------------------------------------------------------------
def by(world, number: int) -> None:
    """HOOK just before world.hurt in bandit_fight.py and predators.py: who deals this hit."""
    if _now is not None and _now.world is world:
        _now.by = number


def with_parts(instances: list) -> list:
    """The body's script instances with 26 and its parts among them; the same list without the switch.
    HOOK: ds/server.py, wire_instances. Never raises."""
    if _now is None or not _now.level or not _now.here():
        return instances
    try:
        have = {row[1] for row in instances}
        if HUD not in have or ROOT in have:
            return instances
        return sorted([*instances, *_now.parts()], key=lambda row: row[0])
    except Exception as ex:  # noqa: BLE001
        log.error("[HURT MARKS] could not be written: %s: %s", type(ex).__name__, ex)
        return instances


def joined(server) -> "HurtMarks | None":
    """HOOK: ds/server.py _join_windows."""
    global _now
    from . import hooks
    _now = None
    if not level():
        door = getattr(server.world, "hurt", None)
        if isinstance(door, hooks.Hooks):                # a kept world, and the switch is off in this join
            door.remove("hurt marks")
        return None
    why = fits()
    if why:
        log.warning("[HURT MARKS] %s is left out: %s", SWITCH, why)
        return None
    _now = HurtMarks(server)
    hooks.on(server.world, "hurt", "world.hurt").add(_now.hurt, order=ORDER, name="hurt marks", kind="around", replace=True)
    return _now
