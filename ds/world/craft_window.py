"""What the button "craft" of the game's own crafting window needs besides the list (ALTA_CRAFT_BUTTON). NOT SEEN in the game.

The list itself is windows.py, ALTA_CRAFT_INSIDE=menu. With the list alone the button stays dead, for two reasons that are
READ in the game's script DR_Component_CraftingManager (reader/out/DR_Component_CraftingManager.txt, part RootScript_Proxy6):

  [21] MaxCanCraft = the smallest of count(Crafter.IStorageAccess.All, ingredient) / cost. IStorageAccess is given by
       DR_Component_StorageAccessor (script 1250): All = InStorages without the wallets. Without it: 0, "missing ingredients".
  [29] HasAvailableSlotForRecipe = Slots.Any(s => !s.ICraftingSlot.ActiveRecipe || the same recipe). `Slots` is variable 9 of
       script 356. Over an empty list that is false: "already crafting".
  [68] the click goes out only while there is no such reason.

So two things are sent, each only with its level of the switch:

  ALTA_CRAFT_BUTTON=storage   script 1250 on the body: InStorages and ViewStorages = [the backpack], bits 0 and 3
  ALTA_CRAFT_BUTTON=slot      that, and one empty crafting place: a thing of its own, recipe DR_CraftingSlot (script 346),
                              named in variable 9 (Slots) of script 356. "1" means the same.
  ALTA_CRAFT_BUTTON_LATER=40  for a test run: both come so many seconds after the join, and the game gets them with the
                              next change of a window or of the backpack. Until then script 1250 is on the body with nothing
                              in it. So one run can look at the list first.
Off (the default): nothing here is sent, and the bytes are the same as before. It only does something together with
ALTA_TRADE=1, ALTA_WINDOWS with crafting, and ALTA_CRAFT_INSIDE.

Where each number is READ:
  1250, its 4 variables (0 InStorages, 2 ViewStorages), its 4 bits     reader/out/DR_Component_StorageAccessor.txt
  356 variable 9 Slots, an entity list                                 reader/out/DR_Component_CraftingManager.txt, line "v9"
  346, 19 variables and 18 bits when Simulated, bits 0 and 2           reader/out/DR_CraftingSlot.txt, states [0] and [1]
  the recipe of the slot                                               the same file's first line, and 356 Proxy0 state [2]
  that 1250 belongs on the player's body                               reader/index.tsv: made by DR_PlayerContainers
The kinds of the variables are checked against data/script_state.json before anything is sent (kinds_fit).

INFERRED, so a run has to show it:
  * which bit of a state with several bits means "on": the first (bits 0 and 3 of 1250, bits 0 and 2 of 346);
  * that the game keeps the storages it is sent, although it steps the body's scripts itself;
  * that the game takes a thing made of a bare recipe (no Guid) in Simulated mode. The map is such a thing with a Guid
    (SEEN, run respond-20261223-003449); the player's arrow is one without, in Remote mode: no crash there, not seen either;
  * the slot is sent Simulated because script 356 state [17] makes the slots follow the player's prediction. It is sent
    without its creation data (the real one names its manager), as the body's scripts are.
The numbers the slot may get (57 down to 52) are used by nothing else: 41 to 46 are the weapons, 47 and 48 the helpers of the
own shot, 50 and 51 the map, 59 and up the backpack (worldmap.py, own_shot.py, sim.py).

ALTA_CRAFT_BAR=1 (25 December 2026, needs the slot): the bar on the HUD while something is made. NOT SEEN.
  READ: script 1218 part RootScript_UI state [4] puts one widget (WBP_CraftingSlot: name, how many are left, the bar, a cross) on the
  HUD for each of its CraftingSlots that has an ActiveRecipe. So variable 3 of 1218 names the slot, and while there is a job the
  slot's script 346 says RecipeCurrent (10), CountRemaining (12), FinalOutputCount (13, the number on the picture) and
  ProgressChaser (6), seconds of the recipe's CraftingTime, which the game counts on by itself; bit 3 = "making progress".
  The cross leaves the slot's script (window_actions.json: DR_CraftingSlot, exit 0 of its parts 4 and 5): the job is stopped.
  INFERRED: that the game keeps RecipeCurrent and CountRemaining as they are sent. In its script they are worked out of the
  Queue, which is not sent. If it works them out anew they are empty, and the HUD shows no bar, as without the switch.
  Without it the slot always says "free".

23 December 2026, what the runs showed and what was added (the note crafting-button.md has the whole of it):
  * SEEN: storage and slot go to the game without a crash (runs 013116 after 45 s, 094340 and 094453 from the join). The
    window was NEVER open while they were there: in 013116 it was closed 10 s before they came, in the other two nobody
    opened it. And the backpack of all three runs held nothing a recipe asks for. So the grey button of 013116 says nothing
    about this file; the picture craft_list.png was taken before the first recipe was picked, hence no ingredient tiles.
  * READ: the numbers "(28)" of the list, the have/need tiles, the "+" tile with its list and the number beside the button
    are all made by the game from ONE thing: Crafter.IStorageAccess.All, which is script 1250 here (script 356 part
    PopulateCraftingListGroupRow state 7; DR_Lib_Item parts Proxy21, EachCost, Proxy18, Proxy19). Nothing else is asked of
    a server for them.
  ALTA_CRAFT_BUTTON=provider  NEW, never sent: storage and slot, and the backpack gets the script that hands it to the player
                              as the real one does: DR_Component_StorageProvider (script 1149, made by DR_Backpack state 2),
                              AccessingEntities = [the body], its states 0, 1 and 2 on. Only if `slot` shows no numbers in
                              the list: then the game works the storages out again by itself (script 1250 state 0 collects
                              what the providers hand in) and throws ours away. It comes with the join, never later: a
                              thing that is in the game does not get one script more.
  Where its numbers are READ: reader/out/DR_Component_StorageProvider.txt (5 variables Simulated, 0 AccessingEntities; 8
  bits; [0] bit 0, [1] "is a container" bit 1, [2] the hand-over bit 2), reader/out/DR_Backpack.txt state 2.
  INFERRED: that a script more on the backpack is taken (the body takes such ones: 1250 itself); that the hand-over of a
  thing reaches another thing's script in the game's own stepping."""
