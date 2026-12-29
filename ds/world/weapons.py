"""A weapon in the player's hands: pistol, rifle, shotgun, bow, axe or pickaxe.

READ 22 December 2026 from the game's own scripts (emulator_out/swarm2/weapons/NOTES.md, sources in its src folder):
- The mesh in the hand is a script of its own on the player's body: DR_Component_MMO_Item (NetId 450). A weapon's
  per-player script (97 for firearms, 120 for tools) makes it with CreateComponent. State 0 receives the values below,
  state 1 (Puppet Mesh Scene, "can mimic") shows the mesh on a socket of the body's mesh, in first and third person alike.
- Which arm pose goes with it: the words RightHandItem and HandState of the animation script (9), see body_anim.py.
- The picture on the weapon card: variable 26 of the HUD script (279), TEMP_ActiveWeaponIcon.
- Slots: 1 and 2 long guns and bows, 3 pistols, 4 axe, 5 pickaxe, 6 fishing pole, 0 bare hands. Keys 1 to 6, 0 sheathes,
  the mouse wheel goes to the next and the previous one. The buttons "slot 9" and "slot 10" are also W and S: never used here.
- Changing weapon (225): the new word goes to the animation at once, the old mesh stays for its stow time, then the new
  mesh comes and is drawn for its draw time. HandState is Swap1 or Swap2, by turns, for 0.3 s.
- A shot: HandState is Shoot1 (even shot number) or Shoot2 (odd) for 0.1 s; the next one after 1 / RateOfFire.
- A reload: ReloadIntro, then ReloadLoop once per round (the round counts from add_at of the loop on), then ReloadOutro;
  the gun can fire again after `again` seconds of the last part.
- An axe that hits nothing: AttackWindup for 10/30 s, then Attack for 13/30 s.
A real server gets all this by running those scripts. This one runs none, so it keeps the few numbers itself and sends the
result, as body_anim.py does for the fists.

SEEN in the game (run 160622): script 450 shows its mesh without the script that made it, and a copy of it that is left out of
an update ends (READ too, 148b07e50: a script the message no longer names gets an "off" entry). Every draw gets a new copy
number, as on a real server.
Not done: the reload and aim clips are moved along by progress values of a kind that is not modelled (Chaser), so the arms may
hold still in them; sound, smoke, the arrow on the bow, and damage.

Switches: ALTA_WEAPON=pistol_single_action, or several with commas: the first one is in the hand when the game starts.
ALTA_WEAPON_START=stowed: bare hands at the start. ALTA_WEAPON_CARD=0: no picture on the weapon card.
ALTA_WEAPON_CARDS=all: the pictures without a number in the dictionary too (card_number; NOT SEEN in the game).
ALTA_WEAPON_ITEM=0: does not send each weapon as an item entity either, so the HUD has no ammo number and nothing can be
taken from the backpack into the hands. With it (the default) a right click on a weapon in the backpack does that. ALTA_WEAPON_BRANCH=<hex>: branch bits of script 450, for experiments.

ADDED 23 December 2026 (project-status/swarm-findings/on-screen-2026-12-23/holes-weapons-ammo-tools.md), each off by default:
ALTA_WEAPON_MORE=1: the rows of NEW can be taken in the hand: recurve bow, both flintlocks, The Iron Bison, Hartspear, axe and
pickaxe of tier 2 to 4, Fellstrike, Berg's Mighty Pick. The same form as the ten weapons before, with other numbers of the
game's dictionary: NOT SEEN in the game. Without it they are refused, as they were.
ALTA_WEAPON_STAND_IN=1: four of them have a mesh without a number in the game's dictionary (MEASURED: Hartspear, the tier 3
axe, Fellstrike, Berg's pick). With this they are shown with the mesh named in `stand_in` (OURS); without it they stay refused.
ALTA_AMMO=1: a gun holds rounds of one kind of ammunition, a reload takes them out of the backpack, and without a fitting
kind there is no reload (AMMO, FITS). ALTA_AMMO_SHOWN=1: the loaded stack also names an item of that kind, for the tooltip's
"Loaded with". ALTA_BOW_PULL=1: a bow is drawn while the aim button is held and shoots as hard as it is drawn.
tool_strength(item): what an axe, a pickaxe or a skinning knife can do, by the game's numbers, for whoever asks."""
from __future__ import annotations

import json
import logging
import os
import struct
from dataclasses import dataclass, replace

from . import body_anim
from .body_anim import FIRE, BodyAnimation, dictionary_number
from .. import switches

log = logging.getLogger("ds.weapons")

AIM, RELOAD, SLOT_KEYS, NEXT_SLOT, PREVIOUS_SLOT, SHEATHE = 1, 2, {3: 1, 4: 2, 5: 3, 6: 4, 7: 5, 8: 6}, 13, 14, 57
SWAP_SHOWN, SHOT_SHOWN = 0.3, 0.15          # the game shows a shot for 0.1 s; a bit longer, the server's word can come late
CANCEL_RELOAD_AFTER = 8 / 30
WINDUP, SWING = 10 / 30, 13 / 30
# ALTA_GAME_NUMBERS=aim_time. READ, ADS of every gun's recipe in all_DCR.txt: ZoomInDuration and ZoomOutDuration are both 0.2 s,
# the bolt action's 0.5 s. AIM_SLACK is OURS: a click this near the end of the way counts, the buttons can come a frame late.
AIM_SECONDS, AIM_SECONDS_OF, AIM_SLACK = 0.2, {"rifle_bolt_action": 0.5}, 1 / 30
# ALTA_GAME_NUMBERS=first_reload. READ all_DCR.txt line 44139, the only recipe with IntroDurationFirstReload.
FIRST_RELOAD = {"shotgun_double_barrel": 0.633333}
# READ 23 December 2026, DR_PlayerAnimation (script 9) states 18 and 19: a weapon's hand state "Attack" is shown as that word
# only with an axe or a pickaxe in the hand. With anything else the animation gets "Shoot1" while AttackCounter is even and
# "Shoot2" while it is odd, as for the fists (body_anim.py). So a spear's stab is Shoot1 / Shoot2, not "Attack".
# This server sends HandState itself, and sent "Attack" for the spear: MEASURED on the pictures of run 003449 (stab-00.0 to
# stab-01.5) the spear does not move. With ALTA_SPEAR_STAB=1 the stab goes out as Shoot1 / Shoot2.
SWINGS = ("Axe", "Pickaxe")
# A click at a sprint is another attack (READ 24 December 2026, DR_Component_AttackType_Melee states 3 to 17, SprintMeleeData of
# both spears): "AttackWindup" for its IntroDuration, then the attack for DamageVolumeDelay + SwingDuration, all of it with the way
# of swinging "SprintAttack". The next one can only begin when it is over. {key: (windup, swing)}; its hurt is combat.RUSHES.
RUSH = {"spear": (0.4, 0.1 + 0.366667), "spear_white_stag_unique": (0.4, 0.1 + 0.366667)}
# The spear in the hands of the body seen from outside, for the pose the server sends while it stands (ALTA_POSE). READ from the
# game's files: the clips AGV_Spear_3P_Biped_Male and its locomotion name, and how long they are.
_SPEAR_3P = "/Game/Alta/Animations/3P/Weapons/Spear/CLP_CHAR_C3P_Human_"
SPEAR_CLIPS = {"stand": (_SPEAR_3P + "S2H_Spear_NC_Idle", 2.0), "crouch": (_SPEAR_3P + "Spear_NC_Crouch_Idle", 2.0),
               "stab": (_SPEAR_3P + "Spear_Attack01", 1.267), "rush": (_SPEAR_3P + "Spear_Attack_Sprint", 0.8)}

# The same for axes and pickaxes. Each clip is stretched over the part of the blow it shows; the idle's 3 seconds are OURS.
_TOOL_3P = "/Game/Alta/Animations/3P/Weapons/Melee2H/CLP_CHAR_C3P_Human_Melee2H_"
TOOL_CLIPS = {"stand": _TOOL_3P + "Idle", "crouch": _TOOL_3P + "Crouch_Idle", "windup": _TOOL_3P + "Attack_WindUp",
              0: _TOOL_3P + "Attack_R2L_Swing", 1: _TOOL_3P + "Attack_L2R_Swing"}

MESH_SCRIPT, MESH_MEMBERS, MESH_STATE = 450, 11, 1
BODY_SCRIPT, BODY_SCENE_STATE = 976, 99     # who made the body's mesh (links.py)
ANIMATION, HUD, HUD_MEMBERS, HUD_CARD, MANAGER = 9, 279, 42, 26, 225
# More variables of script 9 than body_anim.VAR has (Simulated member numbers).
# Branch bit 9 of the animation script is the condition of state 2. State 3 under it hands RightHandItem, AmmoAmount,
# PreviousRightHandItem and AmmoCurrent to the animation graphs. Without the bit the graphs got none of the four and the
# fist came instead of the pistol (SEEN, run 160329: anim_peek.py showed no RightHandItem).
HAND_ITEM_ON = 1 << 9
# DR_Player_3P: its state 2 is the hit mark's widget (WBP_HitPip), always on, which follows HitCount and CritCount. Bit 8 is
# "it is day" (condition 6): without it the script lays its night colours over the picture.
HIT_MARK, HIT_MARK_MEMBERS, HIT_COUNT, HEAD_COUNT, HIT_MARK_BRANCH = 457, 20, 10, 6, 1 << 8
MORE = {"AmmoAmount": 1, "MeleeSwingDirection": 13, "NewRightHandItem": 15, "AmmoCurrent": 30, "AttackPermutationAdditive": 34,
        "ShootCounter": 44, "StowTime": 45, "ADSDesired": 48, "Reloading": 63,
        "ReloadStage": 43}      # only a powder gun sends it: which of the four parts of the reload the arms show

_ITEMS, _GUNS = "/Game/Alta/Gameplay/WorldObjects/Items/", "/Game/Alta/Gameplay/Weapons/"
_CLIPS, _CARDS = "/Game/Alta/Animations/1P/Weapons/", "/Game/Alta/UI/HUD/WeaponCard/WeaponIcons/T_WeaponCard_"


@dataclass(frozen=True)
class Weapon:
    asset: str                              # its configured recipe
    guid: tuple                             # that recipe's Guid A, B, C, D
    slots: tuple
    word: str                               # RightHandItem
    mesh: str
    graph: str                              # the weapon's own animation graph
    draw: float
    stow: float
    rate: float = 0.0                       # shots a second
    rounds: int = 0                         # 0: not a firearm
    reload: tuple = (0.0, 1.0, 0.0, 0.0)    # intro, one round, outro, can fire again this long into the outro
    add_at: float = 0.5
    card: str = ""                          # only pictures that have a number in the game's dictionary
    graph_mimic: str = ""                   # the graph of the first-person copy, when it is another one
    target_socket: str = ""
    base_mmo: str = ""
    loads_itself: bool = False              # the bow: takes the next arrow without R
    recipe: str = _GUNS + "DR_PlayerWeapon_Firearm"
    windup: float = WINDUP                  # a tool or a spear: seconds of "AttackWindup", then of "Attack"
    swing: float = SWING
    stand_in: str = ""                      # OURS: the mesh shown when its own has no number (ALTA_WEAPON_STAND_IN)
    charge: float = 0.0                     # a bow: seconds of aiming until it is fully drawn (ChargeDuration)
    min_charge: float = 0.2                 # and how far it has to be drawn to shoot at all (MinChargeAmount)
    stages: tuple = ()                      # a powder gun: seconds of each stage of its one reload loop (StageDurations)


