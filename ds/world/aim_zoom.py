"""The view narrows while a gun is aimed, and the bolt action's scope (swarm 13 round 2, 25 December 2026). OFF BY DEFAULT.
NOTHING HERE WAS IN A GAME.

  ALTA_AIM_ZOOM=bolt       only with the bolt action rifle, whose view goes to 30 degrees: the first run, nobody can miss it
  ALTA_AIM_ZOOM=1          every gun, the bows and the spear held for the throw
  ALTA_AIM_ZOOM=1,scope    and the bolt action's own sign over the crosshair once it is fully aimed (a second new form;
                           needs ALTA_CROSSHAIR=cross, whose widget it hangs in). bolt,scope works too.

READ (emulator_out/swarm4/game-side/reader/out)
- DR_Lib_PlayerWeapons, part RootScript_Proxy0, script 596 on the player's body: [8] while a zoom is given [9] the view goes
  to ZoomFoV at ZoomFoVChaseRateWorld, [10] the picture of the hands to ZoomFoV * 0.7; [2] walking * MovementSpeedMulti;
  [11][12] Progress runs to 1 in ZoomInDuration and back to 0 in ZoomOutDuration; [3][4] isFullADS at 1.
- DR_PlayerWeapon_Firearm [57], DR_PlayerWeapon_Throwable [57's twin]: what a weapon gives it. ZoomFoV / ADSZoomMulti, both
  rates / ADSTimeMulti, both durations * ADSTimeMulti, MovementScalar * ADSMoveSpeedMulti.
- DR_Component_WeaponStats: each Multi is max(1 + the gun's mods + the player's meal, 0.1). Pozole: ADSZoomMulti +0.1.
- GUNS below: STU_WeaponADSParams of each recipe (emulator_out/swarm4/game-side/02/dcr). The wooden bow gives no view.
- DR_Component_TEMP_BoltActionScopeHackForA2, part Proxy0, script 2740 on the body: [0] while the rifle's ADSProgress >= 0.98
  [1] WBP_Reticle_CrosshairsDynamic_BoltAction inside the crosshair's widget (876). Only the bolt action's recipe has it.
MEASURED (data/script_state.json, Simulated): 596 = 7 bits, 10 members; 2740 = 3 bits, 1 member.
INFERRED (note 02 of game-side-2026-12-22): one copy of 596 without the call that makes it is enough, as other parts were
SEEN to be; bit 1, "ADSDesired", may be set because its list of links is in the script's file.
IF IT CRASHES: ALTA_AIM_ZOOM=bolt,nolink leaves bit 1 and what hangs under it out. Then nothing zooms; it says which bit it was.

Hooks: ds/server.py wire_instances (with_parts), weapons._key and item_instances, gun_arms.AIM (how long the arms take),
fight_more.honoured (which mods can be felt now). Nothing is saved."""
from __future__ import annotations

import logging

from .. import switches
from .chaser import Chaser

log = logging.getLogger("ds.aim_zoom")

SWITCH, WORDS = "ALTA_AIM_ZOOM", ("bolt", "scope", "nolink")
ZOOM, ZOOM_SHAPE, SCOPE, SCOPE_SHAPE = 596, (7, 10), 2740, (3, 1)
ZOOM_AT, SCOPE_AT = 21740, 21741                         # instances on the body
PROGRESS, VIEW, WORLD_RATE, HANDS_RATE, SECONDS_IN, SECONDS_OUT, WALK, HANDS_VIEW, DESIRED, FULL = range(10)
HERE, LINK, AIMING, WALKING, FULLY, ANSWERS, HAS_VIEW = (1 << n for n in range(7))
BOLT = "rifle_bolt_action"
# READ: (ZoomFoV, FoVChaseRateWorld, FoVChaseRateFirstPerson, ZoomInDuration, ZoomOutDuration, MovementScalar); 0 = not given
_PISTOL, _LONG, _SPEAR = (90, 7, 0, 0.2, 0.2, 0.5), (85, 10, 12, 0.2, 0.2, 0.4), (85, 7, 0, 0.2, 0.2, 0.5)
_SHOTGUN = (85, 7, 12, 0.2, 0.2, 0.4)
GUNS = {"pistol_single_action": _PISTOL, "pistol_double_action": _PISTOL, "pistol_great_bison_unique": _PISTOL,
        "powder_pistol": _PISTOL, "rifle_lever_action": _LONG, "rifle_repeater": _LONG, "rifle_breech_loader": _LONG,
        "powder_rifle": _SHOTGUN, "shotgun_pump": _SHOTGUN, "shotgun_double_barrel": _SHOTGUN, BOLT: (30, 8, 12, 0.5, 0.5, 0.3),
        "wooden_bow": (0, 3, 0, 0.833333, 0.833333, 0.5), "recurve_bow": (75, 3, 0, 0.833333, 0.833333, 0.5),
        "spear": _SPEAR, "spear_white_stag_unique": _SPEAR, "pickaxe_legendary_thrown": (95, 10, 12, 1.066667, 0.5, 0.4)}
