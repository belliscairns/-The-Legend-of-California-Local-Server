"""Items, containers and equipment slots: tables and wire encoders (22 December 2026).

The server sends one bag with ALTA_BAG=1 (class Bag, below). Notes with the evidence for every line:
emulator_out/ghidra/out/step6/g3inventory/NOTES.md. Labels there: READ (game code or game files), INFERRED.

How the game holds an inventory (READ from the game's files and its live type list):
  * An item is an ENTITY. Its recipe is a configured recipe (a DCR_ asset, for example DCR_Weapon_WoodenBow) on top
    of a plain recipe (a DR_ asset, for example DR_PlayerWeapon_Firearm). On the wire bucket 0 names the DR_ asset
    (64-bit id) plus the DCR's own Guid (148c3d220, 148c3c960: the id must resolve to a UDeclareRecipe, and a
    UDeclareConfiguredRecipe is not one).
  * A container is an entity whose script DR_Component_ItemContainer (NetId 24) runs the `ItemContainer` state; its
    ledger is a script variable (a map slot number -> STU_ItemStack {Entity, Count, ...}).
  * The player's containers are separate entities: one backpack item (DCR_Backpack_Small at the start), one wallet
    and one entity per equipment slot (DCR_EquipmentSlot_*). The body's script DR_PlayerContainers (NetId 650)
    holds their entity ids in its variables and shows them to the other scripts as ITF_IPlayerContainers.
  * DR_WeaponManager (NetId 225) reads those slots and keeps ActiveSlot / ActiveWeaponEntity.
  * Nothing of this has its own message or bucket: it is bucket 0 (recipe, guid, creator) plus the script data
    (instances, branch bits, variables) of each entity.

What this module gives:
  ITEMS                         asset path, asset id, Guid and base recipe of a few items and slots
  WEAPON_MANAGER_VARS_*         member numbers of DR_WeaponManager's variables per sync mode
  PLAYER_CONTAINERS_VARS_*      member numbers of DR_PlayerContainers' variables per sync mode
  encode_replication_desire()   bucket 0 with the Guid and the Creator entity
  write_variable_scope()        producer.write_variable_scope under its old name (it takes every value below)
  EntityRef, AssetRef, WholeNumber, ListOf, Optional_, StructOf, AnyValue, SlotMap
                                values of variables that are not a bare number; item_stack() builds STU_ItemStack
  write_instance_recipe()       the per-instance HasRecipe part (needs the client's guid table, see load_guid_table)
"""
from __future__ import annotations

import json
import logging
import os
import struct
from dataclasses import dataclass
from pathlib import Path

from ..unreal.bitio import BitWriter
from . import item_catalog, producer
from .producer import (BucketPayloadUnknown, TAG_PRIM, _write_float, _write_int_delta, _write_packed_u16,
                       _write_run, append_bits, ds_asset_id, write_netid, write_packed_u32)
from .. import switches

log = logging.getLogger("ds.inventory")

# --- script NetIds (records of Alta.adic; READ with sim.load_adic on the shipped file) -----------------------
NETID_WEAPON_MANAGER = 225          # DR_WeaponManager:RootScript_Compiled        (on the body)
NETID_PLAYER_CONTAINERS = 650       # DR_PlayerContainers:RootScript_Compiled     (on the body)
NETID_COMPONENT_ITEM = 15           # DR_Component_Item:RootScript_Compiled       (on every item)
NETID_COMPONENT_ITEM_CONTAINER = 24  # DR_Component_ItemContainer:RootScript_Compiled
NETID_ITEM_ROOT = 402               # DR_Item:RootScript_Compiled
NETID_EQUIPABLE_ITEM_ROOT = 160     # DR_Equipable_Item:RootScript_Compiled
NETID_FIREARM_ROOT = 69             # DR_PlayerWeapon_Firearm:RootScript_Compiled (bows are "firearms" here)
NETID_EQUIPMENT_SLOT_ROOT = 106     # DR_IEquipmentSlotDefault:RootScript_Compiled
NETID_BACKPACK_COMPONENT = 2650     # DR_Backpack:RootScript_Compiled
NETID_LIBRARY_WRAPPER = 4911        # DR_TEMP_ProcLibWrapper:RootScript_Compiled (on the library entity)
NETID_LIBRARY_ITEM = 520            # DR_Lib_Item:RootScript_Compiled            (on the library entity)
NETID_UI_MANAGER = 3257             # DR_Player_UIManager_Client:RootScript_Compiled (on the body)
LIBRARY_RECIPE = "/Game/Alta/Gameplay/Core/Entities/DR_TEMP_ProcLibWrapper.DR_TEMP_ProcLibWrapper"
# DR_MainEntity's variable procLibWrapper, by the number of variables of the sync mode: member 9 of the 11 the
# Simulated type has, member 3 of the 4 the Viewed type has (READ: DR_MainEntity.uasset, data/script_state.json).
MAIN_PROC_LIB_WRAPPER = {11: 9, 4: 3}

_G = "/Game/Alta/Gameplay/"


def _item(asset: str, guid: tuple[int, int, int, int], base: str, **more) -> dict:
    path = f"{asset}.{asset.rsplit('/', 1)[1]}"
    base_path = f"{base}.{base.rsplit('/', 1)[1]}"
    return dict(asset=path, asset_id=ds_asset_id(path), guid=guid, guid_bytes=struct.pack("<4I", *guid),
                base_recipe=base_path, base_recipe_id=ds_asset_id(base_path),
                root_script=base_path + ":RootScript_Compiled", **more)


