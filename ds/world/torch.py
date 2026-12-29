"""T: the torch or the lantern of the light slot in the left hand (24 December 2026). Needs ALTA_QUICK_SLOTS=1 (quick_slots.py).

The key, the conditions, the wear and the weapon that makes room work as soon as the slots are on. What the game is SHOWN is
ALTA_TORCH=pose,hand,real,light: each part by itself, all off by default, NONE SEEN in the game yet, the smallest first:
  pose     the left arm holds up something: the word "Torch" as LeftHandItem of script 9 (it always gets "Empty" there today)
  hand     the torch's mesh in the left hand: a second copy of script 450, the one that draws the gun (as throwing.py's "hand"). A copy
           of 450 has no rotation, so the torch may be held at a wrong angle. For the torch and the lantern. Not together with real
  real     the game's own way for the TORCH: its thing carries script 1358 and the body its part 711: mesh with its rotation,
           flame and arm come from the game's script. Takes the place of pose and hand for it
  light    with real: the part's own part 1684, one point light. Without this the torch burns but lights nothing up

READ (emulator_out/swarm4/game-side/reader/out/DR_ItemComponent_EquippedLight.txt, all_DCR.txt 44707 and 42980):
- Part 711 [3][4]: IA_Light (T) works while alive, not reviving, not carrying and not swimming. [16][17]: a press turns it over when the
  thing has durability left, else the message DurabilityErrorString. [7][18]: broken puts it away. [5]: so does swimming.
- [6]: LeftHandOccupied, LeftHandEntity of the weapon manager (225). [8][19][20]: a change to a weapon slot other than 0 and 3 (the pistol)
  puts the light away. DR_Component_WeaponManager: with the left hand taken only slot 3 or bare hands stay; the weapon comes back after.
- Root 1358 [5] to [9]: DurabilityLossPerSecondWhileLit, 0.1, taken off once a second. The torch has 100, the lantern 200.
- Its ActiveLightData, first light: a point light of 100000 with radius 1500, 3000 degrees, LF_FlickeringLight_dim, at (-39, 98, 91).
OURS: a torch that is lit at a leave is out at the next join; torch_more.py can light it again, behind its own switch.
The sound is torch_more.py's too, behind its own switch: the torch's loop has the number 1466 in the dictionary."""
from __future__ import annotations

import logging
import os

from .. import switches

log = logging.getLogger("ds.torch")

SWITCH, KNOWN = "ALTA_TORCH", ("pose", "hand", "real", "light")
KEY = 48                                                 # IA_Light, T@IMC_DefaultContext (input_actions.json)
ONE_HAND = (0, 3)                                        # weapon slots that leave the left hand free (READ)
LOSS, EVERY = 0.1, 1.0                                   # READ: durability a second, seconds between two looks
AGAIN = 0.25                                             # OURS: seconds until a light that found no room is tried again
_G, _A = "/Game/Alta/Gameplay/WorldObjects/", "/Game/Alta/Animations/1P/Systems/Lighting/"
LIGHTS = {"torch": ("Torch", _G + "Torch/SK_Gameplay_Torch_A_base", _A + "AGV_Torch_Prop_Default"),
          "weapon_lantern": ("Lantern", _G + "Lantern/SK_Gameplay_Lantern_A_base", _A + "AGV_Lantern_Prop_Default")}
