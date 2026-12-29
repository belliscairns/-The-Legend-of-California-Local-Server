"""More of the light in the left hand: what torch.py left open (swarm 12, worker 4, 24 December 2026).

Needs ALTA_QUICK_SLOTS=1 and ALTA_TORCH=real (run_everything.bat has both). Five parts, each with its own switch, all off by
default. With all five off no byte to the game and no rule changes (tests/test_torch_more.py). NONE was in a game yet.

  ALTA_TORCH_GLOW=1         the torch's SECOND light: the one that lights the ground. A second copy of part 1684 on the body
  ALTA_TORCH_GLOW=shadow    the same, and it casts shadows as the game's data says; the player's own body then casts none
  ALTA_TORCH_SOUND=1        the burning sound: IdleSound of script 1358 on the light's own thing (the game starts and ends it
                            with the flame; a lantern has no flame and may stay silent). Nobody has heard it: see THE LOOP
  ALTA_TORCH_LANTERN=1      the LANTERN the game's own way, as the torch has it: its thing carries script 1358, the body
                            part 711. Mesh, its turn and size, and the arm. Without this a lit lantern is not to be seen
  ALTA_TORCH_LANTERN=light  the same, and the first of its lights (a third copy of part 1684)
  ALTA_TORCH_REJOIN=1       OURS: a light that burned at the leave burns again a moment after the join. Only with a saved
                            game (ALTA_SAVE): without one nothing of the character is kept
  ALTA_TORCH_BURN=1         the light's burning time while the wear of things is off (ALTA_DURABILITY is not in the start
                            file, so there a torch burns for ever): 0.1 a second while lit, of 100 for a torch and 200 for
                            a lantern. Burned out it goes out and T says so. Saved. No byte to the game. With
                            ALTA_DURABILITY=1 this does nothing: durability.py counts it then

READ (emulator_out/swarm4/game-side/reader/out):
- all_DCR.txt 44707, DCR_Weapon_Torch, ActiveLightData: FOUR lights. 0 and 2 have no MineOnly, so both burn everywhere
  (DR_ItemComponent_EquippedLight part 1684 [2]); 1 and 3 are for mines only. The torch's optional values are printed
  without IsSet ("TOptional{Value=true}"), the lantern's with "IsSet=true": read here as SET (22 of the 316 optionals of
  all_DCR.txt are printed so, among them the 42 and 48 slots of the storage boxes). Were that wrong, all four lights would
  burn everywhere and light 2 had no fall-off exponent: it matters behind ALTA_TORCH_GLOW only.
  torch.py sends light 0: Intensity 100000 without a fall-off exponent, at (-39, 98, 91). SEEN in runs 190336 and 190634
  at 22:00: it lights the torch, the hand and the gun, the ground stays dark. Light 2: Intensity 10, LightFallOffExponent 2,
  AttenuationRadius 1500, Temperature 3500, CastShadows, ShadowResolutionScale 0.25, OuterConeAngle 8, at (46.33, 85.33, 0).
  INFERRED: that one is the light on the ground.
- all_STU.txt 689, STU_LightSource: 21 members; 8 CastShadows (Bool), 15 OuterConeAngle (Number), 17 LightFallOffExponent
  (Optional<Number>), 20 ShadowResolutionScale (Optional<Number>), 2 SocketString (String).
- Part 1684 [0][1]: a light with CastShadows invokes EquippedShadowLightWhile on the body; DR_WeaponManager [52] then sets
  Cast3pShadow = false (script 225, member 37, starts true): the player's own body casts no shadow of the torch in its hand.
  The two branch bits of that Invoke State (2 and 3) are not READ: they and bit 1 stay 0 here, the variable is sent instead.
- Script 1358 member 11 IdleSound (an asset, the same kind as 9 and 10, data/script_state.json). The torch's is
  AAE_Wpn_Torch_Idle_Lp, number 1466 in the game's dictionary. Part 711 [13]
  plays it at the flame's socket while state [12] (the flame's effect) runs, so it starts and ends with the flame. That
  holds for the TORCH. The lantern has no flame effect and none is sent: whether [12] runs with an empty effect is UNKNOWN,
  so ALTA_TORCH_SOUND may stay silent for a lantern.
  THE LOOP CAN BE ENDED (25 December 2026). [13] is a "Sound Scene STATE", not one of the sound ACTIONS of sound.py that
  nothing can end. READ (swarm12-2026-12-24/10b-animal-own-voice-runs.md): when such a state goes, the game stops its
  playing number with a fade of 250 ms or posts the sound's own stop event. Here the whole part 711 leaves the body's list
  each time the light goes out (MEASURED tests/test_ready_rows.py: T, hands taken, burned out, shot down). That the part
  goes is SEEN (flame and light vanish); that the sound goes with it is INFERRED. In runs 062431 and 062922 an animal's
  loop went on after only its BITS were turned off: the part has to go, bits are not enough.
- Part 711 [0]: the mesh is shown only while the weapon is not reloaded and the manager is not busy. NOT BUILT (so since
  swarm 10): torch.PART_ON always has bit 1, so in `real` mode the torch stays in the hand through a reload.
- all_DCR.txt 42980, DCR_Weapon_Lantern: the same component. AnimString "Lantern", AGV_Lantern_Prop_Default (729),
  SK_Gameplay_Lantern_A_base (728), Rotation Roll 270, Scale 0.7, no flame effect, IdleSound AAE_Wpn_Lantern_Idle_Lp (no
  number: announced). FIVE lights; 0, 1 and 4 burn outside a mine. 0: Intensity 10, exponent 2, radius 2000, Temperature
  4000, at (-23, 0, -9) of the socket "Light". 1 is a cone of 40 to 80 degrees with shadows, 4 a small one of radius 100.
WIKI (13-wiki-reference/pages/items/torch.md): 10 Wood and 3 Cloth by hand, 5 s, durability 100, 0.1 a second while lit.
UNKNOWN: whether the game itself keeps a torch lit over a leave. ALTA_TORCH_REJOIN is our own rule. It needs a saved game
(ALTA_SAVE): without one nothing of the character is kept and the log says so. A light that burned at the leave and is not
lit again yet (the first seconds of a join, longer while the player is not in the world) is still written as burning.
OURS, ALTA_TORCH_BURN: what is left is kept for each thing of this join, on the slots themselves (no module variable: with a
second player each has their own); over a leave for the one in the slot (in the slots' own row, as durability.py's
is) and for those in the backpack by their slot there. One that was thrown on the ground and picked up again is a new
thing and whole again.
NOT BUILT: the lantern's cone (state [4] of part 1684, branch bit 5, never sent) and its small light; the mine-only lights.

Numbers (this file's alone): instances on the body 20080 to 20099 (20080 the glow, 20081 the lantern's light); announced
21100 to 21199 (21100 the lantern's sound). No entity of 10280 to 10299 is used."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.torch")

GLOW_AT, LANTERN_LAMP_AT = 20080, 20081                  # instance numbers on the body
LANTERN_SOUND = 21100                                    # announced: ANNOUNCING_NUMBERS.md
SOUNDS = {"torch": "/Game/Alta/Audio/Weapons/Torch/AAE_Wpn_Torch_Idle_Lp",
          "weapon_lantern": "/Game/Alta/Audio/Weapons/Lantern/AAE_Wpn_Lantern_Idle_Lp"}
IDLE_SOUND, ASSET_BEFORE = 11, 10                        # script 1358: IdleSound, and Effect, an asset that is SEEN
MESH_SCALE, MESH_ROTATION = 8, 9                         # STU_StaticMeshParams
CAST_SHADOW, MANAGER_MEMBERS = 37, 45                    # script 225: Cast3pShadow
# STU_LightSource (all_STU.txt 689)
PLACE, SOCKET, INTENSITY, COLOUR, RADIUS, DRAW, FADE, SHADOWS, SOURCE, TEMPERATURE, OUTER, EXPONENT, SHADOW_SCALE = (
    0, 2, 3, 4, 5, 6, 7, 8, 10, 11, 15, 17, 20)
LANTERN, LANTERN_SCALE, LANTERN_TURN, LANTERN_SOCKET = "weapon_lantern", (0.7, 0.7, 0.7), (0.0, 0.0, 270.0), "Light"
AFTER, AGAIN, TRIES = 3.0, 2.0, 15                       # OURS: seconds after the join, between two tries, how often
SAVED, SAVED_BURN = "torch_lit", "torch_burn"            # the parts' names in the character's register (progress_save.py)
LOW = 0.1                                                # OURS: a word on the screen when so much is left
# Kept ON the slots of the join (quick_slots.QuickSlots, new at every join), never in this module: one player's alone.
LEFTS = "_torch_left"                                    # {thing's number: what is left of it}
DUE = "_torch_due"                                       # (weapon slot that had made room, the torch's turn, the light's number)


# ---- the switches ---------------------------------------------------------------------------------------------------
def _word(said: str, word: str) -> str:
    said = (said or "").strip().lower()
    return word if said == word else "on" if switches.is_on(said) else ""


def glow() -> str:
    """"" off, "on" the second light, "shadow" the same with shadows."""
    return _word(switches.text("ALTA_TORCH_GLOW"), "shadow")


def sound() -> bool:
    return switches.on("ALTA_TORCH_SOUND")


def lantern() -> str:
    """"" off, "on" the lantern's mesh and arm, "light" the same with its first light. Only beside ALTA_TORCH=real."""
    from . import torch as T
    return _word(switches.text("ALTA_TORCH_LANTERN"), "light") if "real" in T.shows() else ""