# READ from the game's files with emulator_out/ghidra/out/step6/g3inventory/item_table.py (the Guid is the "Guid"
# of the asset's own JSON; base = the first DR_ recipe up the "Recipe" chain).
ITEMS = {
    "wooden_bow": _item(_G + "WorldObjects/Items/Weapons/DCR_Weapon_WoodenBow",
                        (2496623266, 1178271761, 843071396, 2330758907), _G + "Weapons/DR_PlayerWeapon_Firearm",
                        max_stack=1, equip_type="STUI_EquipType_Weapon_Primary"),
    "recurve_bow": _item(_G + "WorldObjects/Items/Weapons/DCR_Weapon_RecurveBow",
                         (2215764195, 1100694200, 2024309407, 513715822), _G + "Weapons/DR_PlayerWeapon_Firearm",
                         max_stack=1, equip_type="STUI_EquipType_Weapon_Primary"),
    "arrows_tier1": _item(_G + "WorldObjects/Items/Ammo/DCR_Ammo_Arrows_Tier1",
                          (4143405408, 1189770861, 1628993664, 474147168), _G + "Core/Items/Equip/DR_Equipable_Item",
                          max_stack=100),
    "backpack_small": _item(_G + "WorldObjects/Items/Bags/DCR_Backpack_Small",
                            (3638333834, 1109424384, 2811441580, 446913455), _G + "Core/Items/Equip/DR_Equipable_Item",
                            max_stack=1, slot_count=30),
    "potato": _item(_G + "WorldObjects/Items/Food/Edible/DCR_Item_Potato",
                    (68001708, 1120513684, 3430780862, 2470080902), _G + "WorldObjects/Items/Food/DR_Food_New", max_stack=20),
    "skinning_knife_t1": _item(_G + "Systems/Gathering/DCR_Tool_SkinningKnife_T1",
                               (2700554650, 1091292204, 4076083371, 1831157437),
                               _G + "Core/Items/Equip/DR_Equipable_Item", max_stack=1),
    "shirt_t0": _item(_G + "WorldObjects/Items/Apparel/DCR_Apparel_Shirt_T0",
                      (425110864, 1268201907, 201130405, 2053081382), _G + "WorldObjects/Items/Apparel/DR_Equipable_Clothing",
                      max_stack=1),
    "pants_t0": _item(_G + "WorldObjects/Items/Apparel/DCR_Apparel_Pants_T0",
                      (2682849823, 1157955215, 4147373996, 3794676424), _G + "WorldObjects/Items/Apparel/DR_Equipable_Clothing",
                      max_stack=1),
    "stone": _item(_G + "WorldObjects/Items/Components/DCR_Item_Stone",
                   struct.unpack("<4I", bytes.fromhex("b75a2df9fadb0646a289df514c99f27e")),
                   _G + "Core/Entities/DR_Item"),
    # equipment slots: entities too
    "slot_primary1": _item(_G + "Core/Items/Equip/Slots/DCR_EquipmentSlot_Weapon_Primary1",
                           (2972552653, 1142133084, 2817424518, 1841878290),
                           _G + "Core/Items/Behaviors/DR_IEquipmentSlotDefault"),
    "slot_primary2": _item(_G + "Core/Items/Equip/Slots/DCR_EquipmentSlot_Weapon_Primary2",
                           (2021512116, 1080615170, 2116742547, 4018340604),
                           _G + "Core/Items/Behaviors/DR_IEquipmentSlotDefault"),
    "slot_secondary": _item(_G + "Core/Items/Equip/Slots/DCR_EquipmentSlot_Weapon_Secondary",
                            (856142660, 1252924243, 1584448898, 3884095216),
                            _G + "Core/Items/Behaviors/DR_IEquipmentSlotDefault"),
    "slot_ammo_arrows": _item(_G + "Core/Items/Equip/Slots/DCR_EquipmentSlot_Weapon_Ammo_Arrows",
                              (60155472, 1171247830, 3644651186, 1999858115),
                              _G + "Core/Items/Behaviors/DR_IEquipmentSlotDefault"),
}
item_catalog.add_items(ITEMS)            # and every other item of the game, from data/item_catalog.json

# --- variable member numbers -----------------------------------------------------------------------------------
# DR_WeaponManager (NetId 225). Simulated (mode 2): variables type 175, 46 members = the script's 46 variables in
# the order the asset stores them (READ: DR_WeaponManager.uasset; the kinds and sizes of all 46 match
# data/script_state.json). Kinds: E entity id, N number, B true/false, - not a plain value (not modelled here).
_WM_SIM = ("RightHandItem:-", "RotateWeapons_SlotsOrdered:-", "SlotIndex:-", "SlotIndexPrev:-",
           "EmptyReticleWidget:-", "WheelWidget:-", "ActiveSlot:N", "ActiveSlotBeforeCarry:N",
           "ActiveSlotBeforeSheath:N", "ActiveSlotDesired:N", "ActiveTool:E", "ActiveWeaponEntity:E",
           "ActiveWeaponEntityPrev:E", "AuxWeaponSlot:E", "HighlightedTool:E", "ItemMisc:E",
           "LastWeaponEntityDrawn:E", "LeftHandEntity:E", "OverrideActiveSlotDesired:N", "OverrideEntityPrimary1:E",
           "OverrideEntityPrimary2:E", "OverrideEntitySecondary:E", "OverrideEntityToolPick:E",
           "PrimaryWeaponSlot:E", "RotateWeapon_CurrentIndex:N", "RotateWeapon_Increment:N",
           "SecondaryWeaponSlot:E", "SlotToSwapTo:N", "ToolFishing:E", "ToolMine:E", "ToolWood:E",
           "WeaponPrimary1:E", "WeaponPrimary2:E", "WeaponSecondary:E", "WeaponToDraw:E", "AttemptWeaponChange:B",
           "Camera3p:B", "Cast3pShadow:B", "DrawStart:B", "Force3pNoShadow:B",
           "SelectWheelSlotImmediatelyRequested:B", "SkipStow:B", "Stow:B", "ToolWheelOpened:B",
           "WeaponBeingStowed:B", "ToggleView3p:B")