# --- announced numbers, ANNOUNCING_NUMBERS.md ---
WORDS = {"weapon_l_socket": 19920, "Lantern": 19921}
ANIMATION, ANIMATION_MEMBERS, LEFT_HAND = 9, 67, 12      # script 9, LeftHandItem (body_anim.VAR)
MANAGER, MANAGER_MEMBERS, LEFT_ENTITY = 225, (45, 46), 17        # DR_Component_WeaponManager: LeftHandEntity (weapons._manager_state: both counts)
MESH_AT = 1905                                           # instance numbers on the body: 1900 to 1902 are bow.py's and gun_arms.py's
PART_AT, LAMP_AT = 1903, 1904
ROOT, ROOT_SHAPE, ROOT_ID = 1358, (5, 15), 3             # script on the torch, its shape, its instance there
# Bit 0: a copy its maker has linked (party_frame.py, SEEN). READ: mesh [1] and arm [2] stand below the condition [0], bit 1; flame below [9], 12.
PART, PART_SHAPE, PART_ON = 711, (15, 3), 1 << 0 | 1 << 1 | 1 << 2 | 1 << 12
LAMP, LAMP_SHAPE, LAMP_ON = 1684, (6, 1), 1 << 0 | 1 << 4         # [2] there is a light; bit 5 (a cone) stays off: a point light
MESH_PARAMS, LIGHT_SOURCE = (672, 16), (516, 21)         # STU_StaticMeshParams, STU_LightSource (record_numbers.py)
FLAME, FLAME_SOCKET, FLICKER = 3671, "VFX_Flame", 282    # NS_Fire_Torch, LF_FlickeringLight_dim


def shows() -> frozenset:
    said = switches.text(SWITCH).strip().lower().replace("+", ",").replace(" ", ",").split(",")
    want = frozenset(w for w in said if w in KNOWN)
    return want - {"light"} if "real" not in want else want


