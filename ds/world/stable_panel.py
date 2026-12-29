"""The game's own window at the "Manage Stables" table: "My Stable" with a row for each animal, "Make Active" and "Remove"
(25 December 2026). OFF BY DEFAULT, NOT SEEN IN A GAME YET. Needs ALTA_HORSE_RULES=several (horse_rules.py: who owns what) and the HUD.

  ALTA_STABLE_PANEL=frame    F at the table opens the window's frame and body, without a row
  ALTA_STABLE_PANEL=list     and the animals: a row for each with its name
  ALTA_STABLE_PANEL=active   and whose they are and which one is ACTIVE; the buttons do what they say, "Remove" at the second click
  ALTA_STABLE_PANEL=ask      and the game's question before either of them (ask_window.py). Also: 1.
Off, or no room in the messages, or a recorded layout is another one: the page of the list window as before (ranch.Stables). Until the
table is used nothing new goes out, and all of it goes with the closing.

READ emulator_out/swarm4/game-side/reader/out/DR_PlayerStables_Controller.txt: while somebody has pressed F at the table, its part
RootScript_Proxy0 runs for that player: WBP_StandardPanel "My Stable" (state 4) with WBP_PlayerStables (5), the group "My Horses" (12)
and for each entity of the Stables' list HorsesRegistered that is owned by the player a part RootScript_Proxy3 with the row (1). The row asks
the HORSE for its name and its owner (script 118, ITF_IHorse) and the owner for its ActiveHorse (903, ITF_IHorseOwner).
HOW IT IS SENT (OURS, as horse_window.py and shop_window.py do it, both PLAYED): all of it on the PLAYER'S BODY in Simulated form, only while
the window is open; the bits set are the link of a started part and the outcome of conditions. The table's own two parts have no number in the
game's list, so theirs are announced, as downed.py announces a script (SEEN, run 184311). The Stables' list (2953) is on the body too.
The animals in the stables are not in the world, so each gets a stand-in while the window is open: an entity of the horse's or the mule's
recipe with script 118 alone and only its two bits "I am a horse to be asked" (as SEEN with the window of a horse for sale), without the bits
that give it a body, far below the ground. It comes 0.6 s before something names it and leaves a second after nothing does.
MEASURED (data/script_state.json): the forms in SHAPES. fits() compares them before anything is sent.
NOT THERE: the details of the chosen animal at the right side, with "Rename" (WBP_HorseDetails: a part that is made on the horse, with a
further part that only the game runs; no record of either on a horse of a Remote form), and the horses of other members.
INFERRED, for a run to show: that a horse without a body is asked all the same; that both unlisted parts are found by their number.

Numbers: script instances 21220 to 21233 on the body, entities 12440 to 12479, announced 27100, 27101 and 27140 to 27169 (names)."""
from __future__ import annotations

import itertools
import logging
import math

from .. import switches

log = logging.getLogger("ds.stable_panel")

SWITCH, NAME = "ALTA_STABLE_PANEL", "my_stable"
STEPS = ("frame", "list", "active", "ask")
PANEL, HUD, HUD_PANEL_LAYER = 3811, 279, 25              # STUI_EPlayerStables; as panels.py
_PATH = "/Game/Alta/Gameplay/WorldObjects/StablesRanch/DR_PlayerStables_Controller.DR_PlayerStables_Controller:"
TABLE, UI, ROW, HOUSE, OWNER, HORSE = 2968, 27100, 27101, 2953, 903, 118
SCRIPTS = {UI: _PATH + "RootScript_Proxy0_Compiled", ROW: _PATH + "RootScript_Proxy3_Compiled"}
TABLE_AT, UI_AT, ROWS_AT, HOUSE_AT, OWNER_AT = 21220, 21221, 21222, 21232, 21233
ROWS = 8                                                 # horse_rules.MOST
STRUCT, STRING, BOOL, ENTITIES = "14d394fa0", "14d447aa8", "14d447728", "14d3f93d0"
SHAPES = {                                               # script -> (members, bits, the form's mode, kinds of the members written here)
    TABLE: (4, 10, 2, {2: (8, STRUCT), 3: (4, STRUCT)}),
    UI: (9, 33, 2, {0: (16, "14d3e92e0"), 1: (12, STRUCT), 2: (12, STRUCT), 3: (12, STRUCT), 5: (12, STRUCT), 7: (4, STRUCT), 8: (4, STRUCT)}),
    ROW: (2, 2, 2, {0: (4, STRUCT), 1: (1, BOOL)}),
    HOUSE: (1, 3, 2, {0: (16, ENTITIES)}),
    OWNER: (15, 29, 2, {3: (4, STRUCT)}),
    HORSE: (61, 182, 0, {12: (16, STRING), 24: (8, STRUCT), 42: (4, STRUCT), 55: (1, BOOL)})}