# Viewed (mode 1): variables type 179, 16 members. INFERRED: the 14 names found in the saved runtime dump
# (dsscript/s225_rt.pkl), put in the script's order; their kinds and sizes match all 16 recorded members.
# Member 14 is the one name not found in the dump (WeaponBeingStowed is the only one that fits).
_WM_VIEWED = ("SlotIndex:-", "EmptyReticleWidget:-", "ActiveSlot:N", "ActiveSlotBeforeCarry:N",
              "ActiveSlotDesired:N", "ActiveWeaponEntity:E", "AuxWeaponSlot:E", "LeftHandEntity:E",
              "OverrideActiveSlotDesired:N", "PrimaryWeaponSlot:E", "SecondaryWeaponSlot:E",
              "AttemptWeaponChange:B", "DrawStart:B", "SkipStow:B", "WeaponBeingStowed:B", "ToggleView3p:B")
# DR_PlayerContainers (NetId 650). Simulated: type 124, 31 members (READ the same way; kinds match).
_PC_SIM = ("_StartingItemStack:-", "OnEquipped_ItemStack:-", "AllContainers:-", "ContainersNeedingLawlessClear:-",
           "EquipmentContainers:-", "InventoryContainers:-", "InventoryExpansionItemContainers:-",
           "InventoryExpansionSlots:-", "OnStorableAdded_Items:-", "RanchCurrencyToMove:-", "_idx:N",
           "AuxiliaryWeaponSlot:E", "Backpack:E", "BootsApparelSlot:E", "CoatApparelSlot:E", "GliderSlot:E",
           "GlovesApparelSlot:E", "HatApparelSlot:E", "HealSlot:E", "InventorySlot:E", "LightSlot:E",
           "PantsApparelSlot:E", "PrimaryWeaponSlot1:E", "PrimaryWeaponSlot2:E", "SecondaryWeaponSlot:E",
           "ShirtApparelSlot:E", "ToolFishing:E", "ToolMining:E", "ToolSkinning:E", "ToolWood:E", "Initialized:B")
# Viewed: type 128, 25 members (names SEEN in the running game, 22 December 2026).
_PC_VIEWED = ("OnEquipped_ItemStack:-", "AllContainers:-", "EquipmentContainers:-",
              "InventoryExpansionItemContainers:-", "InventoryExpansionSlots:-", "OnStorableAdded_Items:-") + tuple(n for n in _PC_SIM if n.endswith(":E"))


def _table(spec: tuple[str, ...]) -> dict[str, tuple[int, str]]:
    return {s.rsplit(":", 1)[0]: (i, s.rsplit(":", 1)[1]) for i, s in enumerate(spec) if not s.startswith("?")}


WEAPON_MANAGER_VARS_SIMULATED = _table(_WM_SIM)      # type 175, 46 members
WEAPON_MANAGER_VARS_VIEWED = _table(_WM_VIEWED)      # type 179, 16 members
PLAYER_CONTAINERS_VARS_SIMULATED = _table(_PC_SIM)   # type 124, 31 members
PLAYER_CONTAINERS_VARS_VIEWED = _table(_PC_VIEWED)   # type 128, 25 members
VAR_TYPES = {(NETID_WEAPON_MANAGER, 1): (179, 16), (NETID_WEAPON_MANAGER, 2): (175, 46),
             (NETID_PLAYER_CONTAINERS, 1): (128, 25), (NETID_PLAYER_CONTAINERS, 2): (124, 31)}

# Branch bits of DR_WeaponManager (99 bits; dsscript/s225_tree.txt, w2walkdata/rt_branches.py on s225_rt.pkl).
WM_BIT_FIRST_PERSON = 59   # Condition 42: 1 = ImplementOut 43 and the first-person part, 0 = CameraScene 48
WM_BIT_FP_SCENE_PICK = 61  # Condition 44 (Simulated only): which of the two FirstPersonScene states (46 / 47)
WM_BIT_IMPLEMENT_OUT = 53  # Condition 28: 1 = ImplementOut 29 (the script shows its values to other scripts)


# --- values that are more than a bare number --------------------------------------------------------------------
# READ (22 December 2026): the generic delta reader's method table 14da28940 and its methods 149e94cc0 (struct),
# 149e939e0 (value of a declared struct), 149e93de0 (list), 149e94200 (optional), 149e93610 (map), 149e94370 (plain).
# The reader asks a stream of yes/no questions; the noes before a yes are packed into one run code (149e91dd0), and
# runs go straight across the borders of structs, lists and maps. `Asker` is that stream. A value writes itself with
# write_delta(p), called after the yes that it changed at all, and returns the noes left over.
TAG_ARR = 0x41727220    # 'Arr '
TAG_OPTN = 0x4F70746E   # 'Optn'
TAG_DSAS = 0x44534173   # 'DSAs'
TAG_VRNT = 0x56726E74   # 'Vrnt'
TAG_REF = 0x52656620    # 'Ref '


class Asker:
    def __init__(self, p: BitWriter) -> None:
        self.p, self.noes = p, 0

    def no(self, count: int = 1) -> None:
        self.noes += count

    def yes(self, tag: int | None = None) -> None:
        _write_run(self.p, self.noes)
        self.noes = 0
        if tag is not None:
            self.p.write_bits(tag, 32)

    def value(self, value) -> None:
        """One member, element or map value whose previous value is the default."""
        if value is None or value is False or (type(value) in (int, float) and value == 0):
            self.no()
        elif hasattr(value, "write_delta"):
            if getattr(value, "empty", False):
                self.no()
            else:
                self.yes()
                self.noes = value.write_delta(self.p)
        elif value is True:
            self.yes(TAG_PRIM)
            self.p.write_bit(1)
        else:
            self.yes(TAG_PRIM)
            _write_float(self.p, float(value))