from __future__ import annotations

import logging
import os

from .. import switches

log = logging.getLogger("ds.craft")

SWITCH, LATER = "ALTA_CRAFT_BUTTON", "ALTA_CRAFT_BUTTON_LATER"
MANAGER, MANAGER_MEMBERS, MANAGER_SLOTS = 356, 26, 9     # DR_Component_CraftingManager, Simulated; Slots
STORAGE, STORAGE_MEMBERS = 1250, 4                       # DR_Component_StorageAccessor, the same in every mode
IN_STORAGES, VIEW_STORAGES = 0, 2
STORAGE_BITS = 1 << 0 | 1 << 3                           # [0] takes the storages in, [2] hands them out
SLOT_RECIPE = "/Game/Alta/Gameplay/Core/Components/Crafting/DR_CraftingSlot.DR_CraftingSlot"
SLOT_SCRIPT, SLOT_MEMBERS, SLOT_BIT_COUNT = 346, 19, 18  # Simulated
SLOT_BITS = 1 << 0 | 1 << 2                              # [0] takes manager and speed in, [1] hands out "what I make": nothing
BAR = "ALTA_CRAFT_BAR"
WINDOW, WINDOW_MEMBERS, WINDOW_SLOTS = 1218, 16, 3        # DR_Component_CharacterCrafter, Simulated; CraftingSlots
PROGRESS, RECIPE, REMAINING, OUTPUT = 6, 10, 12, 13       # of the slot's script
MAKING_BIT = 1 << 3                                      # [4] the progress has a rate
BAR_KINDS = {PROGRESS: 16, RECIPE: 8, REMAINING: 4, OUTPUT: 4}       # bytes, as recorded (data/script_state.json)
CANCEL = (("DR_CraftingSlot", 4, 0), ("DR_CraftingSlot", 5, 0))
BAR_ROOM = 420                                           # bits more while something is made: 362, rounded up (MEASURED: test_craft_bar)
SLOT_IDS = (57, 56, 55, 54, 53, 52)
SLOT_ROOM = 500                                          # bits a slot takes in a message: 452, rounded up (MEASURED: test_craft_window)
PROVIDER, PROVIDER_MEMBERS, PROVIDER_BIT_COUNT = 1149, 5, 8       # DR_Component_StorageProvider, Simulated
ACCESSING = 0                                            # AccessingEntities
PROVIDER_BITS = 1 << 0 | 1 << 1 | 1 << 2                 # [0] is told who, [1] "I am a container", [2] hands itself to them
PROVIDER_ROOM = 320                                      # bits it adds to the backpack: 296, rounded up (MEASURED: test_craft_window)
LEVELS = ("storage", "slot", "provider")                 # each holds the ones before it