# READ from the recipes (weapon_table.py and held_table.py in emulator_out/swarm2/weapons).
WEAPONS = {
    "pistol_single_action": Weapon(
        _ITEMS + "Weapons/DCR_Weapon_PistolSingleAction", (1858660274, 1253419750, 2139586205, 2693057592), (3,),
        "Revolver1A", _GUNS + "Pistol/Revolver/SK_Revolver_A", _CLIPS + "Pistol/AGV_Pistol_Weapon_Revolver1A",
        0.3, 0.4, 1.25, 6, (1.0, 1.0, 1.4, 0.5), 0.6, "SARevolver"),
    "pistol_double_action": Weapon(
        _ITEMS + "Weapons/DCR_Weapon_PistolDoubleAction", (3899141306, 1272412632, 1929943172, 238468075), (3,),
        "Revolver2A", _GUNS + "Pistol/DoubleAction/SK_DoubleActionRevolver_A_stock",
        _CLIPS + "Pistol/AGV_Pistol_Weapon_Revolver2A", 0.3, 0.4, 2.5, 6, (1.0, 1.0, 1.733, 0.5), 0.5, "Revolver",
        base_mmo="/Game/Alta/Characters/MeshMixer/Weapons/Objects/MMO_DoubleActionRevolver_Base"),
    "rifle_lever_action": Weapon(
        _ITEMS + "Weapons/DCR_Weapon_RIfleLeverAction", (3097878015, 1128098925, 1615481491, 878351480), (1, 2),
        "LeverAction", _GUNS + "Rifle/SK_Rifle_LeverAction_A", _CLIPS + "Rifle/AGV_Rifle_Weapon_LeverAction",
        0.75, 0.4, 1.5, 15, (1.0, 1.0, 1.833, 0.533), 0.5),
    "rifle_repeater": Weapon(
        _ITEMS + "Weapons/DCR_Weapon_RifleRepeater", (3339535882, 1200065234, 2888179339, 2150626489), (1, 2),
        "CarbineRepeater", _GUNS + "Rifle/CarbineRepeater/SK_CarbineRepeater",
        _CLIPS + "Rifle/AGV_Rifle_Weapon_CarbineRepeater", 0.75, 0.4, 0.7, 7, (1.7, 1.0, 2.7, 2.3), 0.6, "RepeaterCarbine"),
    "rifle_bolt_action": Weapon(
        _ITEMS + "Weapons/DCR_Weapon_RifleBoltAction", (2970560040, 1308774011, 2686630294, 1640122111), (1, 2),
        "BoltAction", _GUNS + "Rifle/BoltAction/SK_BoltActionRifle_A_base", _CLIPS + "Rifle/AGV_Rifle_Weapon_BoltAction",
        0.7, 0.4, 0.6, 5, (1.567, 1.0, 2.4, 1.167), 0.5, "BoltActionRifle"),
    "rifle_breech_loader": Weapon(
        _ITEMS + "Weapons/DCR_Weapon_RifleBreechLoader", (3334241847, 1191029188, 3580253860, 273952113), (1, 2),
        "Breech", _GUNS + "BreechRifle/SK_BreechRifle_A", _CLIPS + "Rifle/AGV_Rifle_Weapon_Breech",
        0.75, 0.4, 1.5, 1, (1.567, 1.0, 1.5, 1.0), 0.6),
    "shotgun_pump": Weapon(
        _ITEMS + "Weapons/DCR_Weapon_ShotgunPump", (3515320491, 1324143716, 401767042, 4004547792), (1, 2),
        "PumpShotgun", _GUNS + "Shotgun/PumpAction/SK_PumpActionShotgun_A",
        _CLIPS + "Shotgun/AGV_Shotgun_Weapon_PumpAction", 0.7, 0.7, 1.5, 5, (1.0, 1.0, 1.1, 0.533), 0.5),
    "shotgun_double_barrel": Weapon(
        _ITEMS + "Weapons/DCR_Weapon_ShotgunDoubleBarrel", (2816273372, 1217895386, 71031459, 403681170), (1, 2),
        "Shotgun", _GUNS + "Shotgun/SK_Shotgun_A", _CLIPS + "Shotgun/AGV_Shotgun_Weapon_DoubleBarrel",
        0.7, 0.4, 3.75, 2, (1.633, 0.933, 1.033, 0.613), 0.357),
    "wooden_bow": Weapon(
        _ITEMS + "Weapons/DCR_Weapon_WoodenBow", (2496623266, 1178271761, 843071396, 2330758907), (1, 2),
        "Bow", _GUNS + "Bow/SK_Primitive_Bow_A", _CLIPS + "Bow/AGV_Bow_Weapon_3P_Default", 0.5, 0.4, 2.0, 1,
        (0.0, 0.667, 0.0, 0.0), 0.9, graph_mimic=_CLIPS + "Bow/AGV_Bow_Weapon_1P_Default",
        target_socket="weapon_r_socket", loads_itself=True, charge=1.0),
    "axe": Weapon(
        _ITEMS + "Tools/DCR_Tool_Axe_T1", (4460542, 1308463600, 1847252888, 2579264252), (4,),
        "Axe", _GUNS + "Axe/SK_Axe_T1", _CLIPS + "Melee2H/AGV_Melee2H_Weapon_Default", 0.561, 0.4, card="AxeT1",
        recipe=_GUNS + "DR_PlayerWeapon_Simple"),
    "pickaxe": Weapon(
        _ITEMS + "Tools/DCR_Tool_Pickaxe_T1", (2866627838, 1264334499, 1474737816, 2740471202), (5,),
        "Pickaxe", _GUNS + "Pickaxe/SK_PickAxe_T1", _CLIPS + "Melee2H/AGV_Melee2H_Weapon_Default", 0.561, 0.4,
        recipe=_GUNS + "DR_PlayerWeapon_Simple"),
    # READ 22 December 2026 (DCR_Weapon_Spear, DR_PlayerWeapon_Throwable): a stab is the weapon's hand state "Attack" while more
    # than a fifth of the 0.6 seconds between two stabs is left, and there is no windup. The animation script turns that into
    # Shoot1 / Shoot2 (SWINGS above; sent so with ALTA_SPEAR_STAB=1). Checked 23 December against reader/out: mesh, graph, word, draw, stow and rate are the
    # spear's own, and no clip is sent for it. Throwing it (the weapon's "AttackADS") is not made.
    "spear": Weapon(
        _ITEMS + "Weapons/DCR_Weapon_Spear", (4184889629, 1181159000, 1393582220, 1190743438), (1, 2),
        "Spear", _GUNS + "Spear/SK_SpearWood_A", _CLIPS + "Spear/AGV_1P_Spear_Default", 0.341, 0.4, 1.666,
        recipe=_GUNS + "DR_PlayerWeapon_Throwable", windup=0.0, swing=0.48),
}

# --- the rows of 23 December 2026 (ALTA_WEAPON_MORE) ------------------------------------------------------------------
# READ in emulator_out/swarm4/game-side/reader/out/all_DCR.txt; the line of each recipe is given. Guid: the recipe's, as
# four numbers. MEASURED: which mesh, graph and picture has a number in the game's dictionary (data/Alta.adic).
_AXE = dict(slots=(4,), word="Axe", graph=_CLIPS + "Melee2H/AGV_Melee2H_Weapon_Default", draw=0.561, stow=0.4,
            recipe=_GUNS + "DR_PlayerWeapon_Simple")
_PICK = dict(_AXE, slots=(5,), word="Pickaxe")
_MORE = {
    # DCR_Weapon_RecurveBow, line 43634: as the short bow, with its own mesh; no picture of its card has a number.
    "recurve_bow": Weapon(
        _ITEMS + "Weapons/DCR_Weapon_RecurveBow", (2215764195, 1100694200, 2024309407, 513715822), (1, 2),
        "Bow", _GUNS + "Bow/SK_Bow", _CLIPS + "Bow/AGV_Bow_Weapon_3P_Default", 0.5, 0.4, 2.0, 1,
        (0.0, 0.667, 0.0, 0.0), 0.9, graph_mimic=_CLIPS + "Bow/AGV_Bow_Weapon_1P_Default",
        target_socket="weapon_r_socket", loads_itself=True, charge=1.0),
    # DCR_Weapon_PowderPistol, line 43310, and DCR_Weapon_PowderRifle, line 43411. One round. The reload has four stages
    # (StageDurations) and the round goes in when the last one ends (READ DR_Lib_PlayerWeapons, actions 98 to 105), so
    # here it is one loop as long as all four with the round at its end. The recipes name no RateOfFire (the game's
    # default is 0): the 1.0 is OURS and only gives AttackDuration, the gun is empty after every shot anyway.
    "powder_pistol": Weapon(
        _ITEMS + "Weapons/DCR_Weapon_PowderPistol", (2447994070, 1168948679, 74045628, 2926381472), (3,),
        "BlackPowderPistol", _GUNS + "PowderPistol/SK_PowderPistol_A", _CLIPS + "Pistol/AGV_Pistol_Weapon_BlackPowder3P",
        0.25, 0.4, 1.0, 1, (0.7, 8.1, 1.566667, 0.4), 1.0, graph_mimic=_CLIPS + "Pistol/AGV_Pistol_Weapon_BlackPowder",
        stages=(0.966667, 3.033333, 2.666667, 1.433333)),
    "powder_rifle": Weapon(
        _ITEMS + "Weapons/DCR_Weapon_PowderRifle", (315787451, 1236256595, 3471862451, 1478182204), (1, 2),
        "BlackPowderRifle", _GUNS + "PowderRifle/SK_PowderRifle_A", _CLIPS + "Rifle/AGV_Rifle_Weapon_BlackPowder3P",
        0.75, 0.4, 1.0, 1, (0.9, 9.266667, 0.566667, 0.166667), 1.0,
        graph_mimic=_CLIPS + "Rifle/AGV_Rifle_Weapon_BlackPowder", stages=(1.0, 2.433333, 4.166667, 1.666667)),
    # DCR_Weapon_Pistol_GreatBison_Unique, line 44901: built on the double action revolver; its own are the mesh, the
    # mesh mixer object, one shot a second and the factor 1.75 (combat.MULTI).
    "pistol_great_bison_unique": Weapon(
        _ITEMS + "Weapons/UniqueWeapons/DCR_Weapon_Pistol_GreatBison_Unique", (579225097, 1173582907, 3818435505, 3909883746),
        (3,), "Revolver2A", _GUNS + "Pistol/IronBison/SK_DoubleActionRevolver_A_IronBison",
        _CLIPS + "Pistol/AGV_Pistol_Weapon_Revolver2A", 0.3, 0.4, 1.0, 6, (1.0, 1.0, 1.733, 0.5), 0.5, "Revolver",
        base_mmo="/Game/Alta/Characters/MeshMixer/Weapons/Objects/MMO_DoubleActionRevolver_IronBison"),
    # DCR_Weapon_Spear_WhiteStag_Unique, line 44953: built on the wood spear; its own are the mesh and the damage.
    "spear_white_stag_unique": Weapon(
        _ITEMS + "Weapons/UniqueWeapons/DCR_Weapon_Spear_WhiteStag_Unique", (1408380061, 1167243249, 3150165437, 3272431740),
        (1, 2), "Spear", _GUNS + "Spear/SK_Spear_Hartspear", _CLIPS + "Spear/AGV_1P_Spear_Default", 0.341, 0.4, 1.666,
        recipe=_GUNS + "DR_PlayerWeapon_Throwable", windup=0.0, swing=0.48, stand_in=_GUNS + "Spear/SK_SpearWood_A"),
    # DCR_Tool_Axe_T2 to T4, lines 41051, 41118, 41186; Fellstrike, line 40932, is built on the tier 4 axe.
    "axe_t2": Weapon(_ITEMS + "Tools/DCR_Tool_Axe_T2", (1163427687, 1226314054, 3509151158, 1816763275),
                     mesh=_GUNS + "Axe/SK_Axe_T2", card="AxeT2", **_AXE),
    "axe_t3": Weapon(_ITEMS + "Tools/DCR_Tool_Axe_T3", (2232201844, 1084415955, 951362235, 1830220320),
                     mesh=_GUNS + "Axe/SK_Axe_T3", stand_in=_GUNS + "Axe/SK_Axe_T2", **_AXE),
    "axe_t4": Weapon(_ITEMS + "Tools/DCR_Tool_Axe_T4", (923009927, 1200680883, 3370603186, 381440157),
                     mesh=_GUNS + "Axe/SK_Axe_T4", card="AxeT4", **_AXE),
    "axe_legendary_one_shot": Weapon(
        _ITEMS + "Tools/DCR_Tool_Axe_Legendary_OneShot", (429567936, 1226385664, 3928606872, 2102139526),
        mesh=_GUNS + "Axe/SK_Weapon_Legendary_Axe_A", stand_in=_GUNS + "Axe/SK_Axe_T4", **_AXE),
    # DCR_Tool_Pickaxe_T2 to T4, lines 41903, 41974, 42045; Berg's Mighty Pick, line 41674, is a recipe of its own on the
    # script of the spear (DR_PlayerWeapon_Throwable), with the pickaxe's word and graph.
    "pickaxe_t2": Weapon(_ITEMS + "Tools/DCR_Tool_Pickaxe_T2", (728452632, 1210917672, 1233806979, 475782107),
                         mesh=_GUNS + "Pickaxe/SK_PickAxe_T2", card="PickaxeT2", **_PICK),
    "pickaxe_t3": Weapon(_ITEMS + "Tools/DCR_Tool_Pickaxe_T3", (154067013, 1155161900, 4042078650, 2081687418),
                         mesh=_GUNS + "Pickaxe/SK_PickAxe_T3", **_PICK),
    "pickaxe_t4": Weapon(_ITEMS + "Tools/DCR_Tool_Pickaxe_T4", (1234697777, 1297371861, 3900854706, 1391587522),
                         mesh=_GUNS + "Pickaxe/SK_PickAxe_T4", **_PICK),
    "pickaxe_legendary_thrown": Weapon(
        _ITEMS + "Tools/DCR_Tool_Pickaxe_Legendary_Thrown", (3759915327, 1209877588, 2408184724, 3405687596),
        mesh=_GUNS + "Pickaxe/SK_Weapon_LegendaryPickaxe_A", stand_in=_GUNS + "Pickaxe/SK_PickAxe_T4",
        **dict(_PICK, recipe=_GUNS + "DR_PlayerWeapon_Throwable")),
}
NEW = frozenset(_MORE)
WEAPONS.update(_MORE)
ITEM_OF = {"axe": "axe_t1", "pickaxe": "pickaxe_t1"}      # the two keys here that are not the item's own


