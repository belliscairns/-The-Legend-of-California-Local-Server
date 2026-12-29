"""The trail behind an arrow in flight, the player's and the Outlanders' (swarm of 26 December 2026, note 29: "no trails on arrows").

  ALTA_ARROW_TRAIL=1             both            ALTA_ARROW_TRAIL=mine | theirs         only one of them
Needs what puts the arrow itself into the world: ALTA_TRACER=arrow (tracer.py) for the player's, ALTA_OUTLANDER_ARROWS=fly
(outlanders.py) for theirs. Off: nothing is sent and nothing changes.

WHY THERE WAS NONE. MEASURED in the owner's session (respond-20261226-135852, sent.12.jsonl): both kinds of arrow do fly, moved about
every 1 to 4 frames by 80 to 280 units, 0.1 to 1 second long. But the thing that flies shows only a mesh (script 36). In the game
the trail is not part of the mesh.
READ (emulator_out/swarm4/game-side/reader/out):
- DR_Component_BasicProjectile (script 22) state 56 shows ProjectileData.TrailVFX from "Beam Start", the socket of the weapon it left,
  to "Beam End", the flying thing itself.
- TrailVFX is NS_Proj_Trail_Bow for DCR_Weapon_WoodenBow, DCR_Weapon_RecurveBow and DCR_AIAgent_Bow (all_DCR.txt). It has a
  number in the game's dictionary: 212. (NS_ArrowTrail is only in DR_AIArrowVisuals, which no recipe names: not used.)
- The socket: "barrel_end" for every weapon of the player (DR_PlayerWeapon_Firearm), "sound_default" for the bow man (DR_AI_Bow 101).
- When it ends. An arrow sticks (StickToTarget): on the ground Freeze is set 0.1 s after the hit (states 38 to 40), in a body
  AttachedToTarget at once (51), and either switches state 55, the trail, off.
- Spears, the kunai, the fire bomb and dynamite name no TrailVFX. Only the tomahawks have something, InAirVFX with NS_Tracer_Tomahawk
  at two sockets of their own mesh (state 60, part Proxy4): not built, it needs the mesh to be shown by script 22 too.

BUILT: barrel.py's streak, script 22 on a small helper that flies with the arrow. That form was SEEN for bullets (runs 015338 to
023120); new are only the effect 212 and the socket "sound_default". NOT SEEN with these. barrel.py's helper for loading an effect
beforehand (entity 9164) loads this one too, else the first trail of a game would be missing.
OURS: four helpers for all arrows; a helper that has to come from far away is moved first and shows its trail one message later, so
that no line is drawn across the land; it stays LINGERS seconds where the arrow ended, while what is left of the trail fades."""
from __future__ import annotations

import logging
import math

from . import barrel, own_shot
from . import producer as P
from .. import switches

log = logging.getLogger("ds.arrow_trail")

SWITCH, WORDS = "ALTA_ARROW_TRAIL", ("mine", "theirs")
NUMBERS = range(12100, 12104)
TRAIL = "/Game/Alta/VFX/Particles/Weapon/NS_Proj_Trail_Bow.NS_Proj_Trail_Bow"
MY_SOCKET, THEIR_SOCKET = "barrel_end", "sound_default"
FREEZES = 0.1                                        # READ: state 39
LINGERS, NEAR, SHORTEST = 1.0, 300.0, 0.05           # OURS: seconds, units, seconds
ASKS_AGAIN = 2.0                                     # OURS: seconds


def words() -> frozenset:
    said = switches.text(SWITCH).strip().lower()
    if switches.is_on(said):
        return frozenset(WORDS)
    return frozenset(w.strip() for w in said.split(",")) & frozenset(WORDS)


