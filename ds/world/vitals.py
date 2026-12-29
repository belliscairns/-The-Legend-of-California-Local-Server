"""Tables for the player's health, hunger and comfort scripts. Tables and helpers only: nothing here is called
by the server yet, and no run has been made with them.

Where the values live (READ from the game's own script assets with
emulator_out/ghidra/out/step6/g2vitals/script_vars.py, checked against data/script_state.json):
they are ordinary script variables of script instances on the player's body (entity 3). There is no health
column on the entity and no stat bucket.

  NetId 45   DR_HealthDeathReive_Common  HealthCurrent, CurrentState, IsAlive ...   played by the body script
  NetId 34   DR_Component_Health         HealthCurrent, HealthMaxFinal, thresholds  a component 45 creates
  NetId 625  DR_Hunger                   HungerCurrent (a chaser), HungerState ...   played by the body script
  NetId 1102 DR_Player_Comfort           Comfort, ComfortMult                       played by the body script
  NetId 279  DR_PlayerBody_HUD           its own HealthBase / HealthCurrent / HealthMax feed the health bar

There is no stamina for walking or sprinting: DR_Sprint (58) has no such variable. "Stamina" exists only in
the climbing script (DR_Climbing) and in fishing.

A variable's number in the Simulated variables type is its place in the script's variable list. The Viewed
and Remote types keep fewer variables, in the same order. In Simulated mode the server's shape table drops the
variables that are in no mode (see sim_wire_member).

Notes: emulator_out/ghidra/out/step6/g2vitals/NOTES.md
"""
from __future__ import annotations

from ds.unreal.bitio import BitWriter
from ds.world import producer, script_state

SYNC_REMOTE, SYNC_VIEWED, SYNC_SIMULATED = 0, 1, 2

BODY_ENTITY = 3

HEALTH_NETID = 45              # DR_HealthDeathReive_Common
COMPONENT_HEALTH_NETID = 34    # DR_Component_Health (never loaded in a recorded run: no type ids known)
COMPONENT_DAMAGEABLE_NETID = 26
HUNGER_NETID = 625             # DR_Hunger
COMFORT_NETID = 1102           # DR_Player_Comfort
HUD_NETID = 279                # DR_PlayerBody_HUD
SPRINT_NETID = 58              # DR_Sprint: no stamina in it
STAT_MANAGER_NETID = 7
BUFF_MANAGER_NETID = 61

_ROOT = ":RootScript_Compiled"
HEALTH_SCRIPT = "/Game/Alta/Gameplay/Core/BaseCharacter/DR_HealthDeathReive_Common.DR_HealthDeathReive_Common" + _ROOT
COMPONENT_HEALTH_SCRIPT = "/Game/Alta/Gameplay/Core/Components/Life/DR_Component_Health.DR_Component_Health" + _ROOT
HUNGER_SCRIPT = "/Game/Alta/Gameplay/Systems/Hunger/DR_Hunger.DR_Hunger" + _ROOT
COMFORT_SCRIPT = "/Game/Alta/Gameplay/Systems/Comfort/DR_Player_Comfort.DR_Player_Comfort" + _ROOT
HUD_SCRIPT = "/Game/Alta/Gameplay/Player/DR_PlayerBody_HUD.DR_PlayerBody_HUD" + _ROOT

# Variable lists: (name, kind, modes). kind: "number" 4 bytes, "bool" 1 byte, "chaser" (FDSChaser, 16 bytes),
# "other" anything else. modes: 1 Remote | 2 Viewed | 4 Simulated, as the asset says; 0 = in no mode.