def level(text: str | None = None) -> str:
    """"" (off), "storage", "slot" or "provider", as ALTA_CRAFT_BUTTON says now."""
    text = (switches.text(SWITCH) if text is None else text).strip().lower()
    if text in ("", "0", "off", "no", "false"):
        return ""
    if text in ("1", "on", "yes", "true", "slot"):
        return "slot"
    if text in ("storage", "provider"):
        return text
    log.warning("%s=%r is not storage, slot, provider or 1: it stays off", SWITCH, text)
    return ""


def has(name: str, now: str | None = None) -> bool:
    """The level `now` (ALTA_CRAFT_BUTTON when None) holds the part `name`."""
    now = level() if now is None else now
    return now in LEVELS and LEVELS.index(now) >= LEVELS.index(name)


def later() -> float:
    try:
        return max(0.0, switches.number(LATER, 0.0))
    except ValueError:
        return 0.0


def _shape(netid: int, mode: int) -> dict | None:
    from . import script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    if not 0 <= netid < len(sim.ADIC_RECORDS):
        return None
    return script_state.state_for(sim.ADIC_RECORDS[netid], mode)


def kinds_fit() -> str:
    """"" when the game's recorded layouts are what this file was written for; else what is different. An entity list has
    the same kind in all three places, so a wrong member number shows here and not as a crash."""
    from . import producer
    sim_mode = producer.DS_SYNC_SIMULATED
    storage, manager, slot = _shape(STORAGE, sim_mode), _shape(MANAGER, sim_mode), _shape(SLOT_SCRIPT, sim_mode)
    if not storage or not manager or not slot:
        return "a layout is not recorded (data/script_state.json)"
    if (storage.get("var_members"), storage.get("branch_bits")) != (STORAGE_MEMBERS, 4):
        return f"script {STORAGE} has another layout"
    if manager.get("var_members") != MANAGER_MEMBERS:
        return f"script {MANAGER} has another layout"
    if (slot.get("var_members"), slot.get("branch_bits")) != (SLOT_MEMBERS, SLOT_BIT_COUNT):
        return f"script {SLOT_SCRIPT} has another layout"
    try:
        lists = {storage["var_kinds"][IN_STORAGES], storage["var_kinds"][VIEW_STORAGES], manager["var_kinds"][MANAGER_SLOTS]}
    except (KeyError, IndexError):
        return "the kinds of the variables are not recorded"
    if len(lists) != 1 or next(iter(lists))[0] != 16:
        return "the three entity lists are not of one kind"
    return ""


def provider_fits() -> str:
    """The same for the part that only ALTA_CRAFT_BUTTON=provider sends: "" or what is different."""
    from . import producer
    sim_mode = producer.DS_SYNC_SIMULATED
    provider, storage = _shape(PROVIDER, sim_mode), _shape(STORAGE, sim_mode)
    if not provider or not storage:
        return "the layout of script 1149 is not recorded (data/script_state.json)"
    if (provider.get("var_members"), provider.get("branch_bits")) != (PROVIDER_MEMBERS, PROVIDER_BIT_COUNT):
        return f"script {PROVIDER} has another layout"
    try:
        if provider["var_kinds"][ACCESSING] != storage["var_kinds"][IN_STORAGES]:
            return "AccessingEntities is not an entity list"
    except (KeyError, IndexError):
        return "the kinds of the variables are not recorded"
    return ""


