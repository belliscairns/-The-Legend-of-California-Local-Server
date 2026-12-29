"""Weapon mods: the 48 items "weapon_mod_*" do something (ALTA_WEAPON_MODS=1). NOT SEEN in the game.

Off (the default): nothing here runs, every function below hands back what it was given, and the bytes are the same.

THE GAME'S RULES, each READ in emulator_out/swarm4/game-side/reader/out:
  * Which guns take mods: the 8 whose recipe names an EquipSlotDCR (all_DCR.txt, ITF_IItemMods of each DCR_Weapon_*): FITS
    below. The Great Bison pistol sets it to "" and takes none; breech loader, wooden bow, powder guns, spears have none.
  * How many slots (DR_Component_ItemModManager.txt, script 688, states 1 and 12):
        TotalNumMods = Clamp(InitialNumMods + NumModsToAddArray.Sum() + Clamp(Quality.Value + 1, 0, 3), 0, 3)
    InitialNumMods is 0 in every recipe and nothing adds to the array, so: common 1, uncommon 2, rare and better 3
    (all_STUI.txt: EQuality Common has no Value, Uncommon 1, Rare 2, Epic 3, Legendary 4).
    The server keeps no quality of an item, so every gun counts as ALTA_WEAPON_MODS_QUALITY (OURS, default common: 1 slot).
  * What fits (688 state 3): the mod's ValidEquipTypes holds the slot's EquipType (data/equipment.json "types"), and none of
    its ModTags is on a mod already in the gun (all_DCR.txt, ModTags of each DCR_WeaponMod_*: TAGS below). The sawed-off kit
    has two tags, Barrel and Stock. The game's words for a clash: "Mod Type Already Used".
  * What a mod does: its stats (data/equipment.json "stats") are added into the gun's stats, and
    DR_Component_WeaponStats.txt (script 296, state 5) turns each sum into a factor: Max(1 + sum, floor), floor 0 for
    damage, headshot and spread, 0.1 for the others; MaxAmmo is the flat sum. Where each factor goes:
        fire rate     recovery = 1/rate * 1/RateOfFireMulti                 DR_PlayerWeapon_Firearm.txt line 795
        magazine      AmmoMax = AmmoMaxInitial + MaxAmmo                    the same, state 52
        reload        each part's rate = 1/duration * ReloadSpeedMulti      DR_Lib_PlayerWeapons.txt lines 409-445
        draw, stow    time * DrawAndStowSpeedMulti                          DR_PlayerWeapon_Firearm.txt lines 730-751
        damage        raw = Damage * DamageMulti                            DR_Component_BasicProjectile.txt lines 408-416
        range         falloff start and end * RangeMulti                    the same
        bullet speed  speed * ProjSpeedMulti                                the same, line 294
        spread        (spread / 360) * SpreadMulti; ring degrees * it       line 364; DR_Component_AttackType_Shotgun.txt [17]
        wear          loss * (1 + DurabilityLossMulti)                      DR_Component_Durability.txt line 314
        head          final *= 2 * HeadshotMulti                            DR_Component_Damageable.txt lines 33-120
    and the mods with a script of their own (SCRIPTS below, each READ in its DR_WeaponMod*.txt):
        speed loaders     a reload loop fills the whole magazine; the carbine's loop then lasts 1.6 s
        shell ejector     the reload's first part lasts 0.6 s
        slugs             one projectile, 0 degrees, with the damage of all pellets
        scope             while aiming: headshot +0.3
        spring lever      while NOT aiming: fire rate +0.5, the gun fires on while the button is held
        quick hammer      while NOT aiming: fire rate +2, fires on while the button is held
        power stock       aimed for 2 s without a shot: damage +1 for the next shot
        bow custom grip   while aiming: reload speed +0.6
        bow draw speed    (a stat) charge rate = 1/ChargeDuration * ChargeSpeedMulti, and the least draw that
                          shoots is MinChargeAmount / ChargeSpeedMulti (DR_PlayerWeapon_Firearm.txt lines 929, 1149)
        linked hammers    (a stat) a second volley for each pull; each volley takes a round and wears the gun
                          (DR_Component_AttackType_Shotgun.txt, loop Loop1, actions 26 and 32)
        shotgun grip      (a stat) the spread factor is always 0.5, also from the hip and in the air (the same, [12]-[19])
        sawed-off, dual wield   (stats) the gun goes into the pistol slot / into a long-gun slot (Firearm states 34-41)
  * Where it is done: at the Weapon Modification Table ("Modify" tab). /mod add asks for one near when the trade part is on
    (crafting.Crafting.stations). In the game a mod is locked for good once "Modify" is confirmed
    (DR_Component_WeaponModBench.txt Proxy0 [19]-[22]); /mod remove is kept for tests, OURS.

NOT COUNTED here, because the server has nothing they could change: recoil, aiming time, zoom and walking speed while
aiming (the game's own camera), the bayonet's stab, reload while sprinting, the quick-draw grip, the stealth string
(nobody's "unaware" is kept), the heavy limbs' push, random mods on looted guns. NOT_COUNTED names them.

WHAT THE REST OF THE SERVER CALLS (they are hook lines; this file edits nothing else):
    weapon(anim, slot, base)            weapons.py: the Weapon with rate, rounds, reload, draw, stow changed
    slots_for(anim, entity, key, base)  weapons.py equip(): the weapon slots after sawed-off / dual wield
    per_loop(anim, slot, w)             weapons.py _advance(): rounds a reload loop puts in
    automatic(anim)                     weapons.py _attack(): the trigger need not be let go
    shot(combat, key, base, aiming, in_air)   combat.py _fire(): the Shot with damage, range, speed, spread changed
    head(combat, shot)                  combat.py trace(): factor on the head shot's 2, for the player's own shot only
    wear(key)                           gameplay.py: how much one pull wears the gun
    with_scripts(anim, entity, instances)     weapons.py item_instances(): see below
    joined(server)                      ds/server.py, once per join
    answer(server, rest)                the chat command /mod

SAVED with the progress (progress_save.ProgressKeeper.add) by PLACE, not by entity number: a join gives every item a new
number. ["hand", weapon slot, key, mods] and ["bag", backpack slot, key, mods].

THE VISIBLE PART (ALTA_WEAPON_MODS_SHOW=1, off; NEVER SENT, every bit below is INFERRED from the scripts' text):
the tooltip's block "Weapon Modification" is made by DR_Lib_Item (states 36-40) from
    item.IEquipmentSlotOwner.EquipmentSlots.Where(s => s.IEquipmentSlot.WhileOccupied.ItemStack.Entity.IItemMod)
so the game needs, for a gun with a mod:
    on the gun     script 312 (DR_Component_EquipmentSlotOwner): bits 0 and 2, Simulated variable 0 = [slot entities]
                   script 688 (DR_Component_ItemModManager): variable 0 = the same list, 5 and 6 = the slot count
    one thing per slot   recipe DR_IEquipmentSlotDefault with the Guid of DCR_EquipmentSlot_ItemMod_<gun>, Simulated:
                   script 106: bits 5, 11, 14, 20 and 22 (filled) or 10 and 12 (empty); variable 0 = the item stack,
                   6 = the mod, 3 = [equip type], 7 = the gun, 8 = the player's body
                   script 24 as on the backpack: bits 5 and 18, one slot, ledger {0: the mod}
    on the mod     script 1240 (DR_Component_ItemMod): bits 0 and 1, variable 1 = [its tags]
ALTA_WEAPON_MODS_SHOW=tooltip (25 December 2026, NOT SEEN): only what that block reads, in the form that was SEEN since for the
places of the character window (paper_doll.py: 106 with bits 5, 14, 20 and 22 or 10 and 12, its container 24, script 312 with bits 0
and 2). So without 688, without bit 11 of 106 (a client-only part) and without three values of 24 that were never sent in a slot.
New are only: 312 on a gun and not on the body, slots owned by a gun, 1240 on a mod. A slot is named 0.6 s after it came (as there),
and mods that were in a gun at the join are shown too; "1" shows only what is put in during this game.
The mod's own thing stays in the game while it is in a gun. What is not known is written in holes-weapon-mods.md.
A GUN THAT IS CARRIED NO MORE (28 December 2026). FOUND, RUN by the checks of swarm 17 with the owner's start files: a gun with shown mods
was laid on the ground, and each of its slot things raised KeyError: None in every world message that carried the backpack, because a
slot's scripts were made from the gun's row in the backpack (key_of). READ: the same holds for every way out of the backpack (sold, into a
storage box, lost at a death, /clearinventory, broken, salvaged); a chest was covered by loot_drag.py alone. So here, for every way at once:
  * a slot remembers the kind of its gun from the moment it is made (gun_key), and its scripts never ask the backpack for it;
  * the slot things and mod things of a gun that the player carries no more LEAVE THE GAME with it, and their room is free again (left):
    looked for every WATCH seconds, and by loot_drag.py right after its own moves. OURS, and the rule this file had already: only what
    the player carries is sent with the mods' scripts. NOT SEEN in the real game;
  * when the very same thing is carried again while it still has its mods (out of a box whose window stayed open), its things are made
    anew as at a join (show_again; "tooltip" only, as there). A gun that comes back as ANOTHER thing has them only when its module asks
    (loot_drag.py does), else from the next join on, as before.
Both are forms this file sent already: a thing that leaves, and the things of a join.
NUMBERS: each new slot thing and mod thing takes one of give.py's 1000 numbers of a join. One that no message ever carried is given back
(_out, and where a thing could not be made). One that a message carried is NOT used again: give.GIVEN_IDS says each is used once in a
game, an update can be dated 32 frames back (give.BEFORE_LEDGER), and the only place that uses numbers again, loot_panel.py, does so
after all its other 999. NOT SEEN: whether the game takes a new thing under a number at once."""
from __future__ import annotations

