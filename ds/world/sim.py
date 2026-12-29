"""The server's one world: the player, the things in it, and the game step that lets it change.

The live server (ds/server.py) calls step() before each world message. What the step or anything else changes here
(a thing added, moved, taken away; the player's health) goes to the game with the next message: every thing is an
Entity of the WorldStateProducer (ds/world/producer.py), and there is no second list beside it.

The real game's rules are server-only DeclareScript that is absent from the client, so the rules here are hand-built.
Collision is Box3D (FAltaPhysicsScene, VOXEL_TERRAIN.md), not Chaos; the heights the server knows are those the
player has walked on (body_report.HeightMap).

Wiring (project-status/05-entity-sync/ENTITY_MODEL.md, ENTITYSYNC_SPEC.md §5, NETCODE_SPEC
§2.9): the join seat is three entities -- a main-entity stub, a controller, and
the player body with its ~12 component tables. The NetId of each component class
is a u64 "DSAsset" hash in Alta.adic; the record INDEX is the wire NetId, but the
name->hash function is UNKNOWN (the adic's string records are localization/FName
keys, not class names), so every component NetId here is capture-gated (None)
until one real EntitySync burst reveals an index. See load_adic() below.

Confidence: loop/model HIGH; component NetIds + emit + collision capture-gated.
"""
from __future__ import annotations

import heapq
import logging
import math
import os
import struct
import time
from dataclasses import dataclass, field

from . import respawn
from .health import FallWatch, PlayerHealth
from .producer import WorldStateProducer, Entity, try_out
from .. import switches

log = logging.getLogger("ds.sim")

# Watchdog is 16 ms/frame = 62.5 Hz (NETCODE_SPEC §2.9 / §2.7: 16000e-6 s/frame;
# gap>30 frames & clientFrame>300 -> warning only). The previous 30 was wrong.
FRAME_MS = 16
TICK_HZ = 1000.0 / FRAME_MS  # == 62.5

# EEntitySyncMode (SEEN order at exe 0xd439038); the integer VALUES are UNKNOWN
# (capture-gated), so these ordinals are placeholders for the wire encoding.
SYNC_REMOTE = 0
SYNC_VIEWED = 1
SYNC_SIMULATED = 2

# Recipe references the seat points at (SEEN asset strings, ENTITY_MODEL §1).
PLAYER_BODY_RECIPE = "/Game/Alta/Gameplay/Player/DR_PlayerBody.DR_PlayerBody"
# Full path UNKNOWN; only the DR_MainEntity stem is SEEN.
MAIN_ENTITY_RECIPE = "DR_MainEntity"

# INFERRED in-bounds spawn XY from DT_PlayerSpawn doubles (ENTITY_MODEL §4).
# NOT a SEEN DT_PlayerSpawn row: the row struct is unversioned/unreadable, and
# the server does not need a specific row -- any pristine-terrain XY works and
# the client ground-traces Z. Z comes from approximate_ground_height().
SPAWN_XY = (87104.0, 115236.2)


@dataclass
class Component:
    """One component table on a seated entity. `class_name` is SEEN; `netid` is
    the wire NetId (an index into the Alta.adic table) and is capture-gated:
    None until a real burst reveals the u64 DSAsset hash's index."""
    class_name: str
    table_kind: str          # "key" | "sim" | "custom_chunk"
    netid: int | None = None  # capture-gated (ENTITY_MODEL §3.4)


@dataclass
class SeatEntity:
    """An entity the server seats on the client at join. Shape is RECOVERED;
    component NetIds and the on-wire encoding are capture-gated."""
    entity_id: int
    sync_mode: int
    recipe: str | None
    components: list[Component] = field(default_factory=list)
    transform: tuple[float, float, float] | None = None
    # Controller binding (SEEN field names, SM §1.3): the controller entity
    # drives the body's input. None on non-controller entities.
    controller_entity_id: int | None = None


def _c(class_name: str, table_kind: str) -> Component:
    return Component(class_name, table_kind)


# The player body's ~12 component tables (ENTITY_MODEL §1; exe offsets in that
# doc / MIN_DS_SIM §1.1). Each NetId stays None (capture-gated).
def _body_components() -> list[Component]:
    return [
        _c("Alta::FEntityId", "key"),                 # 0xd394748
        _c("FNSRecipeReference", "sim"),              # 0xd3fee80 -> PLAYER_BODY_RECIPE
        _c("FNativeSpawnPayload", "sim"),             # 0xd4165c0
        _c("FSimTransform", "sim"),                   # position; pair with FTeleportIndex
        _c("FTeleportIndex", "sim"),
        _c("FCharacterMovementConfig", "custom_chunk"),   # values UNKNOWN
        _c("FSharedMovementState", "custom_chunk"),       # @0xd7019b0 group
        _c("FMovementSimulationInput", "sim"),        # input uplink target
        _c("FPredictableMover", "sim"),               # client prediction
        # Box3D mover: FKinematicBody vs FRigidBody is UNKNOWN (MIN_DS_SIM M2).
        # FKinematicBody is the INFERRED choice for a kinematic player body.
        _c("FKinematicBody", "sim"),
        _c("FAnyVoxelInvoker", "sim"),                # terrain-wanting marker (+FRefCountColumn)
        _c("FReplicatedFromServer", "sim"),           # arrives as a server entity
        _c("FEntitySync", "sim"),                     # + FDSSyncEntityIdData
    ]