def item_of(key: str) -> str:
    """The item (inventory.ITEMS, data/equipment.json) of a key of WEAPONS: the same word but for the two tier 1 tools."""
    return ITEM_OF.get(key, key)


def shown_mesh(w: Weapon) -> str | None:
    """The mesh the game is told for this weapon: its own, or with ALTA_WEAPON_STAND_IN=1 the stand-in, when its own has
    no number in the game's dictionary. None when there is none to show."""
    if asset_number(w.mesh) is not None:
        return w.mesh
    if w.stand_in and _on("ALTA_WEAPON_STAND_IN", "0") and asset_number(w.stand_in) is not None:
        return w.stand_in
    return None


# --- what a tool can do (READ, all_DCR.txt: ITF_IStatProvider.StatsIn, ITF_IHarvester, MeleeData, ITF_IDurability) ----
@dataclass(frozen=True)
class Tool:
    kind: str                               # "axe", "pickaxe" or "knife"
    tier: int
    strength: float                         # axe: Lumberjacking_HarvestingDamageMult; pickaxe: MiningStrength (raw); knife: 0
    damage: float                           # what one blow takes off a tree or a rock: the axe's HarvestingDamage (1) times
    #                                         its strength (READ Tool_Axe line 96), the pickaxe's HarvestingDamage alone
    melee: float                            # MeleeData.Damage, on a person or an animal
    durability: float                       # BaseMaxDurability
    stats: dict                             # every stat the tool gives while it is held, by the game's names

    @property
    def shown(self) -> float:
        """The number in the tooltip: "Chopping Strength" is the stat; "Mining Strength" is five times it (audit of
        23 December, items-materials-ore-logs-tools.md)."""
        return self.strength * 5 if self.kind == "pickaxe" else self.strength


def _axe(tier, strength, melee, durability, **more):
    return Tool("axe", tier, strength, 1.0 * strength, melee, durability,
                {"Lumberjacking_HarvestingDamageMult": strength, **more})


def _pick(tier, strength, blow, melee, durability, **more):
    return Tool("pickaxe", tier, strength, blow, melee, durability, {"MiningStrength": strength, **more})


_RARE = {"Lumberjacking_DropsRareWood": 1.0}
_PARTS = {"Skinning_DropsSpecialtyPart": 1.0, "Skinning_DropsSpecialtyMeat": 1.0}
_KNIFE_T4 = {**_PARTS, "Skinning_DropsHQPelt": 1.0, "Skinning_IncreasedSpecialtyPart": 1.0, "Skinning_IncreasedHQPelt": 1.0}
TOOLS = {
    "axe_t1": _axe(1, 30.0, 50.0, 150.0),                                                                       # line 40989
    "axe_t2": _axe(2, 50.0, 75.0, 225.0, **_RARE, Lumberjacking_WoodYield=0.2),                                 # 41051
    "axe_t3": _axe(3, 75.0, 100.0, 250.0, **_RARE, Lumberjacking_WoodYield=0.4, Lumberjacking_ProducesNamedLogs=1.0),   # 41118
    "axe_t4": _axe(4, 100.0, 200.0, 275.0, **_RARE, Lumberjacking_WoodYield=0.6, Lumberjacking_ProducesNamedLogs=1.0,
                   Lumberjacking_LogYield=0.2),                                                                 # 41186
    # Fellstrike, line 40932: the tier 4 axe with strength 120, log yield 0.25 and the stat "one shot" 0.25. (The copies
    # in data/equipment.json say 100 and 0.2: they are the tier 4 axe's, the audit names it.)
    "axe_legendary_one_shot": _axe(4, 120.0, 200.0, 275.0, **_RARE, Lumberjacking_WoodYield=0.6,
                                   Lumberjacking_ProducesNamedLogs=1.0, Lumberjacking_LogYield=0.25,
                                   Lumberjacking_OneShot=0.25),
    "pickaxe_t1": _pick(1, 1.0, 1.0, 50.0, 300.0),                                                              # 41839
    "pickaxe_t2": _pick(2, 3.0, 1.5, 75.0, 450.0, MiningSize=0.5, MiningYield=0.15),                            # 41903
    "pickaxe_t3": _pick(3, 9.0, 3.0, 100.0, 500.0, MiningSize=0.75, MiningYield=0.3),                           # 41974
    "pickaxe_t4": _pick(4, 27.0, 4.0, 200.0, 550.0, MiningSize=1.0, MiningYield=0.5),                           # 42045
    "pickaxe_legendary_thrown": _pick(4, 30.0, 3.0, 200.0, 800.0, MiningSize=1.2, MiningYield=0.6),             # 41674
    # Skinning knives, lines 28587 to 28670 and 28558. They are no weapons (script DR_Equipable_Item): the game keeps
    # them in a tool slot and shows none in the hand, so there is no row in WEAPONS for them.
    "skinning_knife_t1": Tool("knife", 1, 0.0, 0.0, 0.0, 25.0, {}),
    "skinning_knife_t2": Tool("knife", 2, 0.0, 0.0, 0.0, 35.0, dict(_PARTS)),
    "skinning_knife_t3": Tool("knife", 3, 0.0, 0.0, 0.0, 40.0, {**_PARTS, "Skinning_DropsHQPelt": 1.0,
                                                                "Skinning_IncreasedSpecialtyPart": 0.4,
                                                                "Skinning_IncreasedSpecialtyMeat": 1.0}),
    "skinning_knife_t4": Tool("knife", 4, 0.0, 0.0, 0.0, 50.0, {**_KNIFE_T4, "Skinning_IncreasedSpecialtyMeat": 4.0}),
    # Butcher's Skinner: the tier 4 knife whose sixth stat is "always drops specialty meat" instead of the chance of 4.
    "skinning_knife_butcher_unique": Tool("knife", 4, 0.0, 0.0, 0.0, 60.0,
                                          {**_KNIFE_T4, "Skinning_AlwaysDropsSpecialtyMeat": 1.0}),
}


def tool_strength(item: str) -> Tool | None:
    """What this axe, pickaxe or skinning knife can do, by the game's own numbers; None for anything else. `item` is the
    item's key ("axe_t3", "pickaxe_legendary_thrown", "skinning_knife_t2") or a key of WEAPONS ("axe", "pickaxe").
    Chopping: .strength (30, 50, 75, 100, Fellstrike 120) and .damage, what one blow takes off a tree. Mining: .strength
    (1, 3, 9, 27, Berg's pick 30; the tooltip shows .shown, five times it), .damage for a blow on a rock, and .tier,
    which a rock of a higher tier refuses. .stats has all it gives (wood yield, mining area, specialty parts ...)."""
    return TOOLS.get(item_of(str(item or "").strip().lower()))


def tool_row(key: str) -> dict | None:
    """The same in the shape of a row of data/gathering.json "tools" (tier, stats, damage), for gathering.py."""
    tool = tool_strength(key)
    if tool is None:
        return None
    row = {"dcr": WEAPONS[key].asset.rsplit("/", 1)[1] if key in WEAPONS else "", "tier": tool.tier, "stats": dict(tool.stats)}
    if tool.kind != "knife":
        row["damage"] = tool.damage
    return row


# --- ammunition (ALTA_AMMO) -------------------------------------------------------------------------------------------
# READ, all_DCR.txt lines 31846 to 32252: ITF_IAmmo.Damage of every kind of ammunition that is a real item.
AMMO = {"ammo_pistol_tier2": 50.0, "ammo_pistol_tier3": 65.0, "ammo_pistol_tier4": 91.0,
        "ammo_rifle_tier2": 75.0, "ammo_rifle_tier3": 95.0, "ammo_rifle_tier4": 133.0,
        "ammo_powder_weapons_tier2": 110.0, "ammo_powder_weapons_tier3": 110.0, "ammo_powder_weapons_tier4": 110.0,
        "ammo_shotgun_tier2": 300.0, "ammo_shotgun_tier3": 400.0, "ammo_shotgun_tier4": 560.0,
        "arrows_tier1": 40.0, "arrows_tier2": 66.0, "arrows_tier3": 100.0, "arrows_tier4": 140.0}
_BULLETS, _ROUNDS, _POWDER, _SHELLS, _ARROWS = (tuple(k for k in AMMO if k.startswith(word)) for word in (
    "ammo_pistol", "ammo_rifle", "ammo_powder", "ammo_shotgun", "arrows"))
# READ: each gun's ITF_IAmmoConsumer (AmmoTags, EquipmentSlot). The cheapest kind is the first.
FITS = {"pistol_single_action": _BULLETS, "pistol_double_action": _BULLETS, "pistol_great_bison_unique": _BULLETS,
        "rifle_lever_action": _ROUNDS, "rifle_repeater": _ROUNDS, "rifle_bolt_action": _ROUNDS,
        "rifle_breech_loader": _POWDER, "powder_pistol": _POWDER, "powder_rifle": _POWDER,
        "shotgun_pump": _SHELLS, "shotgun_double_barrel": _SHELLS, "wooden_bow": _ARROWS, "recurve_bow": _ARROWS}


def ammo_on() -> bool:
    return _on("ALTA_AMMO", "0")

