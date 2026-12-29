"""The shake and the kick of the view at a shot (swarm 13 round 2, 25 December 2026). OFF BY DEFAULT.
THE KICK DOES NOT WORK: hidden runs 20261226-002258 and -002422, seven shots, no crash, the view 0.0 up after each. Shake: never seen, doubtful.

  ALTA_RECOIL=shake        every shot of a gun shakes the picture as in the game (three quarters of it when aimed)
  ALTA_RECOIL=shake,kick   and throws the view up and to a side, from where it comes back. NEEDS ALTA_RECOIL_TYPES
  ALTA_RECOIL_TYPES=a,b,c  the numbers of three records in the game's own list of types, in this order: STU_RecoilSettings,
                           STU_WeaponStats, STU_Range: 635,761,631. READ in the list of 22 December (the members have the same
                           names; the third is what worldmap.py sends already). Sent in those runs: no crash. On the owner's PC this
                           prints them without starting the game (from the repository's root):
                           alta-local-server/.venv/Scripts/python emulator_out/swarm4/game-side/overview/record_numbers.py
                           STU_RecoilSettings STU_WeaponStats STU_Range
                           A wrong number crashes the game. Without all three `kick` does nothing and the log says so.

READ (emulator_out/swarm4/game-side/reader/out/DR_PlayerWeapon_Firearm.txt)
- Script 97 on the player's body, made by the gun's own script 69: [19] while the gun is Active, [44] {bit 1} "Weapon Fire effects":
  [45] watches ShotCounter of 69 -> action 100, camera shake CameraShake of 69, scale 0.75 when aimed, else 1; [49] watches
  the same -> action 102, recoil: yaw and pitch by chance between RecoilData's least and most, each * Stats.RecoilMulti, up in
  RecoilOverTime, back by RecoveryPitchFactor in RecoveryOverTime.
- KICKS below: Recoil and CameraShake of each recipe (emulator_out/swarm4/game-side/02/dcr).
gun_arms.py sends the same part, only while a gun is reloaded or aimed. Here it stands on the body all the time a gun is in the hand,
because a watch notices a change only when it was there before. The number it watches (69, member 61) goes out already.
NOT SET: bits 48 to 51 (the game would fire by itself), 2 (its own flash), 3 and 4 (the noise for animals).
WHY THE KICK DOES NOT COME (read again 26 December 2026)
- READ: neither the recoil [102] nor the shake [100] has a number as a remote action (97 has four, all sounds), so the server cannot
  tell the game to play one, as it does for sounds (gunfire.write_actions). Only the game itself can, when its own step sees the watch change.
- READ: the values are right: order, kinds and numbers of the three records are those of the game's list.
- READ: in the game only the gun's own Attack changes ShotCounter: the click [28] -> [94] -> 69 Proxy9 [7]. We send the count instead.
- INFERRED, never measured: a count that arrives is a corrected state to the game, not something that happened, so nothing is played.
  The shake hangs on the very same number, so it probably does not work either: do not count it as working before somebody saw it.
- NOT BUILT, the game's own click: it needs bits 43, 44, 47 and 48/49 of 97, bit 70 and the WeaponData record of 69, and script 82
  (durability) with the bit of its CheckDurability procedure, which no text of ours gives. Setting it would be a guess, and
  the game would then fire and count by itself beside the server.
- THE TEST THAT DECIDES: does this game run the clicks and keys of its body's scripts here at all? Press Alt+Z once: the HUD's script (279
  [70], [109]) hides the HUD with no help of ours. If it does not, a click will hardly lead to a kick.
- No other way was found: ClientSetRotation does nothing (MEASURED, view_test.py), and no script of a gun turns the view in another way.
INFERRED: that a camera shake, a class ("..._C"), can be named by an announced number.
The aim follows by itself: the server shoots where the game says that the player looks. Bows are left out (bow.py has the part).
Nothing is saved. Hooks: ds/server.py wire_instances and the input, weapons.item_instances, fight_more.honoured."""
from __future__ import annotations

import logging

from .. import switches
from . import gun_arms

log = logging.getLogger("ds.recoil")