def rejoin() -> bool:
    return switches.on("ALTA_TORCH_REJOIN")


def burning() -> bool:
    return switches.on("ALTA_TORCH_BURN")


def real_keys() -> tuple:
    """torch.Torch._own_thing: the lights that are shown by the game's own script."""
    return ("torch", LANTERN) if lantern() else ("torch",)


def torch_lamp(key) -> bool:
    """torch.Torch.with_parts: the torch's own first light goes below part 711. Not for a lantern that is shown the game's
    own way (its light is another: lantern_light). True without ALTA_TORCH_LANTERN: nothing changes then."""
    return not (key == LANTERN and lantern())


# ---- the light's own thing: script 1358 -----------------------------------------------------------------------------
def _sound_number(key: str) -> int | None:
    """The number of the light's IdleSound; None: it stays silent. The lantern's has no number of its own and is announced."""
    from . import producer
    from .weapons import _full, asset_number, recorded
    kinds = (recorded(1358) or {}).get("var_kinds") or []
    if len(kinds) <= IDLE_SOUND or kinds[IDLE_SOUND] != kinds[ASSET_BEFORE]:
        log.warning("[TORCH] script 1358 is recorded with another shape: no sound")
        return None
    path = SOUNDS.get(key)
    number = asset_number(path) if path else None
    if number is None and key == LANTERN:
        thing = producer.ds_asset_id(_full(path))
        if producer.ANNOUNCED.setdefault(LANTERN_SOUND, thing) != thing:
            log.error("[TORCH] the number %d is taken by something else: the lantern stays silent", LANTERN_SOUND)
            return None
        number = LANTERN_SOUND
    return number


