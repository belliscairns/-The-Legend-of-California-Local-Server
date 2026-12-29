"""The menu of a thing in the backpack: Use, Equip, Place, Drop, Split, Unload, Lock (26 December 2026, the owner's note 24: "only hide shown in
backpack item options"). OFF BY DEFAULT. NOTHING HERE WAS IN A GAME.

  ALTA_ITEM_MENU=1                       the seven entries of GAME below
  ALTA_ITEM_MENU=drop,lock,...           only these; `take`, `deposit` and `sell` come by their own word only (see NOT SHOWN)
Needs ALTA_ITEM_SELECT=1 (a click on a tile opens the menu) and ALTA_ITEM_MOVES (on by default).

WHY THERE WAS ONLY "HIDE" (READ, emulator_out/swarm4/game-side/reader/out/): the menu asks the body for its commands, GetCommands of
ITF_ICommandManager. That is script 1365 (DR_Component_CommandManager), which asks every generator in its variable RegisteredGenerators; the
generators are procedures that script 1260 (DR_Component_PlayerCommands) defines when it starts. This server sent neither, so the list was empty.
"Hide" stands in no script: INFERRED, it is the menu's own line. There is no command to inspect, repair or salvage.

WHAT IS SENT while the inventory is open: 1365 with the generators, and 1260. Whether an entry shows (a gun with rounds in it for Unload, more
than one for Split, IUsable for Use, ...) the game reckons itself from the ledger and the things. READ: a state procedure is a script's file number
and the running state that defines it: entity, instance, number of the state (Alta::FDSProcedure; decompiled, 1475b42a0). NEW FORM: that value was
never in a game. That a script's procedures are there when it is sent with no branch bit: SEEN of others (the library scripts, 3257).

WHAT COMES BACK: exit 0 of part 2 of 1365, {the thing's container and slot, the generator, the command}. It is answered here with what
item_moves.py does already, by the generator's number; the command itself is not looked at.
  Lock/Unlock   READ: always the other way round than it is now. The same ItemMoves.lock as the middle mouse button
  Split         READ: a number picker that begins at half. Here the page of carry_moves.py (ALTA_CARRY_MOVES), or half at once without it (OURS)
  Unload        carry_moves.unload
OURS: a request for the same slot that comes the other way (the tile's own and the menu's: the middle button may send both) within TWICE seconds
is one press, not two. UNKNOWN whether the game does send both.
NOT SHOWN: Sell and Deposit want the HUD's ActiveContainer, which is not told to the game; Customize, Trade and the sign's text have no answer."""
from __future__ import annotations

import logging
from dataclasses import dataclass

from .. import switches

log = logging.getLogger("ds.item_menu")

SWITCH = "ALTA_ITEM_MENU"
MANAGER, COMMANDS = 1365, 1260                           # numbers in the game's dictionary
MANAGER_AT, COMMANDS_AT = 21240, 21241                   # instances on the body
SHAPES = {MANAGER: (8, 3), COMMANDS: (11, 21)}           # branch bits, variables (MEASURED, data/script_state.json)
GENERATORS = 2                                           # 1365: RegisteredGenerators
EXIT = ("DR_Component_CommandManager", 2, 0)
PATH = "/Game/Alta/Gameplay/Core/Command/DR_Component_PlayerCommands.DR_Component_PlayerCommands:RootScript_{}Generator_Compiled"
# word: (part's name, its number in the dictionary, the state of 1260 that defines it). READ DR_Component_PlayerCommands.txt
ROWS = {"equip": ("Equip", 1310, 6), "place": ("Place", 1305, 10), "use": ("Use", 1299, 9), "unload": ("RemoveAmmo", 1307, 12),
        "drop": ("Drop", 1313, 5), "split": ("Split", 1311, 1), "lock": ("SoftLock", 1282, 16),
        "sell": ("Sell", 1319, 7), "deposit": ("Deposit", 1320, 11), "take": ("Take", 1312, 8)}
GAME = ("equip", "place", "use", "unload", "drop", "split", "lock")
RIGHT_CLICK = ("equip", "use", "place", "sell", "deposit", "take")        # READ: what can be the right click's own command (CanBePrimary)
TWICE = 0.3