T_ENUM, T_STABLES = 2, 3
U_VISIBLE, U_PANELS, U_PANEL, U_STABLES, U_MINE, U_SELECTED, U_SRC = 0, 1, 2, 3, 5, 7, 8
U_LINK, U_OPEN, U_HAS_MINE = 1 << 10, 1 << 11, 1 << 30
FRAME, BODY, MINE, EACH, UI_NODES = 4, 5, 12, 13, 34
HOUSE_OUT, OWNER_OUT, OWNER_ACTIVE = 1 << 2, 1 << 0, 3
HORSE_ASKED = 1 << 50 | 1 << 58                          # ITF_IHorse in and out, as horse_window.py
H_NAME, H_LOOK, H_OWNER, H_MULE = 12, 24, 42, 55
CLOSED, SELECTED, MAKE_ACTIVE, REMOVE = "OnClosed", "OnSelected", "MakeActiveClicked", "RemoveClicked"
NUMBERS, NAME_NUMBERS = range(12440, 12480), range(27140, 27170)
BEFORE, AFTER, WATCH = 0.6, 1.0, 1.0                     # seconds, as loot_panel.py
REACH, SURE, DEEP = 525.0, 10.0, 20000.0                 # OURS: how far one may walk; the second click; how far below

_now: "Opening | None" = None
_names: dict = {}                                        # an animal's name -> its announced number, for the whole run
_used = itertools.count()                                # the entities take turns


def step() -> int:
    """0: off, else how many of STEPS."""
    text = switches.text(SWITCH).strip().lower()
    return len(STEPS) if text in ("1", "on", "yes", "true") else STEPS.index(text) + 1 if text in STEPS else 0


def enabled() -> bool:
    from . import horse_rules
    return step() > 0 and horse_rules.has("several")


def _asset(number: int) -> int:
    from . import producer
    return producer.ds_asset_id(SCRIPTS[number])


def _shape(netid: int) -> dict | None:
    from . import script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    if netid not in SCRIPTS and (netid >= len(sim.ADIC_RECORDS) or not isinstance(sim.ADIC_RECORDS[netid], int)):
        return None
    return script_state.state_for(_asset(netid) if netid in SCRIPTS else sim.ADIC_RECORDS[netid], SHAPES[netid][2])


def fits() -> bool:
    """The recorded layouts are those this file was written for: a value of another kind crashes the game."""
    for netid, (members, bits, _, kinds) in SHAPES.items():
        shape = _shape(netid)
        if shape is None or (shape.get("var_members"), shape.get("branch_bits")) != (members, bits) or any(
                tuple(shape["var_kinds"][m]) != kind for m, kind in kinds.items()):
            log.warning("[MY STABLE] script %d has no layout or another one: the list page stays", netid)
            return False
    return True