# The player's own bang and flash (ALTA_GUNFIRE_OWN=1, off: NOT SEEN in the game; own_shot.py tells them). READ from each
# weapon's recipe: Sounds.FiringWeapon and VFX.MuzzleFlash; the bow has ChargeWeapon.FiringFullPowerSound and no flash.
_SHOTS, _FLASHES = "/Game/Alta/Audio/Weapons/", "/Game/Alta/VFX/Particles/Weapon/"
OWN_FIRE = {
    "pistol_single_action": ("Revolver/AAE_Wpn_Revolver_Shot", "NS_Muzzle_Double_Revolver"),
    "pistol_double_action": ("Revolver_DoubleAction/AAE_Wpn_Revolver_DoubleAction_Shot", "NS_Muzzle_Double_Revolver"),
    "rifle_lever_action": ("Rifle_Winchester/AAE_Wpn_Rifle_Shot", "NS_Muzzle_Generic"),
    "rifle_repeater": ("Rifle_Carbine/AAE_Wpn_Rifle_Carbine_Shot", "NS_Muzzle_Generic"),
    "rifle_bolt_action": ("Rifle_BoltAction/AAE_Wpn_Rifle_BoltAction_Shot", "NS_Muzzle_Generic"),
    "rifle_breech_loader": ("Rifle_Breech/AAE_Wpn_Rifle_Breech_Shot", "NS_Muzzle_Generic"),
    "shotgun_pump": ("Shotgun_PumpAction/AAE_Wpn_Shotgun_PumpAction_Shot", "NS_Muzzle_Shotgun_Double"),
    "shotgun_double_barrel": ("Shotgun_DoubleBarrel/AAE_Wpn_Shotgun_Shot", "NS_Muzzle_Shotgun_Double"),
    "wooden_bow": ("Bow/AAE_Wpn_Bow_Fire", ""),
    # The rows of 23 December (READ: lines 43389 and 43394, 43490 and 43495, 44942 with the flash of the double action, 43703).
    "powder_pistol": ("Pistol_BlackPowder/AAE_Wpn_Pistol_BlackPowder_Shot", "NS_Muzzle_Powder_Revolver"),
    "powder_rifle": ("Rifle_BlackPowder/AAE_Wpn_Rifle_BlackPowder_Shot", "NS_Muzzle_Powder_Rifle"),
    "pistol_great_bison_unique": ("Revolver_DoubleAction/AAE_Wpn_Revolver_DoubleAction_IronBison_Shot", "NS_Muzzle_Double_Revolver"),
    "recurve_bow": ("Bow/AAE_Wpn_Bow_Recurve_Fire", ""),
}


# READ DR_PlayerWeapon_Firearm, actions 12, 13 and 15: a bow that was not fully drawn has its own, weaker sound (FiringWeakSound).
WEAK_FIRE = {"wooden_bow": "Bow/AAE_Wpn_Bow_Fire_Weak", "recurve_bow": "Bow/AAE_Wpn_Bow_Recurve_Fire_Weak"}


def own_fire(key: str, pull: float = 1.0) -> tuple | None:
    """(sound, flash or None) of this weapon's shot, as numbers of the game's dictionary; None when it has none there.
    `pull`: how far the bow was drawn (ALTA_BOW_PULL, else always 1)."""
    if key not in OWN_FIRE:
        return None
    sound, flash = OWN_FIRE[key]
    if pull < 1.0:
        sound = WEAK_FIRE.get(key, sound)
    numbers = (asset_number(_SHOTS + sound), asset_number(_FLASHES + flash) if flash else None)
    return None if numbers[0] is None else numbers


def _full(path: str) -> str:
    return path + "." + path.rsplit("/", 1)[1]


def asset_number(path: str) -> int | None:
    from . import sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return sim.name_to_netid(_full(path))


# READ (all_DCR.txt, Icon_HUD of each recipe): the pictures that have no number in the game's dictionary. Without one the game
# draws a fist, whatever is in the hand. {our key: (picture, its announced number)}; ANNOUNCING_NUMBERS.md
CARDS = {"rifle_lever_action": ("LeverActionRifle", 13000), "wooden_bow": ("HunterBow", 13001), "recurve_bow": ("Bow", 13002),
         "rifle_breech_loader": ("BreechRifle", 13003), "shotgun_pump": ("PumpShotgun", 13004),
         "shotgun_double_barrel": ("DoubleBarrelShotgun", 13005), "spear": ("Spear", 13006), "pickaxe": ("PickaxeT1", 13007),
         "pickaxe_t3": ("PickaxeT3", 13008), "pickaxe_t4": ("PickaxeT4", 13009),
         "pickaxe_legendary_thrown": ("Pickaxe_Legendary", 13010), "axe_t3": ("AxeT3", 13011),
         "axe_legendary_one_shot": ("Axe_Legendary", 13012), "spear_white_stag_unique": ("HartSpear", 13013),
         "powder_pistol": ("BlackPowderPistol", 13014), "powder_rifle": ("BlackPowderRifle", 13015)}


def card_number(key: str) -> int | None:
    """The number of the picture for the weapon card. One that the dictionary does not have is announced from now on, in place
    of the one before it (ALTA_WEAPON_CARDS=all): only the weapon in the hand has a picture on the card, and every world message
    carries each announced number again (about 90 bits). The numbers of a message are written after its scripts were asked
    for, so the very message that names the picture announces it."""
    from . import producer
    own = WEAPONS[key].card if key in WEAPONS else ""
    number = asset_number(_CARDS + own) if own else None
    picture, new = CARDS.get(key, ("", 0))
    if number is None and picture and switches.text("ALTA_WEAPON_CARDS").strip().lower() == "all":
        number, thing = asset_number(_CARDS + picture), producer.ds_asset_id(_full(_CARDS + picture))
        if number is None and producer.ANNOUNCED.setdefault(new, thing) == thing:
            number = new
    for _picture, other in CARDS.values():
        if other != number:
            producer.ANNOUNCED.pop(other, None)
    return number


def recorded(netid: int) -> dict | None:
    """The script's shape in Simulated mode, None when it was never recorded."""
    from . import script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return script_state.state_for(sim.ADIC_RECORDS[netid], 2) if netid < len(sim.ADIC_RECORDS) else None


def why_not(key: str) -> str:
    """What is missing to show this weapon, "" when nothing is. A script sent in the wrong shape crashes the game, and
    a wrong word leaves the arms empty: such a weapon is left out."""
    if key not in WEAPONS:
        return f"no such weapon; known: {', '.join(WEAPONS)}"
    w = WEAPONS[key]
    from . import tool_try                               # ALTA_TOOL_TRY: single tools of these
    if key in NEW and not _on("ALTA_WEAPON_MORE", "0") and not tool_try.on(key):
        return f"{key} cannot be taken in the hand yet: it is switched off (ALTA_WEAPON_MORE=1, not seen in the game)"
    try:
        shape = recorded(MESH_SCRIPT)
    except Exception as ex:  # noqa: BLE001 - no Alta.adic, no layouts file
        return f"{type(ex).__name__}: {ex}"
    if shape is None or shape.get("var_members") != MESH_MEMBERS:
        return (f"no recorded shape for script {MESH_SCRIPT}: data/script_state.json is an old one "
                "(the new one is emulator_out/swarm2/live/script_state.json)")
    if shown_mesh(w) is None:
        return f"{w.mesh} has no number in the game's dictionary" + (
            "; ALTA_WEAPON_STAND_IN=1 shows it with another mesh" if w.stand_in else "")
    for path in filter(None, (w.graph, w.graph_mimic, w.base_mmo)):
        if asset_number(path) is None:
            return f"{path} has no number in the game's dictionary"
    for text in filter(None, (w.word, w.target_socket, "attach_gun_socket", "HideRightHandItem")):
        if dictionary_number(text) is None:
            return f"the word {text!r} is not in the game's dictionary"
    return ""