def thing_values(values: dict, key: str) -> dict:
    """torch.Torch.scripts: the variables of script 1358. The same dict without ALTA_TORCH_SOUND. Never raises."""
    try:
        if not sound():
            return values
        from .inventory import AssetRef
        number = _sound_number(key)
        return values if number is None else {**values, IDLE_SOUND: AssetRef(number)}
    except Exception as ex:  # noqa: BLE001 - the light comes first
        log.error("[TORCH] the sound is left out: %s: %s", type(ex).__name__, ex)
        return values


def lantern_scripts(torch, number: int, key: str) -> list:
    """torch.Torch.scripts for a lantern: the two scripts of every item and DR_ItemComponent_EquippedLight with the lantern's
    own values. The form is the torch's, which is SEEN; other are the mesh, its size, its turn and the word. No flame."""
    from . import torch as T
    from .animals import Vector
    from .inventory import AssetRef, EntityRef, StructOf
    from .producer import NodeHandle, Text
    from .weapons import asset_number, recorded
    base = torch.slots.bag._instances(key)
    body, (word, mesh, graph) = torch.slots.giver.body_id, T.LIGHTS[key]
    handle, lit = NodeHandle(body, T.PART_AT, 1), torch._real() == number
    params = StructOf(*T.MESH_PARAMS, {0: AssetRef(asset_number(mesh)), MESH_SCALE: Vector(LANTERN_SCALE),
                                       MESH_ROTATION: Vector(LANTERN_TURN)})
    values = {0: params, 4: Text(T._word(word)), 9: AssetRef(asset_number(graph)), 12: T.LOSS, 13: EntityRef(body), 14: lit,
              **({7: handle, 8: handle} if lit else {})}
    return base + [{"id": T.ROOT_ID, "script": T.ROOT, "entry": 0, "interfaces": base[0]["interfaces"],
                    "state": dict(recorded(T.ROOT), branch_value=1, var_values=thing_values(values, key))}]