class Opening:
    """The window from the F to its closing."""

    def __init__(self, server, stable, table: int) -> None:
        self.server, self.stable, self.table = server, stable, table
        self.world, self.panels = server.world, server.panels
        self.things = getattr(self.world, "things", None)
        self.body = getattr(server, "body_entity_id", None) or 3
        self.step = step()
        self.twins: dict = {}                            # animal id -> (entity, what it was made of)
        self.ready: set = set()                          # the entities the game has had for long enough
        self.bits: dict = {}                             # entity, or "parts" -> the room it takes
        self.told: dict = {}                             # announced number -> what it is
        self.selected: int | None = None                 # an animal's id
        self.sure: tuple = (None, 0.0)                   # Remove was clicked once for this animal, and until when that counts
        self.over = False

    def here(self) -> bool:
        return (not self.over and self.server.world is self.world and getattr(self.world, "things", None) is self.things
                and self.server.panels is self.panels)

    @property
    def open(self) -> bool:
        return self.here() and self.panels.open == NAME

    def animals(self) -> list:
        from . import horse_rules
        return horse_rules.owned(self.stable) if self.step >= 2 else []

    # -- room --
    def _take(self, key, bits: int) -> bool:
        if self.world.room_bits is not None:
            if self.world.used_bits(wild=False) + bits > self.world.room_bits:
                return False
            self.world.room_bits -= bits
        self.bits[key] = bits
        return True

    def _free(self, key) -> None:
        bits = self.bits.pop(key, 0)
        if self.world.room_bits is not None and getattr(self.world, "things", None) is self.things:
            self.world.room_bits += bits

    # -- the stand-ins --
    def _name(self, animal) -> str:
        """What the game cannot know by itself: it calls a mule "Mule" and a horse by its coat (READ DR_Horse, DisplayName)."""
        from .horse_name import named
        from .horse_window import looks_file
        return "" if not named(animal) and (animal.kind == "mule" or animal.look in looks_file()["looks"]) else animal.name

    def _number(self, name: str) -> int | None:
        from . import producer
        if name not in _names:
            free = [n for n in NAME_NUMBERS if n not in _names.values() and n not in producer.ANNOUNCED]
            if not free:
                return None                              # the game then says "Mule" or the name of its coat
            _names[name] = free[0]
        number = _names[name]
        return number if producer.ANNOUNCED.get(number, name) == name else None

    def _twin(self, animal, name_number: int | None):
        from . import producer, spawns
        from .horse_window import looks_file
        from .inventory import AssetRef, EntityRef
        world, prod = self.world, self.world.producer
        recipe = spawns.RECIPES[animal.kind]
        row = spawns.guid_row(recipe)
        if row is None:
            raise ValueError("the horse's recipe has no row in the game's table")
        # Its owner only from step `active` on: the row needs it for ACTIVE, and nobody has sent it yet (states 170 and 171 of 118, without
        # a bit, look from the owner for the game that may move the animal). So the step before shows a horse as it was SEEN: without one.
        values = {H_OWNER: EntityRef(self.body)} if self.step >= 3 else {}
        if name_number is not None:
            values[H_NAME] = producer.Text(name_number)
        coat = looks_file()["looks"].get(animal.look)
        if animal.kind == "mule":
            values[H_MULE] = True
        elif coat is not None:
            values[H_LOOK] = AssetRef(coat)
        scripts = [{"id": 1, "script": HORSE, "entry": 0, "interfaces": spawns.interface_count(recipe.guid_bytes),
                    "state": dict(_shape(HORSE), branch_value=HORSE_ASKED, var_values=values)}]
        number = next(n for n in (NUMBERS[k % len(NUMBERS)] for k in _used) if n not in prod.entities)
        x, y, z = world.player.position

        def make(appear: int):
            e = producer.Entity(entity_id=number, archetype=recipe.dcr.rsplit(".", 1)[-1], sync_mode=producer.SYNC_REMOTE, appear_frame=appear)
            e.bucket_mask = 1 << producer.REPLICATION_DESIRE_BUCKET | 1 << producer.MOVEMENT_BUCKET
            e.bucket_payloads[producer.REPLICATION_DESIRE_BUCKET] = lambda frame: producer.encode_replication_desire_bucket(
                recipe.recipe_asset, frame_offset=max(0, frame - appear), guid=recipe.guid_bytes)
            spawns.put(e, (x, y, z - DEEP), 0.0, appear)
            e.bucket_payloads[producer.MOVEMENT_BUCKET] = lambda frame: producer.encode_movement_bucket(
                e.position, frame_offset=max(0, frame - e.moved_frame - 30), rotation=e.rotation)
            sent = producer.SentOnce()

            def ds_data(frame):
                if not sent.due(frame):
                    return None
                sent.note(frame)
                return spawns.encode_ds_data(scripts, producer.SYNC_REMOTE, 0, *row)
            e.ds_data, e.ds_lost, e.ds_leader = ds_data, sent.lost, self.body
            return e
        appear = max(1, prod.frame_index + 1)
        producer.try_out([make(appear)])
        return make(appear), spawns.encode_ds_data(scripts, producer.SYNC_REMOTE, 0, *row).num_bits + world.THING_BITS

    def tend(self) -> bool:
        """A stand-in for every animal, none for those that went. -> False: one of them cannot be sent."""
        from . import producer
        from .coffin import bits
        have, new = self.animals()[:ROWS], []
        for animal in have:
            name = self._name(animal)
            made_of = animal.kind, animal.look, name
            if self.twins.get(animal.id, (0, None))[1] == made_of:
                continue
            number = self._number(name) if name else None
            entity, cost = self._twin(animal, number)
            if number is not None and number not in self.told:
                cost += bits(number, name)
            if not self._take(entity.entity_id, cost):
                return False
            if number is not None:
                self.told[number] = name
                producer.ANNOUNCED[number] = name
            self._drop([animal.id])
            self.world.producer.add_entity(entity)
            self.twins[animal.id] = entity.entity_id, made_of
            new.append(entity.entity_id)
        self._drop([key for key in self.twins if key not in {a.id for a in have}])
        if new:
            def named() -> None:
                self.ready.update(n for n in new if n in self.bits)
                self.panels._changed()
            self.world.at(self.world.clock + BEFORE, named)
        return True

    def _drop(self, ids) -> None:
        for key in ids:
            if key in self.twins:
                number = self.twins.pop(key)[0]
                self.ready.discard(number)
                self._free(number)
                self.world.at(self.world.clock + AFTER, lambda number=number, prod=self.world.producer: prod.remove_entity(number))

    # -- opening and closing --
    def begin(self) -> bool:
        from . import producer
        told = {number: _asset(number) for number in SCRIPTS}
        if any(producer.ANNOUNCED.get(n, asset) != asset for n, asset in told.items()):
            log.warning("[MY STABLE] an announced number means something else: the list page stays")
            return False
        said = producer.BitWriter()
        producer.write_announced(said, told)
        full = producer.encode_ds_payload(self.parts(7, [12440] * min(ROWS, len(self.animals()))), 2).num_bits
        if not self._take("parts", said.num_bits + full):
            log.info("[MY STABLE] no room for the window (%d bits)", said.num_bits + full)
            return False
        self.told.update(told)
        producer.ANNOUNCED.update(told)
        if not self.tend():
            log.info("[MY STABLE] no room for the animals")
            return False
        log.info("[MY STABLE] %d animals, %d bits", len(self.twins), sum(self.bits.values()))
        self.world.at(self.world.clock + BEFORE, self._show)
        return True

    def _show(self) -> None:
        if not self.here() or self.panels.open is not None or not self.near():
            self.end()
            return
        register()
        self.panels._show(NAME)
        self.world.at(self.world.clock + WATCH, self._watch)

    def near(self) -> bool:
        thing, player = self.world.things.get(self.table), self.world.player
        return (thing is not None and player is not None and not getattr(getattr(self.server, "health", None), "down", False)
                and math.dist(player.position[:2], thing.place[:2]) <= REACH)

    def _watch(self) -> None:
        if self.over:
            return
        if self.open and self.near():
            self.world.at(self.world.clock + WATCH, self._watch)
            return
        self.end()

    def end(self) -> None:
        """Closed: what was sent for it goes, a moment after the last message that names it."""
        if self.over:
            return
        here = self.here()
        if self.open:
            self.panels._show(None)
        self.over = True
        self._drop(list(self.twins))
        self._free("parts")
        if here:
            self.world.at(self.world.clock + AFTER, self._forget)
        else:                                            # another join: no message of it names them
            self._forget()

    def _forget(self) -> None:
        from . import producer
        other = _now.told if _now is not None and _now is not self and not _now.over else {}
        for number, what in self.told.items():
            if number not in other and producer.ANNOUNCED.get(number) == what:
                del producer.ANNOUNCED[number]

    # -- what the body says --
    def parts(self, hud: int, twins: list | None = None) -> list:
        """`twins`: to measure, the entities of the rows."""
        from .inventory import AssetRef, EntityRef, ListOf
        from .mail_window import entity_copies
        from .producer import NodeHandle
        me = self.body
        if twins is None:
            twins = [n for key in sorted(self.twins) if (n := self.twins[key][0]) in self.ready]
        values = {U_VISIBLE: ListOf(AssetRef(PANEL)), U_PANELS: NodeHandle(me, hud, HUD_PANEL_LAYER), U_PANEL: NodeHandle(me, UI_AT, FRAME),
                  U_STABLES: NodeHandle(me, UI_AT, BODY), U_SRC: EntityRef(me)}
        ui = dict(_shape(UI), parent=TABLE_AT, branch_value=U_LINK | U_OPEN, var_values=values)
        out = [(TABLE_AT, TABLE, dict(_shape(TABLE), branch_value=0, var_values={T_ENUM: AssetRef(PANEL), T_STABLES: EntityRef(me)})),
               (UI_AT, UI, ui)]
        if self.step < 2 or not twins:
            return out
        values[U_MINE] = NodeHandle(me, UI_AT, MINE)
        chosen = self.twins.get(self.selected, (None,))[0]
        if chosen in twins:
            values[U_SELECTED] = EntityRef(chosen)
        ui.update(branch_value=U_LINK | U_OPEN | U_HAS_MINE, nodes=UI_NODES,
                  custom_data={EACH: entity_copies([(ROWS_AT + k, twin) for k, twin in enumerate(twins)])})
        out += [(ROWS_AT + k, ROW, dict(_shape(ROW), parent=UI_AT, branch_value=1, var_values={0: EntityRef(twin), 1: True}))
                for k, twin in enumerate(twins)]
        out.append((HOUSE_AT, HOUSE, dict(_shape(HOUSE), branch_value=HOUSE_OUT, var_values={0: ListOf(*map(EntityRef, twins))})))
        if self.step >= 3:
            active = self.twins.get(getattr(self.stable.animal, "id", None), (None,))[0]
            told = {OWNER_ACTIVE: EntityRef(active)} if active in twins else {}
            out.append((OWNER_AT, OWNER, dict(_shape(OWNER), branch_value=OWNER_OUT, var_values=told)))
        return out

    # -- the buttons --
    def _rows(self) -> list:
        """The animals' ids as the rows stand."""
        return [key for key in sorted(self.twins) if self.twins[key][0] in self.ready]

    def _say(self, text: str) -> None:
        from . import red_message
        text = text[:1].upper() + text[1:]
        if not red_message.say(text):
            self.stable.say(text)

    def _do(self, act, number: int) -> None:
        """The answer of the game's question can come a moment late: act() looks at everything again."""
        if not self.open:
            return
        before = self.stable.animal, len(self.animals())
        said = act(number)
        if (self.stable.animal, len(self.animals())) == before:          # refused, and `said` is why
            self._say(said.rstrip("."))
            return
        self.sure = None, 0.0
        if self.selected == number and all(a.id != number for a in self.animals()):
            self.selected = None                         # READ [29]: SelectedHorse = none
        self.stable.say(said)
        self.tend()
        self.panels._changed()

    def button(self, event: str) -> None:
        from . import ask_window
        number, one = self.selected, next((a for a in self.animals() if a.id == self.selected), None)
        if one is None or self.step < 3:
            return
        act = self.stable.make_active if event == MAKE_ACTIVE else self.stable.let_go
        why = ("Get off first" if one is self.stable.animal and self.stable.ridden else f"{one.name} still carries things of yours"
               if one.bags or one.gear else "") if event == REMOVE else ""
        if why:                                          # said before the question, not after it
            self._say(why)
            return
        if self.step >= 4 and ask_window.ask(self.server, ask_window.MAKE_ACTIVE if event == MAKE_ACTIVE else ask_window.REMOVE,
                                             lambda _text: self._do(act, number)):
            return
        if event == REMOVE and (self.sure[0] != number or self.world.clock > self.sure[1]):
            self.sure = number, self.world.clock + SURE
            self._say(f"{one.name} would be gone for good: Remove again")
            return
        self._do(act, number)

    def click(self, instance: int, state: int, event: str) -> bool:
        if (instance, state, event) == (UI_AT, FRAME, CLOSED):
            self.panels._show(None)
            return True
        if (instance, state) == (UI_AT, BODY) and event in (MAKE_ACTIVE, REMOVE):
            self.button(event)
            return True
        rows = self._rows()
        if event == SELECTED and state == 1 and 0 <= instance - ROWS_AT < len(rows):
            self.selected, self.sure = rows[instance - ROWS_AT], (None, 0.0)
            self.panels._changed()
            return True
        return False