def bar_fits() -> str:
    """The same for the bar (ALTA_CRAFT_BAR): "" or what is different."""
    from . import producer
    slot, window = _shape(SLOT_SCRIPT, producer.DS_SYNC_SIMULATED), _shape(WINDOW, producer.DS_SYNC_SIMULATED)
    manager = _shape(MANAGER, producer.DS_SYNC_SIMULATED)
    try:
        if any(slot["var_kinds"][n][0] != size for n, size in BAR_KINDS.items()):
            return f"the variables of script {SLOT_SCRIPT} are of another kind"
        if window["var_members"] != WINDOW_MEMBERS or window["var_kinds"][WINDOW_SLOTS] != manager["var_kinds"][MANAGER_SLOTS]:
            return f"script {WINDOW} has another layout"
    except (KeyError, IndexError, TypeError):
        return "a layout is not recorded (data/script_state.json)"
    return ""


class Work:
    """What the slot is making: one piece at a time."""

    def __init__(self, recipe: int, left: int, output: float, duration: float, seconds: float | None, began: float) -> None:
        self.recipe, self.left, self.output = recipe, left, output
        self.duration, self.seconds, self.began = duration, seconds, began      # the recipe's time, this piece's, the world's clock
        self._chaser = None

    def values(self, frame: int, now: float) -> dict:
        from .chaser import SECONDS_PER_FRAME, Chaser
        from .inventory import AssetRef
        if self._chaser is None:                         # kept: sent again in the middle, the bar does not begin again
            if self.seconds is None:                     # it waits (a station without fuel)
                self._chaser = Chaser.still(max(1, frame), 0.0)
            else:
                start = max(1, frame - int(round((now - self.began) / SECONDS_PER_FRAME)))
                self._chaser = Chaser.towards(start, 0.0, self.duration / max(0.05, self.seconds), self.duration)
        return {PROGRESS: self._chaser, RECIPE: AssetRef(self.recipe), REMAINING: float(self.left), OUTPUT: float(self.output)}