@dataclass(frozen=True)
class EntityRef:
    """An entity-id variable value (Alta::FEntityId, one uint32 member `Data`)."""
    entity_id: int

    def write_delta(self, p: BitWriter) -> int:
        if not self.entity_id:
            return 1                         # its one member `Data` did not change
        q = Asker(p)
        q.yes(TAG_PRIM)
        _write_int_delta(p, int(self.entity_id))
        return q.noes


@dataclass(frozen=True)
class AssetRef:
    """An asset variable (Alta::FDSAsset) by NetId."""
    netid: int

    def write_delta(self, p: BitWriter) -> int:
        q = Asker(p)
        q.yes(TAG_DSAS)
        write_netid(p, self.netid)
        return q.noes


@dataclass(frozen=True)
class WholeNumber:
    """A bare int32 / uint32 (a map's slot number). Not a script Number: those are floats."""
    number: int

    @property
    def empty(self) -> bool:
        return self.number == 0

    def write_delta(self, p: BitWriter) -> int:
        p.write_bits(TAG_PRIM, 32)           # a plain value has no second question
        _write_int_delta(p, self.number)
        return 0


def _write_count_delta(p: BitWriter, count: int) -> None:
    """A list's length (146f1df60, READ): `111` = 0; `0` sign + 4 bits; `10` sign + 8 bits; `110` sign + 32 bits."""
    if count == 0:
        p.write_bits(7, 3)
        return
    prefix, width = ((0,), 4) if count < 16 else ((1, 0), 8) if count < 256 else ((1, 1, 0), 32)
    for bit in prefix:
        p.write_bit(bit)
    p.write_bit(0)
    p.write_bits(count, width)


class ListOf:
    """A list variable (TArray): its length, then every element against its default."""

    def __init__(self, *items) -> None:
        self.items = items

    @property
    def empty(self) -> bool:
        return not self.items

    def write_delta(self, p: BitWriter) -> int:
        q = Asker(p)
        if self.empty:
            q.no()                           # the length did not change
            q.no()                           # nothing moved
            return q.noes
        q.yes(TAG_ARR)
        _write_count_delta(p, len(self.items))
        q.no()                               # no element was compared from the far end
        for item in self.items:
            q.value(item)
        return q.noes


class Optional_:
    """An optional variable that is set (TOptional). An unset one is left out."""

    def __init__(self, value) -> None:
        self.value = value

    def write_delta(self, p: BitWriter) -> int:
        p.write_bits(TAG_OPTN, 32)           # the yes was "set or unset changed"
        q = Asker(p)
        q.value(self.value)
        return q.noes


class StructOf:
    """A value of a declared struct (Alta::FDSStruct): `type_id` in the game-wide type store, `members` in that type,
    `values` {member number: value}. One question for its Data, one for its type, then one or more per member."""

    def __init__(self, type_id: int, members: int, values: dict | None = None, store: int = 1) -> None:
        self.type_id, self.members, self.values, self.store = type_id, members, dict(values or {}), store
        if any(not 0 <= i < members for i in self.values):
            raise BucketPayloadUnknown("a struct value names a member its type does not have")

    def write_delta(self, p: BitWriter) -> int:
        q = Asker(p)
        q.yes()                              # its Data changed
        q.yes()                              # ... and the type of it
        producer._write_type_ref(p, self.type_id, self.store)
        for index in range(self.members):
            q.value(self.values.get(index))
        return q.noes


class AnyValue:
    """The box a script map keeps its values in (Alta::FDSPropertyGenericValue, 24 bytes): one of 97 types, READ
    22 December 2026 from the function that lists them, 148eb4b70: 24 types times plain / list / optional / map.
    Number 32 is a value of a declared struct, kept behind a pointer to TWrapper<FDSStruct>. Its number on the wire is
    the type's own id at +0x30, 3e2bab22 (SEEN 22 December 2026, type_ids_live.py), not the name hash f12317b5.
    Questions: the box changed (the caller asks), its Data changed + 'Vrnt' + the number (149e950a0), the pointer
    changed, its type changed + 'Ref ' + 1 + the type's 32 bits (149e94560), then the struct as always. The game's
    helper for the pointed-to value (146911f80) asks nothing itself.
    Without the box the game stops at the first tag, reads on out of step and crashes (SEEN, run 023557)."""
    STRUCT, STRUCT_WRAPPER = 32, 0x3E2BAB22

    def __init__(self, value: StructOf) -> None:
        self.value = value

    def write_delta(self, p: BitWriter) -> int:
        q = Asker(p)
        q.yes(TAG_VRNT)
        _write_count_delta(p, self.STRUCT)
        q.yes()
        q.yes(TAG_REF)
        p.write_bit(1)                       # there is a type
        p.write_bits(self.STRUCT_WRAPPER, 32)
        q.value(self.value)
        return q.noes


class SlotMap:
    """A script map with number keys (TDSMap<FDSNumber>): an item container's ledger, slot -> item stack. The part
    in <> is the KEY's type, and a script Number is a float; every value sits in an AnyValue box. The game first copies the previous map (empty here), then reads "one more", slot, value until a no, and then
    "one more" and the slot number of every slot that was removed until a no."""

    def __init__(self, slots: dict) -> None:
        self.slots = dict(slots)

    @property
    def empty(self) -> bool:
        return not self.slots

    def write_delta(self, p: BitWriter) -> int:
        q = Asker(p)
        for slot in sorted(self.slots):
            q.yes()                          # one more slot
            q.value(float(slot))
            q.value(AnyValue(self.slots[slot]))
        q.no()                               # no more slots
        q.no()                               # none removed
        return q.noes