def register() -> None:
    """Makes the window known by its name to panels.py and windows.py; only when it opens."""
    from . import panels, windows
    panels.PANEL_ASSET.setdefault(NAME, PANEL)
    windows.WINDOWS.setdefault(NAME, windows.Window(PANEL, UI, SHAPES[UI][0], frame=FRAME, x=CLOSED,
                                                    why_not="it is opened at a stables table (stable_panel.py)"))


# --- the hooks ----------------------------------------------------------------------------------------------------------
def open_at(server, stable, table: int) -> bool:
    """HOOK: ranch.at_thing. -> True: the window comes, or is on its way. False: the list page."""
    global _now
    if not enabled() or stable is None or getattr(server, "panels", None) is None or getattr(server, "ds_mode", 2) != 2:
        return False
    if _now is not None and not _now.over:
        if _now.here() and _now.table == table and not _now.open and _now.panels.open is None:
            return True                                  # the F before is on its way
        _now.end()
    one = None
    try:
        if not fits():
            return False
        one = Opening(server, stable, table)
        if one.begin():
            _now = one
            return True
    except Exception as ex:  # noqa: BLE001 - then the list page
        log.warning("[MY STABLE] no window: %s: %s", type(ex).__name__, ex)
    if one is not None:
        one.end()
    return False