ZOOMS, TIME, MOVES = "Weapon_ADSZoomMulti", "Weapon_ADSTimeMulti", "Weapon_ADSMovementSpeedMulti"


def words() -> frozenset:
    said = {w for w in switches.text(SWITCH).strip().lower().replace("+", ",").replace(" ", ",").split(",") if w}
    found = said & set(WORDS)
    if any(switches.is_on(w) for w in said):
        return frozenset((found | {"all"}) - {"bolt"})
    return frozenset(found) if "bolt" in found else frozenset()


def numbers(anim) -> tuple | None:
    """The weapon's own six with the mods and the meal in them; None: nothing to aim, or this weapon is not asked for."""
    said, key = words(), anim.slots.get(anim.slot, "") if getattr(anim, "slot", 0) else ""
    held = anim.held if key in GUNS and said else None
    if held is None or ("all" not in said and key != BOLT) or not (held.rounds or getattr(anim, "raises", False)):
        return None
    view, world, hands, begin, end, walk = GUNS[key]
    from . import weapon_mods
    part = weapon_mods._active
    have = part.on.get(anim.entity.get(anim.slot)) if part is not None else None
    stats = weapon_mods.stats_of(have, True) if have else {}
    survival = getattr(getattr(anim, "zoom_server", None), "survival", None)

    def multi(name: str) -> float:
        return max(1.0 + stats.get(name, 0.0) + (survival.stat(name) if survival is not None else 0.0), 0.1)
    slow = multi(TIME)
    return view / multi(ZOOMS), world / slow, hands / slow, begin * slow, end * slow, walk * multi(MOVES)


def _aims(anim) -> bool:
    """The weapon is held up. A bow stays up while the next arrow is fetched (ALTA_BOW_ARMS, bow.py), and anim.aiming is off during
    every reload. MEASURED offline: between two arrows the walking pace of both bows went back to full and down again with the bow up all
    the time, and so did the view of the recurve bow. The wooden bow's view never narrows (its recipe gives no ZoomFoV).
    READ DCR_Weapon_WoodenBow: AllowReloadWhileADS; DR_PlayerWeapon_Firearm 57 and 63: this script's aim is the same DesireADS."""
    return bool(anim.aiming or getattr(getattr(anim, "bow_draw", None), "raised", False))


class Zoom:
    """How far the weapon is raised. Sent again later it is the same moving value, or the view would jump."""

    def __init__(self) -> None:
        self.slot, self.aims, self.since, self.moves = 0, False, 0.0, None

    def look(self, anim, frame: int, given: tuple) -> None:
        if self.moves is None or self.slot != anim.slot:
            self.slot, self.aims, self.moves = anim.slot, False, Chaser.still(frame, 0.0)
        if _aims(anim) != self.aims:
            self.aims, self.since = _aims(anim), anim.clock()
            self.moves = Chaser.towards(max(1, frame), self.moves.value(frame), 1 / max(given[3 if self.aims else 4], 0.01),
                                        1.0 if self.aims else 0.0)