def build_join_seat(spawn_xyz: tuple[float, float, float]) -> list[SeatEntity]:
    """The 3-entity join seat the client expects (ENTITY_MODEL §1).

    (a) main-entity stub  -- Remote; the body's create-time MainEntity() must
        resolve (null-tolerance UNKNOWN, MIN_DS_SIM M1).
    (b) controller entity -- Remote; bound to the body so local input has a
        receiver (ControllerEntityId / InputSenders, SM §1.3).
    (c) player body       -- Simulated; the predicted local body.

    The voxel request row (FEntityVoxelRequestId) is NOT seated here: it is
    likely client-derived from FAnyVoxelInvoker (FVoxelInvokerDesireSimJob,
    ENTITY_MODEL §2), so the server emits only the invoker marker.
    """
    main = SeatEntity(
        entity_id=1,
        sync_mode=SYNC_REMOTE,
        recipe=MAIN_ENTITY_RECIPE,
        components=[_c("Alta::FEntityId", "key")],
    )
    controller = SeatEntity(
        entity_id=2,
        sync_mode=SYNC_REMOTE,
        recipe=None,
        components=[_c("Alta::FEntityId", "key"), _c("FControllerSync", "sim")],
        controller_entity_id=3,  # binds input to the body (entity 3)
    )
    body = SeatEntity(
        entity_id=3,
        sync_mode=SYNC_SIMULATED,
        recipe=PLAYER_BODY_RECIPE,
        components=_body_components(),
        transform=spawn_xyz,
    )
    return [main, controller, body]


# ---------------------------------------------------------------------------
# Alta.adic NetId dictionary (ENTITY_MODEL §3). The server MUST load the
# identical shipped file (runtime hash 733e17a0) so NetId indices line up.
# ---------------------------------------------------------------------------

# Populated by load_adic(); index == wire NetId. Empty until loaded so that
# import and the dry loop work even when Alta.adic is absent.
ADIC_RECORDS: list[int | str] = []


def load_adic(path: str) -> list[int | str]:
    """Parse a shipped Alta.adic into an index->value table (index == wire
    NetId). Returns the records list and also caches it in ADIC_RECORDS.

    Format (SEEN, round-trips the shipped file, SHA-256 matched in ENTITY_MODEL
    §3.1): magic 'DNLA', u32 version==2, 12 zero bytes, u32 count at +0x14,
    records from +0x18. tag 0 -> u64 LE DSAsset hash; tag 1 -> FString with an
    int32 length that INCLUDES the trailing NUL (len>0 ANSI, len<0 UTF-16LE).
    """
    global ADIC_RECORDS
    with open(path, "rb") as f:
        d = f.read()
    if d[:4] != b"DNLA":
        raise ValueError("not a NetId dictionary (bad magic)")
    if struct.unpack_from("<I", d, 4)[0] != 2:
        raise ValueError("unexpected adic version")
    count = struct.unpack_from("<I", d, 0x14)[0]  # 12281 for hash 733e17a0
    recs: list[int | str] = []
    p = 0x18
    while p < len(d):
        tag = d[p]; p += 1
        if tag == 0:
            recs.append(struct.unpack_from("<Q", d, p)[0]); p += 8
        elif tag == 1:
            ln = struct.unpack_from("<i", d, p)[0]; p += 4
            if ln >= 0:
                recs.append(d[p:p + ln - 1].decode("latin-1") if ln else ""); p += ln
            else:
                recs.append(d[p:p - 2 * ln - 2].decode("utf-16-le")); p += -2 * ln
        else:
            raise ValueError(f"bad adic tag {tag} at {p - 1}")
    if len(recs) != count:
        raise ValueError(f"adic record count mismatch: {len(recs)} != {count}")
    ADIC_RECORDS = recs
    return recs


def netid_for_index(i: int) -> int | str | None:
    """The dictionary value at wire NetId `i` (u64 DSAsset hash or FString),
    or None if the adic is not loaded / out of range."""
    if 0 <= i < len(ADIC_RECORDS):
        return ADIC_RECORDS[i]
    return None


def asset_of(i: int) -> int | None:
    """The 64-bit asset id a number stands for: from the shipped dictionary, or one this server announces itself."""
    from .producer import ANNOUNCED
    found = netid_for_index(i) if netid_for_index(i) is not None else ANNOUNCED.get(i)
    return found if isinstance(found, int) else None


def name_to_netid(name: str) -> int | None:
    """Wire NetId (Alta.adic index) of an asset path such as
    "/Game/Dir/Asset.Asset:SubObject", or None if the dictionary is not loaded or has no such record.

    READ 2026-12-21: a DSAsset record is the FNV-1a 64 hash of the UTF-16 path (low 48 bits) with the low 16
    bits of the sub-object name's hash on top (producer.ds_asset_id). Checked against the shipped file:
    "DR_PlayerBody.DR_PlayerBody:RootScript_Compiled" is record 976."""
    from .producer import ds_asset_id
    if not ADIC_RECORDS:
        return None
    try:
        return ADIC_RECORDS.index(ds_asset_id(name))
    except ValueError:
        return None