# STU_ItemStack: number 497 in the game-wide type store of this build (SEEN 22 December 2026, global_types.py).
ITEM_STACK_TYPE, ITEM_STACK_MEMBERS = 497, 9
_STACK = ("Entity", "Count", "ItemCreationContext", "HasBeenPickedUp", "SoftLocked", "HardLocked", "TEMP_IsBonus",
          "TEMP_LawlessCount", "MetaData")


def item_stack(entity_id: int, count: float = 1.0, picked_up: bool = True, **more) -> StructOf:
    """One STU_ItemStack: which item entity, and how many."""
    named = {"Entity": EntityRef(entity_id), "Count": float(count), "HasBeenPickedUp": bool(picked_up), **more}
    return StructOf(ITEM_STACK_TYPE, ITEM_STACK_MEMBERS, {_STACK.index(k): v for k, v in named.items()})


# DR_Component_ItemContainer (NetId 24), 45 branch bits. Names SEEN in the running game (22 December 2026).
# Viewed: type 79, 10 members. Simulated: type 75, 30 members, of which number 21 (_LockedSlotIdx) is not sent.
_IC_VIEWED = ("Permissions_Add:-", "Permissions_Add_Final:-", "Permissions_Remove:-", "Permissions_Remove_Final:-",
              "Ledger:-", "OnItemsAdded_Items:-", "AvailableSlotCount:-", "BaseSlotCount:-", "SlotCount:-",
              "OccupiedSlotCount:N")
# Member numbers in the Simulated type (29 sent; READ, script_vars.py, kinds match the recorded ones), and the two
# conditions that hold for a backpack: bit 5 "BaseSlotCount is set", bit 18 "GridBased".
_IC_SIMULATED = {"Ledger": 9, "AvailableSlotCount": 18, "BaseSlotCount": 19, "SlotCount": 20,
                 "DEBUG_SimulateSlotBeingDragged": 21, "DragHeartbeatSlot": 22, "OccupiedSlotCount": 23,
                 "GridBased": 26, "SupportSoftLocking": 28}
# Two of them hold a slot number, with -1 for "none" (READ: their start values in DR_Component_ItemContainer). They have
# to be sent: a variable the server leaves out is 0 in the game, not its start value, and 0 is the first slot. The first
# slot then counts as "being dragged": it is dark and takes no drag, no selecting and no right click (READ: the script's
# IsBeingDragged; SEEN, picture of run 040307). Notes: emulator_out/swarm2/slot-one/NOTES.md.
_IC_NO_SLOT = {"DEBUG_SimulateSlotBeingDragged": -1.0, "DragHeartbeatSlot": -1.0}
_IC_BRANCH_SIMULATED = 1 << 5 | 1 << 18
# DR_Component_Item: bit 5 = Condition 4, Registered: opens the part that publishes the item's picture and name;
# bit 9 = Condition 14, can be stacked (READ: emulator_out/ghidra/out/step6/i2itemlib/s15_tree.txt).
_ITEM_BRANCH_SIMULATED = 1 << 5 | 1 << 9
ITEM_REGISTERED = {producer.DS_SYNC_VIEWED: 5, producer.DS_SYNC_SIMULATED: 15}       # DR_Component_Item's `Registered`


def _item_branch(key: str) -> int:
    """The branch bits of an item's script 15. Condition 14 (bit 9) is "MaxStackCount > 1 || ForceFungible" (READ in the text
    of DR_Component_Item), so not for what a slot holds only one of, a weapon for example. The backpack itself keeps the
    bit: every game so far got it that way."""
    single = ITEMS[key].get("max_stack") == 1 and not item_catalog.rows().get(key, {}).get("fungible")
    return _ITEM_BRANCH_SIMULATED & ~(1 << 9) if single and key != "backpack_small" else _ITEM_BRANCH_SIMULATED