import dataclasses
import json
import logging
import os
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.mods")

SWITCH, SHOW, QUALITY_SWITCH = "ALTA_WEAPON_MODS", "ALTA_WEAPON_MODS_SHOW", "ALTA_WEAPON_MODS_QUALITY"
PART = "weapon_mods"                                     # its name in the progress file
EQUIPMENT_FILE = Path(__file__).resolve().parents[2] / "data" / "equipment.json"
MOST_SLOTS = 3                                           # READ: Clamp(.., 0, 3)
QUALITY = {"common": 0, "uncommon": 1, "rare": 2, "epic": 3, "legendary": 4}     # READ: all_STUI.txt, EQuality_*.Value
BENCH = "weapon_mod_bench"
STEADY_SECONDS = 2.0                                     # READ: DR_WeaponMod_RifleBolt_PowerStock
WATCH = 0.1                                              # OURS: how often the aiming is looked at, seconds

# weapon -> (the equip type of its mod slots, the slot's key in inventory.ITEMS). READ: all_DCR.txt, EquipSlotDCR.
FITS = {
    "pistol_double_action": ("ItemMod_DAPistol", "slot_item_mod_da_pistol"),
    "pistol_single_action": ("ItemMod_SAPistol", "slot_item_mod_sa_pistol"),
    "rifle_lever_action": ("ItemMod_Rifle", "slot_item_mod_rifle"),
    "rifle_bolt_action": ("ItemMod_RifleBolt", "slot_item_mod_rifle_bolt"),
    "rifle_repeater": ("ItemMod_RepeaterCarbine", "slot_item_mod_repeater_carbine"),
    "shotgun_double_barrel": ("ItemMod_Shotgun", "slot_item_mod_shotgun"),
    "shotgun_pump": ("ItemMod_ShotgunPump", "slot_item_mod_shotgun_pump"),
    "recurve_bow": ("ItemMod_RecurveBow", "slot_item_mod_recurve_bow"),
}
_PRE = "weapon_mod_"
# mod (without "weapon_mod_") -> its ModTags. READ: all_DCR.txt, each DCR_WeaponMod_*.
TAGS = {
    "da_pistol_counterweight": ("Barrel",), "da_pistol_dual_wield": ("Stock",), "da_pistol_large_caliber": ("Receiver",),
    "da_pistol_large_cylinder": ("Receiver",), "da_pistol_light_stock": ("Grip",), "da_pistol_long_barrel": ("Barrel",),
    "da_pistol_speed_loader": ("Ammo",),
    "recurve_bow_custom_grip": ("Grip",), "recurve_bow_focused_sight": ("Sight",), "recurve_bow_heavy_limbs": ("Limbs",),
    "recurve_bow_light_limbs": ("Limbs",), "recurve_bow_speed_string": ("String",), "recurve_bow_stealth_string": ("String",),
    "repeater_carbine_ammo_increase": ("Stock",), "repeater_carbine_bayonet": ("Barrel",),
    "repeater_carbine_light_stock": ("Stock",), "repeater_carbine_long_barrel": ("Barrel",),
    "repeater_carbine_overpressure_rounds": ("Ammo",), "repeater_carbine_speed_loader": ("Ammo",),
    "rifle_ammo_increase": ("Ammo",), "rifle_fast_receiver": ("Receiver",), "rifle_light_stock": ("Stock",),
    "rifle_long_barrel": ("Barrel",), "rifle_reload_speed": ("Ammo",), "rifle_scope": ("Sight",),
    "rifle_spring_lever": ("Receiver",),
    "rifle_bolt_greased_bolt": ("Receiver",), "rifle_bolt_large_ammo_tube": ("Ammo",), "rifle_bolt_light_scope": ("Sight",),
    "rifle_bolt_light_stock": ("Stock",), "rifle_bolt_power_stock": ("Stock",),
    "sa_pistol_custom_grip": ("Stock",), "sa_pistol_large_cylinder": ("Receiver",), "sa_pistol_long_barrel": ("Barrel",),
    "sa_pistol_polished_cylinder": ("Ammo",), "sa_pistol_quick_draw_grip": ("Stock",), "sa_pistol_quick_hammer": ("Receiver",),
    "shotgun_db_choke": ("Barrel",), "shotgun_db_custom_grip": ("Forearm",), "shotgun_db_light_stock": ("Stock",),
    "shotgun_db_linked_hammers": ("Receiver",), "shotgun_db_sawed_off": ("Barrel", "Stock"),
    "shotgun_db_shell_ejector": ("Ammo",),
    "shotgun_pump_choke": ("Barrel",), "shotgun_pump_large_ammo_tube": ("Ammo",), "shotgun_pump_light_stock": ("Stock",),
    "shotgun_pump_slugs": ("Barrel",), "shotgun_pump_snap_port": ("Receiver",),
}
# What a mod's own script does. "hip" / "aim" / "steady": stats that count only then.
RATE, AMMO, DAMAGE, RELOAD, SPREAD = ("Weapon_RateOfFireMulti", "Weapon_IncreaseMaxAmmoFlat", "Weapon_DamageMulti",
                                      "Weapon_ReloadSpeedMulti", "Weapon_SpreadMulti")
SPEED, RANGE, DRAW, LOSS, HEAD = ("Weapon_ProjectileSpeedIncreaseMulti", "Weapon_RangeIncreaseMulti",
                                  "Weapon_DrawAndStowTimeMulti", "Weapon_DurabilityLossMulti", "Weapon_HeadshotMulti")