def with_parts(instances: list, entity: int) -> list:
    """HOOK: ds/server.py, wire_instances. The same list while the window is shut. Never raises."""
    one = _now
    if one is not None and not one.over and not one.here():      # a new join began with the window open: its numbers go
        one.end()
    if one is None or not one.open or entity != one.body:
        return instances
    try:
        hud = next((row[0] for row in instances if row[1] == HUD), None)
        there, scripts = {row[0] for row in instances}, {row[1] for row in instances}
        if hud is None or there & set(range(TABLE_AT, OWNER_AT + 1)):
            return instances
        # Somebody else's 903 on the body would answer beside this one: then no row says ACTIVE, and that is all.
        return sorted([*instances, *(row for row in one.parts(hud) if row[1] != OWNER or OWNER not in scripts)], key=lambda row: row[0])
    except Exception as ex:  # noqa: BLE001
        log.error("[MY STABLE] the window could not be written: %s: %s", type(ex).__name__, ex)
        return instances


def feed_click(entity: int, instance: int, state: int, event: str) -> bool:
    """HOOK: window_registry.py, the chain `click`."""
    one = _now
    if one is None or not one.open or entity != one.body:
        return False
    try:
        return one.click(instance, state, event)
    except Exception:  # noqa: BLE001
        log.exception("[MY STABLE] the click")
        return False