class Trail(barrel.Streak):
    """One helper. It waits at the player's bow, flies with an arrow, and lies where that ended until the trail has faded."""

    def __init__(self, world, number: int) -> None:
        super().__init__(world)
        self.number = number

    def follow(self, way, values: dict, began: float) -> None:
        """Flies `way`, which the arrow began at `began`."""
        self.turn += 1
        turn, self.way, self.began = self.turn, way, began
        entity = self.world.producer.entities[self.number]
        moved = entity.moved_frame if math.dist(entity.position, way.shown(0.0)) > NEAR else None
        if self.bits:
            self._say(0, {})

        def up() -> None:
            if self.turn != turn or self.world.clock - began >= self.way.seconds:
                return
            if self.sent.frame is None or entity.moved_frame == moved:
                self.world.at(self.world.clock, up)      # no message has carried "off", or its new place, yet
            else:
                self._say(barrel.FLIES, values)
        up()
        self._ends(way)

    def _ends(self, way) -> None:
        turn, end = self.turn, max(SHORTEST, way.seconds)

        def then(after: float, do) -> None:
            self.world.at(self.began + after, lambda: do() if self.turn == turn else None)

        def lands() -> None:
            if self.bits:
                self._say(barrel.LANDED, {**self.values, barrel.HIT: True})
        off = end
        if way.hit is None:                          # in the ground, a tree, a rock
            then(end, lands)
            off += FREEZES
        then(off, self._off)
        then(off + LINGERS, self.rest)

    def _off(self) -> None:
        if self.bits:
            self._say(0, {})

    def rest(self) -> None:
        self.way = None

    def cut(self, turn: int, way) -> None:
        """The arrow of that turn ends sooner than was thought: it meets the player."""
        if self.turn == turn and self.way is not None:
            self.turn += 1
            self.way = way
            if not self.bits:                        # it was not up yet: too short to be seen
                self.rest()
            else:
                self._ends(way)


class NoRoom(ValueError):
    pass


class Trails:
    """The helpers of one join. `combat` knows the bow in the hand and the place where it is held."""

    def __init__(self, combat) -> None:
        self.combat, self.world, self.producer = combat, combat.world, combat.world.producer
        self.helpers: list[Trail] = []
        self.again = 0.0                             # there was no room: asked again then
        self.dead = self.wanted = self.warm = False  # could not be made; an Outlander is about to shoot; the effect is loaded
        self.shown = 0

    def _idle(self) -> tuple:
        return own_shot.muzzle(self.combat), (self.combat.pitch, self.combat.yaw, 0.0)

    def make(self) -> bool:
        """The helpers come into the world, some frames apart."""
        if self.helpers or self.dead:
            return bool(self.helpers)
        if self.world.clock < self.again:
            return False
        try:
            self._add()
        except NoRoom as ex:                         # no fault: there may be room in a moment (until 27 December 2026 this was for good)
            log.log(logging.DEBUG if self.again else logging.WARNING, "[ARROW] no trails for now: %s", ex)
            self.again = self.world.clock + ASKS_AGAIN
            return False
        except Exception as ex:  # noqa: BLE001 - an arrow without a trail is better than no arrow
            log.warning("[ARROW] no trails: %s: %s", type(ex).__name__, ex)
            self.dead = True
            return False
        log.info("[ARROW] the helpers for the trails are in the world (entities %d to %d)", NUMBERS[0], NUMBERS[-1])
        return True

    def _add(self) -> None:
        from . import spawns, weapons
        weapons.recorded(barrel.BULLET)              # loads the game's dictionary
        world, producer = self.world, self.world.producer
        taken = [n for n in NUMBERS if n in producer.entities or n in getattr(world, "_numbers", ())]
        if taken:
            raise ValueError(f"the numbers {taken} are taken")
        bits = len(NUMBERS) * world.THING_BITS
        if world.room_bits is not None and world.used_bits(wild=False) + bits > world.room_bits:
            raise NoRoom("the messages have no room for them")
        frame = max(1, producer.frame_index + 1, getattr(world, "_last_scripted", 0))

        def build():
            helpers = [Trail(world, n) for n in NUMBERS]
            return helpers, [barrel.thing(h.number, frame + step * spawns.DS_FRAME_STEP, lambda h=h: h.place() or self._idle(),
                                          h.data, h.sent.changed) for step, h in enumerate(helpers, 1)]
        P.try_out(build()[1])                        # what is wrong with them shows here
        helpers, made = build()
        for entity in made:
            producer.add_entity(entity)
        if hasattr(world, "_last_scripted"):
            world._last_scripted = frame + len(made) * spawns.DS_FRAME_STEP
        if world.room_bits is not None:
            world.room_bits -= bits
        self.helpers = helpers

    def look(self) -> None:
        """With every input of the player: with a bow in his hand, or a bow man near, all is ready before an arrow flies."""
        from . import people, tracer
        if self.dead or (self.helpers and self.warm) or self.world.player is None:
            return
        anim = self.combat.anim
        bow = getattr(anim, "slots", {}).get(getattr(anim, "slot", 0)) in tracer.ARROWS and "mine" in words()
        if not self.wanted and "theirs" in words():  # not only when he draws: by then a stronghold may have filled the messages
            from .outlanders import is_one
            self.wanted = any(is_one(mind) for mind in getattr(getattr(self.combat, "bandits", None), "minds", {}).values())
        if (bow or self.wanted) and self.make():
            effect = people.number_of(TRAIL)
            self.warm = effect is None or barrel.of(self.combat)._warm_up(effect, frozenset(("flash",)))

    def fly(self, way, handle, socket: str, shooter: int, what: str):
        """-> (helper, its turn), by which the flight can be cut short; None: there is no trail."""
        from . import people
        from .animals import Vector
        from .inventory import AssetRef, EntityRef, StructOf
        effect, word = people.number_of(TRAIL), barrel._word(socket)
        if handle is None or effect is None or word is None or not self.make():
            return None
        one = min(self.helpers, key=lambda h: (h.bits != 0, h.way is not None, h.began))
        if not own_shot.there(self.world, [one.number]):
            return None                              # they came into the world with this very shot
        one.follow(way, {barrel.DATA: StructOf(barrel.PROJECTILE, barrel.PROJECTILE_MEMBERS, {barrel.TRAIL: AssetRef(effect)}),
                         barrel.SOCKET: P.Text(word), barrel.FROM: Vector(way.barrel), barrel.HANDLE: handle,
                         barrel.SHOOTER: EntityRef(shooter)}, self.world.clock)
        self.shown += 1
        log.info("[ARROW] a trail for %s (entity %d, %.2f s)", what, one.number, way.seconds)
        return one, one.turn