CHARGE = "Weapon_ChargeSpeedMulti"
AIM_TIME = "Weapon_ADSTimeMulti"                         # counted only with ALTA_GAME_NUMBERS=aim_time
FIXED_SPREAD, EXTRA_SHOTS = "Weapon_Shotguns_NoIncreasedSpread", "Weapon_Shotguns_NumExtraShotsFired"
TO_PRIMARY, TO_SECONDARY = "Weapon_EquipmentSlotOverride_Primary", "Weapon_EquipmentSlotOverride_Secondary"
SCRIPTS = {
    "da_pistol_speed_loader": {"whole": True},
    "repeater_carbine_speed_loader": {"whole": True, "loop": 1.6},
    "shotgun_db_shell_ejector": {"intro": 0.6},
    "shotgun_pump_slugs": {"slug": True},
    "rifle_scope": {"aim": {HEAD: 0.3}},
    "rifle_spring_lever": {"hip": {RATE: 0.5}, "auto": True},
    "sa_pistol_quick_hammer": {"hip": {RATE: 2.0}, "auto": True},
    "rifle_bolt_power_stock": {"steady": {DAMAGE: 1.0}},
    "recurve_bow_custom_grip": {"aim": {RELOAD: 0.6}},
}
# Stats and scripts the server has nothing for (see the text above).
NOT_COUNTED = {"Weapon_RecoilMulti": "recoil", "Weapon_ADSTimeMulti": "aiming time", "Weapon_ADSZoomMulti": "zoom",
               "Weapon_ADSMovementSpeedMulti": "walking while aiming",
               "MeleeDamageMulti": "the stab", "Weapon_ReloadSprint": "reload while sprinting"}
NOT_COUNTED_SCRIPT = {"sa_pistol_quick_draw_grip": "the quick draw", "recurve_bow_stealth_string": "the stealth bonus",
                      "recurve_bow_heavy_limbs": "the push", "repeater_carbine_bayonet": "the blade"}
_WORDS = {RATE: "fire rate", DAMAGE: "damage", RELOAD: "reload speed", SPREAD: "spread", SPEED: "bullet speed",
          RANGE: "range", DRAW: "draw time", LOSS: "wear", HEAD: "headshot", CHARGE: "draw speed"}
SERVER_WIDE = {"air": 2.0, "aim": 0.5, "hip": 1.0}       # combat.Combat._fire's `wide` for a shotgun
FIXED_WIDE = 0.5                                         # READ: HasFixedSpread ? .5

_mods: dict = {}
_active = None                                           # the WeaponMods of this join; None: off


class Refused(ValueError):
    """The sentence the player reads."""


def _on(name: str, default: str = "0") -> bool:
    return switches.on(name, default)


def enabled() -> bool:
    return _on(SWITCH)


def mods() -> dict:
    """{mod key: {"fits": equip type, "tags": (..), "stats": {..}, "script": {..}}} for the 48 mods."""
    if not _mods:
        items = json.loads(EQUIPMENT_FILE.read_text(encoding="utf-8"))["items"]
        for short, tags in TAGS.items():
            row = items.get(_PRE + short)
            if row is None or not row.get("types"):
                log.warning("[MODS] %s is not in %s: left out", _PRE + short, EQUIPMENT_FILE.name)
                continue
            _mods[_PRE + short] = {"fits": row["types"][0], "tags": tuple(tags), "stats": dict(row.get("stats") or {}),
                                   "script": SCRIPTS.get(short, {})}
    return _mods


def quality() -> int:
    word = switches.text(QUALITY_SWITCH, "common").strip().lower()
    return QUALITY.get(word, 0)


def slots_of(key: str, quality_value: int | None = None, initial: int = 0) -> int:
    """How many mods this weapon takes. READ: script 688, states 1, 10 and 12."""
    if key not in FITS:
        return 0
    value = quality() if quality_value is None else quality_value
    return max(0, min(MOST_SLOTS, initial + max(0, min(MOST_SLOTS, value + 1))))


def _own(entity) -> int | None:
    """The quality of this very gun (ALTA_ITEM_QUALITY), at least what ALTA_WEAPON_MODS_QUALITY says; None: only that."""
    from . import gear
    q = gear.quality_of(entity)
    return None if q is None else max(q, quality())


def why_not(key: str, have, mod: str, quality_value: int | None = None) -> str:
    """Why `mod` cannot go into the weapon `key` that has the mods `have`; "" when it can."""
    table = mods()
    if key not in FITS:
        return f"{key} takes no mods"
    if mod not in table:
        return f"{mod} is no weapon mod"
    if table[mod]["fits"] != FITS[key][0]:
        other = next((k for k, (kind, _) in FITS.items() if kind == table[mod]["fits"]), "another weapon")
        return f"{_name(mod)} is made for the {other.replace('_', ' ')}"
    room = slots_of(key, quality_value)
    if len(have) >= room:
        return f"all {room} mod slot(s) of this weapon are taken"
    used = {tag for m in have for tag in table[m]["tags"]}
    clash = sorted(used & set(table[mod]["tags"]))
    if clash:
        return f"Mod Type Already Used ({', '.join(clash)})"
    return ""


def stats_of(have, aiming: bool = False, steady: bool = False) -> dict:
    """The sum of the mods' stats, with what their scripts add in this moment."""
    table, total = mods(), {}
    for m in have:
        row = table[m]
        parts = [row["stats"], row["script"].get("aim" if aiming else "hip", {})]
        if aiming and steady:
            parts.append(row["script"].get("steady", {}))
        for part in parts:
            for name, value in part.items():
                total[name] = total.get(name, 0.0) + value
    return total


def factor(stats: dict, name: str, floor: float = 0.1) -> float:
    """READ: DR_Component_WeaponStats state 5: Max(1 + the sum, floor)."""
    return max(1.0 + stats.get(name, 0.0), floor)


def _script(have, word: str):
    table = mods()
    return next((table[m]["script"][word] for m in have if word in table[m]["script"]), None)


def changed_weapon(base, have, aiming: bool = False):
    """weapons.Weapon with the mods worked in. `base` itself when nothing changes."""
    if not have or not base.rounds:
        return base
    s = stats_of(have, aiming)
    intro, one, outro, again = base.reload
    intro, one = _script(have, "intro") or intro, _script(have, "loop") or one
    fast, draw = factor(s, RELOAD), factor(s, DRAW)
    slots = (3,) if s.get(TO_SECONDARY) else (1, 2) if s.get(TO_PRIMARY) else base.slots
    new = dataclasses.replace(
        base, rate=base.rate * factor(s, RATE), rounds=max(1, base.rounds + int(s.get(AMMO, 0.0))),
        reload=(intro / fast, one / fast, outro / fast, again / fast), draw=base.draw * draw, stow=base.stow * draw,
        slots=slots)
    pull = factor(s, CHARGE)
    if getattr(base, "charge", 0.0) and pull != 1.0:     # a bow (weapons.py, ALTA_BOW_PULL)
        new = dataclasses.replace(new, charge=base.charge / pull, min_charge=base.min_charge / pull)
    return base if new == base else new


def changed_shot(base, have, aiming: bool = False, in_air: bool = False, steady: bool = False):
    """combat.Shot with the mods worked in: (the shot, how many volleys leave the barrels)."""
    if not have:
        return base, 1
    s = stats_of(have, aiming, steady)
    spread, far = max(1.0 + s.get(SPREAD, 0.0), 0.0), factor(s, RANGE)
    damage, rings, volleys = base.damage * max(1.0 + s.get(DAMAGE, 0.0), 0.0), base.rings, 1
    if rings:
        if _script(have, "slug"):
            damage, rings = damage * sum(count for count, _ in rings), ((1, 0.0),)
        wide = 1.0
        if s.get(FIXED_SPREAD) == 1:                     # the server's own factor is taken out again
            wide = FIXED_WIDE / SERVER_WIDE["air" if in_air else "aim" if aiming else "hip"]
            from . import combat, game_numbers
            if in_air and aiming and game_numbers.on("air_aim"):
                wide = FIXED_WIDE / combat.AIR_AIM_WIDE
        rings = tuple((count, degrees * spread * wide) for count, degrees in rings)
        volleys = 1 + max(0, int(s.get(EXTRA_SHOTS, 0.0)))
        rings = rings * volleys
    new = dataclasses.replace(base, damage=damage, speed=base.speed * factor(s, SPEED), near=base.near * far,
                              far=base.far * far, spread=base.spread * spread, rings=rings)
    return (base if new == base else new), volleys


def _name(mod: str) -> str:
    return mod[len(_PRE):].replace("_", " ") if mod.startswith(_PRE) else mod.replace("_", " ")


def _aim_time_counts() -> bool:
    from . import game_numbers
    return game_numbers.on("aim_time")