SWITCH, TYPES_SWITCH, WORDS = "ALTA_RECOIL", "ALTA_RECOIL_TYPES", ("shake", "kick")
HERE = 1 << 28 | 1 << 29                                 # as gun_arms.py: "this is the weapon in the hand"
EFFECTS = 1 << 42 | 1 << 1                               # [19] it is active, [44] the effects of a shot
M_RECOIL, M_STATS, M_SHAKE = 6, 10, 34                   # members of 69: RecoilData, Stats, CameraShake
RECOIL_MEMBERS, STATS_MEMBERS, RANGE_MEMBERS, STATS_MAX_AMMO, STATS_RECOIL = 5, 21, 2, 9, 20
_SHAKES = "/Game/Alta/Gameplay/CameraShake/BP_CameraShake_WeaponFire_"
SHAKES = {"Small": 32210, "Large": 32211}                # announced
STAT = "Weapon_RecoilMulti"
# READ: (shake, pitch from, to, yaw from, to, seconds up, seconds back)
KICKS = {"pistol_single_action": ("Small", 3, 4, -2, 2, 0.075, 0.3), "pistol_double_action": ("Large", 2.5, 3.5, -1.5, 1.5, 0.075, 0.3),
         "pistol_great_bison_unique": ("Large", 6, 9, -1.5, 1.5, 0.1, 0.6), "rifle_lever_action": ("Large", 2, 3.5, -1, 1, 0.075, 0.3),
         "rifle_repeater": ("Large", 3, 4, 0, 2, 0.075, 0.5), "rifle_bolt_action": ("Large", 4, 5, -2, 2, 0.075, 0.4),
         "rifle_breech_loader": ("Large", 3, 4, 0, 2, 0.075, 0.5), "shotgun_pump": ("Large", 4, 6, -1, 1, 0.075, 0.5),
         "shotgun_double_barrel": ("Large", 6, 8, -3, 3, 0.075, 0.5), "powder_pistol": ("Small", 4.5, 5.5, -3, 3, 0.075, 0.5),
         "powder_rifle": ("Large", 3, 1.5, -2, 2, 0.075, 0.3)}     # the last one's Min 3 and Max 1.5 are the recipe's own
BACK = 0.8, 1.2                                          # READ: RecoveryPitchFactor, the same for all
_told: set = set()


def words() -> frozenset:
    said = {w for w in switches.text(SWITCH).strip().lower().replace("+", ",").replace(" ", ",").split(",") if w}
    return frozenset((said & set(WORDS)) | ({"shake"} if any(switches.is_on(w) for w in said) else set()))


def types() -> tuple | None:
    """The three numbers; None: not given, or not three."""
    try:
        said = tuple(int(w) for w in switches.text(TYPES_SWITCH).replace(" ", "").split(",") if w)
    except ValueError:
        said = ()
    if len(said) == 3 and all(0 < n < 0x10000 for n in said):
        return said
    if "kick" in words() and TYPES_SWITCH not in _told:
        _told.add(TYPES_SWITCH)
        log.warning("[RECOIL] no kick: %s must have three numbers", TYPES_SWITCH)
    return None


def felt() -> tuple:
    """HOOK fight_more.honoured: the Counterweight's stat counts now."""
    return (STAT,) if "kick" in words() and types() else ()


def _gun(anim) -> str:
    held = getattr(anim, "held", None)
    key = anim.slots.get(anim.slot, "") if held is not None and held.rounds and held.word != "Bow" else ""
    return key if key in KICKS else ""


def _shake(size: str) -> int | None:
    from . import producer
    path = f"{_SHAKES}{size}.BP_CameraShake_WeaponFire_{size}_C"
    number, asset = SHAKES[size], producer.ds_asset_id(path)
    return number if producer.ANNOUNCED.setdefault(number, asset) == asset else None


def weapon_values(anim, slot) -> dict:
    """HOOK weapons.item_instances: three more values of the script 69 of the gun in the hand; {} while the switch is off."""
    said = words()
    key = _gun(anim) if said else ""
    if not key:
        return {}
    from .inventory import AssetRef, StructOf
    size, low, high, left, right, up, back = KICKS[key]
    out = {}
    if "shake" in said:
        number = _shake(size)
        if number is not None:
            out[M_SHAKE] = AssetRef(number)
    numbers = types() if "kick" in said else None
    if numbers is not None:
        settings, stats, span = numbers

        def between(a, b):
            return StructOf(span, RANGE_MEMBERS, {0: float(a), 1: float(b)})
        out[M_RECOIL] = StructOf(settings, RECOIL_MEMBERS, {0: between(left, right), 1: between(low, high), 2: up, 3: between(*BACK),
                                                            4: back})
        from . import weapon_mods
        part = weapon_mods._active
        have = part.on.get(anim.entity.get(slot)) if part is not None else None
        less = weapon_mods.stats_of(have).get(STAT, 0.0) if have else 0.0
        out[M_STATS] = StructOf(stats, STATS_MEMBERS, {**{n: 1.0 for n in range(STATS_MEMBERS) if n != STATS_MAX_AMMO},
                                                       STATS_RECOIL: max(1.0 + less, 0.0)})
    return out