# The shipped dictionary. tools: emulator_out/recovered/tools/extract_adic.py writes it to
# alta-local-server/data/Alta.adic (git-ignored game data). ALTA_ADIC_PATH overrides. Loading is optional.
_LOCAL_ADIC = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                           "data", "Alta.adic")
DEFAULT_ADIC_PATH = switches.text("ALTA_ADIC_PATH") or (_LOCAL_ADIC if os.path.isfile(_LOCAL_ADIC) else "")


RESPAWN = 600.0                              # seconds of the world's clock after which a placed creature or person (an item
#                                              of ALTA_SPAWNS) that died stands again. OURS: the owner may name another number.
#                                              Only with a saved game (Simulation.placed_on); else it is back at the next join.


@dataclass
class Thing:
    """One thing in the world beside the player: a prop, a building, an animal, a person, an item on the ground.
    `number` is its entity number, the one the game knows it by. It is never given to another thing in the same game:
    the game may still have the old one."""
    number: int
    key: str                                 # which thing: a key of spawns.RECIPES (for items also of inventory.ITEMS)
    kind: str                                # prop, building, animal, npc or item
    entity: Entity                           # what goes to the game
    amount: int = 1                          # of an item
    health: float | None = None              # None: it cannot be hurt
    bits: int = 0                            # what it takes of every message at most (Simulation.bits_of)
    moves: bool = False                      # an animal or a person: told anew in every message (Simulation.moves)

    place = property(lambda self: self.entity.position)


class PlayerVitals:
    """The player's health. Not a copy: it reads the one PlayerHealth that the live server damages and sends to the
    game (health.py). What the player carries is Simulation.bag."""

    def __init__(self, entity_id: int, health: PlayerHealth) -> None:
        self.entity_id = entity_id
        self.health = health

    hp = property(lambda self: self.health.current)
    max_hp = property(lambda self: self.health.maximum)
    alive = property(lambda self: self.health.current > 0)
    deaths = property(lambda self: self.health.deaths)


def terrain_height(x: float, y: float) -> float:
    """Deterministic, dependency-free ground height (cm) for (x,y).

    A smooth pseudo-terrain so the world is not a flat plane. Replaces the
    flat 0.0 stub; still an APPROXIMATION (the real voxel surface is in the
    shipped data), but the client ground-traces under echo-accept anyway
    (MIN_DS_SIM §2.3), so an authored height here is what the server needs.
    """
    import math
    return (200.0 * math.sin(x / 4000.0) * math.cos(y / 4000.0)
            + 60.0 * math.sin((x + y) / 1500.0))