class Button:
    """One for each join (crafting.Crafting makes it). Knows whether the parts are there yet, and the slot's number."""

    def __init__(self, world, changed=None) -> None:
        self.world, self.changed = world, changed
        self._game = getattr(world, "things", None)      # sim.new_game makes a new one: then this join is over
        self.level = level()                             # read at the join: the body's scripts are chosen then
        self.armed = False
        self.slot: int | None = None                     # the slot's entity number, once it is in the world
        self.provider = False                            # the backpack hands itself to the body (level provider)
        self.work: Work | None = None                    # ALTA_CRAFT_BAR: what is being made now
        self.bar = False
        self.why_not = ""
        self._again: int | None = None                   # the frame of the body's last update, see with_body
        self._back = 0
        if not self.level:
            return
        self.why_not = kinds_fit()
        if self.why_not:
            log.warning("[CRAFT] %s is left out: %s", SWITCH, self.why_not)
            self.level = ""
            return
        if switches.on(BAR) and has("slot", self.level):
            why = bar_fits()
            self.bar = not why
            if why:
                log.warning("[CRAFT] %s is left out: %s", BAR, why)
        if self.level == "provider":                     # with the join or not at all: see the head of this file
            try:
                self._make_provider()
            except Exception as ex:  # noqa: BLE001 - storage and slot go on without it
                log.warning("[CRAFT] the backpack hands nothing over (%s=provider is left at slot): %s: %s", SWITCH,
                            type(ex).__name__, ex)
        wait = later()
        if wait > 0 and callable(getattr(world, "at", None)):
            world.at(world.clock + wait, self.arm)
            log.info("[CRAFT] the button's parts (%s) come %g s after the join", self.level, wait)
        else:
            self.arm()

    # -- the slot --
    def _body(self) -> int:
        return getattr(getattr(self.world, "player", None), "entity_id", 0) or 3

    def slot_scripts(self, frame: int = 1) -> list:
        from . import producer
        shape = _shape(SLOT_SCRIPT, producer.DS_SYNC_SIMULATED)
        bits, values = SLOT_BITS, {}
        if self.work is not None:
            bits, values = SLOT_BITS | (MAKING_BIT if self.work.seconds is not None else 0), self.work.values(frame, self.world.clock)
        return [{"id": 1, "script": SLOT_SCRIPT, "state": dict(shape, branch_value=bits, var_values=values)}]

    # -- the bar (ALTA_CRAFT_BAR) --
    def begins(self, recipe: int, left: int, output: float, duration: float, seconds: float | None) -> None:
        """A piece is begun and takes `seconds` (None: it waits). Never raises: the crafting goes on whatever is wrong with it."""
        if not self.bar or not self.armed or not self.slot_there():
            return
        self._shows(Work(recipe, left, output, duration, seconds, self.world.clock))

    def ends(self) -> None:
        if self.work is not None:
            self._shows(None)

    def _shows(self, work: Work | None) -> None:
        room, had = getattr(self.world, "room_bits", None), self.work
        try:
            if work is not None:
                from . import producer, spawns
                if had is None and room is not None and self.world.used_bits(wild=False) + BAR_ROOM > room:
                    log.warning("[CRAFT] no bar: the messages have no room for it")
                    return
                self.work = work
                spawns.encode_ds_data(self.slot_scripts(self.world.producer.frame_index + 1), producer.DS_SYNC_SIMULATED)
                work._chaser = None                      # that was the trial: it is dated by the message it goes out in
            self.work = work
        except Exception as ex:  # noqa: BLE001
            log.warning("[CRAFT] the bar is not shown: %s: %s", type(ex).__name__, ex)
            self.work = None
        if room is not None:                             # a bar that is there takes its room, one that is gone gives it back
            self.world.room_bits += BAR_ROOM * ((had is not None) - (self.work is not None))
        if callable(self.changed):
            self.changed()                               # the body's scripts go out again, and the slot's with them

    def cancels(self, source: int, leaving) -> bool:
        """Is this exit the cross of the bar? `source`: the entity it comes from."""
        return self.bar and self.slot is not None and source == self.slot and leaving in CANCEL

    def slot_entity(self, number: int, appear: int):
        """The empty crafting place. Simulated, and it goes with the body's data like the backpack and the map."""
        from . import producer, spawns
        asset = producer.ds_asset_id(SLOT_RECIPE)
        e = producer.Entity(entity_id=number, archetype="DR_CraftingSlot", sync_mode=producer.DS_SYNC_SIMULATED,
                            appear_frame=appear)
        e.bucket_mask = 1 << producer.REPLICATION_DESIRE_BUCKET
        e.bucket_payloads[producer.REPLICATION_DESIRE_BUCKET] = lambda frame: producer.encode_replication_desire_bucket(
            asset, frame_offset=max(0, frame - appear), guid=None)
        sent = producer.SentOnce()

        def ds_data(frame):
            if not sent.due(frame) and frame != self._again:
                return None
            sent.note(frame)
            return spawns.encode_ds_data(self.slot_scripts(frame), producer.DS_SYNC_SIMULATED, min(self._back, frame - sent.first))
        e.ds_data, e.ds_lost, e.ds_leader = ds_data, sent.lost, self._body()
        return e

    def provider_instance(self, number: int, interfaces: int = 0) -> dict:
        """The backpack's script that hands it to the body, as one more script of the backpack."""
        from . import producer
        from .inventory import EntityRef, ListOf
        shape = _shape(PROVIDER, producer.DS_SYNC_SIMULATED)
        return {"id": number, "script": PROVIDER, "entry": 0, "interfaces": interfaces,
                "state": dict(shape, branch_value=PROVIDER_BITS, var_values={ACCESSING: ListOf(EntityRef(self._body()))})}

    def _make_provider(self) -> None:
        """From the join on the backpack's scripts end with script 1149. The backpack writes its scripts anew each time it is
        sent (Bag.live), so this is one entry there and nothing of inventory.py changes."""
        from . import producer, spawns
        world = self.world
        bag = getattr(world, "bag", None)
        if bag is None or getattr(bag, "mode", None) != producer.DS_SYNC_SIMULATED:
            raise ValueError("there is no backpack in Simulated mode")
        why = provider_fits()
        if why:
            raise ValueError(why)
        if bag.backpack_id in getattr(getattr(world, "producer", None), "_shown", ()):
            raise ValueError("the backpack is in the game already")
        backpack, before = bag.backpack_id, bag.live.get(bag.backpack_id)
        if getattr(before, "craft_provider", False):
            before = before.plain                        # a second join of the same world: not twice
        plain = before or (lambda: bag._instances("backpack_small"))

        def scripts():
            mine = list(plain())
            if not self.here() or any(i.get("script") == PROVIDER for i in mine):
                return mine
            return mine + [self.provider_instance(1 + max(i["id"] for i in mine), mine[-1].get("interfaces", 0))]
        scripts.craft_provider, scripts.plain = True, before
        tried = scripts()
        if tried[-1].get("script") != PROVIDER:
            raise ValueError("the backpack's scripts could not be added to")
        spawns.encode_ds_data(tried, producer.DS_SYNC_SIMULATED)         # what is wrong with it shows here, not in a message
        room = getattr(world, "room_bits", None)
        if room is not None and world.used_bits(wild=False) + PROVIDER_ROOM > room:
            raise ValueError("the messages have no room for it")
        bag.live[backpack] = scripts
        if room is not None:
            world.room_bits -= PROVIDER_ROOM
        self.provider = True
        log.info("[CRAFT] the backpack (entity %d) hands itself to the player: script %d is on it", backpack, PROVIDER)

    def _make_slot(self) -> None:
        from . import producer
        world = self.world
        prod = getattr(world, "producer", None)
        if prod is None:
            raise ValueError("this world sends nothing")
        number = next((n for n in SLOT_IDS if n not in prod.entities), None)
        if number is None:
            raise ValueError("no number is free for it")
        room = getattr(world, "room_bits", None)
        if room is not None and world.used_bits(wild=False) + SLOT_ROOM > room:
            raise ValueError("the messages have no room for one more thing")
        appear = max(1, prod.frame_index + 1)                    # as a given item comes (give.py)
        producer.try_out([self.slot_entity(number, appear)])     # what is wrong with it shows here, not in a message
        prod.add_entity(self.slot_entity(number, appear))
        if room is not None:
            world.room_bits -= SLOT_ROOM
        self.slot = number

    def arm(self) -> None:
        """From now on the body's scripts name the backpack as storage, and (level slot) the slot. Never raises."""
        if self.armed or not self.level:
            return
        if has("slot", self.level):
            try:
                self._make_slot()
            except Exception as ex:  # noqa: BLE001 - the list without a button is better than no join
                log.warning("[CRAFT] no crafting slot, the button stays dead: %s: %s", type(ex).__name__, ex)
        self.armed = True
        log.info("[CRAFT] the crafting window's button: the backpack is named as storage%s",
                 f", the slot is entity {self.slot}" if self.slot else "")
        if callable(self.changed):
            self.changed()                               # the body's scripts go out again with them

    def with_body(self, frame: int, back: int = 0) -> None:
        """The body's script data goes out again in the message of `frame`: the slot's goes with it (as Bag.with_body)."""
        self._again, self._back = frame, back
        from . import craft_boxes                        # ALTA_CRAFT_BOXES; nothing without it
        craft_boxes.with_body(frame, back)

    # -- what the body's scripts say --
    def here(self) -> bool:
        """Still the join this was made for, and the switch still says so."""
        return bool(level()) and getattr(self.world, "things", None) is self._game

    def slot_there(self) -> bool:
        """The slot is in the world now. A name of a thing that is not there is never sent."""
        entity = getattr(getattr(self.world, "producer", None), "entities", {}).get(self.slot) if self.slot else None
        return entity is not None and entity.archetype == "DR_CraftingSlot" and not entity.leaving

    def live_state(self, netid: int, made: dict | None, state: dict, backpack: int) -> dict | None:
        from .inventory import EntityRef, ListOf
        if not self.level or not self.armed or not self.here():
            return made
        if (netid, state.get("var_members")) == (STORAGE, STORAGE_MEMBERS) and backpack:
            from . import craft_boxes                    # ALTA_CRAFT_BOXES: and the storage cabinet; the backpack alone without it
            bag = craft_boxes.storages(backpack)
            return dict(state, branch_value=state.get("branch_value", 0) | STORAGE_BITS,
                        var_values={**(state.get("var_values") or {}), IN_STORAGES: bag, VIEW_STORAGES: bag})
        if made is not None and self.slot_there() and (netid, made.get("var_members")) == (MANAGER, MANAGER_MEMBERS):
            return dict(made, var_values={**(made.get("var_values") or {}), MANAGER_SLOTS: ListOf(EntityRef(self.slot))})
        if self.bar and made is not None and self.slot_there() and (netid, made.get("var_members")) == (WINDOW, WINDOW_MEMBERS):
            return dict(made, var_values={**(made.get("var_values") or {}), WINDOW_SLOTS: ListOf(EntityRef(self.slot))})
        return made