def lost_of(mod: str) -> list:
    """In words, what this mod does in the game and not here."""
    from . import fight_more                             # ALTA_FIGHT: two of them do count with it
    counts, short = fight_more.honoured(), mod[len(_PRE):]
    return ([NOT_COUNTED[n] for n in mods()[mod]["stats"]
             if n in NOT_COUNTED and n not in counts and not (n == AIM_TIME and _aim_time_counts())]
            + ([NOT_COUNTED_SCRIPT[short]] if short in NOT_COUNTED_SCRIPT and short not in counts else []))


def effect_text(mod: str) -> str:
    """One mod in words: its tags, what is counted, and what is not."""
    row = mods()[mod]
    parts, lost = [], lost_of(mod)
    short = mod[len(_PRE):]
    for name, value in row["stats"].items():
        if name == AMMO:
            parts.append(f"{value:+g} rounds")
        elif name in _WORDS:
            parts.append(f"{_WORDS[name]} {value * 100:+g}%")
        elif name == AIM_TIME and _aim_time_counts():
            parts.append(f"{NOT_COUNTED[name]} {value * 100:+g}%")
        elif name == FIXED_SPREAD:
            parts.append("spread never widens")
        elif name == EXTRA_SHOTS:
            parts.append("both barrels at once")
        elif name == TO_SECONDARY:
            parts.append("goes in the pistol slot")
        elif name == TO_PRIMARY:
            parts.append("goes in a long-gun slot")
    script = row["script"]
    if script.get("whole"):
        parts.append("one reload fills it")
    if script.get("intro"):
        parts.append("quicker start of the reload")
    if script.get("slug"):
        parts.append("one slug instead of pellets")
    for when, label in (("aim", "aiming"), ("hip", "from the hip"), ("steady", "aimed 2 s")):
        for name, value in script.get(when, {}).items():
            parts.append(f"{_WORDS[name]} {value * 100:+g}% {label}")
    if script.get("auto"):
        parts.append("fires on while held")
    text = f"{_name(mod)} [{'+'.join(row['tags'])}]"
    if parts:
        text += " " + ", ".join(parts)
    if lost:
        text += f" (not counted here: {', '.join(lost)})"
    return text


# --- the visible part: numbers READ in reader/out, see the module's text ---
MANAGER, OWNER, MOD, SLOT, CONTAINER = 688, 312, 1240, 106, 24
SHAPES = {MANAGER: (11, 7), OWNER: (5, 2), MOD: (4, 2), SLOT: (30, 10)}       # script: (branch bits, Simulated members)
M_SLOTS, M_FROM_QUALITY, M_TOTAL = 0, 5, 6
MANAGER_BITS = 1 << 0 | 1 << 2 | 1 << 4 | 1 << 5 | 1 << 6
MANAGER_WITH_SLOTS = 1 << 7 | 1 << 8                     # state 10 "has a slot recipe and TotalNumMods > 0", state 11
OWNER_BITS, O_SLOTS = 1 << 0 | 1 << 2, 0
MOD_BITS, MOD_TAGS = 1 << 0 | 1 << 1, 1
S_STACK, S_TYPES, S_ITEM, S_OWNER, S_PLAYER = 0, 3, 6, 7, 8
SLOT_ALWAYS = 1 << 5 | 1 << 11 | 1 << 14 | 1 << 20
SLOT_EMPTY, SLOT_FILLED = 1 << 10 | 1 << 12, 1 << 22
_TYPE = "/Game/Alta/Gameplay/Core/Items/Equip/Slots/STUI_EquipType_{0}.STUI_EquipType_{0}"
_TAG = "/Game/Alta/Gameplay/Systems/Crafting/ItemMods/STUI_ModTag_{0}.STUI_ModTag_{0}"


def _shape(netid: int) -> dict:
    from . import script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    shape = script_state.state_for(sim.ADIC_RECORDS[netid], 2) if 0 <= netid < len(sim.ADIC_RECORDS) else None
    if shape is None:
        raise ValueError(f"no recorded shape for script {netid}")
    return shape


def show_fits() -> str:
    """Why the visible part cannot be sent; "" when every script has the shape this file was written for."""
    try:
        for netid, (bits, members) in SHAPES.items():
            shape = _shape(netid)
            if (shape.get("branch_bits"), shape.get("var_members")) != (bits, members):
                return f"script {netid} is recorded with another shape than this file was written for"
        _shape(CONTAINER)
    except Exception as ex:  # noqa: BLE001 - no table, no file: then nothing is shown
        return f"{type(ex).__name__}: {ex}"
    return ""


def _asset(pattern: str, word: str):
    from . import sim
    from .inventory import AssetRef
    number = sim.name_to_netid(pattern.format(word))
    return None if number is None else AssetRef(number)


def show_mode() -> str:
    """"" (nothing is shown), "full" (ALTA_WEAPON_MODS_SHOW=1) or "tooltip"."""
    return "tooltip" if switches.text(SHOW).strip().lower() == "tooltip" else "full" if _on(SHOW) else ""