# --- NetId 45, DR_HealthDeathReive_Common: 36 variables -------------------------------------------------
HEALTH_VARS = (
    ("_CriteriaCondition_Location", "other", 4), ("OnHealthChanged_Info", "other", 7),
    ("DeathTransform", "other", 4), ("RespawnTransform", "other", 0),
    ("OptDownedOrDeadChaser", "other", 4), ("DEBUG_OverrideKillerString", "other", 4),
    ("KillerString", "other", 4), ("PendingImpacts", "other", 7), ("RecentDamagers", "other", 7),
    ("RecentDamagersPlayers", "other", 4), ("RevealKillerChaser", "other", 0),
    ("DeathScreenWidget", "other", 4), ("_CustomWidgetProvider", "other", 4), ("_recentDmgIdx", "number", 4),
    ("BleedOutKiller", "other", 7), ("CurrentState", "number", 7), ("HealthCurrent", "number", 7),
    ("LastKiller", "other", 4), ("MostRecentBody", "other", 4), ("AwaitingRelease", "bool", 7),
    ("CurtainFalling", "bool", 7), ("DamageGateActive", "bool", 4), ("DeathIsLive", "bool", 4),
    ("DiedToPlayer", "bool", 4), ("DropDeathBag", "bool", 4), ("HasCreatedDeathbox", "bool", 4),
    ("HasRespawnTransform", "bool", 4), ("HiddenForRespawn", "bool", 4), ("IsAlive", "bool", 4),
    ("IsIncapacitated", "bool", 4), ("OnFocreKill_AllowBleedout", "bool", 7), ("PendingDeathbox", "bool", 4),
    ("ReviveInteractionStarted", "bool", 4), ("SkipBleedOut", "bool", 4), ("WaitingForResurrect", "bool", 7),
    ("WasForceKilled", "bool", 4),
)
HEALTH_BRANCH_BITS = 93
HEALTH_SIM_TYPE, HEALTH_SIM_MEMBERS = 174, 36          # recorded; no "variables read" mask was recorded for it
HEALTH_REMOTE_TYPE, HEALTH_VIEWED_TYPE, HEALTH_VIEWED_MEMBERS = 176, 178, 11
# The Viewed type has one member more than the asset's mode marks give. Its kinds fit one variable only:
# OptDownedOrDeadChaser (24 bytes) at place 1. So the Viewed order is:
HEALTH_VIEWED_ORDER = ("OnHealthChanged_Info", "OptDownedOrDeadChaser", "PendingImpacts", "RecentDamagers",
                       "BleedOutKiller", "CurrentState", "HealthCurrent", "AwaitingRelease", "CurtainFalling",
                       "OnFocreKill_AllowBleedout", "WaitingForResurrect")

# --- NetId 34, DR_Component_Health: 23 variables (no live shape: type ids and Viewed extras unknown) -------
COMPONENT_HEALTH_VARS = (
    ("DamagedInfo", "other", 7), ("DISPATCH_OnHealthChanged_Info", "other", 7),
    ("DamageOverTimeDealers", "other", 0), ("ModifyHealthTimers_Add", "other", 7),
    ("ModifyHealthTimers_While", "other", 7), ("ModifyOverTime_Timer", "other", 0), ("_mod", "number", 0),
    ("HealthCurrent", "number", 7), ("HealthCurrentPercent", "number", 4), ("HealthMax", "number", 4),
    ("HealthMaxFinal", "number", 7), ("HealthMaxFinalPrev", "number", 4), ("HealthRegenStatMulti", "number", 7),
    ("ModifyOverTime_CappedRate", "number", 0), ("ModifyOverTime_TargetRate", "number", 4),
    ("ModifyOverTime_Value", "number", 0), ("Threshold_Critical", "number", 4),
    ("Threshold_CriticalPercent", "number", 4), ("Threshold_Wounded", "number", 4),
    ("Threshold_WoundedPercent", "number", 4), ("WoundedThresholdMulti", "number", 4),
    ("_onForceKilled_AllowBleedOut", "other", 7), ("Initialized", "other", 4),
)