class Simulation:
    """The server's one world. The live server (ds/server.py) uses this same player: `player` is the very Entity
    whose buckets and script data go to the game (adopt_body), `health` is the health the game is told, and
    `player.position` follows what the game reports (player_moved). `things` is everything else that is in it, `bag`
    what the player carries."""

    FIRST_THING = 100                    # 1 main entity, 2 controller, 3 body, 59 to 76 the backpack and what is in it

    def __init__(self, producer: WorldStateProducer | None = None,
                 adic_path: str | None = None, health: PlayerHealth | None = None):
        self.health = health or PlayerHealth()
        self.health.on_died, self.health.on_respawn = self._player_died, self.respawn      # ALTA_PLAYER_DEATH, ALTA_RESPAWN
        # a fall is a hurt like any other (hurt_door.py); `hurt` is looked up each time, so who replaces it sees the falls too
        self.health.door = lambda amount, why, kind, now=None: self.hurt(amount, why, kind, now)
        self.respawns = 0                                      # goes up with every respawn: the body has to be moved
        self.start: tuple[float, float, float] | None = None   # where the live body is placed; None: SPAWN_XY
        self.heights = None                                    # body_report.HeightMap: heights really walked on
        self.producer = producer or WorldStateProducer()
        self.tick = 0
        self.player: Entity | None = None
        self.seat: list[SeatEntity] = []
        self.vitals: PlayerVitals | None = None
        self.new_game()
        # Optional, guarded: load the NetId dictionary if a path is available.
        path = adic_path or DEFAULT_ADIC_PATH
        if path and os.path.isfile(path):
            try:
                recs = load_adic(path)
                log.info("[M4] loaded Alta.adic: %d NetIds (index == wire NetId)", len(recs))
            except Exception as e:  # noqa: BLE001 -- keep the dry loop runnable
                log.warning("[M4] Alta.adic load failed (%s); NetIds stay capture-gated", e)
        else:
            log.info("[M4] Alta.adic not loaded; NetIds capture-gated (set ALTA_ADIC_PATH)")

    # A world that is kept over the joins (ALTA_WORLD_START, ds/world/kept.py World) has other values here. In this one a
    # thing dates itself in the connection's frames, and what lives goes by the world's one clock.
    kept = False
    frames_ahead = 0                                           # the world's frame less the connection's
    life_clock = property(lambda self: self.clock)             # the seconds what lives (life.py) goes by

    def new_game(self) -> None:
        """An empty world for the next game that connects: no things, nothing planned, the clock at 0.
        Two halves since 23 December 2026 (world start split): what is the world's and what is the player's. Today both
        are made anew at every join; a world that is kept over a join (PLAN step 6) will call only the second."""
        self.new_world()
        self.new_player()

    def new_world(self) -> None:
        """The world's half: its things, what lives in it, its clock, what is planned, the numbers it gave out."""
        self.things: dict[int, Thing] = {}
        self.room_bits: int | None = None                      # what the messages have room for (None: no limit), see set_room
        self.message_bits: int | None = None                   # the most one message holds, for thing_room (None: not known)
        self.carried_bits: int | None = None                   # how much of it is taken off for things carried (give.py)
        self.life = None                                       # life.Life: what lives here by itself (ALTA_WILDLIFE)
        self.clock = 0.0                                       # seconds this world has run
        from . import daynight
        daynight.new_world(self)                               # day_shift, moon: which time of day it is (habitat.now)
        self.weather = None                                    # weather.Weather, made at the first question (ALTA_WEATHER)
        self._plans: list[tuple] = []                          # (when, order, what to do), a heap
        self._planned = 0
        self._numbers: set[int] = set()                        # every number a thing of this game has had
        self._last_scripted = 0                                # frame of the newest thing that brought script data
        # What ALTA_SPAWNS placed, by the item's own text ("bandit_bow+@1700,300,0,180"; "#2" for a twin): so that its
        # health and its death can be saved without a thing's number. Off (and nothing of it runs) without a saved game.
        self.placed_on = False
        self.placed: dict[str, int] = {}                       # the item's text -> the number of its thing in this game
        self.fallen: dict[str, float] = {}                     # the item's text -> the clock at which it died
        self._placed_spawns: dict[str, object] = {}            # the item's text -> its spawns.Spawn, to stand it again
        self._placed_saved: dict[str, dict] = {}               # what the file said, until the item is planned

    def new_player(self) -> None:
        """The player's half: what belongs to the one game that is connected."""
        self._died: list = []                                  # on_player_died: who asked did so for a join that is over
        self.bag = None                                        # inventory.Bag when the server sends one (ALTA_BAG)
        self._died: list = []                                  # on_player_died: who wants to know. Each join says so anew (gameplay.py)
        self.reports = 0                                       # how often the game said where the body is
        self.reported_at = 0.0                                 # and when it last did (`clock`)
        self.trail = respawn.Trail()                           # where the player walked: they wake up there after dying
        self.move_body = None                                  # tells the game to put the body at a place (the server sets it)
        self._put_there: list | None = None                    # [place, when, how often again]: see _falls_through

    def spawn_player(self, entity_id: int = 3) -> Entity:
        # Seat the recovered 3-entity join model (main stub, controller, body).
        # Body entity_id is 3 to match build_join_seat()'s controller binding.
        x, y, z = self.spawn_point()
        self.seat = build_join_seat((x, y, z))
        # The producer still tracks the live body as a producer.Entity so the
        # existing emit path is unchanged (producer NetId fill is capture-gated).
        self.player = Entity(entity_id=entity_id, archetype="Player",
                             position=(x, y, z))
        self.producer.add_entity(self.player)
        self.health.new_join()
        self.vitals = PlayerVitals(entity_id, self.health)
        log.info("[M4] seated %d entities (body=%d @%s), hp=%.0f",
                 len(self.seat), entity_id, self.player.position, self.vitals.hp)
        return self.player

    come_in_at: tuple[float, float, float] | None = None       # a saved place to come in at (persistence.py), for this join

    def start_place(self) -> tuple[float, float, float]:
        """Where a new character begins; also where the player wakes up when nothing else fits."""
        return self.start or (*SPAWN_XY, self.approximate_ground_height(*SPAWN_XY))

    def spawn_point(self) -> tuple[float, float, float]:
        """Where this join begins."""
        return self.come_in_at or self.start_place()

    def adopt_body(self, body: Entity, producer: WorldStateProducer) -> None:
        """The body that goes to the game IS the player from here on, in place of the one made at join."""
        body.position = self.player.position if self.player is not None else self.spawn_point()
        self.player, self.producer = body, producer
        if self.vitals is None:
            self.vitals = PlayerVitals(body.entity_id, self.health)
        self.vitals.entity_id = body.entity_id

    def player_moved(self, location, known: bool = True) -> None:
        """Where the game says the body is (0,0,0 = it does not know yet): position, falls and their damage.
        known=False: the height may be wrong, a crouch or a change of view is under way: no place to wake up at."""
        location = tuple(location)
        if self.player is not None and self._put_there is not None and self._falls_through(location):
            return
        if self.player is not None and location != (0.0, 0.0, 0.0):
            self.player.position = location
            self.reports += 1
            self.reported_at = self.clock
            if self.come_in_at and math.dist(location, self.come_in_at) < 1.0:
                known = False                            # it hangs where it was put until the ground is loaded
            if not known:
                self.trail.wait(self.clock)
            elif self.trail.feed(location, self.clock, up=self.health.current > 0):
                log.info("[RESPAWN] point %d of the trail at %.0f, %.0f, %.0f", len(self.trail.points),
                         *self.trail.points[-1])
        self.health.feed_location(location)

    def move_player(self, place) -> bool:
        """The server puts the player at `place` (x, y, height of the feet): the game is told with a new TeleportIndex
        (body_report.BodyTracker.jump), and for the server the player is there at once. False: not possible right now."""
        place = tuple(float(v) for v in place)
        if self.player is None or self.move_body is None or not self.move_body(place):
            return False
        self.player.position = place
        self.trail.wait(self.clock, place)
        self.health.falls = FallWatch()                        # the way there is no fall
        self._put_there = [place, self.clock, 0]
        return True

    # SEEN 24 December 2026 (runs 042855, 043133, and the same in four runs of the day before the join): put down far away, the
    # player sometimes falls through the ground and dies of it. SEEN run 043600: put back 20 times at the same height does not help,
    # the picture is one from just under the ground. An outpost's levelled ground lies higher than the height map says there. So
    # each time they are put back a little higher.
    THROUGH, THROUGH_SECONDS, THROUGH_TIMES, THROUGH_LIFT = 600.0, 60.0, 20, 50.0     # OURS: so far under the place and the land; so long

    def _falls_through(self, location) -> bool:
        """The server put the player somewhere and they fall through the ground there: they are put back, each time higher."""
        place, since, times = self._put_there
        if self.clock - since > self.THROUGH_SECONDS or math.dist(location[:2], place[:2]) > 2000.0:
            if location != (0.0, 0.0, 0.0):
                self._put_there = None                         # over, or they walked away
            return False
        if location == (0.0, 0.0, 0.0) or self.health.current <= 0 or location[2] > place[2] - self.THROUGH:
            return False
        from . import terrain
        land = terrain.land()
        ground = land.at(*location[:2]) if land is not None else None
        if ground is None or location[2] > ground - self.THROUGH / 2 or times >= self.THROUGH_TIMES:
            return False                                       # a real way down, a cellar, or it does not help
        lift = self.THROUGH_LIFT * (times + 1)
        if not self.move_player((place[0], place[1], place[2] + lift)):
            return False
        self._put_there = [place, since, times + 1]
        log.info("[WORLD] the player fell through the ground: put back %.0f higher (%d)", lift, times + 1)
        return True

    def approximate_ground_height(self, x: float, y: float) -> float:
        """Server-authored ground so the player doesn't fall through voxels.
        Now delegates to the deterministic terrain_height() field (was a flat
        0.0 stub). Under echo-accept the client ground-traces anyway
        (MIN_DS_SIM §2.3); this gives the authoritative Z a real shape."""
        if self.start is not None:               # the real map: a height walked on there, or the start's own
            known = self.heights.at(x, y) if self.heights is not None else None
            return self.start[2] if known is None else known
        return terrain_height(x, y)

    # --- things that come, move and go -----------------------------------------
    # What one thing takes of every message at most. MEASURED: 723 bits when it is turned (move_thing can turn any of
    # them; 519 when not), 200 more when it has a size of its own.
    THING_BITS, SCALE_BITS = 730, 200

    @staticmethod
    def moves(spawn) -> bool:
        """Every message says which moment of its clip it is in: it is never quiet."""
        from . import animals, people, spawns
        return bool(people.posed(spawn) or spawn.ds and animals.posed(spawns.RECIPES[spawn.recipe]))

    @classmethod
    def bits_of(cls, spawn) -> int:
        from . import people                                   # animals.POSE_BITS is the same number
        return cls.THING_BITS + (cls.SCALE_BITS if spawn.scale else 0) + (people.POSE_BITS if cls.moves(spawn) else 0)

    # ALTA_WORLD_SHARE: the things take turns, and of the player's own data what does not fit goes with the next message
    # (producer._fit). So what is due does not have to fit in ONE message. It had to until 27 December 2026: the player's own
    # data was taken off one message and only the rest was doubled. MEASURED in run 20261226-232043: a full backpack and the
    # window of a box left 6,340 of 182,784 bits, so no thing, no item and no animal was let in (bugs 60, 61, 64), while the
    # messages were mostly 50,000 bits.
    SHARE_ROOM = 2                           # OURS: the player's own data and all things together take so many messages at most
    # The things alone: their records and those of the player's own entities fit in ONE message that carries no script data, so
    # whatever moves can be told in every such message. OURS, MEASURED offline 27 December: 78 entities of the player's own with a
    # full backpack take 23,000 bits of records, 20 more come with a window. Who carries little has more, as before that day: twice
    # what one message has left beside the player's own data. That shrinks twice as fast as room_bits: animals and the
    # pieces of a ranch, which make room by thing_room, are gone before what one takes finds none.
    OWN_RECORDS_BITS = 33_000

    # ALTA_ROOM_WAITS: nothing is refused in normal play, what does not fit in a message waits (producer._fit). There is still an end, and it is
    # there for SPEED, not because a message is full: one goes out every 33 ms and everything in the world is looked at for each. MEASURED
    # 28 December 2026, the server's whole work for one message: 14 ms with 328 things, 21 with 553, 25 with 628 (one in twenty 33). So OURS:
    # three messages' worth, which is some 550 things beside a full backpack (MEASURED: 81 at the owner's stronghold).
    WAITS_ROOM = 3

    def set_room(self, message_bits: int, own: int) -> None:
        """How much there is room for: a message holds `message_bits`, `own` is what the player's own data takes when all of
        it is due (server.ROOM_FOR_GROWTH with it). What comes later is taken off room_bits by whoever brings it."""
        self.message_bits = message_bits
        messages = self.WAITS_ROOM if self.producer.waits else self.SHARE_ROOM if self.producer.share else 1
        self.room_bits = max(0, message_bits * messages - own)

    @property
    def thing_room(self) -> int | None:
        """The room there is for things (those that are there counted in: used_bits). Without ALTA_WORLD_SHARE it is room_bits, and with
        ALTA_ROOM_WAITS too."""
        return self.room_bits if self.producer.waits else self.near_room

    @property
    def near_room(self) -> int | None:
        """What one message holds of things that all have something new in it: the records of the player's own are off already."""
        if self.producer.waits and None not in (self.room_bits, self.message_bits):      # room_bits is more messages here: not to be reckoned with
            return min(self.room_bits, max(self.message_bits // 2, self.message_bits - self.OWN_RECORDS_BITS))
        if self.room_bits is None or self.message_bits is None or not self.producer.share:
            return self.room_bits
        return min(self.room_bits, max(self.message_bits // 2, self.message_bits - self.OWN_RECORDS_BITS,
                                       self.SHARE_ROOM * (self.room_bits - self.message_bits)))

    def free_for_life(self, but=(), moving: bool = True) -> float:
        """The bits that are free for what the server chooses by itself: wild animals, more guards, a line-up. `but`: numbers that make way
        and do not count; `moving`: it is for what moves. Without ALTA_ROOM_WAITS all things share near_room. With it a thing that stands still
        takes nothing of a message once the game has it, so 250 walls must not keep the animals away: what moves has near_room to itself,
        and only the end of the whole world (thing_room) counts the rest."""
        if self.room_bits is None:
            return math.inf
        but = frozenset(but)
        others = [t for n, t in self.things.items() if n not in but]
        whole = sum(t.bits for t in others)
        if not self.producer.waits:
            return self.near_room - whole
        free = self.thing_room - whole
        return min(free, self.near_room - sum(t.bits for t in others if t.moves)) if moving else free

    def wild_numbers(self) -> tuple:
        """The wild animals the game has: they make way by themselves (interest.py)."""
        return tuple(self.life.interest.numbers.values()) if self.life is not None else ()

    def used_bits(self, wild: bool = True) -> int:
        """What the things take of the room. `wild` False: without the animals that make room by themselves (interest.py)."""
        shown = () if wild else self.wild_numbers()
        return sum(thing.bits for thing in self.things.values()) - sum(self.things[n].bits for n in shown if n in self.things)

    def add_thing(self, spawn, *, amount: int = 1, health: float | None = None) -> Thing:
        """Put a thing in the world (`spawn`: spawns.Spawn); the game gets it with the next message. Raises when it
        cannot be made: everything it will send is written once here, not first in the middle of a message."""
        from . import give, prompts, spawns
        spawn = prompts.dress(spawn)         # ALTA_PROMPTS: the button of a thing one can use
        if amount < 1 or (health is not None and not health > 0):
            raise ValueError("a thing needs an amount of at least 1 and, if it has health, more than 0")
        if self.room_bits is not None and self.used_bits() + self.bits_of(spawn) > self.thing_room:
            raise ValueError(f"there is no room for another thing beside the {len(self.things)} in the world")
        frame = max(1, self.producer.frame_index + 1)
        if spawn.ds:                         # two things with script data come a few frames apart, see build_entities
            frame = max(frame, self._last_scripted)
        step = spawns.fill_step(self.producer.frame_index - getattr(self, "frames_ahead", 0))    # of THIS game's stay: kept.py dates ahead

        def build():
            return spawns.build_entities([spawn], first_id=self.FIRST_THING, appear_frame=frame, step=step,
                                         taken=(1, 2, 3, *give.GIVEN_IDS, *self.producer.entities, *self._numbers))[0]
        try_out([build()])
        entity = build()
        entity.shares = True
        if spawn.ds:
            self._last_scripted = entity.appear_frame
        self._numbers.add(entity.entity_id)
        recipe = spawns.RECIPES[spawn.recipe]
        thing = Thing(entity.entity_id, spawn.recipe, recipe.kind, entity, amount, health, self.bits_of(spawn), self.moves(spawn))
        thing.spawn = spawn                  # what it was made from: build_far.py makes it again
        self.things[thing.number] = thing
        self.producer.add_entity(entity)
        log.info("[WORLD] + %s (entity %d) at %s%s", thing.key, thing.number, ",".join("%.0f" % v for v in thing.place),
                 ", with script data" if entity.ds_data else "")
        return thing

    def move_thing(self, number: int, place, yaw: float | None = None) -> None:
        """Put a thing somewhere else; `yaw` None leaves its direction. KeyError: there is no such thing."""
        from . import spawns
        spawns.put(self.things[number].entity, place, yaw, max(1, self.producer.frame_index + 1))

    def remove_thing(self, number: int, slowly: bool = False) -> bool:
        """Take a thing out of the world; `slowly`: the game keeps it for 20 more frames. False: it is not there."""
        thing = self.things.pop(number, None)
        if thing is None:
            return False
        self.producer.remove_entity(number, delay=slowly)
        log.info("[WORLD] - %s (entity %d)", thing.key, number)
        return True

    def plan_thing(self, spawn, placed: str | None = None) -> None:
        """Add a thing at its time (spawn.after, seconds of this world) and take it away at its time (spawn.until).
        `placed`: its name among what ALTA_SPAWNS placed (placed_key), None: it is not kept. One that the file says died
        less than RESPAWN seconds ago comes when that time is over; one that was hurt has the health it had."""
        def come():
            thing = self.add_thing(spawn)
            if placed is not None:
                self._stands(placed, thing)
            if spawn.until is not None:
                self.at(spawn.until, lambda: self.remove_thing(thing.number))
        wait = self._dead_for_how_long(placed) if placed is not None else 0.0
        if wait > 0:
            self.fallen[placed] = self.clock + wait - RESPAWN
            self.at(self.clock + wait, lambda: self._stand_again(placed))
            log.info("[WORLD] %s died %.0f s ago: it stands again in %.0f s", placed, RESPAWN - wait, wait)
        elif spawn.after > self.clock:
            self.at(spawn.after, come)
        else:
            come()

    # --- what ALTA_SPAWNS placed: its health and its death are kept (world start split, step 5d) ---
    def placed_key(self, item: str, spawn) -> str | None:
        """The name a placed thing is kept by: the item's own text, "#2" for a second one with the same text. None: it is
        not kept (no saved game; or it comes and goes by the clock, "~5-12")."""
        if not self.placed_on or spawn.after > 0 or spawn.until is not None:
            return None
        key, n = item.strip(), 1
        while key in self._placed_spawns:
            n, key = n + 1, f"{item.strip()}#{n + 1}"
        self._placed_spawns[key] = spawn
        return key

    def _dead_for_how_long(self, key: str) -> float:
        """Seconds until a placed thing that the file calls dead stands again; 0: it stands now."""
        try:
            saved = self._placed_saved.get(key) or {}
            dead_for = float(saved["dead_for"]) if "dead_for" in saved else None
        except (TypeError, ValueError):
            dead_for = None
        if dead_for is None or not 0.0 <= dead_for < RESPAWN:
            return 0.0
        self._placed_saved.pop(key, None)
        return RESPAWN - dead_for

    def _stands(self, key: str, thing: Thing) -> None:
        self.placed[key] = thing.number
        self.fallen.pop(key, None)
        saved = self._placed_saved.pop(key, None) or {}
        try:
            if "health" in saved and float(saved["health"]) > 0:
                thing.health = float(saved["health"])
        except (TypeError, ValueError):
            pass

    def thing_died(self, number: int) -> None:
        """combat.py says so when somebody dies. A placed one stands again RESPAWN seconds later. Never raises."""
        if not self.placed_on:
            return
        key = next((k for k, n in self.placed.items() if n == number and k not in self.fallen), None)
        if key is not None:
            self.fallen[key] = self.clock
            self.at(self.clock + RESPAWN, lambda: self._stand_again(key))

    def _stand_again(self, key: str) -> None:
        died, spawn = self.fallen.get(key), self._placed_spawns.get(key)
        if died is None or spawn is None or self.clock < died + RESPAWN - 1e-6:
            return                                             # it stands, or it died again since
        if self.placed.get(key) in self.things:                # the body still lies there
            self.at(self.clock + 30.0, lambda: self._stand_again(key))
            return
        self._stands(key, self.add_thing(spawn))               # no room: it is logged (step) and it is back at the next join

    def placed_state(self) -> dict:
        """For the save, the WORLD's part "placed": {the item's text: {"dead_for": seconds} or {"health": what is left}}.
        One that stands unhurt has no row. Seconds since, never a time of the clock; never a thing's number."""
        out = {key: {"dead_for": round(max(0.0, self.clock - died), 1)} for key, died in self.fallen.items()}
        for key, number in self.placed.items():
            thing = self.things.get(number)
            if key not in out and thing is not None and thing.health is not None and thing.health > 0:
                out[key] = {"health": round(float(thing.health), 2)}
        # What the file holds for an item that was not placed in this game (another ALTA_SPAWNS for one run): it stays, so
        # that the dead one is still dead and the hurt one still hurt when its item is back. The dead wait on with the clock.
        for key, row in self._placed_saved.items():
            if key in out or key in self.placed:
                continue
            try:
                if "dead_for" in row:
                    dead_for = float(row["dead_for"]) + self.clock
                    if 0.0 <= dead_for < RESPAWN:
                        out[key] = {"dead_for": round(dead_for, 1)}
                elif "health" in row and float(row["health"]) > 0:
                    out[key] = {"health": round(float(row["health"]), 2)}
            except (TypeError, ValueError):
                continue
        return out

    def placed_back(self, saved) -> None:
        """What placed_state gave, before the items of ALTA_SPAWNS are planned (plan_thing reads it)."""
        if not isinstance(saved, dict):
            raise ValueError("no rows of placed things")
        self._placed_saved = {str(k): dict(v) for k, v in saved.items() if isinstance(v, dict)}

    # --- the game step ---------------------------------------------------------
    def at(self, when: float, do) -> None:
        """Do something in the step that reaches this time of the world's clock."""
        self._planned += 1
        heapq.heappush(self._plans, (when, self._planned, do))

    def step(self, dt: float) -> None:
        """One game step: `dt` seconds go by, and what was planned for them happens, in order. One plan that fails
        is logged and does not stop the others."""
        self.tick += 1
        self.clock += max(0.0, dt)
        due = []
        while self._plans and self._plans[0][0] <= self.clock:
            due.append(heapq.heappop(self._plans)[2])
        for do in due:
            try:
                do()
            except Exception as ex:  # noqa: BLE001 - whatever is wrong with one plan
                log.error("[WORLD] something planned for %.1f s could not be done: %s: %s", self.clock,
                          type(ex).__name__, ex)
        if self.life is not None:
            self.life.step()

    # --- health ------------------------------------------------------------
    def hurt(self, amount: float, why: str, kind: str = "world", now: float | None = None) -> float:
        """THE door for hurting the player: everybody who takes health off them calls this. `why` is for the log,
        `kind` (a key of hurt_door.KINDS: bullet, arrow, blow, bite, blast, fire, fall, hunger, command ...) decides
        whether the worn clothing counts. Returns the health that is left."""
        from . import hurt_door
        return hurt_door.through(self, amount, why, kind, now)

    def apply_damage(self, amount: float, why: str = "the world", kind: str = "world") -> float:
        """The old door, kept for its callers: nothing before a player is in or after they are down, then `hurt`.
        Who names no kind is "world": clothing counts, as it always did here once gameplay.py had joined.
        Clamps at 0 and triggers death. Returns hp."""
        if self.vitals is None or not self.vitals.alive:
            return 0.0
        if amount < 0:
            raise ValueError("damage must be >= 0; use heal() to add hp")
        self.hurt(amount, why, kind)
        return self.vitals.hp

    def heal(self, amount: float) -> float:
        if self.vitals is None or not self.vitals.alive or amount < 0:
            return self.vitals.hp if self.vitals else 0.0
        self.health.heal(amount)
        return self.vitals.hp

    def on_player_died(self, do) -> None:
        """`do()` is called once each time the player dies (ALTA_PLAYER_DEATH), at the moment health reaches 0."""
        self._died.append(do)

    def _player_died(self) -> None:
        for do in list(self._died):
            try:
                do()
            except Exception as ex:  # noqa: BLE001 - one listener that fails does not stop the others
                log.error("[WORLD] a listener to the player's death failed: %s: %s", type(ex).__name__, ex)

    def respawn(self) -> None:
        """The player who died wakes up with full health, at the place the rule gives (respawn.py)."""
        self.health.restore()
        self.respawns += 1
        if self.player is None:
            return
        body, (place, what) = self.player.position, self.wakes_up_at()
        self.health.injury.woke(time.monotonic())
        if self.move_body is None:                             # no game that could be told: only the server's own books
            self.player.position = place
        elif math.dist(body, place) < respawn.SAME_PLACE:
            log.info("[RESPAWN] gets up on the spot, it is %s", what)
        elif self.move_player(place):
            log.info("[RESPAWN] wakes up %.0f m from the body: %s", math.dist(body, place) / 100.0, what)
        else:
            log.warning("[RESPAWN] gets up on the spot: the game cannot be told another place right now")

    def wakes_up_at(self) -> tuple[tuple[float, float, float], str]:
        """(place, what it is) for the player lying where they are now."""
        found = None
        if self.health.waking == respawn.NEAR:
            from . import body_rules, building                  # ALTA_BODY=graveyard: of the outposts found
            try:
                enemies = respawn.dangers(self)
            except Exception as ex:  # noqa: BLE001 - waking up must not fail on them
                log.error("[RESPAWN] the enemies could not be looked for: %s: %s", type(ex).__name__, ex)
                enemies = []
            found = respawn.choose(self.player.position, self.trail.points, beds=building.beds_of(self), safe=body_rules.safe_places(self),
                                   times=self.health.injury.farther, enemies=enemies, start=self.start_place())
        if found is None:
            return self.start_place(), "the start"
        (x, y, z), what = found
        return (x, y, z + respawn.LIFT), what