class WeaponAnimation(BodyAnimation):
    """BodyAnimation with a weapon in the hand. `slots` is {slot number: key of WEAPONS}. Everything that changes what the
    game is to show goes into _key(), so `version` goes up and the server sends the body again, as for a punch."""

    mesh_owner = mesh_instance = 0                                   # the mesh in the hand, as with_hand sent it last
    gun_arms = None                                                  # gun_arms.GunArms, with ALTA_GUN_ARMS
    on_press = None                                                  # fishing.py: called with the fire and aim buttons that went down
    fishing_word = None                                              # fishing.py, ALTA_FISHING_ARMS: (HandState with the line out, its number)
    fishing_arms = None                                              # fishing_cast.Arms, with ALTA_FISHING_CAST=arms
    on_noise = None                                                  # sound.wire, with ALTA_SOUNDS: (what, weapon, in how many seconds)

    def __init__(self, slots: dict, clock=None, drawn: bool = True, items: bool = False) -> None:
        self.slots = dict(slots)
        self.rounds = {n: WEAPONS[k].rounds for n, k in self.slots.items()}
        self.items = items
        self.entity = {n: self.FIRST_ITEM + n for n in self.slots}   # slot -> the number of the weapon as an item
        self.put_away: dict[int, int] = {}                           # weapons back in the backpack: number -> rounds in it
        self.slot = self.wanted = next(iter(self.slots), 0) if drawn else 0
        self._last = self.slot or next(iter(self.slots), 0)          # what the sheathe key brings back
        self.draws, self.swaps, self.shots = 1, 0, 0
        self.previous_word = "Empty"
        self.aiming = self._trigger_used = False
        self._stow_until = self._draw_until = self._swap_until = 0.0
        self._shot_at = self._swing_at = float("-inf")
        self._thrown_until, self._aim_since = 0.0, None              # ALTA_SPEAR_AIM, see threw and _attack
        self._gun_way = (0, 0.0, 0.0, False)                         # aim_time: slot, since when, how far up it was then, going up
        self._fired_shells: set = set()                              # first_reload: item numbers of guns with fired shells in them
        self._rush = False                                           # the last swing began at a sprint, see RUSH
        self.reload, self._phase_at, self._reload_from, self._round_in = "", 0.0, 0.0, False
        self._buttons: frozenset = frozenset()
        self.on_shot = None                                          # combat.Combat.fire: (weapon, aiming, in the air)
        self.hits = self.head_hits = 0                               # the mark on the crosshair counts them
        self._again: int | None = None                               # see with_body
        self._back = 0
        # ALTA_AMMO: what the gun in each slot is loaded with, and where the rounds come from (the backpack). The bag is
        # set by equipper() or combat.from_env(); without one the rounds come from nothing, as without the switch.
        self.ammo, self.bag, self.say = ammo_on(), None, None
        self.loaded = {n: FITS[k][0] for n, k in self.slots.items() if self.ammo and k in FITS}   # OURS: named at the start = loaded, cheapest kind
        self._kind_away: dict[int, str] = {}                         # weapons back in the backpack: number -> kind in it
        self.ammo_choice: dict[str, str] = {}                        # weapon -> the kind the player asked for
        self._loading = ""                                           # the kind this reload puts in
        self.fired_ammo = ""                                         # the kind of the round that just left (combat.py)
        # ALTA_BOW_PULL: how far the bow is drawn, 0 to 1, and how far it was when the last arrow left (combat.py).
        self.pulls, self.charge, self.pull, self._charge_at = _on("ALTA_BOW_PULL", "0"), 0.0, 1.0, None
        super().__init__(clock)

    # -- what is in the hand --
    @property
    def held(self) -> Weapon | None:
        """The weapon whose mesh is in the hand now."""
        from . import weapon_mods                                     # ALTA_WEAPON_MODS
        w = weapon_mods.weapon(self, self.slot, WEAPONS[self.slots[self.slot]]) if self.slot else None
        return self._first_reload(w) if w is not None and self.slots[self.slot] in FIRST_RELOAD else w

    def _first_reload(self, w: Weapon) -> Weapon:
        """READ DR_PlayerWeapon_Firearm Proxy10 [78]: with no fired shell in the gun there is none to take out first."""
        from . import game_numbers
        if not game_numbers.on("first_reload") or self.entity.get(self.slot) in self._fired_shells:
            return w
        key = self.slots[self.slot]
        first = FIRST_RELOAD[key] * w.reload[1] / WEAPONS[key].reload[1]      # as much quicker as its mods make the rest
        return replace(w, reload=(min(w.reload[0], first),) + tuple(w.reload[1:]))

    def aim_seconds(self) -> float:
        """How long the gun in the hand takes up to the eye, and down again (aim_time)."""
        from . import weapon_mods
        return weapon_mods.aim_seconds(self, self.slot, AIM_SECONDS_OF.get(self.slots.get(self.slot), AIM_SECONDS))

    def gun_up(self) -> float:
        """How far up the gun is now, 0 to 1: the game's ADSProgress (aim_time). Within AIM_SLACK of the end it is there."""
        slot, since, there, rising = self._gun_way
        if slot != self.slot:
            return 0.0
        far, whole = self.clock() - since, self.aim_seconds()
        if far > 0 and far + AIM_SLACK >= (1.0 - there if rising else there) * whole:
            return 1.0 if rising else 0.0
        return there + far / whole if rising else there - far / whole

    @property
    def coming(self) -> Weapon | None:
        """The weapon the arms are posed for: during a change that is the next one already."""
        from . import weapon_mods                                     # ALTA_WEAPON_MODS
        return weapon_mods.weapon(self, self.wanted, WEAPONS[self.slots[self.wanted]]) if self.wanted else None

    @property
    def ready(self) -> bool:
        return self.slot == self.wanted and self.clock() >= self._draw_until

    @property
    def attacking(self) -> bool:
        """The game is to show a punch now: only with bare hands."""
        return not self.wanted and not self.slot and super().attacking

    @property
    def hands_free(self) -> bool:
        """body_anim.hand: only bare hands show a word such as "Whistle". READ DR_HorseOwner [56]: the game would put the weapon
        away for it and plays only the sound while reloading or busy; putting it away is not done here (OURS)."""
        return super().hands_free and not self.wanted and not self.slot and not self.reload and not self.thrown

    def select(self, slot: int) -> None:
        if slot == self.wanted or (slot and slot not in self.slots):
            return
        now = self.clock()
        self.previous_word = self.coming.word if self.coming else "Empty"
        if self.slot == self.wanted:                                  # else the old one is on its way down already
            self._stow_until = now + (self.held.stow if self.held else 0.0)
        self._last = slot or self.wanted
        self.wanted = slot
        if slot and self.on_noise:
            self.on_noise("Equip", self.slots[slot], max(0.0, self._stow_until - now))
        self.swaps += 1
        self._swap_until = now + SWAP_SHOWN
        self.reload, self._attack_until = "", 0.0
        if slot:
            self._thrown_until = 0.0                                  # the next weapon comes: it is not held as a throw
        self._shot_at = self._swing_at = float("-inf")

    def let_fall(self) -> None:
        """The hand is empty at once, without the time a weapon takes to be put away. For a fall with ALTA_DOWNED_STILL (server.py)."""
        self.select(0)
        if self.slot:
            self.slot, self._stow_until, self._swap_until = 0, 0.0, 0.0
            self.draws += 1                                           # as _advance counts a change
            log.info("[WEAPON] in hand: nothing (fallen)")

    def equip(self, key: str, entity: int) -> tuple:
        """A weapon comes from the backpack into a weapon slot and into the hands. -> (slot, key, item number) of what was
        in that slot, key and number None when it was free. A long gun takes the second long slot while the first is
        taken; with both taken it changes places with the one in the hand, else with the first."""
        from . import weapon_mods                                     # ALTA_WEAPON_MODS: sawed-off, dual wield
        fits = weapon_mods.slots_for(self, entity, key, WEAPONS[key].slots)
        slot = next((n for n in fits if n not in self.slots), self.wanted if self.wanted in fits else fits[0])
        old, old_entity, was = self.slots.get(slot), self.entity.get(slot), ""
        if old:
            self.put_away[old_entity] = self.rounds[slot]
            if self.loaded.get(slot):
                self._kind_away[old_entity] = self.loaded[slot]
            self.loaded.pop(slot, None)
            if self.wanted == slot:
                was, self.wanted = self.coming.word, 0
            if self.slot == slot:                                     # it is in the backpack now, so not in the hand
                self.slot = 0
            self.reload = ""
        self.slots[slot], self.entity[slot] = key, entity
        # ALTA_AMMO: a gun that was never in the hands comes as the game makes it, with nothing in it (READ: AmmoLoadedStack
        # starts empty); one that was put away comes back with what it had.
        self.rounds[slot] = self.put_away.pop(entity, 0 if self._counts_ammo(key) else WEAPONS[key].rounds)
        kind = self._kind_away.pop(entity, "")
        if kind and self.rounds[slot]:
            self.loaded[slot] = kind
        self.select(slot)
        self.previous_word = was or self.previous_word
        return slot, old, old_entity

    def take_off(self, slot: int) -> tuple:
        """The weapon of this slot goes out of it, as `equip` does with the one it replaces; the slot stays free. -> (key, item
        number). What is loaded in it is kept for when it comes back. In the hand: the hand is empty at once, and stays so."""
        key, entity = self.slots[slot], self.entity[slot]
        if slot in (self.slot, self.wanted):
            if self.wanted == slot:
                self.select(0)
            if self.slot == slot:
                self.slot, self._stow_until = 0, 0.0
            self.reload = ""
        self.put_away[entity] = self.rounds.pop(slot)
        if self.loaded.get(slot):
            self._kind_away[entity] = self.loaded[slot]
        self.loaded.pop(slot, None)
        del self.slots[slot]
        self.version += 1
        return key, entity

    def _step_slot(self, way: int) -> None:
        order = sorted(self.slots)
        at = order.index(self.wanted) + way if self.wanted else (0 if way > 0 else -1)
        self.select(order[at % len(order)])

    # -- the player's keys --
    def feed_input(self, buttons, throttle_x: int, throttle_y: int, in_window: bool = False) -> None:
        held = frozenset(buttons)
        pressed, self._buttons = held - self._buttons, held
        if FIRE not in held:
            self._trigger_used = False
        self.swing_in_window = bool(in_window)                        # ALTA_SWING: no swing that was asked for begins in a window
        self._advance(self.clock())
        from . import tool_wheel                                      # ALTA_TOOL_KEY: X; the same two when off
        pressed, buttons = tool_wheel.keys(self, held, pressed, buttons, bool(in_window))
        if self.on_press and not in_window and pressed & {FIRE, AIM}:
            self.on_press(pressed & {FIRE, AIM})
        from . import ammo_wheel                                      # ALTA_AMMO_KEY: R held chooses the kind; the same two when off
        pressed, buttons = ammo_wheel.keys(self, held, pressed, buttons, in_window)
        if not in_window and self.slots:                              # in a window the keys and the wheel belong to that
            for button in sorted(pressed):
                if button in SLOT_KEYS:
                    self.select(SLOT_KEYS[button])
                elif button == NEXT_SLOT:
                    self._step_slot(1)
                elif button == PREVIOUS_SLOT:
                    self._step_slot(-1)
                elif button == SHEATHE:
                    self.select(0 if self.wanted else self._last)
                elif button == RELOAD:
                    self._start_reload(asked=True)
        self.aiming = AIM in held and not in_window and self.ready and not self.reload and bool(self.held and (self.held.rounds or self.raises))
        self._aim_since = (self._aim_since if self._aim_since is not None else self.clock()) if self.aiming else None
        if self._gun_way[0] != self.slot or self._gun_way[3] != self.aiming:                  # aim_time
            self._gun_way = self.slot, self.clock(), self.gun_up(), self.aiming
        super().feed_input(buttons, throttle_x, throttle_y, in_window)

    def _attack(self, now: float) -> None:
        """BodyAnimation calls this when the fire button goes down, and again and again while it stays down."""
        if self.thrown:
            return                                                    # the arm that threw does not punch as well
        if not self.slot and not self.wanted:
            return super()._attack(now)
        w = self.held
        if not self.ready or w is None:
            return
        if w.word == "FishingPole":                                   # it casts and reels (fishing.py), it does not strike
            return
        if not w.rounds:                                              # a tool: swings on while the button is held
            if self.raises and self._aim_since is not None and now < self._aim_since + RAISE_SECONDS:
                return                                                # READ Proxy2 state 49: no attack while it is on its way up
            from . import swing                                       # ALTA_SWING: the game's own two swings of a tool and their times
            if swing.refuses(self, w, now):
                return                                                # a button that only stays down begins none
            self._rush = bool(self.sprinting and self.slots[self.slot] in RUSH and w.word not in SWINGS and _own_stab())
            self._swing_at, self._attack_until = now, now + (sum(self.swing_times(w)) if self._rush else
                                                             1.0 / w.rate if w.rate else w.windup + w.swing)
            swing.begins(self, w, now)                                # ALTA_SWING: which swing this is, and until when it lasts
            from . import meals                                       # ALTA_MEALS=swing
            meals.swing(self, now)
            self.shots += 1
            if self.on_blow:
                self.on_blow(self.slots[self.slot])
            return
        from . import weapon_mods                                     # ALTA_WEAPON_MODS: quick hammer, spring lever
        if self._trigger_used and not weapon_mods.automatic(self):                                        # one shot for each pull of the trigger
            return
        self._trigger_used = True
        if self.reload:
            if not w.loads_itself and self.reload != "ReloadOutro" and now >= self._reload_from + CANCEL_RELOAD_AFTER:
                self.reload, self._phase_at = "ReloadOutro", now
            return
        if not self.rounds[self.slot]:
            log.info("[WEAPON] %s is empty: R reloads", self.slots[self.slot])
            if _on("ALTA_EMPTY_RELOAD", "0") and (not self._counts_ammo(self.slots[self.slot]) or self.ammo_for(self.slot)[0]):
                self._start_reload()                                  # OURS: the trigger of an empty gun loads it when there are rounds
                return
            if self.on_noise:
                self.on_noise("DryFire", self.slots[self.slot])
            if self._counts_ammo(self.slots[self.slot]):              # ALTA_AMMO: say why a bow or a gun stays empty
                kind, why = self.ammo_for(self.slot)
                if not kind:
                    self._note(why)
            return
        aimed = self.aiming
        from . import game_numbers
        if not w.charge and game_numbers.on("aim_time"):
            # READ DR_PlayerWeapon_Firearm Proxy10 [74], [75], action 95: while 0 < ADSProgress < 1 the click is lost.
            up = self.gun_up()
            if 0.0 < up < 1.0:
                log.info("[WEAPON] %s is on its way %s the eye: no shot", self.slots[self.slot], "to" if self.aiming else "from")
                return
            aimed = up == 1.0
        self.pull = 1.0
        if self.pulls and w.charge:
            # READ DR_PlayerWeapon_Firearm, action 92: a click shoots only when ChargeProgress has reached MinChargeAmount.
            if self.charge < w.min_charge:
                log.info("[WEAPON] %s is not drawn far enough to shoot: %.2f of %.2f (hold the aim button)",
                         self.slots[self.slot], self.charge, w.min_charge)
                from . import fight_more                              # ALTA_FIGHT=pull: it is said
                fight_more.too_early()
                return
            self.pull, self.charge = self.charge, 0.0
        key = self.slots[self.slot]
        self.fired_ammo = (self.loaded.get(self.slot) or FITS[key][0]) if self._counts_ammo(key) else ""
        self.rounds[self.slot] -= 1
        self._fired_shells.add(self.entity.get(self.slot))            # first_reload
        if not self.rounds[self.slot]:
            self.loaded.pop(self.slot, None)
        self.shots += 1
        self._shot_at, self._attack_until = now, now + 1.0 / w.rate
        log.info("[WEAPON] shot %d with %s, %d of %d rounds left", self.shots, self.slots[self.slot],
                 self.rounds[self.slot], w.rounds)
        if self.on_shot:
            self.on_shot(self.slots[self.slot], aimed, self.movement == "Jump")

    def swing_times(self, w: Weapon) -> tuple[float, float]:
        """(seconds of "AttackWindup", seconds of the attack) of the swing that began last."""
        from . import swing                                           # ALTA_SWING
        plan = swing.plan(self)
        if plan is not None:
            return plan.windup, plan.attack
        return RUSH.get(self.slots.get(self.slot), (w.windup, w.swing)) if self._rush else (w.windup, w.swing)

    @property
    def raises(self) -> bool:
        """ALTA_SPEAR_AIM=1: a spear is in the hand, and the aim button raises it for the throw."""
        w = self.held
        return bool(w and w.word == "Spear" and _on("ALTA_SPEAR_AIM", "0"))

    @property
    def thrown(self) -> bool:
        """The arm is still on its way after a throw (ALTA_SPEAR_AIM)."""
        return self.clock() < self._thrown_until

    def threw(self, seconds: float) -> None:
        """throwing.py: the spear leaves the hand now; the arm finishes the throw for so long (its recipe's OutroTime)."""
        if _on("ALTA_SPEAR_AIM", "0"):
            self._thrown_until = self.clock() + seconds

    @property
    def rushing(self) -> bool:
        """The attack out of a sprint is on (combat.py: it hurts more and later)."""
        w = self.held
        return bool(self._rush and w and self.clock() - self._swing_at < sum(self.swing_times(w)))

    def pose(self) -> tuple[int, float]:
        """BodyAnimation's, with the spear in the hands of the body that stands still (ALTA_SPEAR_STAB)."""
        w = self.held
        if self.fallen or not w or w.rounds or not _own_stab():
            return super().pose()
        from .producer import ds_asset_id
        if w.word in SWINGS:
            since, (windup, swing) = self.clock() - self._swing_at, self.swing_times(w)
            if 0.0 <= since < windup:
                return ds_asset_id(_full(TOOL_CLIPS["windup"])), since / windup
            if windup <= since < windup + swing:
                from . import swing as game_swing                     # ALTA_SWING: the clip of the side it comes from
                return ds_asset_id(_full(TOOL_CLIPS[game_swing.clip(self, self.shots % 2)])), (since - windup) / swing
            return ds_asset_id(_full(TOOL_CLIPS["crouch" if self.movement == "Crouch" else "stand"])), self.clock() / 3.0 % 1.0
        if w.word != "Spear":                                         # a fishing pole has none of these clips
            return super().pose()
        since, name = self.clock() - self._swing_at, "rush" if self._rush else "stab"
        if not 0.0 <= since < SPEAR_CLIPS[name][1]:
            since, name = self.clock(), "crouch" if self.movement == "Crouch" else "stand"
        path, seconds = SPEAR_CLIPS[name]
        return ds_asset_id(_full(path)), since / seconds % 1.0

    def mark_hit(self, head: bool = False) -> None:
        """A shot hit somebody: the game shows its mark on the crosshair when one of these numbers goes up."""
        self.hits, self.head_hits = self.hits + (not head), self.head_hits + head

    def _start_reload(self, asked: bool = False) -> None:
        w = self.held
        if w and w.rounds and self.ready and not self.reload and self.rounds[self.slot] < w.rounds:
            if self._counts_ammo(self.slots[self.slot]):
                kind, why = self.ammo_for(self.slot)
                if not kind:                                          # READ: no reload without ammunition that fits
                    if asked:
                        self._note(why)
                    return
                self._loading = kind
            self.reload, self._phase_at, self._round_in = "ReloadIntro", self.clock(), False
            self._reload_from = self._phase_at

    # -- ammunition (ALTA_AMMO) --
    def _counts_ammo(self, key: str) -> bool:
        return self.ammo and self.bag is not None and key in FITS

    def _note(self, line: str) -> None:
        log.info("[WEAPON] %s", line)
        from . import red_message                                     # ALTA_RED_MESSAGES: OUT OF AMMO, also where nobody has a chat
        red_message.refused(line)
        if self.say and line:
            try:
                self.say(line)
            except Exception as ex:  # noqa: BLE001 - a chat line must not stop the player's input
                log.warning("[WEAPON] not said: %s: %s", type(ex).__name__, ex)

    def spare(self, kind: str) -> int:
        """How many rounds of this kind are in the backpack."""
        if self.bag is None:
            return 0
        from . import extra_count                                     # ALTA_CARRY=bag: the worn extra bag too. Else 0
        return int(sum(count for _entity, key, count in self.bag.slots.values() if key == kind) + extra_count.count(self.bag, (kind,)))

    def held_back(self, slot: int) -> int:
        """The small number under the loaded rounds on the HUD: how many rounds in the backpack the next reload can take."""
        kind = self.ammo_for(slot)[0]
        return self.spare(kind) if kind else 0

    def ammo_for(self, slot: int) -> tuple[str, str]:
        """(the kind the next reload of the gun in this slot takes, "") or ("", why there is none).
        READ (DR_PlayerWeapon_Firearm, LoadWeapon): a reload takes rounds of ONE chosen kind (AmmoSelected) out of the
        player's storage into the gun's one ammo slot, so kinds are never mixed in a gun. OURS: which kind is chosen
        when the player did not say (/ammo use): the kind that is in the gun, else the one with the most damage."""
        key = self.slots.get(slot, "")
        fits = FITS.get(key, ())
        have = {kind: self.spare(kind) for kind in fits}
        inside = self.loaded.get(slot, "") if self.rounds.get(slot) else ""
        if inside:
            if have.get(inside):
                return inside, ""
            return "", (f"No more {_name(inside)} in the backpack. {_name(key)} still holds {self.rounds[slot]}: "
                        "another kind goes in when it is empty.")
        wanted = self.ammo_choice.get(key, "")
        if have.get(wanted):
            return wanted, ""
        there = [kind for kind in fits if have[kind]]
        if not there:
            return "", f"No ammunition for {_name(key)} in the backpack: it takes {_name(fits[0]) if fits else 'none'}."
        return max(there, key=lambda kind: (AMMO[kind], -fits.index(kind))), ""

    def _load_one(self) -> bool:
        """One round goes from the backpack into the gun in the hand. -> False when there is none of the kind left."""
        kind, bag = self._loading, self.bag
        stacks = sorted(((slot, row) for slot, row in bag.slots.items() if row[1] == kind and row[2] >= 1),
                        key=lambda pair: (pair[1][2], pair[0]))       # the smallest stack first, as durability.py pays
        if not stacks:
            from . import extra_count
            if extra_count.draw(bag, kind, 1) < 1:
                return False
            self.loaded[self.slot] = kind
            return True
        at, (entity, _key, count) = stacks[0]
        if count > 1:
            bag.slots[at] = (entity, kind, count - 1)
        else:
            del bag.slots[at]
            bag.locked.discard(at)
        self.loaded[self.slot] = kind
        return True

    def choose_ammo(self, kind: str) -> str:
        """The player names the kind the gun in his hands is to take from now on (chat: /ammo use <kind>)."""
        key = self.slots.get(self.slot, "")
        fits = FITS.get(key, ())
        if not fits:
            raise ValueError("take a gun or a bow in your hands first")
        if kind not in fits:
            raise ValueError(f"{_name(key)} takes: {', '.join(fits)}")
        self.ammo_choice[key] = kind
        return f"{_name(key)} takes {_name(kind)} at the next reload ({self.spare(kind)} in the backpack)"

    def ammo_report(self) -> str:
        """What is in the gun in the hands and what the backpack has for it, in words."""
        key = self.slots.get(self.slot, "")
        fits = FITS.get(key, ())
        if not fits:
            return "No gun or bow in your hands."
        left, kind = self.rounds.get(self.slot, 0), self.loaded.get(self.slot, "")
        inside = f"{left} of {WEAPONS[key].rounds}" + (f" {_name(kind)}" if kind and left else "")
        spare = ", ".join(f"{self.spare(k)} {_name(k)}" for k in fits if self.spare(k)) or "none"
        return f"{_name(key)}: {inside} loaded. In the backpack: {spare}." + (
            "" if self.ammo else " (ALTA_AMMO is off: a reload costs nothing.)")

    # -- time --
    def tick(self) -> None:
        self._advance(self.clock())
        super().tick()

    def _advance(self, now: float) -> None:
        from . import swing                                           # ALTA_SWING: the button that asks for the next swing
        swing.advance(self, now)
        if self.slot != self.wanted and now >= self._stow_until:
            self.slot = self.wanted
            self.draws += 1
            self._draw_until = now + (self.held.draw if self.held else 0.0)
            log.info("[WEAPON] in hand: %s", self.slots.get(self.slot, "nothing"))
        w = self.held
        if w and w.loads_itself and not self.rounds[self.slot] and now >= self._attack_until:
            self._start_reload()
        while self.reload and w:                                      # more than one step when a frame came late
            from . import meals                                       # ALTA_MEALS=reload
            intro, one, outro, again = meals.reload(self, w.reload)
            since = now - self._phase_at
            if self.reload == "ReloadIntro" and since >= intro:
                self.reload, self._phase_at = "ReloadLoop", self._phase_at + intro
                self._fired_shells.discard(self.entity.get(self.slot))       # first_reload: the intro took them out
            elif self.reload == "ReloadLoop" and not self._round_in and since >= one * w.add_at:
                if self._counts_ammo(self.slots[self.slot]) and not self._load_one():
                    # READ DR_Lib_PlayerWeapons 46, 111: the ammunition went away in the middle: the reload ends.
                    self._note(f"No more {_name(self._loading)} in the backpack.")
                    self.reload, self._phase_at = "ReloadOutro", self._phase_at + one * w.add_at
                    continue
                self.rounds[self.slot] += 1
                from . import weapon_mods                             # ALTA_WEAPON_MODS: a speed loader fills it in one loop
                for _ in range(weapon_mods.per_loop(self, self.slot, w) - 1):
                    if self.rounds[self.slot] >= w.rounds or (
                            self._counts_ammo(self.slots[self.slot]) and not self._load_one()):
                        break
                    self.rounds[self.slot] += 1
                self._round_in = True
                log.info("[WEAPON] reloading: %d of %d rounds", self.rounds[self.slot], w.rounds)
                if self._counts_ammo(self.slots[self.slot]):
                    from . import events
                    events.tell("reload", weapon=self.slots[self.slot], ammo=self._loading, rounds=self.rounds[self.slot])
            elif self.reload == "ReloadLoop" and since >= one:
                full = self.rounds[self.slot] >= w.rounds
                if self._counts_ammo(self.slots[self.slot]) and not self.spare(self._loading):
                    full = True                                       # READ 51: ... or nothing of the kind is left
                self.reload, self._phase_at = "ReloadOutro" if full else "ReloadLoop", self._phase_at + one
                self._round_in = False
            elif self.reload == "ReloadOutro" and since >= (again or outro):
                self.reload = ""
            else:
                break
        if self.pulls:
            self._draw(now, w)

    def _draw(self, now: float, w: Weapon | None) -> None:
        """ALTA_BOW_PULL. READ DR_PlayerWeapon_Firearm, states 64 to 69 and actions 108 to 111: ChargeProgress goes to 1
        in ChargeDuration seconds while the player aims, the last shot's recovery is over and nothing is reloaded; else
        it goes back to 0 twice as fast. The game sends nothing for it but the aim button."""
        dt, self._charge_at = (0.0 if self._charge_at is None else max(0.0, now - self._charge_at)), now
        if w is None or not w.charge:
            self.charge = 0.0
        elif self.aiming and self.ready and not self.reload and now >= self._attack_until:
            self.charge = min(1.0, self.charge + dt / w.charge)
        else:
            self.charge = max(0.0, self.charge - 2.0 * dt / w.charge)

    # -- what the game is told --
    def reload_stage(self) -> tuple[int, float, float] | None:
        """(which of the four, when it began, how many seconds it takes) while a powder gun is loaded; None: no gun with stages.
        READ DR_Lib_PlayerWeapons 40, 98 to 105: one after the other, each with a time of its own, and the ball goes in after the last."""
        w = self.held
        if w is None or not w.stages or self.slot != self.wanted:
            return None
        if self.reload != "ReloadLoop":
            return 0, self._phase_at, 0.0
        times = [s * w.reload[1] / sum(w.stages) for s in w.stages]
        at, now = self._phase_at, self.clock()
        for n, seconds in enumerate(times[:-1]):
            if now < at + seconds:
                return n, at, seconds
            at += seconds
        return len(times) - 1, at, times[-1]

    def _hand_state(self) -> tuple[str, str]:
        """(BaseHandState, HandState) with a weapon in the hand or changing."""
        now = self.clock()
        if now < self._thrown_until:
            return "AttackADS", "AttackADS"                           # READ DR_PlayerWeapon_Throwable part Proxy2, state 4
        if self.hand_word in body_anim.BASHES:
            return "Idle", self.hand_word                             # ALTA_SWING_WHOLE=bash. READ DR_PlayerAnimation [22] before [36]
        if now < self._swap_until:
            return "Idle", "Swap1" if self.swaps % 2 else "Swap2"
        if self.reload:
            return self.reload, self.reload
        if now < self._shot_at + SHOT_SHOWN:
            return "Idle", "Shoot2" if self.shots % 2 else "Shoot1"
        since, w = now - self._swing_at, self.held
        windup, swing = self.swing_times(w) if w else (0.0, 0.0)
        if w and since < windup + swing:
            word = "AttackWindup" if since < windup else "Attack"
            from . import swing as game_swing                         # ALTA_SWING_CHOP: "AttackHit" at a tree or a rock
            word = game_swing.word(self, word)
            if word == "Attack" and w.word not in SWINGS and _own_stab():
                return word, "Shoot2" if self.shots % 2 else "Shoot1"
            return word, word
        return "Idle", "Idle"

    def _key(self) -> tuple:
        key = super()._key() + (self.slot, self.wanted, self.draws, self.shots, self.aiming, self.rounds.get(self.slot),
                                self._hand_state(), self.hits, self.head_hits, self.thrown)
        if self.fishing_word is not None:
            key += (self.fishing_word,)
        if self.fishing_arms is not None and self.fishing_arms.key() is not None:
            key += (self.fishing_arms.key(),)
        if (stage := self.reload_stage()) is not None:
            key += (stage[0],)
        if self.ammo and self.bag is not None and _on("ALTA_AMMO_SHOWN", "0"):
            # The loaded stack names a stack of the backpack: when that one goes (sold, dropped, used up) the gun's
            # data has to go out again, or it would keep naming an item that is no longer in the game.
            key += (self._ammo_item(self.loaded.get(self.slot, "")),)
        if self._counts_ammo(self.slots.get(self.slot, "")) and _on("ALTA_AMMO_HELD", "0"):
            key += (self.held_back(self.slot),)
        from . import aim_zoom                                        # ALTA_AIM_ZOOM: nothing more when off
        from . import whole_swing                                     # ALTA_SWING_WHOLE=run: nothing more when off
        return key + (self.gun_arms.key() if self.gun_arms is not None else ()) + aim_zoom.key(self) + whole_swing.key(self)

    def named_values(self) -> dict:
        values = super().named_values()
        w = self.coming
        word = w.word if w else "Spear" if self.thrown else "Empty"
        values.update(RightHandItem=word, FinalRightHandItem=word, PreviousRightHandItem=self.previous_word)
        base, hand = self._hand_state()
        if w or hand != "Idle":
            values.update(BaseHandState=base, HandState=hand)
        if w:
            values.update(AttackCounter=float(self.shots), AttackPermutation=1.0 if w.rounds else float(self.shots % 2),
                          AttackDuration=1.0 / w.rate if w.rounds else w.swing)
            if not w.rounds and w.word not in SWINGS and _own_stab():
                # READ DR_PlayerWeapon_Throwable, part "Attack" action 8: RandInt(0, 2), apart from which of Shoot1 and Shoot2
                # it is. OURS: by turns, so that all four come and a lost message changes nothing.
                values["AttackPermutation"] = float(self.shots // 2 % 2)
        from . import whole_swing                                     # ALTA_SWING_WHOLE=run: no sprint in the arms while a tool swings
        whole_swing.legs(self, values)
        return values

    def more_values(self) -> dict:
        w, held = self.coming, self.held
        left = self.rounds.get(self.wanted, 0)
        stow = min(2.0, max(0.4, held.stow)) if held else 0.4
        return {"NewRightHandItem": w.word if w else "Spear" if self.thrown else "Empty", "StowTime": stow, "ShootCounter": float(self.shots),
                "AttackPermutationAdditive": float(1 + self.shots % 3), "ADSDesired": self.aiming,
                "AmmoAmount": "Empty" if not left else "Full" if w and left >= w.rounds else "Partial",
                "AmmoCurrent": float(left), "Reloading": bool(self.reload),
                **({"ReloadStage": float(stage[0])} if (stage := self.reload_stage()) and stage[0] else {}),       # 0 is what the script starts with
                # The way of a swing is the axe's and the pickaxe's (DR_Component_AttackType_Tool_Axe). The spear's attack,
                # DR_Component_AttackType_Melee, leaves it empty for a plain stab (READ). The guns keep what they had.
                "MeleeSwingDirection": _swing_way(self, "SprintAttack" if self.rushing else "" if w and not w.rounds and w.word not in SWINGS and _own_stab()
                                                  else "AttackHorizR" if self.shots % 2 else "AttackHorizL")}

    def live_state(self, netid: int, state: dict, text_number=None) -> dict | None:
        if netid == ANIMATION:
            out = super().live_state(netid, state, text_number)
            if out is None:
                return None
            from .producer import Text
            find, more = text_number or dictionary_number, {}
            for name, value in self.more_values().items():
                if isinstance(value, str):
                    number = find(value)
                    if number is None:
                        continue
                    value = Text(number)
                more[MORE[name]] = value
            branch = out["branch_value"] | (HAND_ITEM_ON if self.coming or self.thrown else 0)
            kept = out["var_values"]
            if self.fishing_word is not None and self.coming and self.coming.word == "FishingPole":
                more[body_anim.VAR["HandState"]] = Text(self.fishing_word[1])
            if self.more_values()["MeleeSwingDirection"] == "":      # ALTA_SPEAR_STAB: not the word a gun or an axe left there
                kept = {member: v for member, v in kept.items() if member != MORE["MeleeSwingDirection"]}
            return dict(out, var_values={**kept, **more}, branch_value=branch)
        if netid == HUD and state.get("var_members") == HUD_MEMBERS and _on("ALTA_WEAPON_CARD", "1"):
            from .inventory import AssetRef
            card = card_number(self.slots.get(self.slot, "")) if self.held else None
            return _with(state, {HUD_CARD: AssetRef(card) if card else None})
        if netid == MANAGER and self.items:
            return self._manager_state(state)
        if netid == HIT_MARK and state.get("var_members") == HIT_MARK_MEMBERS:
            return _with(state, {HIT_COUNT: float(self.hits), HEAD_COUNT: float(self.head_hits)})
        from . import worldmap
        return worldmap.body_state(netid, state)                      # ALTA_MAP_ZOOM: the size of the marks on the map

    def with_hand(self, instances: list, entity: int, branch: int | None = None) -> list:
        """The body's script instances [(number, script, state)] with the copy of script 450 that shows the weapon in the
        hand, or without one. Each draw has a number of its own, above all others."""
        from .inventory import AssetRef
        from .producer import NodeHandle, Text
        others = [i for i in instances if i[1] != MESH_SCRIPT]
        w, body = self.held, next((n for n, net, _ in others if net == BODY_SCRIPT), None)
        self.mesh_instance = 0
        if w is None or body is None:
            return others
        number = max(n for n, _, _ in others) + self.draws
        self.mesh_owner, self.mesh_instance = entity, number          # barrel.py: what hangs on this mesh finds it
        values = {1: Text(dictionary_number("attach_gun_socket")),
                  4: NodeHandle(entity, body, BODY_SCENE_STATE), 5: NodeHandle(entity, number, MESH_STATE),
                  7: AssetRef(asset_number(w.graph)), 9: AssetRef(asset_number(shown_mesh(w) or w.mesh))}
        if w.rounds:                                                  # a tool's script does not give this one
            values[0] = Text(dictionary_number("HideRightHandItem"))
        if w.target_socket:
            values[2] = Text(dictionary_number(w.target_socket))
        if w.base_mmo:
            values[6] = AssetRef(asset_number(w.base_mmo))
        if w.graph_mimic:
            values[8] = AssetRef(asset_number(w.graph_mimic))
        shape = recorded(MESH_SCRIPT)
        if branch is None:
            branch = int(switches.text("ALTA_WEAPON_BRANCH", "0") or "0", 16)
        out = others + [(number, MESH_SCRIPT, dict(shape, var_values=values,
                                                   branch_value=branch & ((1 << shape["branch_bits"]) - 1)))]
        return out

    # -- the weapons as items (ALTA_WEAPON_ITEM) --
    FIRST_ITEM = 40                                                   # entity 41 to 46, by slot; nothing else uses them
    # Variables of 225, Simulated: ActiveSlot, ActiveSlotDesired, ActiveWeaponEntity, and one per slot.
    MANAGER_MEMBERS, ACTIVE, DESIRED, ENTITY = 46, 6, 9, 11
    BY_SLOT = {1: 31, 2: 32, 3: 33, 4: 30, 5: 29, 6: 28}
    FIREARM, FIREARM_MEMBERS = 69, 80
    AMMO_LOADED = 1 << 19                                             # condition 11 of script 69: AmmoLoadedStack is set
    # ALTA_AMMO_HELD. READ DR_PlayerWeapon_Firearm states 61 to 64: bit 55 "the active weapon is this one", 56 "a kind is chosen",
    # 57 hands AmmoSelectedAmount (member 48) to the HUD as AmmoHeld. SEEN, run 20261224-195133: 6 over 14; member 2 is not needed.
    AMMO_HELD, HELD_BITS = 48, 55

    def _manager_state(self, state: dict) -> dict | None:
        """The weapon manager names the weapon's entity: the HUD reads the ammo number of ActiveWeapon there."""
        if state.get("var_members") not in (self.MANAGER_MEMBERS, self.MANAGER_MEMBERS - 1):
            return None
        from .inventory import EntityRef
        entity = {n: EntityRef(self.entity[n]) for n in self.slots}
        return _with(state, {self.ACTIVE: float(self.slot) or None, self.DESIRED: float(self.slot) or None,
                             self.ENTITY: entity.get(self.slot), **{self.BY_SLOT[n]: e for n, e in entity.items()}})

    def item_instances(self, entity: int, key: str, body: int) -> list:
        """The scripts of a weapon's entity: its root script with the loaded rounds, and the item component."""
        from .inventory import NETID_COMPONENT_ITEM, EntityRef, Optional_, item_stack
        from .spawns import interface_count
        w, slot = WEAPONS[key], next((n for n, e in self.entity.items() if e == entity and n in self.slots), None)
        from . import weapon_mods                                     # ALTA_WEAPON_MODS: the magazine with its mods
        w = weapon_mods.weapon(self, slot, w) if slot else w
        left = self.rounds[slot] if slot else self.put_away.get(entity, 0)
        in_hand = slot is not None and slot == self.slot
        root = asset_script(w.recipe)
        shape, item = recorded(root), recorded(NETID_COMPONENT_ITEM)
        if shape is None or item is None:
            raise ValueError(f"no recorded shape for script {root} or {NETID_COMPONENT_ITEM}")
        values, bits = {}, 0
        if root == self.FIREARM and shape["var_members"] == self.FIREARM_MEMBERS:
            most = float(w.rounds or w.word == "FishingPole")         # the bait on the hook. READ DCR_Tool_FishingPole_Base: AmmoMaxInitial 1, the bait
            values = {46: most, 47: most, 56: EntityRef(body), 61: float(self.shots),
                      65: in_hand, 77: bool(self.reload) and in_hand}
            if in_hand and w.word == "Bow" and getattr(self, "bow_draw", None):
                values.update(self.bow_draw.weapon_values())
            if in_hand and self.gun_arms is not None:                 # ALTA_GUN_ARMS: how far the aim is
                values.update(self.gun_arms.weapon_values())
            if in_hand:
                from . import aim_zoom                                # ALTA_AIM_ZOOM: the same two when nobody gave them
                values.update(aim_zoom.weapon_values(self, values))
                from . import recoil                                  # ALTA_RECOIL: what the kick and the shake are made of
                values.update(recoil.weapon_values(self, slot))
            if left:
                # Which ammo it is (the stack's Entity) stays empty: there is no ammo item yet. The HUD reads Count.
                # ALTA_AMMO_SHOWN: it names an item of the loaded kind that is in the backpack, see _ammo_item.
                kind = self.loaded.get(slot, "") if slot else self._kind_away.get(entity, "")
                values[0], bits = Optional_(item_stack(self._ammo_item(kind), left, picked_up=False)), self.AMMO_LOADED
            if in_hand and self._counts_ammo(key) and _on("ALTA_AMMO_HELD", "0"):
                values[self.AMMO_HELD] = float(self.held_back(slot))
                bits |= (int(switches.text("ALTA_AMMO_HELD_BITS") or "7", 16) & 7) << self.HELD_BITS
        count = interface_count(struct.pack("<4I", *w.guid))
        made = [{"id": 1, "script": root, "entry": 0, "interfaces": count,
                 "state": dict(shape, branch_value=bits, var_values=values)},
                {"id": 2, "script": NETID_COMPONENT_ITEM, "entry": 0, "interfaces": count,
                 "state": dict(item, branch_value=1 << 5, var_values={15: True})}]
        from . import gear_show                                       # ALTA_GEAR_SHOW
        made = weapon_mods.with_scripts(self, entity, gear_show.with_scripts(entity, item_of(key), made))      # ALTA_WEAPON_MODS_SHOW
        if in_hand and w.word == "FishingPole":
            from . import fishing_cast                                # ALTA_FISHING_CAST: the same list when off
            made = fishing_cast.with_script(self, entity, body, made)
        return made

    def _ammo_item(self, kind: str) -> int:
        """The item the loaded stack names: 0, nothing, unless ALTA_AMMO and ALTA_AMMO_SHOWN are on (NOT SEEN in the
        game). READ DR_Lib_Item state 25: the tooltip's "Loaded with" is the Name of the stack's Entity and its Count. A
        kind of item is one entity whatever stack it lies in (READ: LoadWeapon takes by the entity's id), so the stack
        of that kind in the backpack is named. When the last spare round has left the backpack there is none to name."""
        if not kind or not self.ammo or self.bag is None or not _on("ALTA_AMMO_SHOWN", "0"):
            return 0
        return next((int(entity) for _slot, (entity, key, _count) in sorted(self.bag.slots.items()) if key == kind), 0)

    def with_body(self, frame: int, back: int) -> None:
        """The body's script data goes out again in the message of `frame`: the weapons' goes with it (Bag.with_body)."""
        self._again, self._back = frame, back

    def entities(self, body: int, appear_frame: int = 1) -> list:
        """One entity per weapon, sent like the things in the backpack (inventory.Bag._entity)."""
        from . import producer, spawns
        out, appear = [], max(1, int(appear_frame))
        table = json.loads(spawns.GUID_FILE.read_text())["guids"] if self.items else []
        for slot, key in self.slots.items() if self.items else ():
            w = WEAPONS[key]
            guid = struct.pack("<4I", *w.guid)
            row, recipe = table.index(guid.hex()), producer.ds_asset_id(_full(w.recipe))
            e = producer.Entity(entity_id=self.entity[slot], archetype=w.asset.rsplit("/", 1)[1], sync_mode=2,
                                appear_frame=appear)
            e.bucket_mask = 1 << producer.REPLICATION_DESIRE_BUCKET
            e.bucket_payloads[producer.REPLICATION_DESIRE_BUCKET] = (
                lambda frame, recipe=recipe, guid=guid: producer.encode_replication_desire_bucket(
                    recipe, frame_offset=max(0, frame - appear), guid=guid))
            sent = producer.SentOnce()

            def ds_data(frame, entity=self.entity[slot], key=key, row=row, sent=sent):
                if not sent.due(frame) and frame != self._again:
                    return None
                sent.note(frame)
                return spawns.encode_ds_data(self.item_instances(entity, key, body), 2, 0 if frame == sent.first else self._back,
                                             row, len(table))
            e.ds_data, e.ds_lost = ds_data, sent.lost
            out.append(e)
        return out

    def __str__(self) -> str:
        w = self.coming
        if not w:
            return super().__str__()
        ammo = f", {self.rounds[self.wanted]} of {w.rounds} rounds" if w.rounds else ""
        return f"{super().__str__()}, {self.slots[self.wanted]} ({self._hand_state()[1]}{', aiming' if self.aiming else ''}{ammo})"


def _with(state: dict, values: dict) -> dict:
    """The state with these variables set; None takes one out again."""
    out = {**(state.get("var_values") or {}), **values}
    return dict(state, var_values={k: v for k, v in out.items() if v is not None})


def asset_script(recipe: str) -> int:
    """The number of a recipe's root script."""
    from . import sim
    return sim.name_to_netid(_full(recipe) + ":RootScript_Compiled")


def _on(name: str, default: str) -> bool:
    return switches.on(name, default)


def _name(key: str) -> str:
    """The English name of an item for a chat line; the key itself when the catalogue has none."""
    try:
        from . import item_catalog
        return str(item_catalog.rows().get(key, {}).get("name") or key)
    except Exception:  # noqa: BLE001 - no catalogue file
        return key


def wire(anim, bag=None, say=None) -> None:
    """Gives the weapons the backpack their rounds come out of (ALTA_AMMO) and a way to say a line in the chat. Called by
    equipper() and combat.from_env(); what is already set stays."""
    if isinstance(anim, WeaponAnimation):
        anim.bag = anim.bag if anim.bag is not None else bag
        anim.say = anim.say or say


RAISE_SECONDS = 0.2                         # READ: the spear's ADS.ZoomInDuration


def _swing_way(anim, before: str) -> str:
    """ALTA_SWING: the way of the swing the game has for it (swing.py); `before` while the switch is off."""
    from . import swing
    return swing.way(anim, before)


def _own_stab() -> bool:
    """ALTA_SPEAR_STAB=1: a stab is shown as Shoot1 / Shoot2 and without a way of swinging; a click at a sprint is the spear's
    attack out of a sprint (RUSH); the body that the server poses holds and thrusts the spear (SPEAR_CLIPS).
    Without it the spear sends what it sent in run 003449: the word "Attack", where no stab was seen."""
    return _on("ALTA_SPEAR_STAB", "0")


def slots_from(text: str) -> dict:
    """{slot: key} for a list like "pistol_single_action,rifle_lever_action,axe", in that order."""
    slots: dict = {}
    for key in (k.strip().lower() for k in text.split(",") if k.strip()):
        why = why_not(key)
        free = [] if why else [n for n in WEAPONS[key].slots if n not in slots]
        if not why and not free:
            why = "its slot is taken"
        if why:
            log.warning("[WEAPON] %r is left out: %s", key, why)
        else:
            slots[free[0]] = key
    return slots


# --- what ds/server.py calls; each does nothing without ALTA_WEAPON ---------------------------------------------------
def animation() -> BodyAnimation:
    """The body's animation, with the weapons that ALTA_WEAPON names. Without any the hands are bare until the player
    takes one from the backpack (equipper); ALTA_WEAPON=empty says the same. ALTA_WEAPON=0: no weapons at all."""
    from . import fishing
    if fishing.mode() == "hand":                                      # before the saved things come back: a pole that was in the hand
        fishing.install_poles()
    text = switches.text("ALTA_WEAPON").strip()
    if text.lower() == "empty":
        text = ""
    slots = slots_from(text) if text.lower() not in ("", "0", "off", "no", "false") else {}
    if not slots:
        if text.lower() in ("0", "off", "no", "false") or not _on("ALTA_WEAPON_ITEM", "1") or why_not(next(iter(WEAPONS))):
            return BodyAnimation()
        return WeaponAnimation({}, items=True)
    drawn = switches.text("ALTA_WEAPON_START", "hand").strip().lower() != "stowed"
    log.info("[WEAPON] %s; %s", ", ".join(f"key {n}: {k}" for n, k in sorted(slots.items())),
             "the first one is in the hand" if drawn else "bare hands at the start")
    return WeaponAnimation(slots, drawn=drawn, items=_on("ALTA_WEAPON_ITEM", "1"))


def weapon_of(item: str) -> str | None:
    """The key in WEAPONS of an item of the backpack, None when it is no weapon that is known here."""
    from . import inventory
    guid = inventory.ITEMS[item]["guid_bytes"]
    return next((k for k, w in WEAPONS.items() if struct.pack("<4I", *w.guid) == guid), None)


def equipper(anim, bag, body: int):
    """What a right click on a weapon in the backpack does (ItemMoves.on_equip): it goes into the hands, and what was in
    its weapon slot takes its place in the backpack. None when there are no weapons in this game."""
    wire(anim, bag)
    if not isinstance(anim, WeaponAnimation) or not anim.items or bag is None:
        return None
    from . import inventory
    from .item_moves import Refused
    item_of = {weapon_of(k): k for k in inventory.ITEMS if weapon_of(k)}
    from . import fight_more
    if not fight_more.keep_hands(bag, anim, lambda: [anim.entity[n] for n in anim.slots]):       # ALTA_FIGHT=hands
        bag.in_hands = lambda: [anim.entity[n] for n in anim.slots]

    def on_equip(item: str, entity: int, at: int) -> bool:
        key = weapon_of(item)
        why = f"{item} cannot be put on or taken in the hand yet" if key is None else why_not(key)
        if why:
            raise Refused(why)
        locked = at in bag.locked
        bag.live[entity] = lambda: anim.item_instances(entity, key, body)
        slot, old, old_entity = anim.equip(key, entity)
        bag.slots.pop(at)
        bag.locked.discard(at)
        if old:
            bag.slots[at] = (old_entity, item_of[old], 1.0)
        log.info("[WEAPON] key %d: %s from the backpack%s%s", slot, key, f", {old} went back into it" if old else "",
                 " (it was locked)" if locked else "")
        from . import events
        events.tell("equip", item=item, slot=slot)
        return True
    return on_equip


def take_off(anim, bag, slot: int, to: int | None = None, room=None) -> str:
    """ALTA_WEAPON_OFF=1: a weapon of the character window goes back into the backpack, into `to` or, where that is taken, the
    first free slot. room(bits) -> False when the messages to the game have no room for one stack more."""
    from . import inventory
    from .item_moves import ROW_BITS, Refused
    if not isinstance(anim, WeaponAnimation) or slot not in anim.slots:
        raise Refused("nothing is in that place")
    size = int(bag.kind["slot_count"])
    if to is None or not 0 <= to < size or to in bag.slots:
        to = next((n for n in range(size) if n not in bag.slots), None)
    if to is None:
        raise Refused("the backpack is full")
    item = next((k for k in inventory.ITEMS if weapon_of(k) == anim.slots[slot]), None)
    if item is None:
        raise Refused(f"{anim.slots[slot]} is no thing that lies in a backpack")
    if room is not None and not room(ROW_BITS):
        raise Refused("the messages to the game have no room for another stack")
    key, entity = anim.take_off(slot)
    bag.slots[to] = (entity, item, 1.0)
    log.info("[WEAPON] key %d: %s goes back into slot %d, the key is free", slot, key, to)
    return f"{item} is taken off into slot {to}"


def with_hand(anim, instances: list, entity: int, mode: int) -> list:
    return anim.with_hand(instances, entity) if isinstance(anim, WeaponAnimation) and mode == 2 else instances


def body_scripts(anim, extra: str) -> str:
    """The body's script list with the one for the hit mark, when shots can hit (ALTA_COMBAT), and with the one that says how
    big the marks on the map are (ALTA_MAP_ZOOM, worldmap.py; it is here because live_state above fills it in)."""
    extra = _with_hit_mark(anim, extra)
    if isinstance(anim, WeaponAnimation):
        from . import worldmap
        extra = worldmap.body_scripts(extra)
    return extra


def _with_hit_mark(anim, extra: str) -> str:
    from .combat import enabled
    if not enabled() or not isinstance(anim, WeaponAnimation) or not _on("ALTA_HIT_MARK", "1"):
        return extra
    shape = recorded(HIT_MARK)
    if shape is None or shape.get("var_members") != HIT_MARK_MEMBERS:
        return extra
    return f"{extra},{HIT_MARK}:{HIT_MARK_BRANCH:x}" if extra else extra


def with_body(anim, frame: int, back: int) -> None:
    if isinstance(anim, WeaponAnimation):
        anim.with_body(frame, back)


def entities(anim, body: int, appear_frame: int) -> list:
    """The weapons' own entities (ALTA_WEAPON_ITEM=1); none, with a warning, when they cannot be written."""
    if not isinstance(anim, WeaponAnimation) or not anim.items:
        return []
    from .producer import try_out
    try:
        try_out(anim.entities(body, appear_frame))
        return anim.entities(body, appear_frame)
    except Exception as ex:  # noqa: BLE001 - a missing data file, no recorded shape
        log.warning("[WEAPON] the weapons are not sent as items: %s: %s", type(ex).__name__, ex)
        anim.items = False
        return []