# --- NetId 625, DR_Hunger: 26 variables ------------------------------------------------------------------
HUNGER_VARS = (
    ("OnDamaged_Info", "other", 7), ("TooltipHungerEffects", "other", 4), ("HealthRegenMultis", "other", 4),
    ("HungerCurrent", "chaser", 7), ("MealBuffTimeRemaining", "chaser", 7), ("SuppressRegenTimer", "chaser", 4),
    ("CP_GroupBox", "other", 4), ("StatusBars", "other", 4), ("Amount", "number", 4),
    ("BuffFromMeal", "other", 7), ("CONST_HungerOnResurrectIfStarving", "number", 4),
    ("DamageDone_Amount", "number", 0), ("Debug_HungerCurrentNumber", "number", 4),
    ("HealthRegenDelayStatMulti", "number", 4), ("HealthRegenMulti", "number", 4),
    ("HealthRegenPerSecond", "number", 4), ("HungerLowMax", "number", 4), ("HungerMax", "number", 4),
    ("HungerMin", "number", 4), ("HungerState", "number", 7), ("HungerStatePrevious", "number", 4),
    ("FullDisplayMaxMinutes", "number", 4), ("AllowRegenAtLowHP", "bool", 4), ("AlwaysMaxRegen", "bool", 0),
    ("CheatHungerPaused", "bool", 4), ("SuppressRegen", "bool", 4),
)
HUNGER_BRANCH_BITS = 56
HUNGER_SIM_TYPE, HUNGER_SIM_MEMBERS, HUNGER_SIM_MASK = 104, 26, 0x37ff7ff   # mask: all but 11 and 23 (recorded)
HUNGER_REMOTE_TYPE, HUNGER_VIEWED_TYPE, HUNGER_VIEWED_MEMBERS = 106, 108, 6
# Viewed places 0..3 are sure. Places 4 and 5 are two numbers: HungerState and one more that the kinds do not
# single out (11 candidates), so HungerState is at 4 or 5: do not send it in Viewed mode.
HUNGER_VIEWED_ORDER = ("OnDamaged_Info", "HungerCurrent", "MealBuffTimeRemaining", "BuffFromMeal", None, None)
# Constants in the script (READ from its number pool; the names are the asset's own settings).
HUNGER_STARTING = 30.0                  # HungerStarting
HUNGER_RATE = 1.0 / 60.0                # HungerRate (0.016667)
COMFORT_MULT_FROM_HUNGRY = -0.25        # CONST_ComfortMultFromHungry
COMFORT_MULT_FROM_STARVING = -1.0       # CONST_ComfortMultFromStarving
HUNGER_OTHER_NUMBERS = (0.0, 1.0, 2.0, 3.0, 1000.0, 980.0, 5.0, 10.0, 15.0, 45.0, 120.0)   # not matched to names
# Limits READ from data/script_values.json, DR_Hunger start values (record 66ee43429153aeaa, Simulated mode):
HUNGER_MAX = 45.0                       # HungerMax (start value): the cap
HUNGER_LOW_MAX = 15.0                   # HungerLowMax: state 1 at or above it, state 2 below it
HUNGER_MIN = 0.0                        # HungerMin: INFERRED (no start value recorded); where starving begins
HEALTH_REGEN_PER_SECOND = 15.0          # HealthRegenPerSecond (start value)
HEALTH_REGEN_MULTI = 1.0                # HealthRegenMulti (start value)
HUNGER_ON_RESURRECT_IF_STARVING = 10.0  # CONST_HungerOnResurrectIfStarving (start value)
FULL_DISPLAY_MAX_MINUTES = 120.0        # FullDisplayMaxMinutes (start value)
HUNGER_REGEN_DELAY_SECONDS = 5.0        # READ from the number pool / state 63 Chaser(5 * ...); the mapping is INFERRED
# The chaser wire form is now READ (emulator_out/swarm4/game-side/lead/chaser/chaser.py, 22 December 2026). The
# server's plain writer (producer.write_variable_scope) still cannot write a chaser; only write_variable_scope
# below can. So Hunger.send_values leaves HungerCurrent out unless the caller asks and routes through it.
CHASER_WIRE_PROVEN = True