class Bag:
    """The player's backpack and what is in it, as the game holds them: the backpack is an entity whose container
    script has a ledger (slot -> item stack), each item is an entity of its own, and script 650 on the body names
    the backpack. Lives on the server's world (Simulation.bag).

    `contents` is [(key of ITEMS, count)], one slot each from slot 0. The backpack and the items are sent in Simulated
    mode, like the player's body: the grid of slots is drawn by a part of the container script that runs in no other
    mode (state 23, SimulatedClientProxy; READ). In Viewed mode (ALTA_BAG_MODE=1) the inventory opens with an empty
    frame (SEEN, run 033126)."""

    def __init__(self, contents=(("stone", 3),), first_id: int = 60, branches: dict | None = None,
                 mode: int | None = None) -> None:
        self.mode = int(switches.text("ALTA_BAG_MODE", "2")) if mode is None else mode
        self._again: int | None = None                   # the frame of the body's last update, see with_body
        self._back = 0                                   # and how many frames back its data is dated
        self.backpack_id = first_id
        self.library_id = first_id - 1
        self.kind = ITEMS["backpack_small"]
        self.slots = {n: (first_id + 1 + n, key, count) for n, (key, count) in enumerate(contents)}
        self.locked: set[int] = set()                    # slots the player locked (item_moves.py)
        self.live: dict = {}                             # item number -> its scripts, for one that changes (weapons.py)
        self.in_hands = tuple                            # -> the numbers of the items in the player's hands (weapons.py)
        self.branches = dict(branches or {})             # script NetId -> branch bits, for experiments
        if len(self.slots) > self.kind["slot_count"]:
            raise ValueError("more items than the backpack has slots")

    # -- what the body's scripts say about it --
    def body_scripts(self, extra: str) -> str:
        """The body's extra scripts plus the containers script (650) and the inventory panel (703)."""
        have = {item.strip().partition(":")[0] for item in extra.split(",")}
        # ALTA_ITEM_SELECT=1 (off by default; sent in run 160104, no mark seen yet): the body also gets the script that remembers the
        # selected item. The body makes it itself on a real server (READ: node 73 of DR_PlayerBody). It has no variables,
        # and its one branch bit belongs to a client-only part, which the game switches on itself (as 703 and 24 show).
        select = switches.on("ALTA_ITEM_SELECT")
        wanted = (NETID_PLAYER_CONTAINERS, 703) + ((NETID_UI_MANAGER,) if select else ())
        return ",".join([extra] + [f"{n}:{self.branches.get(n, 0):x}" for n in wanted
                                   if str(n) not in have]).strip(",")

    def body_var_values(self, netid: int, members: int) -> dict | None:
        table = {31: PLAYER_CONTAINERS_VARS_SIMULATED, 25: PLAYER_CONTAINERS_VARS_VIEWED}.get(members)
        if netid != NETID_PLAYER_CONTAINERS or table is None:
            return None
        values = {table["Backpack"][0]: EntityRef(self.backpack_id)}
        if "Initialized" in table:                       # otherwise the script starts handing out the starting kit
            values[table["Initialized"][0]] = True
        return values

    def main_var_values(self, members: int) -> dict | None:
        """The main entity's variable that names the library entity. The picture of an item in its slot comes from a
        procedure of the item library, and the slot finds the library as MainEntity().IMainEntity.ProcLib (READ:
        container script, part EachSlot; interface 1330, member 0)."""
        member = MAIN_PROC_LIB_WRAPPER.get(members)
        return None if member is None else {member: EntityRef(self.library_id)}

    # -- the entities --
    def _library(self, appear: int) -> producer.Entity:
        """The entity that holds the game's libraries of procedures; of the about 30 only the item library is sent, and
        the currency library when there is money (purse.py)."""
        from . import purse, script_state, sim
        if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
            sim.load_adic(sim.DEFAULT_ADIC_PATH)
        instances = [(n + 1, netid, purse.library_state(netid, script_state.state_for(sim.ADIC_RECORDS[netid], self.mode)))
                     for n, netid in enumerate((NETID_LIBRARY_WRAPPER, NETID_LIBRARY_ITEM) + purse.library_scripts())]
        if any(shape is None for _, _, shape in instances):
            raise BucketPayloadUnknown("no recorded shape for the library scripts")
        recipe = ds_asset_id(LIBRARY_RECIPE)
        e = producer.Entity(entity_id=self.library_id, archetype="DR_TEMP_ProcLibWrapper",
                            sync_mode=self.mode, appear_frame=appear)
        e.bucket_mask = 1 << producer.REPLICATION_DESIRE_BUCKET
        e.bucket_payloads[producer.REPLICATION_DESIRE_BUCKET] = (
            lambda frame: producer.encode_replication_desire_bucket(recipe, frame_offset=max(0, frame - appear)))
        more = lambda: getattr(self, "library_more", list)()                    # ALTA_COACH_MAP=fare (coach_map.py). Off: nothing
        self._timed(e, lambda offset: producer.encode_ds_data(instances + more(), self.mode, frame_offset=offset))
        return e

    def _timed(self, e: producer.Entity, encode) -> None:
        """Gives an entity its script data: in the first message that carries it (again when that one was lost), and
        with the body's (with_body)."""
        sent = producer.SentOnce()

        def ds_data(frame):
            if not sent.due(frame) and frame != self._again:
                return None
            sent.note(frame)
            # Never dated before the thing itself was there: a given one can be newer than the update's date.
            return encode(min(self._back, frame - sent.first))
        e.ds_data, e.ds_lost = ds_data, sent.lost

    def _container_values(self) -> dict:
        from . import lawless_marks                      # ALTA_LAWLESS_ICON: how many of a stack are lawless; {} without it
        size, used = float(self.kind["slot_count"]), float(len(self.slots))
        named = {"Ledger": SlotMap({n: item_stack(eid, count, **({"SoftLocked": True} if n in self.locked else {}), **lawless_marks.icon(eid))
                                    for n, (eid, _, count) in self.slots.items()}),
                 "AvailableSlotCount": Optional_(size - used), "BaseSlotCount": Optional_(size),
                 "SlotCount": Optional_(size), "OccupiedSlotCount": used}
        if self.mode == producer.DS_SYNC_SIMULATED:
            named = dict(named, GridBased=True, SupportSoftLocking=True, **_IC_NO_SLOT)
            from . import drag_dark                      # ALTA_DRAG_DARK: the slot a thing is dragged out of; {} when off
            return {**{_IC_SIMULATED[k]: v for k, v in named.items()}, **drag_dark.values(self)}
        names = [n.rsplit(":", 1)[0] for n in _IC_VIEWED]
        return {names.index(k): v for k, v in named.items()}

    def _instances(self, key: str) -> list:
        from . import script_state, sim
        if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
            sim.load_adic(sim.DEFAULT_ADIC_PATH)
        root = sim.name_to_netid(ITEMS[key]["root_script"])
        if root is None:
            raise BucketPayloadUnknown(f"{key}: its root script has no number in Alta.adic")
        scripts = [(root, None), (NETID_COMPONENT_ITEM, {ITEM_REGISTERED[self.mode]: True})]
        from . import clothing_icons                     # ALTA_CLOTHING_ICONS: clothing gets its picture from its mesh
        scripts[1][1].update(clothing_icons.values(key, self.mode))
        from . import scroll_icons                       # ALTA_SCROLL_ICONS, ALTA_SIGN_ICON: a recipe scroll and the sign too
        scripts[1][1].update(scroll_icons.values(ITEMS[key]["asset"], self.mode))
        from . import item_pictures                      # ALTA_ITEM_PICTURES: a fitting picture where the game's own says TEST
        scripts[1][1].update(item_pictures.values(key, self.mode))
        scripts[0] = (root, scroll_icons.root_values(key, self.mode))    # ALTA_SCROLL_NAMES=info: a scroll's DisplayInfo; None without it
        branches = dict(self.branches)
        if self.mode == producer.DS_SYNC_SIMULATED:
            branches.setdefault(NETID_COMPONENT_ITEM_CONTAINER, _IC_BRANCH_SIMULATED)
            branches.setdefault(NETID_COMPONENT_ITEM, scroll_icons.item_bits(key, _item_branch(key)))    # a named scroll is not stacked
            for script, bits in scroll_icons.root_bits(ITEMS[key]["asset"], key).items():    # ALTA_SCROLL_NAMES; {} without it
                branches.setdefault(script, bits)
        if key == "backpack_small":
            scripts += [(NETID_BACKPACK_COMPONENT, None), (NETID_COMPONENT_ITEM_CONTAINER, self._container_values())]
        out = []
        for n, (netid, values) in enumerate(scripts):
            shape = script_state.state_for(sim.ADIC_RECORDS[netid], self.mode)
            if shape is None:
                raise BucketPayloadUnknown(f"no recorded shape for script {netid}")
            out.append({"id": n + 1, "script": netid, "entry": 0,
                        "state": dict(shape, branch_value=branches.get(netid, 0), var_values=values)})
        # Every script of the item gets the recipe's values. On the root script alone they do not reach the item
        # component (15), which publishes name and picture: the slots stayed black (SEEN, run 040219; 040307 has them).
        from .spawns import interface_count
        for inst in out:
            inst["interfaces"] = interface_count(ITEMS[key]["guid_bytes"])
        named = scroll_icons.item_interfaces(key, self.mode, ITEMS[key]["guid_bytes"])   # ALTA_SCROLL_NAMES=item: () without it
        if named:
            out[1]["own_interfaces"] = named             # a scroll's name is an "in" value of ITF_IItem on its item component (15)
        return out

    def _entity(self, entity_id: int, key: str, appear: int) -> producer.Entity:
        from . import spawns
        item = ITEMS[key]
        table = json.loads(spawns.GUID_FILE.read_text())["guids"]
        row, size = table.index(item["guid_bytes"].hex()), len(table)
        self._instances(key)                             # what is wrong with it shows now
        e = producer.Entity(entity_id=entity_id, archetype=item["asset"].rsplit(".", 1)[-1],
                            sync_mode=self.mode, appear_frame=appear)
        e.bucket_mask = 1 << producer.REPLICATION_DESIRE_BUCKET
        e.bucket_payloads[producer.REPLICATION_DESIRE_BUCKET] = (
            lambda frame: producer.encode_replication_desire_bucket(
                item["base_recipe_id"], frame_offset=max(0, frame - appear), guid=item["guid_bytes"]))
        # Made again each time: the backpack's ledger may have changed since (give.py).
        from . import gear_show                          # ALTA_GEAR_SHOW: its bar and its quality; the same list without it
        from . import mod_tiles                          # ALTA_MOD_TILES: what a weapon mod's background hangs on; the same list without it
        self._timed(e, lambda offset: spawns.encode_ds_data(gear_show.with_scripts(
            entity_id, key, mod_tiles.with_script(key, self.mode, self.live.get(entity_id, lambda: self._instances(key))())),
            self.mode, offset, row, size))
        return e

    def with_body(self, frame: int, back: int = 0) -> None:
        """The body's script data goes out again in the message of `frame`: send the backpack's with it. The game
        replays every Simulated entity from that frame, so they have to arrive together."""
        if self.mode == producer.DS_SYNC_SIMULATED:
            self._again, self._back = frame, back

    def entities(self, appear_frame: int = 1) -> list:
        appear = max(1, int(appear_frame))
        return [self._library(appear), self._entity(self.backpack_id, "backpack_small", appear)] + [
            self._entity(eid, key, appear) for eid, key, _ in self.slots.values()]