# --- the form of creation data (what ALTA_CRAFT_INSIDE=menu sends) ---
FORM = "ALTA_CRAFT_CREATION"


def write_struct(p, record: int, members: int, store: int = 1, values: dict | None = None) -> None:
    """One interface's values in a script's creation data. As it stands this writes EXACTLY what
    producer.write_variable_scope writes, so producer.write_creation needs no hook and none should be put in.

    Corrected by the reviewer (23 December 2026). The first version left one `1` bit out, on the inference that the game's
    type for a script's variables (09f1f751) holds a struct (6331d15f) as its one member and so asks one question more.
    That is not so:
      READ, emulator_out/ghidra/out/step6/types_live.txt (the game's own list of types):
        T 6331d15f Alta::FDSStruct               members=1   M 0 Data      @0x0 size=0x70 kind=14d447bb0
        T 09f1f751 Alta::FDSVariableScopeSummary members=1   M 0 Variables @0x0 size=0x70 kind=14d447bb0
      Both have one member of the same kind at the same place. They are read the same way: member changed, its type
      changed, the type, the members.
      SEEN, run respond-20261222-231544: the game's clicks carry an FDSStruct (FClientOnlyExitInput.Data) and
      input_decode._Reader.typed reads it as "its Data changed, its type changed, the type"; 23 of them were read to the end.
    So the form with five `1` bits is right for creation data too (148b0aee0 and 148b07e50 call 149e91bf0 with the same
    flags). ALTA_CRAFT_CREATION=short writes the one-bit-shorter form; by the above it is out of step and is expected to
    crash the game. It is kept only so that the test can show the difference: do not use it in a run."""
    from . import producer
    scope = producer.BitWriter()
    producer.write_variable_scope(scope, record, members, store, values)
    if switches.text(FORM).strip().lower() != "short":
        producer.append_bits(p, scope)
        return
    r = producer.BitReader(scope.to_bytes(), scope.num_bits)
    head = [r.read_bit() for _ in range(5)]
    if head != [1, 1, 1, 1, 1]:
        raise ValueError("the variables do not begin as this was written for: nothing is sent")
    for _ in range(4):
        p.write_bit(1)
    left = scope.num_bits - 5
    p.write_bits(int.from_bytes(scope.to_bytes(), "little") >> 5, left)