# --- NetId 1102, DR_Player_Comfort: 9 variables ----------------------------------------------------------
COMFORT_VARS = (
    ("BenefitLines", "other", 7), ("CP_GroupBox", "other", 4), ("Debug_PersonalGroup", "other", 4),
    ("Breakpoints", "other", 7), ("StatBonuses", "other", 4), ("Comfort", "number", 7),
    ("ComfortMult", "number", 7), ("Debug_ComfortOverride", "number", 4),
    ("Debug_ComfortBeingOverriden", "bool", 4),
)
COMFORT_BRANCH_BITS = 13
COMFORT_SIM_TYPE, COMFORT_SIM_MEMBERS = 42, 9
COMFORT_REMOTE_TYPE, COMFORT_VIEWED_TYPE, COMFORT_VIEWED_MEMBERS = 44, 46, 4
COMFORT_VIEWED_ORDER = ("BenefitLines", "Breakpoints", "Comfort", "ComfortMult")

# --- NetId 279, DR_PlayerBody_HUD: the variables its health bar state (50) reads; Simulated type only ------
HUD_SIM_TYPE, HUD_SIM_MEMBERS = 184, 42
HUD_HEALTH_SIM = {"HealthBase": 33, "HealthCurrent": 34, "HealthMax": 35,       # numbers
                  "isGravelyWounded": 39, "isWounded": 40}                        # true/false

DEFAULT_HEALTH = 100.0   # the server's own DEFAULT_MAX_HP; the game's real base value was not found


def sim_member(variables: tuple, name: str) -> int:
    """The variable's number in the Simulated variables type (= its place in the list)."""
    for i, (n, _kind, _modes) in enumerate(variables):
        if n == name:
            return i
    raise KeyError(name)


def sim_wire_member(variables: tuple, name: str) -> int | None:
    """The member number to use on the wire in Simulated mode when the script has a "variables read" mask:
    script_state.state_for then counts only the variables that are in the Simulated type (modes has 4), so
    the number is the variable's rank among those. None: the variable is in no mode."""
    i = sim_member(variables, name)
    if not variables[i][2] & 4:
        return None
    return sum(1 for _n, _k, m in variables[:i] if m & 4)


def viewed_member(order: tuple, name: str) -> int | None:
    """The member number in the Viewed (and Remote) variables type, or None when it is not known."""
    return order.index(name) if name in order else None


def health_var_values(var_members: int, health: float = DEFAULT_HEALTH) -> dict:
    """{member: value} for NetId 45, picked by the member count of the variables type in use.
    11 (Viewed / Remote): HealthCurrent. 36 (Simulated, every variable): HealthCurrent and IsAlive.
    34 (Simulated, if the two variables that are in no mode are dropped): the same two, two places lower.
    CurrentState is left at 0: the number that means "alive" was not read."""
    if var_members == HEALTH_VIEWED_MEMBERS:
        return {viewed_member(HEALTH_VIEWED_ORDER, "HealthCurrent"): float(health)}
    if var_members == HEALTH_SIM_MEMBERS:
        return {sim_member(HEALTH_VARS, "HealthCurrent"): float(health), sim_member(HEALTH_VARS, "IsAlive"): True}
    if var_members == sum(1 for _n, _k, m in HEALTH_VARS if m & 4):
        return {sim_wire_member(HEALTH_VARS, "HealthCurrent"): float(health),
                sim_wire_member(HEALTH_VARS, "IsAlive"): True}
    return {}


def comfort_var_values(var_members: int, comfort: float = 0.0, mult: float = 1.0) -> dict:
    """{member: value} for NetId 1102: Comfort and ComfortMult, by member count (4 Viewed, 9 Simulated)."""
    if var_members == COMFORT_VIEWED_MEMBERS:
        return {2: float(comfort), 3: float(mult)}
    if var_members == COMFORT_SIM_MEMBERS:
        return {sim_member(COMFORT_VARS, "Comfort"): float(comfort),
                sim_member(COMFORT_VARS, "ComfortMult"): float(mult)}
    return {}


def hud_health_var_values(var_members: int, health: float = DEFAULT_HEALTH,
                          health_max: float = DEFAULT_HEALTH) -> dict:
    """{member: value} for NetId 279 in Simulated mode (42 members): the three numbers its health bar reads.
    Nothing for any other count: the Viewed type does not hold them."""
    if var_members != HUD_SIM_MEMBERS:
        return {}
    h = HUD_HEALTH_SIM
    return {h["HealthBase"]: float(health_max), h["HealthCurrent"]: float(health), h["HealthMax"]: float(health_max)}