def words() -> tuple:
    said = {w.strip().lower() for w in switches.text(SWITCH).replace("+", ",").split(",") if w.strip()}
    if said & {"1", "on", "yes", "true"}:
        said |= set(GAME)
    return tuple(word for word in ROWS if word in said)


@dataclass(frozen=True)
class Procedure:
    """A variable's value: a procedure that a running script defines (Alta::FDSStateProcedure). `script`: the number of the part's file."""
    script: int
    entity: int
    instance: int
    node: int

    def write_delta(self, p) -> int:
        from . import producer
        from .inventory import Asker
        q = Asker(p)
        q.yes()                                          # Script
        q.yes(producer.TAG_DSAS)
        producer.write_netid(p, self.script)
        q.yes()                                          # NodeId
        q.yes()                                          # its Data
        for number, write in ((self.entity, producer._write_int_delta), (self.instance, producer._write_int_delta),
                              (self.node, producer._write_int16_delta)):
            if number:
                q.yes(producer.TAG_PRIM)
                write(p, number)
            else:
                q.no()
        return q.noes


def _shape(number: int) -> dict | None:
    from . import script_state, sim
    return script_state.state_for(sim.ADIC_RECORDS[number], 2)


def why_not(want) -> str:
    """"" when the game's dictionary and the recorded layouts are those this was written for."""
    from . import producer, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    for word in want:
        part, number, _ = ROWS[word]
        if len(sim.ADIC_RECORDS) <= number or sim.ADIC_RECORDS[number] != producer.ds_asset_id(PATH.format(part)):
            return f"number {number} is not the command {word}"
    for number, layout in SHAPES.items():
        shape = _shape(number)
        if not shape or (shape.get("branch_bits"), shape.get("var_members")) != layout:
            return f"script {number} has another layout"
    return ""