_now: Button | None = None                               # of the newest join: the server has one player


def joined(world, changed=None) -> Button:
    """Called by crafting.Crafting for each join. Never raises."""
    global _now
    try:
        _now = Button(world, changed)
    except Exception as ex:  # noqa: BLE001 - crafting through the chat must go on
        log.warning("[CRAFT] %s is left out: %s: %s", SWITCH, type(ex).__name__, ex)
        _now = Button.__new__(Button)
        _now.world, _now.changed, _now.level, _now.armed, _now.slot, _now.why_not = world, changed, "", False, None, str(ex)
        _now.provider = _now.bar = False
        _now.work = None
        _now._again, _now._back, _now._game = None, 0, None
    return _now


def body_scripts(extra: str) -> str:
    """The body's scripts plus the storage accessor: at the end, so the numbers of the others stay. Only when the crafting
    manager (356) is among them, which is what asks for it. HOOK: panels.HudPanels.body_scripts."""
    have = {item.strip().partition(":")[0] for item in extra.split(",")}
    if not level() or kinds_fit() or str(MANAGER) not in have or str(STORAGE) in have:
        return extra
    return f"{extra},{STORAGE}"


def live_state(netid: int, made: dict | None, state: dict, backpack: int = 0) -> dict | None:
    """`made` is what windows.live_state gave for this script (None: it has no part in it), `state` what it was given.
    -> `made` itself while the switch is off. HOOK: panels.HudPanels.live_state."""
    from . import learning
    made = learning.window_state(netid, made)            # ALTA_LEARN_WINDOW: the list without what is not learned; `made` while off
    if _now is None or not _now.level:
        return made
    try:
        return _now.live_state(netid, made, state, backpack)
    except Exception as ex:  # noqa: BLE001
        log.error("[CRAFT] the button's parts could not be written: %s: %s", type(ex).__name__, ex)
        return made