def body_var_values(netid: int, var_members: int, health: float = DEFAULT_HEALTH) -> dict:
    """{member: value} for one of the body's extra scripts, plain numbers and true/false only; {} for a script
    that has none here. Used by ds/server.py for every script in ALTA_BODY_EXTRA_SCRIPTS."""
    if netid == HEALTH_NETID:
        return health_var_values(var_members, health)
    if netid == COMFORT_NETID:
        return comfort_var_values(var_members)
    if netid == HUD_NETID:
        return hud_health_var_values(var_members, health)
    return {}


def hunger_chaser(frame: int = 0, value: float = HUNGER_STARTING, rate: float = HUNGER_RATE,
                  target: float = 0.0) -> tuple:
    """A chaser value (StartTime.Frames, StartValue, Rate, TargetValue) for HungerCurrent. The start value and
    the rate are the script's own constants; the target 0 and the direction of the rate are guesses."""
    return (int(frame), float(value), float(rate), float(target))


def hunger_var_values(var_members: int, frame: int = 0, value: float = HUNGER_STARTING) -> dict:
    """{member: chaser tuple} for NetId 625: HungerCurrent, by member count (6 Viewed, 24 Simulated with the
    mask, 26 Simulated without). Needs write_variable_scope below: producer's own writes numbers and
    true/false only."""
    ch = hunger_chaser(frame, value)
    if var_members == HUNGER_VIEWED_MEMBERS:
        return {viewed_member(HUNGER_VIEWED_ORDER, "HungerCurrent"): ch}
    if var_members == bin(HUNGER_SIM_MASK).count("1"):
        return {sim_wire_member(HUNGER_VARS, "HungerCurrent"): ch}
    if var_members == HUNGER_SIM_MEMBERS:
        return {sim_member(HUNGER_VARS, "HungerCurrent"): ch}
    return {}


def write_variable_scope(p: BitWriter, type_id: int, members: int, store: int = 0,
                         values: dict | None = None) -> None:
    """producer.write_variable_scope, plus chaser members: a value that is a 4-tuple
    (frames, start value, rate, target value) is written as an FDSChaser with all four members changed.

    The chaser form is WORKED OUT, NOT READ AND NOT RUN: it copies how the movement entry writes a struct
    member (no tag for the struct itself; per sub-member a "changed" code, 'Prim', the value) and how it
    writes a struct inside a struct (ControllerId: one more "changed" code for the inner member).
      StartTime (FDSTime, one int member Frames): changed, changed, 'Prim', int delta against 0
      StartValue, Rate, TargetValue: changed, 'Prim', `0` + 32 raw float bits each
    Without chaser values the bits are the same as producer's."""
    values = values or {}
    if type_id < 0 or not any(isinstance(v, tuple) for v in values.values()):
        producer.write_variable_scope(p, type_id, members, store, values)
        return
    head = BitWriter()                                   # the part before the members: reuse producer's
    producer.write_variable_scope(head, type_id, members, store, {})
    tail = BitWriter()
    producer._write_run(tail, members)                   # what producer wrote after the header for "no values"
    producer.append_bits(p, _first_bits(head, head.num_bits - tail.num_bits))
    prev = -1
    for index in sorted(values):
        if not 0 <= index < members:
            raise producer.BucketPayloadUnknown(f"variable member {index} is outside the type's {members} members")
        producer._write_run(p, index - prev - 1)
        value = values[index]
        if isinstance(value, tuple):
            frames, start, rate, target = value
            producer._write_run(p, 0)                    # StartTime changed
            producer._write_run(p, 0)                    #   Frames changed
            p.write_bits(producer.TAG_PRIM, 32)
            producer._write_int_delta(p, int(frames))
            for v in (start, rate, target):
                producer._write_run(p, 0)
                p.write_bits(producer.TAG_PRIM, 32)
                producer._write_float(p, float(v))
        else:
            p.write_bits(producer.TAG_PRIM, 32)
            if isinstance(value, bool):
                p.write_bit(1 if value else 0)
            else:
                producer._write_float(p, float(value))
        prev = index
    producer._write_run(p, members - prev - 1)