DEFAULT_CONTENTS = "stone*3,potato*5"


# On a key press or a hit the body, the backpack and all its items go out again, in one message, and that has a largest
# size (DSProtocol.WORLD_MESSAGE_BITS_MAX). With 4 packets a message 16 items fitted; with 8 all 30 slots can be full.
MOST_ITEMS = 30


def bag_from_env() -> Bag | None:
    """ALTA_BAG="stone*3,potato*5" chooses what is in the backpack (this is also the default), ALTA_BAG=empty
    has nothing in it, ALTA_BAG=0 sends no backpack. ALTA_BAG_BRANCH="24:hex,650:hex" sets branch bits of its scripts. An item that cannot be made is left out
    with a warning; an error is raised only when not even an empty backpack can be made."""
    text = switches.text("ALTA_BAG").strip().lower() or DEFAULT_CONTENTS
    if text in ("0", "off", "no", "false"):
        return None
    branches = {int(a): int(b, 16) for a, _, b in (x.partition(":") for x in
                                                   switches.text("ALTA_BAG_BRANCH").split(",") if x.strip())}
    if text in ("1", "on", "yes", "true"):
        text = DEFAULT_CONTENTS
    if text == "empty":
        text = ""
    contents = []
    for item in (x.strip() for x in text.split(",") if x.strip()):
        key, _, count = (part.strip() for part in item.partition("*"))
        key = item_catalog.find(key, ITEMS) or key       # "short bow" and "dcr_weapon_woodenbow" are wooden_bow
        try:
            number = float(count or 1)
        except ValueError:
            number = 0.0
        if key in ITEMS and 0 < number < float("inf"):
            contents.append((key, number))
        else:
            log.warning("ALTA_BAG: %r is left out: %s", item, "the count is not a number above 0" if key in ITEMS
                        else item_catalog.no_such(key, ITEMS))
    if len(contents) > MOST_ITEMS:
        log.warning("ALTA_BAG: only the first %d items are used, %d are left out: more do not fit in one message",
                    MOST_ITEMS, len(contents) - MOST_ITEMS)
        contents = contents[:MOST_ITEMS]

    def why_not(items) -> str:
        try:
            producer.try_out(Bag(items, branches=branches).entities())
            return ""
        except Exception as ex:  # noqa: BLE001 - no recorded shape, a number that does not fit, a missing data file
            return f"{type(ex).__name__}: {ex}"
    if why_not(contents):
        empty = why_not([])
        if empty:
            raise BucketPayloadUnknown(empty)
        for item in list(dict.fromkeys(contents)):
            if why := why_not([item]):
                log.warning("ALTA_BAG: '%s*%g' is left out: %s", *item, why)
                contents = [c for c in contents if c != item]
    return Bag(contents, branches=branches)