# ---- the body: more copies of part 1684, and the weapon manager ---------------------------------------------------------
def glow_light(shadow: bool):
    """The torch's light 2 as the game's data has it (READ all_DCR.txt 44707). Without `shadow` the two members that only
    shadows need stay away."""
    from .animals import Vector
    from .inventory import Optional_, StructOf
    from .party_frame import Color
    from . import torch as T
    values = {PLACE: Vector((46.33, 85.33, 0.0)), INTENSITY: 10.0, COLOUR: Color(255, 255, 255), RADIUS: 1500.0, DRAW: 8000.0,
              FADE: 6000.0, SOURCE: 1.0, TEMPERATURE: 3500.0, OUTER: 8.0, EXPONENT: Optional_(2.0)}
    if shadow:
        values.update({SHADOWS: True, SHADOW_SCALE: Optional_(0.25)})
    return StructOf(*T.LIGHT_SOURCE, values)


def lantern_light():
    """The lantern's light 0 (READ all_DCR.txt 42980): no shadows in the game's data either. Its ShadowResolutionScale is
    left out: it means nothing without them."""
    from .animals import Vector
    from .body_anim import dictionary_number
    from .inventory import Optional_, StructOf
    from .party_frame import Color
    from .producer import Text
    from . import torch as T
    values = {PLACE: Vector((-23.0, 0.0, -9.0)), INTENSITY: 10.0, COLOUR: Color(255, 255, 255), RADIUS: 2000.0, DRAW: 8000.0,
              FADE: 6000.0, SOURCE: 1.0, TEMPERATURE: 4000.0, OUTER: 8.0, EXPONENT: Optional_(2.0)}
    socket = dictionary_number(LANTERN_SOCKET)
    if socket is not None:                               # without the word the light hangs at the mesh's own place
        values[SOCKET] = Text(socket)
    return StructOf(*T.LIGHT_SOURCE, values)


def _lamp(at: int, light) -> tuple:
    """One more copy of part 1684 below the torch's part: exactly the form of torch.py's own lamp, which is SEEN."""
    from . import torch as T
    from .weapons import recorded
    return at, T.LAMP, dict(recorded(T.LAMP), parent=T.PART_AT, branch_value=T.LAMP_ON, var_values={0: light})


def _shown(instances: list) -> bool:
    """torch.py has put the light's part 711 among the body's scripts: it burns and the game has its thing."""
    from . import torch as T
    return any(row[0] == T.PART_AT and row[1] == T.PART for row in instances)


def with_parts(instances: list, body: int) -> list:
    """HOOK: ds/server.py, wire_instances, right after torch.with_parts. The same list unless a light burns the game's own
    way and ALTA_TORCH_GLOW or ALTA_TORCH_LANTERN=light adds a light to it. Never raises."""
    from . import quick_slots
    q = quick_slots.now()
    if q is None or q.torch is None:
        return instances
    try:
        key = q.key("light")
        if key != LANTERN:
            _forget()                                    # the lantern's sound goes along in every message while it is announced
        if not _shown(instances):
            return instances
        more = []
        if key == "torch" and glow():
            more.append(_lamp(GLOW_AT, glow_light(glow() == "shadow")))
        elif key == LANTERN and lantern() == "light":
            more.append(_lamp(LANTERN_LAMP_AT, lantern_light()))
        return sorted([*instances, *more], key=lambda row: row[0]) if more else instances
    except Exception as ex:  # noqa: BLE001 - the body comes first
        log.error("[TORCH] the second light is left out: %s: %s", type(ex).__name__, ex)
        return instances


def manager_values(torch, state: dict, values: dict, number) -> dict:
    """torch.Torch.live_state, script 225: with ALTA_TORCH_GLOW=shadow and the torch burning the game's own way the body
    casts no shadow of its own (READ DR_WeaponManager [52]). The same dict otherwise. Never raises."""
    try:
        if number is None or glow() != "shadow" or torch.slots.key("light") != "torch":
            return values
        from . import script_state, sim
        names = script_state.variable_names(sim.ADIC_RECORDS[225], 2)
        if state.get("var_members") != MANAGER_MEMBERS or len(names) <= CAST_SHADOW or names[CAST_SHADOW] != "Cast3pShadow":
            return values
        return {**values, CAST_SHADOW: False}
    except Exception as ex:  # noqa: BLE001 - the body comes first
        log.error("[TORCH] the body's own shadow stays: %s: %s", type(ex).__name__, ex)
        return values