def _first_bits(w: BitWriter, count: int) -> BitWriter:
    """A copy of the first `count` bits of `w`."""
    out = BitWriter()
    data = w.to_bytes()
    for i in range(count):
        out.write_bit(data[i >> 3] >> (i & 7) & 1)
    return out


def instance_state(script_path: str, mode: int, var_values: dict | None = None,
                   branch_value: int = 0) -> dict | None:
    """The `state` encode_ds_payload takes for one of these scripts in this sync mode (shape from
    data/script_state.json), with the given variable values. None when the script was never recorded
    (DR_Component_Health)."""
    state = script_state.state_for(producer.ds_asset_id(script_path), mode)
    if state is None:
        return None
    state["branch_value"] = branch_value
    if var_values:
        state["var_values"] = dict(var_values)
    return state


def body_vitals_instances(mode: int, first_instance_id: int, health: float = DEFAULT_HEALTH,
                          comfort: float = 0.0) -> list[tuple]:
    """[(instance id, NetId, state)] for health (45), hunger (625) and comfort (1102) on the body, with only
    plain numbers and true/false set (so producer's own writer can send them). Hunger gets no values.
    All branch bits 0: which branch each script should be at was not worked out."""
    out = []
    for k, (netid, path, values) in enumerate((
            (HEALTH_NETID, HEALTH_SCRIPT, lambda n: health_var_values(n, health)),
            (HUNGER_NETID, HUNGER_SCRIPT, lambda n: {}),
            (COMFORT_NETID, COMFORT_SCRIPT, lambda n: comfort_var_values(n, comfort)))):
        state = script_state.state_for(producer.ds_asset_id(path), mode)
        if state is None:
            continue
        vals = values(state["var_members"])
        if vals:
            state["var_values"] = vals
        out.append((first_instance_id + k, netid, state))
    return out


def extra_scripts_text(base: str = "12:c,225") -> str:
    """The ALTA_BODY_EXTRA_SCRIPTS text with the three vitals scripts added (all branch bits 0)."""
    return f"{base},{HEALTH_NETID},{HUNGER_NETID},{COMFORT_NETID}"


# --- Food: how much hunger each eaten item gives ----------------------------------------------------------
# READ from data/item_catalog.json (rows with a "hunger" field, build 0.1.25612). Keyed by the catalog's own
# item id. The HungerMax above is 45, so Hearty Stock / Jerky (45) fill an empty stomach in one meal.
FOOD_HUNGER = {
    "cooked_food_hearty_broth": 45.0, "cooked_food_jerky": 45.0,
    "cooked_food_basic_meat_plus_plus": 30.0, "cooked_food_bone_broth": 30.0,
    "cooked_food_cooked_fish": 30.0, "cooked_food_cooked_vegetable": 30.0,
    "cooked_meal_regen_when_low_health": 30.0, "cooked_food_charred_meat": 20.0,
    "test_fancy_feast": 20.0, "currants": 10.0, "fruit_base": 10.0, "grapes": 10.0,
    "orange": 10.0, "prickly_pear": 10.0, "yucca": 10.0, "strawberry": 4.0,
    "beans": 3.0, "cactus_pad": 3.0, "corn": 3.0, "edible_base": 3.0, "mushroom": 3.0,
    "onion": 3.0, "pepper": 3.0, "potato": 3.0, "seaweed": 3.0, "vegetable_base": 3.0,
    "cooked_food_base": 1.0,
}
# The friendly names the catalog gives, lowercased, so a caller can look up by either (READ, same rows).
FOOD_DISPLAY_NAMES = {
    "hearty stock": "cooked_food_hearty_broth", "jerky": "cooked_food_jerky",
    "meat and mushroom mash": "cooked_food_basic_meat_plus_plus", "bone broth": "cooked_food_bone_broth",
    "fish on a stick": "cooked_food_cooked_fish", "seared vegetable mash": "cooked_food_cooked_vegetable",
    "harvest stew": "cooked_meal_regen_when_low_health", "charred meat": "cooked_food_charred_meat",
    "fancy feast": "test_fancy_feast", "currants": "currants", "grapes": "grapes", "orange": "orange",
    "prickly pear tuna": "prickly_pear", "yucca": "yucca", "strawberry": "strawberry", "beans": "beans",
    "nopal": "cactus_pad", "corn": "corn", "mushroom": "mushroom", "onion": "onion",
    "cliff pepper": "pepper", "potato": "potato", "seaweed": "seaweed",
}