def vars_for(table: dict[str, tuple[int, str]], **named) -> dict[int, object]:
    """{member number: value} for write_variable_scope from names, for example
    vars_for(WEAPON_MANAGER_VARS_VIEWED, ActiveSlot=1.0, ActiveWeaponEntity=10). The kind decides the form."""
    out: dict[int, object] = {}
    for name, value in named.items():
        index, kind = table[name]
        if kind == "E":
            out[index] = value if isinstance(value, EntityRef) else EntityRef(int(value))
        elif kind == "N":
            out[index] = float(value)
        elif kind == "B":
            out[index] = bool(value)
        else:
            raise BucketPayloadUnknown(f"variable {name} is not a plain number, true/false or entity id")
    return out


def write_variable_scope(p: BitWriter, type_id: int, members: int, store: int = 0,
                         values: dict | None = None) -> None:
    """producer.write_variable_scope, which lets a value with write_delta() write itself."""
    producer.write_variable_scope(p, type_id, members, store, values)


def write_int_packed(w: BitWriter, value: int) -> None:
    """Unreal SerializeIntPacked (reader 141793850, READ): bytes of (7 bits << 1) | more."""
    while True:
        low, value = value & 0x7F, value >> 7
        w.write_bits((low << 1) | (1 if value else 0), 8)
        if not value:
            return


def encode_replication_desire(recipe_asset: int, frame_offset: int = 0, guid: bytes | None = None,
                              creator: int | None = None) -> BitWriter:
    """Bucket 0 for one entity in the raw form (148c3d220, READ): bReplicating 1, Mode 0, the 64-bit id of a DR_
    recipe, HasGuid [+ 16 bytes: the DCR's Guid A, B, C, D as little-endian uint32], HasCreator [+ packed int].
    With creator None this is bit for bit producer.encode_replication_desire_bucket."""
    sub = BitWriter()
    sub.write_bit(1)
    sub.write_bit(0)
    sub.write_bits(recipe_asset & 0xFFFFFFFF, 32)
    sub.write_bits((recipe_asset >> 32) & 0xFFFFFFFF, 32)
    if guid is None:
        sub.write_bit(0)
    else:
        if len(guid) != 16:
            raise ValueError("guid must be 16 bytes")
        sub.write_bit(1)
        for byte in guid:
            sub.write_bits(byte, 8)
    if creator is None:
        sub.write_bit(0)
    else:
        sub.write_bit(1)
        write_int_packed(sub, creator)
    w = BitWriter()
    write_packed_u32(w, frame_offset)
    _write_packed_u16(w, sub.num_bits)
    append_bits(w, sub)
    return w


def item_bucket0(name: str, creator: int | None = None, frame_offset: int = 0) -> BitWriter:
    """Bucket 0 of an entity made from one of ITEMS: its base DR_ recipe and the DCR's Guid."""
    item = ITEMS[name]
    return encode_replication_desire(item["base_recipe_id"], frame_offset, item["guid_bytes"], creator)


# --- the client's table of configured-recipe Guids ---------------------------------------------------------------
# READ (148ee1fd0, 148ee1090): the client keeps every configured recipe's Guid in one table sorted by (A, B, C, D)
# as unsigned numbers (pointer 14f339018, count 14f339020, index width in bits 14edf5ad4). A script instance names
# its configured recipe by its index in that table (148b061d0). The table is read once from a running game by
# emulator_out/ghidra/out/step6/g3inventory/guid_table_peek.py into data/recipe_guids.json (game data, not in Git).
GUID_TABLE_PATH = Path(switches.text("ALTA_RECIPE_GUIDS") or
                       Path(__file__).resolve().parents[2] / "data" / "recipe_guids.json")


def load_guid_table(path: str | os.PathLike | None = None) -> dict | None:
    """{"count": n, "bits": b, "index": {guid hex (32 digits, wire byte order): index}} or None when not recorded."""
    try:
        raw = json.loads(Path(path or GUID_TABLE_PATH).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    return {"count": raw["count"], "bits": raw["bits"], "index": {g: i for i, g in enumerate(raw["guids"])}}


def write_instance_recipe(p: BitWriter, guid: bytes | None, entry_index: int = 0, table: dict | None = None) -> None:
    """The HasRecipe part of one script instance record (148b07e50 and 148b061d0, READ): HasRecipe(1); when set,
    `1` = table index, the index in `bits` raw bits, then the entry index as a NetId-style int. guid None writes
    HasRecipe = 0, which is what producer.encode_ds_payload writes today."""
    if guid is None:
        p.write_bit(0)
        return
    if table is None:
        raise BucketPayloadUnknown("the client's recipe guid table is not recorded (guid_table_peek.py)")
    index = table["index"].get(guid.hex())
    if index is None:
        raise BucketPayloadUnknown("this Guid is not in the client's recipe guid table")
    p.write_bit(1)                       # HasRecipe
    p.write_bit(1)                       # by table index
    p.write_bits(index, table["bits"])
    write_netid(p, entry_index)