def _forget() -> None:
    from . import producer
    from .weapons import _full
    if LANTERN_SOUND in producer.ANNOUNCED and producer.ANNOUNCED[LANTERN_SOUND] == producer.ds_asset_id(_full(SOUNDS[LANTERN])):
        del producer.ANNOUNCED[LANTERN_SOUND]


# ---- the burning time, while nothing else wears ---------------------------------------------------------------------------
def _life(key: str) -> float:
    from . import item_catalog
    try:
        return float(item_catalog.rows().get(key, {}).get("durability") or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _lefts(q) -> dict | None:
    """{thing's number: what is left}, on the slots of this join; None: the switch is off, or durability.py counts the wear
    (ALTA_DURABILITY)."""
    if not burning() or q is None or q._wear() is not None:
        return None
    return vars(q).setdefault(LEFTS, {})


def left_of(q, entity: int, key: str) -> float | None:
    """What is left of this light; None: nothing counts it here."""
    lefts, life = _lefts(q), _life(key)
    if lefts is None or not life:
        return None
    if entity not in lefts:
        row = vars(q).get("_worn", {}).get(entity)       # the slot's row of the saved game (quick_slots.load)
        lefts[entity] = min(life, max(0.0, float(row[0]))) if row else life
    return lefts[entity]


def burned_out(q) -> bool:
    """torch.Torch._broken, while the wear of things is off. False without ALTA_TORCH_BURN. Never raises."""
    try:
        row = q.held.get("light")
        left = left_of(q, row[0], row[1]) if row is not None else None
        return left is not None and left <= 0
    except Exception as ex:  # noqa: BLE001 - the key comes first
        log.error("[TORCH] what is left of the light is not known: %s: %s", type(ex).__name__, ex)
        return False


def burn(q, loss: float) -> bool:
    """torch.Torch._burn, once a second while lit and the wear of things is off: True = it has burned out just now.
    False without ALTA_TORCH_BURN. Never raises."""
    try:
        row = q.held.get("light")
        left = left_of(q, row[0], row[1]) if row is not None else None
        if left is None:
            return False
        life = _life(row[1])
        now = _lefts(q)[row[0]] = max(0.0, round(left - loss, 3))
        _to_row(q, row[0], now, life)
        if int(now) != int(left):                        # the whole number has changed: for a run to read in the log.
            # MEASURED (the test pins it): "torch: 99.9 of 100 left" 1 s after a whole torch is lit, "98.9" at 11 s, "97.9" at 21 s
            log.info("[TORCH] %s: %g of %g left", row[1], now, life)
        if 0 < now <= life * LOW < left:                 # OURS: nothing else shows what is left while nothing wears
            from . import quick_slots
            quick_slots.sign(f"Your {quick_slots.name_of(row[1]).lower()} is burning low.")
        return now <= 0
    except Exception as ex:  # noqa: BLE001 - the light comes first
        log.error("[TORCH] the light does not burn down: %s: %s", type(ex).__name__, ex)
        return False


def _to_row(q, entity: int, now: float, life: float) -> None:
    """quick_slots.dump writes `_worn` of the thing in a slot while durability.py is off: so it is saved with its slot."""
    if "_worn" not in vars(q):
        q._worn = {}                                     # the class's own dict is everybody's
    q._worn[entity] = [now, life]


def renumbered(q, old: int, new: int) -> None:
    """torch.Torch._own_thing: the light got a new number (its thing with script 1358). Nothing without ALTA_TORCH_BURN."""
    try:
        lefts = _lefts(q)
        if lefts is None or old == new:
            return
        key = q.key("light")
        left = left_of(q, old, key) if key else None
        lefts.pop(old, None)
        if left is not None:
            lefts[new] = left
            vars(q).get("_worn", {}).pop(old, None)
            if left < _life(key):
                _to_row(q, new, left, _life(key))
    except Exception as ex:  # noqa: BLE001 - the light comes first
        log.error("[TORCH] what is left did not go along to the new thing: %s: %s", type(ex).__name__, ex)


def _dump_burn(q) -> dict:
    """The lights in the BACKPACK that have burned for a while, by their slot there (the one in T is in the slots' own row)."""
    lefts = _lefts(q) or {}
    return {"bag": [[at, key, lefts[entity]] for at, (entity, key, _count) in sorted(q.bag.slots.items())
                    if entity in lefts and lefts[entity] < _life(key)]}


def _load_burn(q, saved) -> None:
    lefts = _lefts(q)
    rows = saved.get("bag") if isinstance(saved, dict) else None
    if lefts is None or not isinstance(rows, list):
        return
    for row in rows:
        try:
            at, key, left = int(row[0]), str(row[1]), float(row[2])
            entity, there, _count = q.bag.slots[at]
            if there == key and _life(key):
                lefts[entity] = min(_life(key), max(0.0, left))
        except Exception:  # noqa: BLE001 - a row nobody can use: that light is whole again
            continue


# ---- over a leave ---------------------------------------------------------------------------------------------------
def _due(q) -> int | None:
    """The light burned at the leave and this join has not lit it again YET -> the weapon slot that had made room (0: none).
    None: nothing is owed, or no longer: T was used in between (the torch's turn has moved on) or another light is in the slot."""
    owed, t, row = vars(q).get(DUE), q.torch, q.held.get("light")
    if owed is None or t is None or row is None or t._turn != owed[1] or row[0] != owed[2]:
        return None
    return owed[0]


def _dump(q) -> dict:
    """What is owed is written as burning: a leave or a save before the light is lit again must not forget it."""
    t = q.torch
    if t.lit:
        return {"lit": True, "before": int(t._before)}
    owed = _due(q)
    return {"lit": owed is not None, "before": int(owed or 0)}


def _load(q, saved) -> None:
    if not isinstance(saved, dict) or not saved.get("lit"):
        return
    try:
        before = int(saved.get("before") or 0)
    except (TypeError, ValueError):
        before = 0
    t, row = q.torch, q.held.get("light")
    if t is not None and row is not None:
        vars(q)[DUE] = (before, t._turn, row[0])
    q.world.at(q.world.clock + AFTER, lambda: _relight(q, before, TRIES))


def _over(q, why: str) -> None:
    """This join owes the light nothing more, and the log says why it is not lit."""
    vars(q).pop(DUE, None)
    log.info("[TORCH] it burned at the leave: not lit again (%s)", why)


def _relight(q, before: int, tries: int) -> None:
    """What the key T would do, without a word on the screen when it cannot be done."""
    try:
        t = q.torch
        if not q.here() or t is None:
            return                                       # the player has left: still owed (_dump), the next join lights it
        if t.lit or _due(q) is None:
            return _over(q, "the key or the slot was used first")
        if t._broken() or t._carries() or t._placing():
            return _over(q, "it is burned out, or the hands are taken")
        if t.why_not():                                  # not in the world yet, or down, or swimming
            if tries > 1:
                q.world.at(q.world.clock + AGAIN, lambda: _relight(q, before, tries - 1))
            elif q.world.player is not None:             # as a light that burns is put away then (torch.Torch._look)
                _over(q, "the hands cannot hold it")
            else:
                log.info("[TORCH] it burned at the leave: the player is not in the world yet, the next join lights it")
            return
        t.press()
        vars(q).pop(DUE, None)
        anim = t._anim()
        if t.lit and not t._before and before and anim is not None and anim.wanted == 0 and before in getattr(anim, "slots", ()):
            t._before = before                           # the weapon that had made room before the leave comes back with T
        log.info("[TORCH] it burned at the leave: %s", "lit again" if t.lit else "not lit again")
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[TORCH] it is not lit again: %s: %s", type(ex).__name__, ex)


def joined(server) -> None:
    """HOOK: ds/server.py, _join_progress, after world_save.player_made (the slots are back by then). Never raises."""
    try:
        _forget()                                        # what a join before left announced
        q = getattr(server, "quick_slots", None)
        if q is None or q.torch is None or not (rejoin() or burning()):
            return
        vars(q).pop(LEFTS, None)                         # counted anew from what the saved game has brought back
        from . import progress_save
        mine = progress_save.character_register(server) if getattr(server, "keeper", None) is not None else None
        if mine is None:
            if rejoin():                                 # a run without a saved game cannot show this switch: say so. Not a
                log.info("[TORCH] ALTA_TORCH_REJOIN: nothing of the character is kept in this run (no ALTA_SAVE), "
                            "so no light is lit again")
            return
        if mine is not None and burning() and q._wear() is None:
            progress_save.keep(mine, SAVED_BURN, lambda: _dump_burn(q), lambda saved: _load_burn(q, saved))
        if mine is not None and rejoin():
            progress_save.keep(mine, SAVED, lambda: _dump(q), lambda saved: _load(q, saved))
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[TORCH] the light is not kept over a leave: %s: %s", type(ex).__name__, ex)