def food_value(item_name: str) -> float | None:
    """How much hunger eating `item_name` gives, or None when the item is not a food. Takes the catalog's item
    id (e.g. "cooked_food_jerky") or its friendly name (e.g. "Jerky"), case ignored. For claude-code-7."""
    if not item_name:
        return None
    key = str(item_name).strip()
    if key in FOOD_HUNGER:
        return FOOD_HUNGER[key]
    low = key.lower()
    if low in FOOD_HUNGER:
        return FOOD_HUNGER[low]
    if low in FOOD_DISPLAY_NAMES:
        return FOOD_HUNGER[FOOD_DISPLAY_NAMES[low]]
    return None


class Hunger:
    """The player's hunger as the game's DR_Hunger (NetId 625) keeps it: a value that falls by itself, and the
    four states it moves through. Server-side only; nothing here is sent until the lead wires ALTA_HUNGER.

    Limits READ from data/script_values.json (DR_Hunger start values, record 66ee43429153aeaa): HungerMax 45,
    HungerLowMax 15, HealthRegenPerSecond 15, HealthRegenMulti 1. HungerMin 0 is INFERRED (no start value).
    HUNGER_RATE (1/60 a second) and HUNGER_STARTING (30) are the module's own constants, read earlier from the
    script's number pool. The states are READ from the script's branch (DR_Hunger states 1 to 18):
        0 well fed  a meal buff is active            1 normal    HungerCurrent >= HungerLowMax
        2 hungry    0 < HungerCurrent < HungerLowMax 3 starving  HungerCurrent <= HungerMin
    """

    def __init__(self, maximum: float = HUNGER_MAX, current: float | None = None,
                 low_max: float = HUNGER_LOW_MAX, minimum: float = HUNGER_MIN, rate: float = HUNGER_RATE) -> None:
        self.maximum = float(maximum)
        self.low_max = float(low_max)
        self.minimum = float(minimum)
        self.rate = float(rate)                 # units a second it falls (a positive number)
        self.current = self.maximum if current is None else float(current)
        self.starting = self.current            # what a new join begins with
        self.buff_from_meal = False             # a meal buff is on: makes state 0 (well fed) while fed
        self.regen_per_second = HEALTH_REGEN_PER_SECOND
        self.regen_multi = HEALTH_REGEN_MULTI
        self.version = 0                        # goes up with every change; the server sends when it moved

    @property
    def state(self) -> int:
        """0 well fed, 1 normal, 2 hungry, 3 starving (READ from DR_Hunger states 1 to 18)."""
        if self.current <= self.minimum:
            return 3
        if self.current < self.low_max:
            return 2
        return 0 if self.buff_from_meal else 1

    @property
    def starving(self) -> bool:
        return self.state == 3

    def new_join(self) -> None:
        """The next player: back to the value a join begins with, meal buff off."""
        self.current, self.buff_from_meal = self.starting, False
        self.version += 1

    def step(self, seconds: float) -> None:
        """Let hunger fall for this many seconds of the server's own clock. Stops at HungerMin (starving)."""
        if seconds <= 0:
            return
        from . import game_numbers
        after = self.current - self.rate * seconds
        if not game_numbers.on("hunger_rate"):           # rounded, 1/30 s takes 0.0006 instead of 0.00056
            after = round(after, 4)
        after = max(self.minimum, after)
        if after != self.current:
            self.current = after
            self.version += 1

    def eat(self, amount: float) -> float:
        """Eat a food worth `amount` hunger. Raises the value, capped at HungerMax, and turns the meal buff on.
        Returns how much hunger was actually added."""
        amount = float(amount or 0.0)
        before = self.current
        if amount > 0:
            self.current = min(self.maximum, self.current + amount)
            self.buff_from_meal = True
            if self.current != before:
                self.version += 1
        return round(self.current - before, 3)

    def eat_item(self, item_name: str) -> float:
        """Eat a named catalog item; 0 when it is not a food (food_value is None)."""
        value = food_value(item_name)
        return self.eat(value) if value is not None else 0.0

    def health_regen_per_second(self) -> float:
        """What DR_Hunger feeds the health ModifyOverTime procedure (states 24 to 33, 49). READ: while fed the
        script adds HealthRegenPerSecond * HealthRegenMulti a second; when hungry or starving it stops. The
        fed/stop split is READ from HungerState; the starving DRAIN number is INFERRED (the script turns the
        rate negative, the amount was not read), so 0 is returned there rather than a guessed drain."""
        return self.regen_per_second * self.regen_multi if self.state in (0, 1) else 0.0

    def chaser(self, frame: int = 0) -> tuple:
        """The HungerCurrent chaser (StartTime.Frames, StartValue, Rate, TargetValue): starts at the present
        value and falls at the rate towards HungerMin. The 4-tuple write_variable_scope writes. For a stopping
        'towards' chaser pass the current sim frame (1 or more); see hunger_chaser and chaser.py."""
        return hunger_chaser(frame, self.current, self.rate, self.minimum)

    def send_values(self, netid: int, var_members: int, mode: int, frame: int = 0,
                    include_chaser: bool = False) -> dict:
        """{member: value} to merge into a script instance's var_values for this sync mode, the form health.py
        hands to the body update. Only value kinds with a recorded layout are emitted.

        NetId 625: in Simulated mode HungerState (a plain number) carries the level. HungerCurrent is a Chaser;
        although its wire form is now READ, the server's plain variable writer cannot write it, so it is LEFT
        OUT unless include_chaser is set (and the caller encodes through write_variable_scope). In Viewed/Remote
        mode HungerState's place is not pinned down (do not send), so only the optional chaser can go.
        NetId 279 (HUD): {} on purpose - no numeric food member was read; the food bar is driven through the
        hunger script's own StatusBars widget path (DR_Hunger states 21 to 23), not HUD numbers."""
        if netid != HUNGER_NETID:
            return {}
        out: dict = {}
        if mode == SYNC_SIMULATED:
            masked = var_members == bin(HUNGER_SIM_MASK).count("1")
            number = sim_wire_member if masked else sim_member
            if masked or var_members == HUNGER_SIM_MEMBERS:
                out[number(HUNGER_VARS, "HungerState")] = float(self.state)
                if include_chaser and CHASER_WIRE_PROVEN:
                    out[number(HUNGER_VARS, "HungerCurrent")] = self.chaser(frame)
        elif mode in (SYNC_VIEWED, SYNC_REMOTE):
            if include_chaser and CHASER_WIRE_PROVEN:
                place = viewed_member(HUNGER_VIEWED_ORDER, "HungerCurrent")
                if place is not None:
                    out[place] = self.chaser(frame)
        return out

    def live_state(self, state: dict, frame: int = 0, include_chaser: bool = False) -> dict | None:
        """A NetId 625 instance state (from instance_state / script_state) with the present hunger in it, the
        way health.live_state does for health. None when nothing can be sent for this shape/mode."""
        mode = SYNC_SIMULATED if state.get("var_members") in (
            HUNGER_SIM_MEMBERS, bin(HUNGER_SIM_MASK).count("1")) else SYNC_VIEWED
        values = self.send_values(HUNGER_NETID, state.get("var_members", 0), mode, frame, include_chaser)
        if not values:
            return None
        return dict(state, var_values={**(state.get("var_values") or {}), **values})