class Menu:
    """One for each join."""

    def __init__(self, server, items, want: tuple) -> None:
        self.server, self.world, self.items, self.words = server, server.world, items, want
        self.up: bool | None = None                      # decided when the inventory opens; None: it is shut
        self.last: tuple = ()                            # (which way, (container, slot, whether it is the lock), clock) of the last request
        self._bits: int | None = None

    def rows(self, entity: int) -> list:
        from .inventory import ListOf
        listed = ListOf(*(Procedure(ROWS[w][1], entity, COMMANDS_AT, ROWS[w][2]) for w in self.words))
        return [(MANAGER_AT, MANAGER, dict(_shape(MANAGER), branch_value=0, var_values={GENERATORS: listed})),
                (COMMANDS_AT, COMMANDS, dict(_shape(COMMANDS), branch_value=0, var_values={}))]

    def _room(self, entity: int) -> bool:
        from . import producer
        if self._bits is None:
            self._bits = producer.encode_ds_payload(self.rows(entity), 2).num_bits
        room = self.world.room_bits
        if room is None or self.world.used_bits() + self._bits <= room:
            return True
        log.info("[ITEM MENU] no room in the messages for its %d bits: the menu stays short this time", self._bits)
        return False

    def with_parts(self, instances: list, entity: int) -> list:
        if "inventory" not in self.server.panels.shown:
            self.up = None
            return instances
        if self.up is None:
            self.up = self._room(entity)
        if not self.up or any(row[0] in (MANAGER_AT, COMMANDS_AT) or row[1] in SHAPES for row in instances):
            return instances
        return sorted([*instances, *self.rows(entity)], key=lambda row: row[0])

    # -- what comes back --
    def _again(self, way: str, *what) -> bool:
        """The same was asked for the other way a moment ago: one press of the player's."""
        now, last = self.world.clock, self.last
        if last and last[0] != way and last[1] == what and 0 <= now - last[2] < TWICE:
            self.last = ()
            return True
        self.last = (way, what, now)
        return False

    def feed(self, go, shot: dict) -> bool:
        """HOOK around ItemMoves.feed."""
        from . import window_actions
        acts, stay, mine = shot.get("ClientOnlyExitInputs") or (), [], []
        for act in acts:
            data = act.get("Data") if isinstance(act, dict) else None
            where, what = window_actions.exit_of(data), window_actions.content(data)
            if where == EXIT:
                values = what[1] if what is not None else {}
                ref = (values.get("ItemRef") or {}).get("Value") or {}
                word = self.word(values.get("CommandGenerator"))
                if not self.items.on or self.world.bag is None:
                    continue
                if word in RIGHT_CLICK + ("lock",) and self._again("menu", ref.get("Container"), ref.get("Slot"), word == "lock"):
                    continue
                mine.append((ref, word))
                continue
            if what is not None and what[0] in ("ItemContainer_RequestPrimaryAction", "ItemContainer_RequestSoftLock"):
                if self._again("tile", act["SourceNodeId"]["Data"]["EntityId"], what[1].get("Slot"), what[0].endswith("SoftLock")):
                    continue
            stay.append(act)
        done = go(shot if len(stay) == len(acts) else dict(shot, ClientOnlyExitInputs=stay))
        for ref, word in mine:
            done |= self.items._try(f"menu, {word}", lambda: self.answer(ref, word))
        return done

    def word(self, generator) -> str | None:
        """Which entry this generator (a procedure, as the game sends it back) is; None: none of ours."""
        at = ((generator if isinstance(generator, dict) else {}).get("NodeId") or {}).get("Data") or {}
        if (at.get("EntityId"), at.get("InstanceId")) != (self.items.body, COMMANDS_AT):
            return None
        return next((w for w in self.words if ROWS[w][2] == at.get("NodeIndex")), None)

    def answer(self, ref: dict, word: str | None) -> str | None:
        """-> what was done in words, None: the backpack is as it was. Raises Refused."""
        from .item_moves import Refused, slot_number, stack_in
        if word is None:
            raise Refused("the server has no answer to this command yet")
        items, bag = self.items, self.items._container(ref.get("Container"))
        slot = slot_number(bag, ref.get("Slot"))
        entity, key, count = stack_in(bag, slot)
        if word == "lock":
            return items.lock(bag, slot, slot not in bag.locked)
        if word == "drop":
            return items.drop(bag, slot)
        if word in ("equip", "use", "place"):
            return items.use(bag, slot)
        if word in RIGHT_CLICK:                          # sell, deposit, take: what a right click does then
            return items._answer("PrimaryAction", {"Instigator": items.body, "Slot": slot}, ref["Container"], 0)
        from . import carry_moves
        if word == "unload":
            return carry_moves.unload(self.server, entity, key)
        return self.split(bag, slot, entity, key, count)

    def split(self, bag, slot: int, entity: int, key: str, count: float) -> str | None:
        from . import carry_moves
        from .item_moves import Refused
        to = next((n for n in range(bag.kind["slot_count"]) if n not in bag.slots), None)
        if not count >= 2 or to is None:
            raise Refused(carry_moves.NO_SPLIT)          # READ: "No Space to Split"
        half = int(count // 2)
        pages = carry_moves._now
        if bag is self.world.bag and pages is not None and pages.here() and "tools" in pages.words and pages.door is not None:
            if pages.open(carry_moves.Thing(pages.door.window(), slot, entity, key, split=half)):
                return None
        return self.items.move(bag, slot, bag, to, count=float(half))


def with_parts(server, instances: list, entity: int) -> list:
    """HOOK ds/server.py, wire_instances: the same list while the switch is off or the inventory is shut. Never raises."""
    menu = getattr(getattr(server, "item_moves", None), "item_menu", None)
    if menu is None:
        return instances
    try:
        return menu.with_parts(instances, entity)
    except Exception as ex:  # noqa: BLE001 - the body comes first
        menu.up = False
        log.error("[ITEM MENU] could not be written: %s: %s", type(ex).__name__, ex)
        return instances


def joined(server) -> Menu | None:
    """For ds/server.py, by name, at every join. Without the switch nothing is made and nothing is hung on."""
    items, want = getattr(server, "item_moves", None), words()
    if items is None or not want or server.panels is None:
        return None
    why = why_not(want)
    if why:
        log.warning("[ITEM MENU] left out: %s", why)
        return None
    from . import hooks
    made = items.item_menu = Menu(server, items, want)
    # 40: outside carry_moves (50, the button Store All), so that one press is counted once before anybody answers it.
    hooks.on(items, "feed").add(made.feed, order=40, name="item menu", kind="around", replace=True)
    log.info("[ITEM MENU] on: %s", ", ".join(want))
    return made