def of(combat) -> Trails:
    trails = getattr(combat, "arrow_trails", None)
    if trails is None or trails.producer is not combat.world.producer:
        trails = combat.arrow_trails = Trails(combat)
    return trails


def look(combat) -> None:
    """HOOK combat.Combat.feed_input. Never raises."""
    if not words():
        return
    try:
        of(combat).look()
    except Exception as ex:  # noqa: BLE001
        log.error("[ARROW] the trails could not be made ready: %s: %s", type(ex).__name__, ex)


def mine(combat, key: str, way) -> None:
    """HOOK tracer.Tracer._arrow: the player's arrow begins to fly. Never raises."""
    if "mine" not in words():
        return
    try:
        bow = barrel.of(combat)
        of(combat).fly(way, bow.mesh(), MY_SOCKET, bow.body(), "your " + key)
    except Exception as ex:  # noqa: BLE001
        log.error("[ARROW] your arrow has no trail: %s: %s", type(ex).__name__, ex)


def bow_of(entity):
    """The node of the bow in an Outlander's hands: his script names it itself (READ: MeshHandle, the variable people.py sends)."""
    from . import people
    gun = people.GUNS["bow"]
    holder = getattr(entity, "gunfire", None) or getattr(entity, "mover", None)
    for inst in getattr(holder, "instances", None) or ():
        if inst["script"] == gun.script:
            handle = (inst["state"].get("var_values") or {}).get(gun.handle)
            return handle if isinstance(handle, P.NodeHandle) else None
    return None


def draws(combat) -> None:
    """HOOK outlanders.Band.fire: one of them wants to shoot. Never raises."""
    if "theirs" not in words():
        return
    try:
        trails = of(combat)
        trails.wanted = True
        trails.look()
    except Exception as ex:  # noqa: BLE001
        log.error("[ARROW] the trails could not be made ready: %s: %s", type(ex).__name__, ex)


def theirs(combat, thing, way):
    """HOOK outlanders.Band._loose: his arrow begins to fly. -> what `ends` takes. Never raises."""
    if "theirs" not in words():
        return None
    try:
        return of(combat).fly(way, bow_of(thing.entity), THEIR_SOCKET, thing.number, "an Outlander's arrow")
    except Exception as ex:  # noqa: BLE001
        log.error("[ARROW] an Outlander's arrow has no trail: %s: %s", type(ex).__name__, ex)
        return None


def ends(trail, way) -> None:
    """HOOK outlanders.Band.lands: this arrow meets the player, so its way is shorter."""
    if trail is not None:
        trail[0].cut(trail[1], way)