class WeaponMods:
    """One for each join: which mods sit in which gun, and what that does."""

    def __init__(self, server) -> None:
        self.server, self.world = server, getattr(server, "world", None)
        self.mode, self.ready = "full", set()            # ALTA_WEAPON_MODS_SHOW; slots the game has had long enough to be named
        self.on: dict[int, list] = {}                    # the gun's entity -> its mods, in slot order
        self.head_factor = 1.0                           # of the last shot, for combat.trace
        self._shot = None                                # that shot itself: only it gets the head factor
        self.volleys = 1                                 # of the last shot, for the wear
        self._aim_since: float | None = None
        self._cache: dict = {}
        self._kept: list = []                            # read from the file, not yet put on a gun
        self._game = getattr(self.world, "things", None)
        self.showing = False
        self.slot_entity: dict[int, list] = {}           # the gun -> the entities of its mod slots
        self.mod_entity: dict[tuple, int] = {}           # (the gun, index) -> the mod's own entity
        self.gun_key: dict[int, str] = {}                # the gun -> its item key, from when its first slot was made: afterwards it may be
        #                                                  in no backpack that could be asked (see the top)
        self._took: dict[int, int] = {}                  # a slot thing or mod thing MADE HERE -> the bits it took of the room (0: not counted)
        self._away: dict[int, str] = {}                  # a gun whose things left while it still had mods -> its key, until it is back or gone

    # -- where things are --
    @property
    def anim(self):
        anim = getattr(self.server, "body_anim", None)
        return anim if hasattr(anim, "slots") and hasattr(anim, "entity") else None

    @property
    def bag(self):
        return getattr(self.world, "bag", None)

    def clock(self) -> float:
        return float(getattr(self.world, "clock", 0.0) or 0.0)

    def in_hand(self) -> tuple:
        """(weapon slot, key, entity) of the gun in the hands or on its way there; (0, None, None) without one."""
        anim = self.anim
        slot = (anim.wanted or anim.slot) if anim is not None else 0
        if not slot or slot not in anim.slots:
            return 0, None, None
        return slot, anim.slots[slot], anim.entity.get(slot)

    def places(self) -> dict:
        """{the gun's entity: ("hand" or "bag", slot, key)} of every gun the player has."""
        out, anim, bag = {}, self.anim, self.bag
        for slot, key in (anim.slots.items() if anim is not None else ()):
            if key in FITS and anim.entity.get(slot) is not None:
                out[anim.entity[slot]] = ("hand", int(slot), key)
        for slot, row in (bag.slots.items() if bag is not None else ()):
            if row[1] in FITS:
                out.setdefault(row[0], ("bag", int(slot), row[1]))
        return out

    def key_of(self, entity: int) -> str | None:
        """The item key of a thing the player carries: a gun, or anything in or on its way into the backpack."""
        place = self.places().get(entity)
        if place:
            return place[2]
        bag = self.bag
        rows = list(bag.slots.values()) if bag is not None else []
        rows += list(getattr(getattr(self.server, "giver", None), "waiting", ()))
        found = next((row[1] for row in rows if row[0] == entity), None)
        if found is None and entity in self.mod_entity.values():
            (gun, index) = next(k for k, e in self.mod_entity.items() if e == entity)
            mods_there = self.on.get(gun, [])
            found = mods_there[index] if index < len(mods_there) else None
        return found

    # -- what the mods do (the hooks) --
    def weapon(self, anim, slot, base):
        have = self.on.get(anim.entity.get(slot)) if slot else None
        if not have:
            return base
        aiming = bool(getattr(anim, "aiming", False))
        if not aiming and getattr(base, "loads_itself", False) and getattr(anim, "reload", ""):
            # READ all_DCR.txt, both bows: ReloadParams AllowReloadWhileADS=true. The game's isADS stays on while the next
            # arrow is taken; weapons.py's `aiming` goes off for the reload, so the aim button itself is asked.
            from . import weapons
            aiming = weapons.AIM in getattr(anim, "_buttons", ())
        key = (base, tuple(have), aiming)
        if key not in self._cache:
            if len(self._cache) > 256:
                self._cache.clear()
            self._cache[key] = changed_weapon(base, have, key[2])
        return self._cache[key]

    def shot(self, key: str, base, aiming: bool, in_air: bool):
        self.head_factor, self.volleys, self._shot = 1.0, 1, None
        slot, held, entity = self.in_hand()
        have = self.on.get(entity) if held == key else None
        if not have or base is None:
            return base
        now = self.clock()
        steady = bool(aiming) and self._aim_since is not None and now - self._aim_since >= STEADY_SECONDS
        new, self.volleys = changed_shot(base, have, bool(aiming), bool(in_air), steady)
        self.head_factor = max(1.0 + stats_of(have, bool(aiming), steady).get(HEAD, 0.0), 0.0)
        if self.head_factor != 1.0:
            # combat.trace is also asked by bandits (bandits.py), thrown things (throwing.py) and the tracer: the factor
            # goes to this one Shot only, so it is made a thing of its own.
            new = dataclasses.replace(base) if new is base else new
            self._shot = new
        if aiming:
            self._aim_since = now                        # READ: the bonus ends with the shot
        if self.volleys > 1:                             # READ: each volley takes a round (action 32)
            rounds = self.anim.rounds
            rounds[slot] = max(0, rounds.get(slot, 0) - (self.volleys - 1))
            if not rounds[slot]:                         # weapons.py forgets the kind of round with the last one
                getattr(self.anim, "loaded", {}).pop(slot, None)
        return new

    def head_for(self, shot) -> float:
        return self.head_factor if shot is not None and shot is self._shot else 1.0

    def wear(self, key: str) -> float:
        _slot, held, entity = self.in_hand()
        have = self.on.get(entity) if held == key else None
        if not have:
            return 1.0
        s = stats_of(have)                               # asked before the shot is worked out: so from the stats
        return max(0.01, 1.0 + s.get(LOSS, 0.0)) * (1 + max(0, int(s.get(EXTRA_SHOTS, 0.0))))

    def per_loop(self, anim, slot, w) -> int:
        have = self.on.get(anim.entity.get(slot))
        return max(1, int(w.rounds)) if have and _script(have, "whole") else 1

    def automatic(self, anim) -> bool:
        slot = getattr(anim, "slot", 0)
        have = self.on.get(anim.entity.get(slot)) if slot else None
        return bool(have and _script(have, "auto") and not anim.aiming and not anim.reload and anim.rounds.get(slot, 0) > 0)

    def slots_for(self, anim, entity, key, base):
        have = self.on.get(entity)
        if not have:
            return base
        s = stats_of(have)
        return (3,) if s.get(TO_SECONDARY) else (1, 2) if s.get(TO_PRIMARY) else base

    def _watch(self) -> None:
        """Since when the player aims (the power stock asks)."""
        if _active is not self or getattr(self.world, "things", None) is not self._game:
            return
        aiming = bool(getattr(self.anim, "aiming", False))
        if not aiming:
            self._aim_since = None
        elif self._aim_since is None:
            self._aim_since = self.clock()
        self.world.at(self.clock() + WATCH, self._watch)
        if self.slot_entity or self.mod_entity or self._away:        # the visible part: a gun that went, or came back (see the top)
            self.left()
            self._back()

    # -- putting in and taking out --
    def _bench_near(self) -> bool:
        """True when a Weapon Modification Table stands near, or when this server cannot put one up at all."""
        crafting = getattr(getattr(self.server, "trade", None), "crafting", None)
        if crafting is None:
            return True
        try:
            return BENCH in crafting.stations()
        except Exception as ex:  # noqa: BLE001 - then the rule cannot be asked
            log.warning("[MODS] the table could not be looked for: %s: %s", type(ex).__name__, ex)
            return True

    def _refit(self, entity: int) -> None:
        """After a change: never more rounds in the gun than its magazine holds now."""
        anim, place = self.anim, self.places().get(entity)
        self._cache.clear()
        if anim is None or place is None or place[0] != "hand":
            return
        from . import weapons
        base = weapons.WEAPONS.get(place[2])
        if base is not None and base.rounds:
            most = changed_weapon(base, self.on.get(entity, [])).rounds
            anim.rounds[place[1]] = min(anim.rounds.get(place[1], 0), most)

    def _changed(self) -> None:
        changed = getattr(getattr(self.server, "panels", None), "_changed", None)
        if callable(changed):
            changed()
        save = getattr(self._keeper(), "save", None)
        if callable(save):
            try:
                save()
            except Exception as ex:  # noqa: BLE001 - the mod is in the gun; it is saved with the next save
                log.warning("[MODS] not saved now: %s: %s", type(ex).__name__, ex)

    def find_in_bag(self, text: str, key: str | None = None) -> tuple:
        """(backpack slot, mod key) of the mod the player means; the ones that fit `key` come first."""
        bag, table = self.bag, mods()
        words = [w for w in text.lower().replace("_", " ").split() if w not in ("weapon", "mod")]
        have = [(slot, row[1]) for slot, row in sorted(bag.slots.items()) if row[1] in table] if bag is not None else []
        if not have:
            raise Refused("there is no weapon mod in your backpack; they are made at a Weapon Modification Table")
        whole = _PRE + "_".join(text.lower().split())
        hits = [(s, m) for s, m in have if m == whole or m == text.lower()] or [
            (s, m) for s, m in have if words and all(w in _name(m).split() or w in m for w in words)]
        if key in FITS:
            hits.sort(key=lambda row: table[row[1]]["fits"] != FITS[key][0])
        if not hits:
            raise Refused("no such mod in your backpack. You have: " + ", ".join(dict.fromkeys(_name(m) for _, m in have)))
        return hits[0]

    def add(self, text: str) -> str:
        slot, key, entity = self.in_hand()
        if key is None:
            raise Refused("take the gun in your hand first")
        if key not in FITS:
            raise Refused(f"{key.replace('_', ' ')} takes no mods")
        at, mod = self.find_in_bag(text, key)
        why = why_not(key, self.on.get(entity, []), mod, _own(entity))
        if why:
            raise Refused(why)
        if not self._bench_near():
            raise Refused("that is done at a Weapon Modification Table: stand near one (/place weapon_mod_bench)")
        bag = self.bag
        from . import lawless_marks                      # ALTA_LAWLESS_ITEMS: the game's own filter of a mod slot
        why = lawless_marks.no_use(bag.slots[at][0], "a weapon")
        if why:
            raise Refused(why)
        mod_entity, _key, count = bag.slots[at]
        if count > 1:                                    # READ: MaxStackCount 1, so this is not the game's case
            bag.slots[at], mod_entity = (mod_entity, _key, count - 1), None
        else:
            bag.slots.pop(at)
            bag.locked.discard(at)
        self.on.setdefault(entity, []).append(mod)
        self._refit(entity)
        self._show(entity, key, len(self.on[entity]) - 1, mod_entity)
        from . import events
        events.tell("weapon_mod", weapon=key, mod=mod, added=True)
        from . import fight_more                         # ALTA_FIGHT=mods
        fight_more.mod_went_in(mod, lost_of(mod))
        log.info("[MODS] %s is in %s (entity %d), slot %d of %d", mod, key, entity, len(self.on[entity]), slots_of(key, _own(entity)))
        self._changed()
        return f"In your {key.replace('_', ' ')}: {effect_text(mod)}."

    def remove(self, text: str) -> str:
        _slot, key, entity = self.in_hand()
        have = self.on.get(entity) if key else None
        if not have:
            raise Refused("the gun in your hand has no mod")
        try:
            index = int(text) - 1
        except ValueError:
            index = next((n for n, m in enumerate(have) if text and text.lower().replace(" ", "_") in m), -1)
        if not 0 <= index < len(have):
            raise Refused(f"say which: 1 to {len(have)}")
        mod = have[index]
        giver = getattr(self.server, "giver", None)
        if giver is None:
            raise Refused("there is no backpack to put it in")
        try:
            giver.give(mod, 1)                           # no room, no numbers left: then nothing is taken out
        except Refused:
            raise
        except Exception as ex:  # noqa: BLE001 - the player reads why
            raise Refused(f"not taken out: {ex}") from None
        have.pop(index)
        if not have:
            self.on.pop(entity, None)
        self._refit(entity)
        self._unshow(entity, index)
        from . import events
        events.tell("weapon_mod", weapon=key, mod=mod, added=False)
        log.info("[MODS] %s is out of %s (entity %d)", mod, key, entity)
        self._changed()
        return f"Taken out: {_name(mod)}. It is in your backpack."

    def listing(self) -> str:
        slot, key, entity = self.in_hand()
        table, bag = mods(), self.bag
        lines = []
        if key in FITS:
            have, room = self.on.get(entity, []), slots_of(key, _own(entity))
            lines.append(f"{key.replace('_', ' ')}: {len(have)} of {room} mod slot(s) used.")
            lines += [f"{n}: {effect_text(m)}" for n, m in enumerate(have, 1)]
            mine = list(dict.fromkeys(row[1] for _, row in sorted(bag.slots.items()) if row[1] in table)) if bag else []
            fit = [m for m in mine if not why_not(key, have, m, _own(entity))]
            if fit:
                lines.append("In your backpack that fit: " + ", ".join(_name(m) for m in fit) + ". /mod add <name>")
        else:
            lines.append("No gun that takes mods is in your hand." if key is None else f"{key.replace('_', ' ')} takes no mods.")
            places = self.places()
            lines += [f"{places[e][2].replace('_', ' ')}: " + ", ".join(_name(m) for m in have)
                      for e, have in sorted(self.on.items()) if e in places and have]
        return "\n".join(line[:295] for line in lines[:6])

    def answer(self, rest: str) -> str:
        word, _, more = rest.strip().partition(" ")
        word = word.lower()
        if word in ("", "list"):
            return self.listing()
        if word == "add" and more.strip():
            return self.add(more.strip())
        if word in ("remove", "take") and more.strip():
            return self.remove(more.strip())
        raise Refused("/mod [list | add <mod> | remove <n>]")

    # -- kept over a restart --
    def _keeper(self):
        for name in ("progression", "gameplay"):
            keeper = getattr(getattr(self.server, name, None), "keeper", None)
            if keeper is not None and hasattr(keeper, "add"):
                return keeper
        try:                                             # neither is on: with a saved game the character's register is
            from . import progress_save                  # made for it (world start split, step 5e), else nothing is saved
            return progress_save.character_register(self.server)
        except Exception:  # noqa: BLE001 - then they are not saved, as before
            return None

    def dump(self) -> dict:
        places = self.places()
        rows = [[*places[e][:3], list(have)] for e, have in sorted(self.on.items()) if have and e in places]
        return {"version": 1, "at": rows + [row for row in self._kept if row not in rows]}

    def load(self, value) -> None:
        rows = value.get("at") if isinstance(value, dict) else None
        self._kept = [list(row) for row in rows or () if isinstance(row, (list, tuple)) and len(row) == 4]
        self.settle()

    def settle(self) -> None:
        """What the file names goes onto the guns that are where it says. A row whose gun is not there (yet) is kept."""
        by_place = {place: entity for entity, place in self.places().items()}
        left, table = [], mods()
        for where, slot, key, have in self._kept:
            entity = by_place.get((where, slot, key))
            if entity is None:
                left.append([where, slot, key, have])
                continue
            good = []
            for m in have if isinstance(have, list) else ():
                if m in table and not why_not(key, good, m, MOST_SLOTS):       # the file's slot count is trusted
                    good.append(m)
            if good and entity not in self.on:
                self.on[entity] = good
                self._refit(entity)
                log.info("[MODS] restored on %s (%s %s): %s", key, where, slot, ", ".join(good))
        self._kept = left

    # -- the visible part (ALTA_WEAPON_MODS_SHOW) --
    def here(self) -> bool:
        return self.showing and _active is self and getattr(self.world, "things", None) is self._game

    def _body(self) -> int:
        return int(getattr(getattr(self.server, "giver", None), "body_id", 0) or
                   getattr(self.server, "body_entity_id", 0) or 3)

    def slot_instances(self, gun: int, index: int, key: str | None = None) -> list:
        """The scripts of one mod slot of a gun: the slot (106) and its one-place container (24). `key`: the gun's kind, as the slot
        was made for it. Without it: as remembered, then as the backpack says. FOUND 28 December: asked of the backpack alone it was
        None for a gun that had just left it, and this raised in every world message (see the top)."""
        from . import inventory
        from .inventory import EntityRef, ListOf, Optional_, SlotMap, item_stack
        from .spawns import interface_count
        key = key or self.gun_key.get(gun) or self.key_of(gun)
        if key not in FITS:                              # no slot is made for such a thing (_make_slot)
            raise ValueError(f"entity {gun} ({key}) is no gun that takes mods: it has no mod slot")
        kind, slot_key = FITS[key]
        mod = self.mod_entity.get((gun, index))
        filled = mod is not None and index < len(self.on.get(gun, ()))
        types = _asset(_TYPE, kind)
        values = {S_OWNER: EntityRef(gun), S_PLAYER: EntityRef(self._body())}
        if types is not None:
            values[S_TYPES] = ListOf(types)
        named = {"BaseSlotCount": Optional_(1.0), "SlotCount": Optional_(1.0), "GridBased": True,
                 "SupportSoftLocking": True, **inventory._IC_NO_SLOT,
                 "AvailableSlotCount": Optional_(0.0 if filled else 1.0), "OccupiedSlotCount": 1.0 if filled else 0.0}
        if filled:
            values.update({S_STACK: Optional_(item_stack(mod, 1.0)), S_ITEM: EntityRef(mod)})
            named["Ledger"] = SlotMap({0: item_stack(mod, 1.0)})
        always = SLOT_ALWAYS
        if self.mode == "tooltip":                       # the very form of paper_doll.instances
            always = SLOT_ALWAYS & ~(1 << 11)
            for name in ("BaseSlotCount", "AvailableSlotCount", "OccupiedSlotCount"):
                del named[name]
        count = interface_count(inventory.ITEMS[slot_key]["guid_bytes"])
        return [{"id": 1, "script": SLOT, "entry": 0, "interfaces": count,
                 "state": dict(_shape(SLOT), branch_value=always | (SLOT_FILLED if filled else SLOT_EMPTY),
                               var_values=values)},
                {"id": 2, "script": CONTAINER, "entry": 0, "interfaces": count,
                 "state": dict(_shape(CONTAINER), branch_value=inventory._IC_BRANCH_SIMULATED,
                               var_values={inventory._IC_SIMULATED[k]: v for k, v in named.items()})}]

    def with_scripts(self, entity: int, instances: list) -> list:
        """An item's scripts with what the mods need: 688 and 312 on a gun that takes mods, 1240 on a mod."""
        if not self.here() or not instances or any(i.get("script") in (MANAGER, OWNER, MOD) for i in instances):
            return instances
        from .inventory import EntityRef, ListOf
        key = self.key_of(entity)
        last = max(i["id"] for i in instances)
        more = {"entry": 0, "interfaces": instances[-1].get("interfaces", 0)}
        if key in FITS:
            slots, room = self.slot_entity.get(entity, []), slots_of(key, _own(entity))
            if self.mode == "tooltip":
                slots = [n for n in slots if n in self.ready]
            listed = {0: ListOf(*(EntityRef(n) for n in slots))} if slots else {}
            if self.mode == "tooltip":
                return list(instances) + [{"id": last + 1, "script": OWNER, **more, "state": dict(
                    _shape(OWNER), branch_value=OWNER_BITS, var_values={O_SLOTS: listed[0]} if slots else {})}]
            return list(instances) + [
                {"id": last + 1, "script": MANAGER, **more, "state": dict(
                    _shape(MANAGER), branch_value=MANAGER_BITS | (MANAGER_WITH_SLOTS if slots else 0),
                    var_values={**listed, M_FROM_QUALITY: float(room), M_TOTAL: float(room)})},
                {"id": last + 2, "script": OWNER, **more, "state": dict(
                    _shape(OWNER), branch_value=OWNER_BITS, var_values={O_SLOTS: listed[0]} if slots else {})}]
        if key in mods():
            tags = [a for a in (_asset(_TAG, tag) for tag in mods()[key]["tags"]) if a is not None]
            return list(instances) + [{"id": last + 1, "script": MOD, **more, "state": dict(
                _shape(MOD), branch_value=MOD_BITS, var_values={MOD_TAGS: ListOf(*tags)} if tags else {})}]
        return instances

    def kept_entities(self) -> list:
        """Things that are in no backpack slot and must stay in the game: the slots, and the mods that sit in them."""
        if not self.here():
            return []
        return [n for slots in self.slot_entity.values() for n in slots] + list(self.mod_entity.values())

    def _show(self, gun: int, key: str, index: int, mod_entity: int) -> None:
        """A mod went in: its slot becomes a thing of the game (once), and names the mod. Never raises."""
        if not self.here():
            return
        if mod_entity is not None:
            self.mod_entity[(gun, index)] = mod_entity
        try:
            while len(self.slot_entity.get(gun, ())) < slots_of(key, _own(gun)):
                self._make_slot(gun, key, len(self.slot_entity.get(gun, ())))
        except Exception as ex:  # noqa: BLE001 - the mod works; it is only not shown
            log.warning("[MODS] the mod slot of %s is not shown: %s: %s", key, type(ex).__name__, ex)

    def _unshow(self, gun: int, index: int) -> None:
        if not self.here():
            return
        left = {k: e for k, e in self.mod_entity.items() if k != (gun, index)}
        self.mod_entity = {((g, i - 1) if g == gun and i > index else (g, i)): e for (g, i), e in left.items()}

    def _new_number(self) -> int | None:
        """A number for a new thing. Not one that a carried thing kept over a leave and a join (give._add_entities)."""
        giver, bag, prod = getattr(self.server, "giver", None), self.bag, getattr(self.world, "producer", None)
        from . import equipment
        worn = equipment._now
        taken = {row[0] for row in bag.slots.values()} | set(bag.in_hands()) | set(getattr(prod, "entities", ()))
        if worn is not None:
            taken |= {row[0] for rows in (worn.worn, *(p.slots for p in worn.pouches.values())) for row in rows.values()}
        return next((n for n in giver._numbers if n not in taken), None)

    def _soon(self, numbers) -> None:
        """paper_doll.BEFORE: these things are in the game a moment before a gun names them."""
        from .paper_doll import BEFORE

        def name():
            if self.here():
                self.ready |= set(numbers)
                changed = getattr(getattr(self.server, "panels", None), "_changed", None)
                if callable(changed):
                    changed()
        self.world.at(self.world.clock + BEFORE, name)

    def _show_kept(self) -> None:
        """The mods that came out of the saved game: they have no thing in this game yet."""
        for gun in sorted(self.on) if self.here() else ():
            key = self.key_of(gun)
            if key not in FITS or not self.on[gun] or self.slot_entity.get(gun) or any(g == gun for g, _ in self.mod_entity):
                continue
            if not self.show_again(gun, key):            # no room, no number: then the next gun finds none either
                return

    def show_again(self, gun: int, key: str | None = None) -> bool:
        """This gun is carried, has mods and has no things for them (a saved game; out of a box; the same thing back after it was away):
        first a thing for each mod, and BEFORE later the slots that name them. Only with ALTA_WEAPON_MODS_SHOW=tooltip: with "1" the mods
        of a saved game are not shown either. -> they are being made. Never raises: the mods work without their pictures."""
        try:
            from .paper_doll import BEFORE
            key = key or self.key_of(gun)
            if (not self.here() or self.mode != "tooltip" or key not in FITS or self.key_of(gun) != key or not self.on.get(gun)
                    or self.slot_entity.get(gun) or any(g == gun for g, _ in self.mod_entity)):
                return False
            self._away.pop(gun, None)
            for index, mod in enumerate(self.on[gun]):
                number = self._new_number()
                try:
                    if number is None:
                        raise ValueError("no numbers are left for new things in this game")
                    self.mod_entity[(gun, index)] = number                  # first: its scripts are worked out from this
                    self._put_in(number, mod)
                except Exception as ex:  # noqa: BLE001 - the mod works; it is only not shown
                    self.mod_entity.pop((gun, index), None)
                    self._number_back(number)            # no message ever carried it (_put_in adds the thing last)
                    log.warning("[MODS] %s in %s (entity %d) is not shown: %s: %s", mod, key, gun, type(ex).__name__, ex)
                    return False

            def slots() -> None:                         # then what names them, when the gun is still carried
                if self.here() and self.key_of(gun) is not None:
                    self._show(gun, key, 0, None)
            self.world.at(self.world.clock + BEFORE, slots)
            return True
        except Exception:  # noqa: BLE001
            log.exception("[MODS] the mods of entity %d are not shown", gun)
            return False

    # -- a gun that is carried no more, and one that is carried again (see the top) --
    def _number_back(self, number) -> None:
        """A number that was taken for a new thing and that no message ever carried is the next one again (give.Numbers.put_back)."""
        prod = getattr(self.world, "producer", None)
        back = getattr(getattr(getattr(self.server, "giver", None), "_numbers", None), "put_back", None)
        if number is not None and callable(back) and number not in getattr(prod, "entities", ()):
            back([number])

    def _out(self, number: int) -> None:
        """A slot thing or mod thing leaves the game. What it took of the room is free again when it was made here, and its number
        too when no message ever carried it: then the thing is gone at once (producer.remove_entity), else it is still there, leaving."""
        world, bag, prod = self.world, self.bag, getattr(self.world, "producer", None)
        made, took = number in self._took, self._took.pop(number, 0)
        self.ready.discard(number)
        if bag is not None:
            bag.live.pop(number, None)
        remove = getattr(prod, "remove_entity", None)
        if not callable(remove) or not remove(number):
            return                                       # not in the game, or leaving already
        if took and getattr(world, "room_bits", None) is not None:
            world.room_bits += took
        if made:
            self._number_back(number)

    def left(self) -> None:
        """The slot things and mod things of every gun that the player carries no more (not in the backpack, not in the hands, not on its
        way into the backpack) leave the game, whichever way the gun went. A mod thing the player was once given is left to give.py,
        which takes it out and counts its room anew (Giver._tidy). Never raises."""
        try:
            if not self.here() or not (self.slot_entity or self.mod_entity):
                return
            given = getattr(getattr(self.server, "giver", None), "_bits", {})
            for gun in sorted({*self.slot_entity, *(g for g, _ in self.mod_entity)}):
                if self.key_of(gun) is not None:         # carried
                    continue
                key = self.gun_key.pop(gun, None)
                for (g, index), number in sorted(self.mod_entity.items()):
                    if g == gun:
                        del self.mod_entity[(g, index)]
                        if number not in given:
                            self._out(number)
                slots = self.slot_entity.pop(gun, [])
                for number in slots:
                    self._out(number)
                if key in FITS and self.on.get(gun):     # it may come back as the very same thing (_back)
                    self._away[gun] = key
                log.info("[MODS] the gun (entity %d) is carried no more: its %d mod slot(s) left the game", gun, len(slots))
        except Exception:  # noqa: BLE001 - only the pictures
            log.exception("[MODS] the mod slots of a gun that left could not be taken out of the game")

    def _back(self) -> None:
        """A gun whose things left is carried again as the very same thing, with its mods: they get things again. Forgotten when its
        mods are gone (sold, or taken at a death) or its own thing has left the game: then it can only come back as another thing.
        Never raises."""
        try:
            things = getattr(getattr(self.world, "producer", None), "entities", {})
            for gun, key in sorted(self._away.items()):
                if not self.on.get(gun):
                    del self._away[gun]
                elif self.key_of(gun) == key:
                    del self._away[gun]
                    self.show_again(gun, key)
                elif gun not in things or getattr(things[gun], "leaving", False):
                    del self._away[gun]
        except Exception:  # noqa: BLE001 - only the pictures
            log.exception("[MODS] a gun that came back has no things for its mods")

    def _put_in(self, number: int, key: str) -> None:
        """One thing more in the game, as paper_doll._add does it. Raises when there is no room."""
        from . import producer
        world, bag, giver = self.world, self.bag, self.server.giver
        appear = max(1, world.producer.frame_index + 1)
        producer.try_out([bag._entity(number, key, appear)])        # what is wrong with it shows here
        bits = world.producer.RECORD_BITS_MOST[True] + bag._entity(number, key, appear).ds_data(appear).num_bits
        if world.room_bits is not None:
            if world.used_bits(wild=False) + bits + world.THING_BITS > world.room_bits:
                raise ValueError("the messages to the game have no room for it")
            world.room_bits -= bits
        e = bag._entity(number, key, appear)
        e.ds_leader = giver.body_id
        world.producer.add_entity(e)
        self._took[number] = bits if world.room_bits is not None else 0       # given back when it leaves (_out)

    def _make_slot(self, gun: int, key: str, index: int) -> None:
        from . import producer
        world, bag, giver = self.world, self.bag, getattr(self.server, "giver", None)
        prod = getattr(world, "producer", None)
        if prod is None or bag is None or giver is None:
            raise ValueError("this world sends nothing")
        number = self._new_number()
        if number is None:
            raise ValueError("no numbers are left for new things in this game")
        slot_key, appear = FITS[key][1], max(1, prod.frame_index + 1)
        self.gun_key[gun] = key                          # the slot's scripts are made from this, not from the backpack (see the top)
        bag.live[number] = lambda: self.slot_instances(gun, index, key)
        self.slot_entity.setdefault(gun, []).append(number)
        try:
            producer.try_out([bag._entity(number, slot_key, appear)])    # what is wrong with it shows here
            bits = prod.RECORD_BITS_MOST[True] + bag._entity(number, slot_key, appear).ds_data(appear).num_bits
            room = getattr(world, "room_bits", None)
            if room is not None:
                if world.used_bits(wild=False) + bits + world.THING_BITS > room:
                    raise ValueError("the messages to the game have no room for it")
                world.room_bits -= bits
            e = bag._entity(number, slot_key, appear)
            e.ds_leader = giver.body_id                  # the game replays the player and what it carries together
            prod.add_entity(e)
            self._took[number] = bits if room is not None else 0      # given back when it leaves (_out)
        except Exception:
            self.slot_entity[gun].remove(number)
            bag.live.pop(number, None)
            self._number_back(number)                    # no message ever carried it: it is the next one again
            raise
        if self.mode == "tooltip":
            self._soon([number])
        log.info("[MODS] mod slot %d of %s (entity %d) is entity %d", index + 1, key, gun, number)

    def arm_show(self) -> None:
        """From now on every gun and mod of the backpack is sent with the mods' scripts. Never raises."""
        bag = self.bag
        why = show_fits() if bag is not None else "there is no backpack"
        if not why and getattr(bag, "mode", 2) != 2:
            why = "the backpack is not sent in Simulated mode"
        if why:
            log.warning("[MODS] %s=1, but nothing is shown: %s", SHOW, why)
            return
        if not isinstance(bag.live, _Live):
            bag.live = _Live(bag.live, self)
        else:
            bag.live.keeper = self
        before = bag.in_hands
        plain = getattr(before, "plain", before)         # a second join of the same world: not twice

        def in_hands():
            return list(plain()) + self.kept_entities()
        in_hands.plain = plain
        bag.in_hands = in_hands
        self.showing = True
        self.mode = show_mode() or "full"
        if self.mode == "tooltip":
            self.world.at(self.world.clock + 1.0, self._show_kept)
        log.info("[MODS] the mods are sent to the game too (%s=1): never seen there", SHOW)