class Torch:
    def __init__(self, slots) -> None:
        self.slots, self.world, self.server = slots, slots.world, slots.server
        self.lit = False
        self._held: frozenset = frozenset((KEY,))        # a key that is down at the join was not pressed for this
        self._before = 0                                 # the weapon slot that made room
        self._turn = 0
        self._waits = False                              # it is lit, but there was no room to show it
        self._spare: int | None = None                   # the number it did not use then: each number comes only once

    # -- questions --
    def _anim(self):
        anim = getattr(self.server, "body_anim", None)
        return anim if hasattr(anim, "wanted") and hasattr(anim, "select") else None

    def why_not(self) -> str:
        health = getattr(self.world, "health", None)
        if self.world.player is None or (health is not None and (health.current <= 0 or getattr(health, "down", False))):
            return "You cannot do that now."
        if str(getattr(self.world.player, "movement_state", "")).startswith("Swim"):
            return "You cannot use a light while swimming."
        return ""

    def _carries(self) -> bool:
        """A log on the shoulder (timber.py). READ part 711 [3]: the key does nothing then, neither on nor off."""
        return getattr(getattr(self.server, "timber", None), "hand", None) is not None

    def _placing(self) -> bool:
        """OURS: something is being put up (build_menu.py), the keys are its own."""
        placing = getattr(getattr(self.server, "trade", None), "placing", None)
        return getattr(getattr(getattr(placing, "building", None), "menu", None), "shown", None) is not None

    def _broken(self) -> bool:
        wear, row = self.slots._wear(), self.slots.held.get("light")
        if wear is None:
            from . import torch_more                     # ALTA_TORCH_BURN: its own burning time; False without it
            return torch_more.burned_out(self.slots)
        return wear is not None and row is not None and not wear.usable(row[0], row[1])

    # -- the key --
    def feed_input(self, buttons, in_window: bool) -> None:
        held = frozenset(buttons) & {KEY}
        pressed, self._held = held - self._held, held
        try:
            self._look()
            if pressed and not in_window and not self._placing():
                self.press()
        except Exception as ex:  # noqa: BLE001 - a key must not end the server's reading
            log.error("[TORCH] the key could not be reckoned: %s: %s", type(ex).__name__, ex)

    def press(self) -> None:
        from .quick_slots import name_of, refuse
        if self._carries():
            return refuse("Put down what you carry first.")
        if self.lit:
            return self.out("T")
        why = self.why_not()
        if why:
            return refuse(why)
        if "light" not in self.slots.held:
            return refuse("There is no torch in its slot.")
        if self._broken():
            return refuse(f"Your {name_of(self.slots.key('light')).lower()} is burned out.")
        self._own_thing()
        self.lit, self._turn = True, self._turn + 1
        anim = self._anim()
        if anim is not None and anim.wanted not in ONE_HAND:
            self._before = anim.wanted
            anim.select(0)
        else:
            self._before = 0
        turn = self._turn
        self.world.at(self.world.clock + EVERY, lambda: self._burn(turn))
        if self._waits:
            self.world.at(self.world.clock + AGAIN, lambda: self._again(turn))
        log.info("[TORCH] %s in the left hand%s", self.slots.key("light"), ", not to be seen yet" if self._waits else "")
        self.slots.changed()

    def out(self, why: str, weapon_back: bool = True) -> None:
        if not self.lit:
            return
        self.lit, self._waits, self._turn = False, False, self._turn + 1
        anim, before, self._before = self._anim(), self._before, 0
        if weapon_back and before and anim is not None and anim.wanted == 0 and not self._carries():
            anim.select(before)                          # nothing happens when that slot is empty by now
        log.info("[TORCH] put away: %s", why)
        self.slots.changed()

    def _look(self) -> None:
        """What puts it away without the key."""
        if not self.lit:
            return
        anim = self._anim()
        if self.why_not():
            self.out("the hands cannot hold it", weapon_back=False)
        elif anim is not None and anim.wanted not in ONE_HAND:
            self.out("a weapon that takes both hands", weapon_back=False)

    def other(self, _old) -> None:
        """quick_slots.py: another light is in the slot, or none."""
        if self.lit:
            self.out("it left the slot")

    def _burn(self, turn: int) -> None:
        if turn != self._turn or not self.lit or not self.slots.here():
            return
        self._look()
        wear, row = self.slots._wear(), self.slots.held.get("light")
        if not self.lit or row is None:
            return
        from . import torch_more                         # ALTA_TORCH_BURN: its own burning time while nothing else wears
        if (wear is not None and (now := wear._row(row[0], row[1])) is not None and wear._lower(row[0], now, LOSS) <= 0) or (
                wear is None and torch_more.burn(self.slots, LOSS)):
            from .quick_slots import name_of, refuse
            refuse(f"Your {name_of(row[1]).lower()} is burned out.")
            self.out("burned out")
            return
        self.world.at(self.world.clock + EVERY, lambda: self._burn(turn))

    # -- what the game is shown --
    def _again(self, turn: int) -> None:
        """It is lit and there was no room to show it. MEASURED (note 46, 26 December 2026): the messages were full for the
        moment T was pressed in, had 3700 bits free seconds later, and the player stood there with empty hands for good."""
        if turn != self._turn or not self.lit or not self._waits or not self.slots.here() or "light" not in self.slots.held:
            return
        self._own_thing()
        if self._waits:
            self.world.at(self.world.clock + AGAIN, lambda: self._again(turn))
            return
        log.info("[TORCH] there is room now: %s is shown", self.slots.key("light"))
        self.slots.changed()

    def _number(self) -> int:
        """A new number, or the one that a try without room left over."""
        spare, self._spare = self._spare, None
        used = {row[0] for row in self.slots.bag.slots.values()} | self.slots.entities() | set(self.world.producer.entities)
        return spare if spare is not None and spare not in used else self.slots.number()

    def _own_thing(self) -> None:
        """`real`: the torch must have come into the game WITH its script 1358. One that came as a plain item gets a new number."""
        row, waited, self._waits = self.slots.held["light"], self._waits, False
        from . import torch_more                         # ALTA_TORCH_LANTERN: the lantern too; without it only the torch
        if "real" not in shows() or row[1] not in torch_more.real_keys() or row[0] in self.slots.bag.live or not self._fits():
            return
        (entity, key, count), number = row, None
        try:
            number = self._number()
            self.slots.bag.live[number] = lambda: self.scripts(number, key)
            self.slots.show({number: key})
        except Exception as ex:  # noqa: BLE001 - no room: it burns all the same, unseen until there is some (_again)
            self.slots.bag.live.pop(number, None)
            self._waits, self._spare = True, number
            if not waited:                               # said once, not at every try
                log.warning("[TORCH] it is not shown yet: %s: %s", type(ex).__name__, ex)
            return
        wear = self.slots._wear()
        if wear is not None and entity in wear.state:
            wear.state[number] = wear.state.pop(entity)
        self.slots.held["light"] = (number, key, count)  # the plain one leaves the game by itself (give._tidy)
        torch_more.renumbered(self.slots, entity, number)

    @staticmethod
    def _fits() -> bool:
        from .weapons import recorded
        for script, shape in ((ROOT, ROOT_SHAPE), (PART, PART_SHAPE), (LAMP, LAMP_SHAPE)):
            have = recorded(script)
            if have is None or (have.get("branch_bits"), have.get("var_members")) != shape:
                log.warning("[TORCH] script %d is recorded with another shape: ALTA_TORCH=real is left out", script)
                return False
        return True

    def _real(self) -> int | None:
        """The number of the torch when the game's own scripts show it now."""
        row = self.slots.held.get("light")
        return row[0] if (self.lit and "real" in shows() and row is not None and row[0] in self.slots.bag.live
                          and self.slots.shown(row[0])) else None

    def scripts(self, number: int, key: str = "torch") -> list:
        """The torch's own thing: the two scripts of every item, and DR_ItemComponent_EquippedLight."""
        from . import torch_more                         # ALTA_TORCH_LANTERN, ALTA_TORCH_SOUND: nothing changes without them
        if key != "torch":
            return torch_more.lantern_scripts(self, number, key)
        from .animals import Vector
        from .inventory import AssetRef, EntityRef, StructOf
        from .producer import NodeHandle, Text
        from .weapons import asset_number, dictionary_number, recorded
        base = self.slots.bag._instances("torch")
        body, word, mesh, graph = self.slots.giver.body_id, *LIGHTS["torch"]
        handle = NodeHandle(body, PART_AT, 1)
        lit = self._real() == number
        # The rotation is FRotator3f (pitch, yaw, roll), three bare numbers as a place is (npc.py).
        values = {0: StructOf(*MESH_PARAMS, {0: AssetRef(asset_number(mesh)), 9: Vector((90.0, 90.0, 0.0))}),
                  4: Text(dictionary_number(word)), 6: Text(dictionary_number(FLAME_SOCKET)), 9: AssetRef(asset_number(graph)),
                  10: AssetRef(FLAME), 12: LOSS, 13: EntityRef(body), 14: lit, **({7: handle, 8: handle} if lit else {})}
        values = torch_more.thing_values(values, key)
        return base + [{"id": ROOT_ID, "script": ROOT, "entry": 0, "interfaces": base[0]["interfaces"],
                        "state": dict(recorded(ROOT), branch_value=1, var_values=values)}]

    def with_parts(self, instances: list, body: int) -> list:
        """The body's scripts of this message, with the light's among them."""
        from .animals import Vector
        from .inventory import AssetRef, EntityRef, StructOf
        from .party_frame import Color
        from .weapons import BODY_SCRIPT, recorded
        number = self._real()
        have = next((i for i, net, _ in instances if net == BODY_SCRIPT), None)
        if have is None or not self.lit:
            return instances
        out = list(instances)
        if number is not None:
            source = number, ROOT_ID
            out.append((PART_AT, PART, dict(recorded(PART), link=(body, source, source), branch_value=PART_ON,
                                            var_values={1: EntityRef(number), 2: True})))
            from . import torch_more                     # ALTA_TORCH_LANTERN: the lantern has its own light; True without it
            if "light" in shows() and torch_more.torch_lamp(self.slots.key("light")):
                lamp = StructOf(*LIGHT_SOURCE, {0: Vector((-39.0, 98.0, 91.0)), 3: 100000.0, 4: Color(255, 255, 255), 5: 1500.0,
                                                6: 8000.0, 7: 6000.0, 10: 1.0, 11: 3000.0, 16: AssetRef(FLICKER)})
                out.append((LAMP_AT, LAMP, dict(recorded(LAMP), parent=PART_AT, branch_value=LAMP_ON, var_values={0: lamp})))
        elif "hand" in shows() and self._busy() is False:
            mesh = self._mesh(body, have)
            out += [mesh] if mesh else []
        return sorted(out, key=lambda row: row[0]) if len(out) > len(instances) else instances

    def _busy(self) -> bool:
        """READ part 711 state 0: the light is not shown while the weapon is reloaded or changed."""
        anim = self._anim()
        return anim is not None and (bool(getattr(anim, "reload", "")) or not getattr(anim, "ready", True))

    def _mesh(self, body: int, body_script: int):
        from .inventory import AssetRef
        from .producer import NodeHandle, Text
        from .weapons import BODY_SCENE_STATE, MESH_MEMBERS, MESH_SCRIPT, MESH_STATE, asset_number, recorded
        shape, light = recorded(MESH_SCRIPT), LIGHTS.get(self.slots.key("light"))
        if shape is None or shape.get("var_members") != MESH_MEMBERS or light is None:
            return None
        socket, mesh, graph = _word("weapon_l_socket"), asset_number(light[1]), asset_number(light[2])
        if None in (socket, mesh, graph):
            return None
        return MESH_AT, MESH_SCRIPT, dict(shape, branch_value=0, var_values={
            1: Text(socket), 4: NodeHandle(body, body_script, BODY_SCENE_STATE), 5: NodeHandle(body, MESH_AT, MESH_STATE),
            7: AssetRef(graph), 9: AssetRef(mesh)})

    def live_state(self, netid: int, state: dict) -> dict:
        """Script 9: what the left arm holds; script 225: whose thing that is."""
        from .inventory import EntityRef
        from .producer import Text
        want = shows()
        if netid == ANIMATION and state.get("var_members") == ANIMATION_MEMBERS and want & {"pose", "real"}:
            light = LIGHTS.get(self.slots.key("light")) if self.lit and not self._busy() else None
            if light is None or ("pose" not in want and self._real() is None):
                _unsay("Lantern")
                return state                             # body_anim.py has just said "Empty"
            word = _word(light[0])
            return dict(state, var_values={**(state.get("var_values") or {}), LEFT_HAND: Text(word)}) if word else state
        if netid == MANAGER and state.get("var_members") in MANAGER_MEMBERS and "real" in want:
            values, number = dict(state.get("var_values") or {}), self._real()
            values.pop(LEFT_ENTITY, None)
            if number is not None:
                values[LEFT_ENTITY] = EntityRef(number)
            from . import torch_more                     # ALTA_TORCH_GLOW=shadow: the same values without it
            return dict(state, var_values=torch_more.manager_values(self, state, values, number))
        return state


def _word(text: str) -> int | None:
    """A text's number; one of WORDS is announced from now on."""
    from . import producer
    from .weapons import dictionary_number
    number = dictionary_number(text)
    if number is None and text in WORDS and producer.ANNOUNCED.setdefault(WORDS[text], text) == text:
        number = WORDS[text]
    return number


def _unsay(text: str) -> None:
    from . import producer
    if producer.ANNOUNCED.get(WORDS[text]) == text:
        del producer.ANNOUNCED[WORDS[text]]


def with_parts(instances: list, body: int) -> list:
    """HOOK: ds/server.py, wire_instances: the same list unless a light is lit and ALTA_TORCH shows it. Never raises."""
    from . import quick_slots
    q = quick_slots.now()
    if q is None or q.torch is None:
        return instances
    try:
        if not q.torch.lit or "hand" not in shows():
            _unsay("weapon_l_socket")
        return q.torch.with_parts(instances, body)
    except Exception as ex:  # noqa: BLE001 - the body comes first
        log.error("[TORCH] the light in the hand is left out: %s: %s", type(ex).__name__, ex)
        return instances


def joined(slots) -> Torch:
    for text in WORDS:
        _unsay(text)
    return Torch(slots)