def key(anim) -> tuple:
    """HOOK weapons._key: the body goes out again when the weapon is fully up. () while the switch is off."""
    zoom = getattr(anim, "aim_zoom", None)
    given = numbers(anim) if zoom is not None else None
    return () if given is None else (_full(anim, zoom, given),)


def _full(anim, zoom: Zoom, given: tuple) -> bool:
    return zoom.aims and _aims(anim) and anim.clock() - zoom.since >= given[3]


def weapon_values(anim, values: dict) -> dict:
    """HOOK weapons.item_instances: ADSProgress and ADSDesired of the gun's own script (69), which 2740 reads. Not for a
    bow (bow.py gives its own), and not in the place of gun_arms.py's, which take as long (arm_seconds)."""
    zoom = getattr(anim, "aim_zoom", None)
    if zoom is None or zoom.moves is None or zoom.slot != anim.slot or 16 in values or numbers(anim) is None or anim.held.word == "Bow":
        return {}
    return {16: zoom.moves, 66: zoom.aims}


def arm_seconds(anim, before: float) -> float:
    """HOOK gun_arms.py: the arms take as long as the view. `before` while the switch is off."""
    given = numbers(anim)
    return before if given is None else max(given[3 if anim.aiming else 4], 0.01)


def felt() -> tuple:
    """HOOK fight_more.honoured: the stats that do count now."""
    return (ZOOMS, TIME, MOVES) if "all" in words() else ()


def _shape(number: int, want: tuple) -> dict | None:
    from .weapons import recorded
    shape = recorded(number)
    return shape if shape is not None and (shape.get("branch_bits"), shape.get("var_members")) == want else None


def with_parts(server, instances: list, body: int, frame: int) -> list:
    """HOOK ds/server.py wire_instances: the body's scripts with 596 while such a weapon is in the hand. The same list
    while the switch is off. Never raises."""
    anim = getattr(server, "body_anim", None)
    if not words() or anim is None or not hasattr(anim, "slots"):
        return instances
    try:
        return _with_parts(server, anim, instances, body, frame)
    except Exception:  # noqa: BLE001 - the body comes first
        log.exception("[ZOOM] left out")
        return instances


def _with_parts(server, anim, instances: list, body: int, frame: int) -> list:
    anim.zoom_server = server
    given, shape = numbers(anim), _shape(ZOOM, ZOOM_SHAPE)
    if given is None or shape is None or anim.fallen or any(row[0] in (ZOOM_AT, SCOPE_AT) for row in instances):
        anim.aim_zoom = None
        return instances
    zoom = anim.aim_zoom = getattr(anim, "aim_zoom", None) or Zoom()
    zoom.look(anim, frame, given)
    full = _full(anim, zoom, given)
    view, world, hands, begin, end, walk = given
    bits = HERE | ANSWERS
    if zoom.aims and "nolink" not in words():
        bits |= LINK | AIMING | WALKING | (HAS_VIEW if view else 0) | (FULLY if full else 0)
    values = {PROGRESS: zoom.moves, VIEW: float(view), WORLD_RATE: float(world), HANDS_RATE: float(hands), SECONDS_IN: begin,
              SECONDS_OUT: end, WALK: walk, DESIRED: zoom.aims, FULL: full}
    out = instances + [(ZOOM_AT, ZOOM, dict(shape, branch_value=bits, var_values=values))]
    scope = _scope(anim, instances, full)
    if scope is not None:
        out.append((SCOPE_AT, SCOPE, scope))
    return sorted(out, key=lambda row: row[0])


def _scope(anim, instances: list, full: bool) -> dict | None:
    from . import crosshair
    from .inventory import EntityRef
    said, shape = words(), _shape(SCOPE, SCOPE_SHAPE)
    gun = anim.entity.get(anim.slot) if anim.items else None
    if "scope" not in said or "nolink" in said or not full or not gun or shape is None or anim.slots.get(anim.slot) != BOLT:
        return None
    if not any(net == crosshair.SCRIPT and state.get("branch_value") == crosshair.ON for _i, net, state in instances):
        return None                                      # its widget would have no place to hang in
    return dict(shape, branch_value=0b111, var_values={0: EntityRef(gun)})