def with_part(server, instances: list, body: int) -> list:
    """HOOK ds/server.py wire_instances, after gun_arms: script 97 with the effects of a shot. The same list while the switch
    is off. Never raises."""
    anim = getattr(server, "body_anim", None)
    if not words() or anim is None or not hasattr(anim, "slots"):
        return instances
    try:
        return _with_part(anim, instances, body)
    except Exception:  # noqa: BLE001 - the body comes first
        log.exception("[RECOIL] left out")
        return instances


def looked(server) -> None:
    """HOOK ds/server.py, after combat.feed_input: every look the game reports. Nothing without the switch. Never raises."""
    anim = getattr(server, "body_anim", None)
    if anim is None or not hasattr(anim, "slots") or not words():
        return
    try:
        _watch(server, anim)
    except Exception:  # noqa: BLE001 - only the log wants it
        log.exception("[RECOIL] the look could not be followed")


def _watch(server, anim) -> None:
    """For test runs: what the view did in the second after a shot, by what the game itself reports. Only the log hears of it."""
    combat, now = getattr(server, "combat", None), server.world.clock
    if combat is None:
        return
    at, was = (combat.pitch, combat.yaw), getattr(anim, "_recoil_seen", None)
    if was is None:
        was = anim._recoil_seen = {"shots": anim.shots, "at": at, "from": None}
    begun = was["from"]
    if begun is not None:
        begun["up"] = max(begun["up"], at[0] - begun["at"][0])
        begun["side"] = max(begun["side"], abs((at[1] - begun["at"][1] + 180.0) % 360.0 - 180.0))
        if now >= begun["until"] or anim.shots != was["shots"]:
            if max(begun["up"], begun["side"]) < 0.05:
                log.info("[RECOIL] shot %d with %s (%s sent): the view did not move", begun["shot"], begun["gun"], begun["sent"])
            else:
                log.info("[RECOIL] shot %d with %s (%s sent): the view went %.1f up and %.1f to a side, and is %.1f above where it was", begun["shot"],
                         begun["gun"], begun["sent"], begun["up"], begun["side"], at[0] - begun["at"][0])
            was["from"] = None
    if anim.shots != was["shots"] and _gun(anim):
        what = [w for w in WORDS if w in words() and (w == "shake" or types())]
        was["from"] = {"shot": anim.shots, "gun": _gun(anim), "sent": " and ".join(what) or "nothing", "at": was["at"], "up": 0.0, "side": 0.0, "until": now + 1.0}
    was["shots"], was["at"] = anim.shots, at


def _with_part(anim, instances: list, body: int) -> list:
    from .inventory import EntityRef
    from .weapons import recorded
    weapon, shape = anim.entity.get(anim.slot) if anim.items else None, recorded(gun_arms.PART)
    if (not _gun(anim) or anim.fallen or not weapon or shape is None
            or (shape.get("branch_bits"), shape.get("var_members")) != gun_arms.SHAPE):
        return instances
    if any(net == gun_arms.PART for _i, net, _s in instances):       # a reload or an aim is on: the same part
        return [(i, net, dict(state, branch_value=state["branch_value"] | EFFECTS) if net == gun_arms.PART else state)
                for i, net, state in instances]
    w, source = anim.held, (weapon, 1)
    values = {gun_arms.DURATION: 1.0 / w.rate if w.rate else 1.0, gun_arms.SPEED: 1.0, gun_arms.SHOTS: float(anim.shots),
              gun_arms.SOURCE: EntityRef(weapon), gun_arms.AIMS: bool(anim.aiming)}
    row = gun_arms.INSTANCE, gun_arms.PART, dict(shape, link=(body, source, source), branch_value=HERE | EFFECTS, var_values=values)
    return sorted([*instances, row], key=lambda one: one[0])