class _Live(dict):
    """inventory.Bag.live, with the mods' scripts added to what each item sends."""

    def __init__(self, before, keeper) -> None:
        super().__init__(before)
        self.keeper = keeper

    def get(self, entity, default=None):
        made = super().get(entity, default)
        keeper = self.keeper
        if made is None or keeper is None or not keeper.here():
            return made
        return lambda: keeper.with_scripts(entity, made())


# --- what the rest of the server calls: each hands back what it got while the switch is off ---
def weapon(anim, slot, base):
    from . import gear                                   # ALTA_PELT_BONUSES: a special timber, a worn or saddled pelt
    base = gear.weapon(anim, slot, base)
    return base if _active is None or base is None else _active.weapon(anim, slot, base)


def slots_for(anim, entity, key, base):
    return base if _active is None else _active.slots_for(anim, entity, key, base)


def aim_seconds(anim, slot, base: float) -> float:
    """How long the gun in this slot takes up to the eye (ALTA_GAME_NUMBERS=aim_time). READ DR_Component_WeaponStats state 5."""
    have = _active.on.get(anim.entity.get(slot)) if _active is not None and slot else None
    return base * factor(stats_of(have), AIM_TIME) if have else base


def per_loop(anim, slot, w) -> int:
    return 1 if _active is None else _active.per_loop(anim, slot, w)


def automatic(anim) -> bool:
    return False if _active is None else _active.automatic(anim)


def shot(combat, key, base, aiming=False, in_air=False):
    from . import gear                                   # ALTA_ITEM_QUALITY: before the mods, which know their own shot again
    base = gear.shot(combat, key, base)
    return base if _active is None or base is None else _active.shot(key, base, aiming, in_air)


def head(combat=None, shot=None) -> float:
    """The factor on the head shot's 2, for the player's own modded shot `shot` and no other."""
    return 1.0 if _active is None else _active.head_for(shot)


def wear(key) -> float:
    return 1.0 if _active is None else _active.wear(key)


def with_scripts(anim, entity, instances):
    return instances if _active is None else _active.with_scripts(entity, instances)


def answer(server, rest: str) -> str:
    part = getattr(server, "weapon_mods", None) or _active
    if part is None:
        raise Refused("weapon mods are off (ALTA_WEAPON_MODS=1)")
    return part.answer(rest)


def joined(server):
    """Once per join, after the backpack, the weapons, the progression and the gameplay are there. None: switched off."""
    global _active
    _active = None
    if not enabled():
        return None
    try:
        part = WeaponMods(server)
        mods()
        keeper = part._keeper()
        _active = part
        if keeper is not None:
            keeper.add(PART, part.dump, part.load)
            stored = getattr(keeper, "_stored", {}).get(PART)
            if stored is not None:
                part.load(stored)
        if show_mode():
            part.arm_show()
        at = getattr(part.world, "at", None)
        if callable(at):
            at(part.clock() + WATCH, part._watch)
        log.info("[MODS] weapon mods are on: %d mods, %d guns take them, %d slot(s) each (%s=%s)%s",
                 len(mods()), len(FITS), slots_of(next(iter(FITS))), QUALITY_SWITCH,
                 switches.text(QUALITY_SWITCH, "common"), "" if keeper else "; not saved: no progress file")
        return part
    except Exception as ex:  # noqa: BLE001 - the player comes first
        _active = None
        log.warning("[MODS] weapon mods are off: %s: %s", type(ex).__name__, ex)
        return None
