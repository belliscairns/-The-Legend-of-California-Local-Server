"""EntitySync world-state producer.

The shipped client only CONSUMES world state. The recovered consumer chain
(project-status/05-entity-sync/ENTITYSYNC_SPEC.md, SEEN) is:

    ProcessServerWorldState        RVA 0xd7948a0 / 0x8c29c60
    ConsumeStartReplicationEntities      0x8c26f60
    packed-delta parser                  0x6000ff0
    FReplicatedWorldState          (+ an ack watchdog 0x8c2b0e0, 16 ms/frame)

The *message framing* is now recovered to the bit (ENTITYSYNC_SPEC §7) and
implemented below: preamble (the ack block), per-partition bodies, entity
records, the {More, bits, body} chain, and the chunked wrapper. The ONE piece
that is genuinely runtime-built (a UE Iris lazy-singleton serializer config,
0x5f68840) is the per-bucket *component payload* quantisation -- that stays a
clearly-marked capture-gated stub (`encode_bucket_payload`). A loopback
channel-3 capture (capture/decode.py) or a client .altademo (tag 2) fills it.

So: framing = implemented + round-trips; component bytes = capture-gated.
Confidence: framing HIGH (SEEN widths); bucket payloads UNKNOWN.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import logging
import math
import os

from ..unreal.bitio import BitWriter, BitReader
from .. import switches
from . import changes

log = logging.getLogger("ds.producer")

# READ 2026-12-21 (step 6, fourth part): after an entity's 3 buckets the client's body reader (148c28590) calls
# sim+0x178 slot +0x18 = FDeclareScriptSyncClientSimJob::ReceiveEntity (148b065c0, named by its profiler label)
# on the SAME body reader (ctx+0x318 = the reader at 148c28590). Its first read is 1 bit, "has DeclareScript
# (DS) data" (148b06741: mov edx,1 -> ReadBits); 0 skips the rest. Before this, the server wrote nothing there,
# so the client took the next "more entities" bit as this flag. ALTA_DS_DATA_BIT=0 restores the old layout.
WRITE_DS_DATA_BIT = switches.on("ALTA_DS_DATA_BIT", True, other=True, empty=True)

# READ 2026-12-21 (step 6, sixth part): right after ReceiveEntity the same loop calls sim+0x180 slot +8 =
# FVoxelModificationSyncClientSimJob's per-entity reader (148c99360) on the same body reader. Its first read is
# 1 bit, "has voxel modification data"; 0 returns at once. Without it the client took the NEXT entity's "more
# entities" bit as this flag, so only the first entity of a message was ever read correctly (SEEN: a second
# entity was never created, and run 144144 crashed on a nonsense array size). ALTA_VOXEL_BIT=0 leaves it out.
WRITE_VOXEL_BIT = switches.on("ALTA_VOXEL_BIT", True, other=True, empty=True)

# READ 2026-12-22 (148c28590, 148c27770; project-status/swarm-findings/game-side-network-research/02-ENTITY-LIFECYCLE-
# AND-REPLICATION.md): the game ends an entity only on its Leaving record, never because a message leaves it out. So a
# record that would say nothing new may stay out. ALTA_WORLD_SKIP (off unless set):
#   "2"      in every second message, leave out what says the same as the last record written for it (the proof run:
#            if the game keeps them, nothing flickers);
#   "still"  leave out, in every message, what says the same as the last record the game confirmed it has. Every five
#            seconds or so it is said once more all the same (SAY_AGAIN): word for word what goes out thirty times a second
#            without the switch. Should the game ever have dropped something it confirmed, that is mended by itself.
# Never left out: the player's own entities, anything with script data due or bound to a leader, a newcomer, a
# Leaving record, and a record whose buckets differ from the reference. The room counted for a message is unchanged.
SKIP_ALTERNATE, SKIP_STILL = "2", "still"
PLAYER_ENTITY_IDS = (1, 2, 3)                   # main entity, controller, body (sim.build_join_seat)


def world_skip(text: str | None) -> str:
    """ALTA_WORLD_SKIP as a mode: "2", "still" or "" (off). Anything else is off."""
    text = (text or "").strip().lower()
    return text if text in (SKIP_ALTERNATE, SKIP_STILL) else ""


# ALTA_WORLD_SHARE=1 (off unless set; brings "still" with it): the things of the world share what a message has room for.
# What the game has already takes none of it. What is left goes first to the player's own, to leaving marks and to script
# data (a shot, a hit, a death) with its record, then to what moves: near things first, the others by how long they
# have waited, a far one more patiently. What waits is only told later: the game keeps what it has of it (SEEN, run
# 20261224-001028). So more may live around the player than one message holds (sim.Simulation.thing_room).
SHARE_NEAR = 1_500.0                            # 15 m: these never wait for anything farther
SHARE_PATIENCE = ((4_000.0, 1), (8_000.0, 2), (15_000.0, 4))     # up to so far: it may wait so many messages; beyond: 8
SHARE_RESERVE = 4                               # one part in so many is kept for what moves while much script data is due
SHARE_WAIT = 8                                  # OURS: script data that no message had room for so many times in a row (a quarter second) goes first
SAY_AGAIN, SAY_AT_ONCE = 150, 4                 # OURS: "still": so many messages unsaid, then once more; so many things a message

# ALTA_OWN_STILL=1 (off unless set; needs ALTA_WORLD_SKIP=still or ALTA_WORLD_SHARE): the records of the player's own things (what he carries and
# wears, the doll, the map: only a recipe and the frame it came in) stay out of the messages too once the game has confirmed them. MEASURED
# 27 December 2026: 14,000 of the 27,000 bits of a message in which nothing happens said that again, 30 times a second. READ 148c28590: an entity
# ends only at its Leaving record, whatever its scripts' mode. The body itself is always in. NOT SEEN in the game.
#
# ALTA_NUMBERS_ONCE=1 (off unless set): the announced numbers go out until a message with them was confirmed, and after that only with script data,
# which is what mostly uses them. READ 148c29c60: the game keeps a number and skips one it has. That they still go along with every script data is on
# purpose: a number the game does not know crashes it, and in three places it forgets them all (148c26ae0, 148c2c7f0, 148b05d20). NOT SEEN.
#
# ALTA_ROOM_WAITS=1 (off unless set; needs ALTA_WORLD_SHARE, brings ALTA_OWN_STILL with it): nothing is refused because the messages are full,
# only when there are more things (some 550) than the server can look at in time (sim.Simulation.WAITS_ROOM). What does not fit waits its turn: the
# player's own and what he sees at once (shots, sounds, windows), then what the game has already (a hit, a death), then newcomers, each time near things first; what
# waited SHARE_WAIT messages goes before all. All but the player's own keeps to a pace: MEASURED in run 20261226-232043, of the messages of 169,000 bits
# 7 of 100 were lost, of those of 48,000 bits 1 in 800. A lost message slows the pace down, each one that arrives raises it a little.
PACE_MOST, PACE_LEAST, PACE_MORE = 96_000, 48_000, 500      # OURS, bits a message
# What waited LATE frames or more for room (about a second: a frame is 16 ms, npc.FRAME_SECONDS) is written to the log when it goes: which thing,
# what of it waited, how long. What still waits after STILL times as long is written then, once. One line in LATE frames at most, with the
# LATE_NAMED that waited longest. OURS, 28 December 2026. MEASURED in that day's play: 63139 messages arrived and 0 were lost, the fullest
# was 26 % full; whether anything was late the log could not say. Nothing of this is sent.
LATE, STILL, LATE_NAMED, FRAME = 62, 10, 6, 0.016


def record_moved(ent, place: tuple, frame: int, hold: int = 125) -> int:
    """For a thing that is asked where it is in every message: puts it there and gives the frame offset of its place. With own_still a place
    that is the same is dated, as that of any other thing, `hold` frames after it was put there at the latest: so it can stay out."""
    if (ent.position, ent.rotation) == place and ent.moved_frame and switches.on("ALTA_OWN_STILL"):
        return max(0, frame - ent.moved_frame - hold)
    (ent.position, ent.rotation), ent.moved_frame = place, frame
    return 0


def world_share() -> bool:
    return switches.on("ALTA_WORLD_SHARE")


def record_said(record: BitWriter, mask: int):
    """What a record without script data tells the game: the mask and, per bucket, (bucket, frame offset, bits, sub-
    stream), or (1, None) for a Movement bucket without data. The offset counts back from the message's frame, so the
    caller turns it into the entry's own frame before comparing two messages. -> None when the record cannot be read
    this way (a leaver)."""
    r = BitReader(record.to_bytes(), record.num_bits)
    r.read_bits(1 + 32)                          # More, EntityId
    if r.read_bit():
        return None                              # Leaving
    if r.read_bits(3) != mask:
        return None
    said = [mask]
    for bucket in range(3):
        if not (mask >> bucket) & 1:
            continue
        if bucket == MOVEMENT_BUCKET and not r.read_bit():
            said.append((bucket, None))          # HasData = 0
            continue
        offset = read_packed_u32(r)
        n = r.read_bits(8 * (r.read_bit() + 1))  # PackedU16
        said.append((bucket, offset, n, r.read_bits(n)))
    return tuple(said)

# --- EEntitySyncMode (SEEN order; integer values SEEN 0..3) ------------------
SYNC_REMOTE = 0
SYNC_VIEWED = 1
SYNC_SIMULATED = 2
SYNC_NONE = 3

# Chunked wrapper Type field (SEEN): 0 = packed-delta, 1 = out-of-band.
CHUNK_TYPE_DELTA = 0
CHUNK_TYPE_OOB = 1

BASELINE_PARTITION_SEQUENCE = 1  # SEEN: baseline seq=1 covers frames 0..F


# --- local packed-int helpers (UE SerializeIntPacked-style byte widths) ------
# Defined locally per the no-shared-edit rule; the lead dedups later.
def write_packed_u32(w: BitWriter, v: int) -> None:
    """Mirror of the client's PackedU32 (0x2a7e3a0): 2-bit byte-count k, then
    8*(k+1) value bits, LSB-first."""
    v &= 0xFFFFFFFF
    k = 0 if v < (1 << 8) else 1 if v < (1 << 16) else 2 if v < (1 << 24) else 3
    w.write_bits(k, 2)
    w.write_bits(v, 8 * (k + 1))


def read_packed_u32(r: BitReader) -> int:
    k = r.read_bits(2)
    return r.read_bits(8 * (k + 1))


def write_packed_i32(w: BitWriter, v: int) -> None:
    """Signed PackedInt32 (0x2a7e330): smallest byte width in which v fits as
    two's complement, 2-bit k, then the bits."""
    for k in range(4):
        n = 8 * (k + 1)
        if -(1 << (n - 1)) <= v < (1 << (n - 1)):
            break
    w.write_bits(k, 2)
    w.write_bits(v & ((1 << n) - 1), n)


def read_packed_i32(r: BitReader) -> int:
    k = r.read_bits(2)
    n = 8 * (k + 1)
    raw = r.read_bits(n)
    if raw >= (1 << (n - 1)):
        raw -= (1 << n)
    return raw


def append_bits(dst: BitWriter, src: BitWriter) -> None:
    """LSB-first copy of every bit in src into dst. Whole bytes at a time: bit by bit this was nine tenths of what a
    world message costs, and with 54 creatures in it the server took longer than the time between two messages."""
    dst.write_bits(int.from_bytes(src.to_bytes(), "little"), src.num_bits)


# --- entity model ------------------------------------------------------------
@dataclass
class Entity:
    """A replicated entity the server owns.

    `bucket_mask` (3 bits) selects which of the 3 component buckets carry a
    payload this frame; `bucket_payloads` maps bucket index -> BitWriter of the
    (capture-gated) component bytes. For the minimal baseline every entity sends
    bucket_mask=0, so no component bytes are needed and the frame is fully
    encodable today.
    """
    entity_id: int
    archetype: str = ""
    sync_mode: int = SYNC_SIMULATED
    position: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation: tuple[float, float, float] | None = None      # of a placed thing (spawns.build_entity)
    moved_frame: int = 0                                    # the frame it was last put somewhere
    components: dict = field(default_factory=dict)
    bucket_mask: int = 0
    bucket_payloads: dict = field(default_factory=dict)
    # The per-entity bit the spec called "HasBool" is the Leaving flag
    # (148c28590, overnight team 2026-12-21). A leaving entity takes the next
    # entry of the body's LeaverTransitionBits array (the spec's "Bools") and
    # has NO bucket mask after it. leaver_delay=1 makes the client cease the
    # entity 20 frames after the partition frame instead of at once.
    leaving: bool = False
    leaver_delay: int = 0
    # The first server frame whose messages carry this entity (0 = from the start).
    appear_frame: int = 0
    # DeclareScript (DS) sync data: a function of the partition frame returning the
    # bits written after the buckets (encode_ds_data), or None for "no DS data".
    ds_data: object = None
    # Called when the newest script data of this entity never reached the game: ds_data then has to give it again.
    # With True: that of its leader did, so nobody else sees to it.
    ds_lost: object = None
    # Script data that belongs together goes out in one message: the entity it goes with (the backpack and what is in
    # it go with the player's body), or 0.
    ds_leader: int = 0
    # A thing of the world (sim.Simulation.add_thing): with ALTA_WORLD_SHARE its record may wait for a later message.
    shares: bool = False
    # It stands still and never changes but by its script data (map_places.py): once the game has confirmed its record it
    # stays out of the messages and takes no room, whatever ALTA_WORLD_SKIP says.
    quiet: bool = False


@dataclass
class Sent:
    """What one message carried that the game is told only once: the script data and the leaving marks in it."""
    frame: int
    data: list = field(default_factory=list)             # entities
    leaving: list = field(default_factory=list)
    # For the decode log (ds/decode_log.py): the numbers of all entities in it, and what the script data was made of.
    entities: list = field(default_factory=list)
    scripts: dict = field(default_factory=dict)
    # ALTA_WORLD_SKIP: what each record without script data said (entity -> (dated buckets)), see WorldStateProducer.
    said: dict = field(default_factory=dict)
    updates: dict = field(default_factory=dict)          # entity -> changes.Update, what the script data brought it to
    numbers: dict = field(default_factory=dict)          # the announced numbers in it (ALTA_NUMBERS_ONCE)


class SentOnce:
    """For script data that goes out once: the frame it was given in, and that it has to go again when it was lost."""

    def __init__(self) -> None:
        self.first: int | None = None        # the frame it was first given in
        self.last: int | None = None         # and the newest one (an update)

    def due(self, frame: int) -> bool:
        return self.first in (None, frame)

    def note(self, frame: int) -> None:
        if self.first is None:
            self.first = frame
        self.last = frame

    def lost(self, alone: bool = False) -> None:
        """An update belongs to the body's, which goes out again with it: only when it was lost alone it goes again
        from here."""
        if alone or self.last == self.first:
            self.first = self.last = None


# --- Movement bucket (bucket 1) ---------------------------------------------
# Recovered 2026-12-21 (project-status/05-entity-sync/STEP5_MOVEMENT.md):
#   * Movement = ENetSummaryType 1 (148bf9ed0 registers the handler under key 1).
#   * Per-entity read 148c02890: HasData(1), PackedU32 FrameOffset, PackedU16
#     NumBits, then NumBits of sub-stream: A(1) [0 = default baseline], then
#     Alta::FNSMovementEntry as a generic delta (149e91bf0 / walker 146911f80).
#   * Member order READ FROM THE RUNNING CLIENT's type registry (dump_type.py):
#     0 MovementState, 1 ParentTransform, 2 AnimationState, 3 TransformLocation
#     (FVector3f: 3 floats, primitive code 9), 4 TransformRotator,
#     5 TransformScale3D, 6 ControllerId, 7 TeleportIndex, 8 bIsSynced,
#     9 bIsDisjointHistory.
#   * "Changed?" queries share one run-length code (149e91dd0); a changed
#     primitive carries the 32-bit tag 'Prim' (SerializeInt, max 0xffffffff)
#     then its value; a float is 0 + 32 raw bits (149e8e580).
MOVEMENT_BUCKET = 1
TAG_PRIM = 0x5072696D   # 'Prim'

# Run codes of 149e91dd0: a prefix code answering a series of "changed?" queries.
# Then-changed codes: `unchanged` queries answer 0 and the next one answers 1 without reading.
_RUN_CODES = {
    0: [1],                       # changed now
    1: [0, 1],
    2: [0, 0, 0, 1],
    3: [0, 0, 1],
    4: [0, 0, 0, 0, 0, 1],
    5: [0, 0, 0, 0, 1],
    6: [0, 0, 0, 0, 0, 0, 0, 1],
    7: [0, 0, 0, 0, 0, 0, 1, 0, 1],
    8: [0, 0, 0, 0, 0, 0, 0, 0, 0, 1],
    9: [0, 0, 0, 0, 0, 0, 1, 0, 0, 1],
    10: [0, 0, 0, 0, 0, 0, 0, 0, 1],
    11: [0, 0, 0, 0, 0, 0, 1, 1, 0, 1],
    14: [0, 0, 0, 0, 0, 0, 1, 1, 1, 1],
}
# Continue codes: that many queries answer 0 and the query after them reads a new code.
_RUN_CONTINUE = {
    12: [0, 0, 0, 0, 0, 0, 1, 0, 0, 0],
    13: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    15: [0, 0, 0, 0, 0, 0, 1, 1, 0, 0],
}
_RUN_LONG = [0, 0, 0, 0, 0, 0, 1, 1, 1, 0]   # then x (149e8e900): 16 + x queries answer 0, continue


def _write_run(w: BitWriter, unchanged: int) -> None:
    """`unchanged` queries answer 0, then the next one answers 1."""
    while unchanged not in _RUN_CODES:
        if unchanged >= 16:
            x = min(unchanged - 16, 255)
            for bit in _RUN_LONG:
                w.write_bit(bit)
            if x == 0:
                w.write_bit(1); w.write_bit(1)            # `11` = 0
            elif x < 16:
                w.write_bit(0); w.write_bits(x, 4)        # `0` + 4 bits
            else:
                w.write_bit(1); w.write_bit(0); w.write_bits(x, 8)   # `10` + 8 bits
            unchanged -= 16 + x
        else:                                             # 12, 13 or 15
            for bit in _RUN_CONTINUE[unchanged]:
                w.write_bit(bit)
            unchanged = 0
    for bit in _RUN_CODES[unchanged]:
        w.write_bit(bit)


def _write_unchanged(w: BitWriter) -> None:
    """A generic delta (149e91bf0) in which nothing changed: `0`, then the first "changed?" query answered no.
    The first bit does NOT mean "no changes": it only picks the form without type tags (reader 14da289c0), and
    149e90680 asks its queries either way. A lone `0` makes the client take the bits that follow for the answer
    (SEEN 22 December 2026, run 014814: five bits lost, then a crash on the next field)."""
    w.write_bit(0)
    _write_run(w, 1)


def _write_float(w: BitWriter, value: float) -> None:
    import struct as _st
    w.write_bit(0)                                   # 149e8e580: 0 -> 32 raw bits
    w.write_bits(_st.unpack("<I", _st.pack("<f", value))[0], 32)


def _write_int_delta(w: BitWriter, delta: int) -> None:
    """Integer primitives travel as a delta against the baseline (149e94370,
    reader 146f1e1b0): `111` = 0; `0` sign + 8 bits; `10` sign + 16 bits;
    `110` sign + 32 bits. Sign 1 means negative."""
    if delta == 0:
        for bit in (1, 1, 1):
            w.write_bit(bit)
        return
    mag = abs(delta)
    if mag < 1 << 8:
        prefix, width = (0,), 8
    elif mag < 1 << 16:
        prefix, width = (1, 0), 16
    else:
        prefix, width = (1, 1, 0), 32
    for bit in prefix:
        w.write_bit(bit)
    w.write_bit(1 if delta < 0 else 0)
    w.write_bits(mag, width)


# FNSMovementEntry member indexes (read from the client's type registry).
_MV_ANIMATION = 2
_MV_LOCATION, _MV_ROTATOR, _MV_SCALE, _MV_CONTROLLER, _MV_TELEPORT, _MV_SYNCED, _MV_LAST = 3, 4, 5, 6, 7, 8, 9

# A finished pose in the Movement entry (member AnimationState, Alta::FSyncAnimationState), READ 22 December 2026.
# Its Instructions are a small program (FAnimInstruction, 23 kinds, listed by 14658e2d0; run by 14637ac60: each one
# writes a pose into a buffer, the last one's buffer is the result). Kind 0, FSampleInstruction, is "this clip at this
# time": enough for a whole pose, with no dependencies, buffer 0 and not complete, which are the defaults (all zero).
# A clip travels as tag 'Weak' and its plain 64-bit asset id: this reader is given no number list (148c02890 passes
# none to 149e91bf0), so 149e94cc0 takes 8 raw bytes. The clip must already be loaded in the game.
TAG_OPTN, TAG_ARR, TAG_VRNT, TAG_WEAK = 0x4F70746E, 0x41727220, 0x56726E74, 0x5765616B
_SAMPLE_INSTRUCTION = 0


def _write_pose(s: BitWriter, before: int, clip_asset_id: int, at: float) -> int:
    """AnimationState = one FSampleInstruction: the clip at `at` (0 to 1 of its length). `before` questions are
    answered no first; returns how many are to be answered no before the next member's."""
    _write_run(s, before)                        # AnimationState: set or unset changed
    s.write_bits(TAG_OPTN, 32)
    _write_run(s, 0)                             # its struct
    _write_run(s, 0)                             # Instructions
    _write_run(s, 0)                             # ... their number: one
    s.write_bits(TAG_ARR, 32)
    s.write_bit(0); s.write_bit(0); s.write_bits(1, 4)      # 146f1df60: `0`, sign, 4 bits
    _write_run(s, 1)                             # (no element compared from the far end), the element
    _write_run(s, 0)                             # Variant: its kind
    s.write_bits(TAG_VRNT, 32)
    for bit in (1, 1, 1):                        # 146f1df60: 0
        s.write_bit(bit)
    _write_run(s, 0)                             # FSampleInstruction
    _write_run(s, 0)                             # AnimClip (TWeakObjectPtr)
    _write_run(s, 0)                             # ... WeakPtr
    _write_run(s, 0)                             # ... its value
    s.write_bits(TAG_WEAK, 32)
    s.write_bits(clip_asset_id & 0xFFFFFFFF, 32)
    s.write_bits(clip_asset_id >> 32, 32)
    unsent = 0
    if at > 0.0:
        _write_run(s, 0)                         # Time (FPercentage)
        _write_run(s, 0)                         # ... Value
        s.write_bits(TAG_PRIM, 32)
        _write_float(s, float(at))
    else:
        unsent = 1
    # Dependencies, BufferIndex, NodeIndex, bIsComplete; AnimationEvents, RagdollQuats, PoseYawOffset, PoseSceneOffset
    return unsent + 4 + 4


def encode_movement_entry(location: tuple[float, float, float] | None = None,
                          controller_id: int | None = None, synced: bool = False,
                          *, rotation: tuple[float, float, float] | None = None,
                          scale: tuple[float, float, float] | None = None,
                          teleport_index: int | None = None, pose: tuple[int, float] | None = None) -> BitWriter:
    """The Movement sub-stream: FNSMovementEntry equal to the default except
    TransformLocation = location, ControllerId = controller_id (the entity id
    of the controller that owns this body) and/or bIsSynced = true, and
    AnimationState = `pose` (asset id of a clip, how far into it from 0 to 1).
    An entry replaces the whole record, so a pose needs the body's true location with it."""
    if pose is not None and location is None:
        raise ValueError("a pose without a location would put the entity at 0,0,0")
    s = BitWriter()
    s.write_bit(0)              # A: baseline = default entry
    if (location is None and not controller_id and not synced
            and rotation is None and scale is None and not teleport_index):
        _write_unchanged(s)     # 149e91bf0
        return s
    s.write_bit(1)              # 149e91bf0: the form with type tags
    _write_run(s, 0)            # Q1 entry changed (149e90680)
    _write_run(s, 0)            # Q2 element changed
    prev = -1                   # one query per member; unchanged struct members ask nothing inside
    if pose is not None:
        prev = _MV_ANIMATION - _write_pose(s, _MV_ANIMATION, *pose)      # what is left unasked counts as unchanged
    if location is not None:
        _write_run(s, _MV_LOCATION - prev - 1)   # MovementState/ParentTransform/AnimationState no; Location yes
        for v in location:      # X, Y, Z
            _write_run(s, 0)    # changed
            s.write_bits(TAG_PRIM, 32)
            _write_float(s, float(v))
        prev = _MV_LOCATION
    if rotation is not None:
        _write_run(s, _MV_ROTATOR - prev - 1)    # TransformRotator (member 4, FRotator3f: 3 floats)
        for v in rotation:
            _write_run(s, 0)
            s.write_bits(TAG_PRIM, 32)
            _write_float(s, float(v))
        prev = _MV_ROTATOR
    if scale is not None:
        _write_run(s, _MV_SCALE - prev - 1)      # TransformScale3D (member 5, FVector3f: 3 floats)
        for v in scale:
            _write_run(s, 0)
            s.write_bits(TAG_PRIM, 32)
            _write_float(s, float(v))
        prev = _MV_SCALE
    if controller_id:
        _write_run(s, _MV_CONTROLLER - prev - 1)  # ... ControllerId yes (FEntityId: one uint32, `Data`)
        _write_run(s, 0)        # Data changed
        s.write_bits(TAG_PRIM, 32)
        _write_int_delta(s, int(controller_id))  # baseline value is 0
        prev = _MV_CONTROLLER
    if teleport_index:
        _write_run(s, _MV_TELEPORT - prev - 1)   # TeleportIndex (member 7, bare int32, delta vs 0)
        s.write_bits(TAG_PRIM, 32)
        _write_int_delta(s, int(teleport_index))
        prev = _MV_TELEPORT
    if synced:
        _write_run(s, _MV_SYNCED - prev - 1)     # ... bIsSynced yes (bool: 'Prim' then one raw bit)
        s.write_bits(TAG_PRIM, 32)
        s.write_bit(1)
        prev = _MV_SYNCED
    _write_run(s, _MV_LAST - prev)               # the rest unchanged
    return s                    # ends with a pending "changed": 149e90680 accepts it, no end bit


def encode_movement_bucket(location: tuple[float, float, float] | None = None, frame_offset: int = 0,
                           controller_id: int | None = None, synced: bool = False,
                           *, rotation: tuple[float, float, float] | None = None,
                           scale: tuple[float, float, float] | None = None,
                           teleport_index: int | None = None, pose: tuple[int, float] | None = None) -> BitWriter:
    """Bucket-1 payload for one entity (148c02890)."""
    sub = encode_movement_entry(location, controller_id, synced,
                                rotation=rotation, scale=scale, teleport_index=teleport_index, pose=pose)
    w = BitWriter()
    w.write_bit(1)                                   # HasData
    write_packed_u32(w, frame_offset)                # FrameOffset
    n = sub.num_bits                                 # PackedU16 (0x2a7e370): 1 bit k, (k+1)*8 bits
    k = 0 if n < 256 else 1
    w.write_bit(k)
    w.write_bits(n, 8 * (k + 1))
    append_bits(w, sub)
    return w


# --- ReplicationDesire bucket (bucket 0) --------------------------------------
# Recovered 2026-12-21 (project-status/03-player/STEP6_BODY_RECIPE.md):
#   * Bucket keys: ReplicationDesire = 0 (148c399d0), Movement = 1 (148bf9ed0),
#     TerrainSpawnInstancing = 2 (148c69d40).
#   * Alta::FNSReplicationDesireEntry = {RecipeCreationPath: FDSAsset (u64),
#     ConfiguredRecipeGuid: FGuid, Creator: FEntityId, bReplicating: bool}
#     (member list read from the running client's type registry).
#   * Per-entity read 148c3d220: PackedU32 FrameOffset, PackedU16 NumBits, then
#     the sub-stream: bReplicating(1); if set: Mode(1) [0 = raw asset id,
#     1 = index into the client's configured-recipe table]; raw: 64-bit FDSAsset,
#     HasGuid(1) [+128 bits], HasCreator(1) [+packed int]. The client acts on an
#     entry only when its frame is newer than the entity's last one, then calls
#     148c3c960, which creates the entity from the recipe.
#   * FDSAsset of an asset (148e14be0): FNV-1a 64 (141712ea0) over the UTF-16LE
#     text "Package.Asset", low 48 bits; a sub-object path adds the low 16 bits
#     of its own hash at the top. Checked against the running client: the id of
#     DR_PlayerBody is present in its memory.
REPLICATION_DESIRE_BUCKET = 0
TERRAIN_SPAWN_INSTANCING_BUCKET = 2
PLAYER_BODY_RECIPE = "/Game/Alta/Gameplay/Player/DR_PlayerBody.DR_PlayerBody"


def _fnv1a64_utf16(text: str) -> int:
    h = 0xCBF29CE484222325
    for byte in text.encode("utf-16-le"):
        h = ((h ^ byte) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def ds_asset_id(object_path: str) -> int:
    """The 64-bit FDSAsset the client derives for an asset path
    ("/Game/Dir/Asset.Asset", optionally ":SubObject")."""
    top, _, sub = object_path.partition(":")
    value = _fnv1a64_utf16(top) & 0xFFFFFFFFFFFF
    if sub:
        value |= (_fnv1a64_utf16(sub) & 0xFFFF) << 48
    return value


def _write_packed_u16(w: BitWriter, n: int) -> None:
    k = 0 if n < 256 else 1                          # 0x2a7e370: 1 bit k, then (k+1)*8 bits
    w.write_bit(k)
    w.write_bits(n, 8 * (k + 1))


def encode_replication_desire_bucket(recipe_asset: int | None, frame_offset: int = 0,
                                     guid: bytes | None = None) -> BitWriter:
    """Bucket-0 payload for one entity. `recipe_asset` is a ds_asset_id, or None
    to say the entity is no longer replicating. `frame_offset` is how many frames
    before the partition frame the entry was made; keep the entry frame constant
    so the client creates the entity once."""
    sub = BitWriter()
    if recipe_asset is None:
        sub.write_bit(0)                             # bReplicating = false
    else:
        sub.write_bit(1)                             # bReplicating
        sub.write_bit(0)                             # raw asset id, not a table index
        sub.write_bits(recipe_asset & 0xFFFFFFFF, 32)
        sub.write_bits((recipe_asset >> 32) & 0xFFFFFFFF, 32)
        if guid is None:
            sub.write_bit(0)                         # no ConfiguredRecipeGuid
        else:
            if len(guid) != 16:
                raise ValueError("guid must be 16 bytes")
            sub.write_bit(1)
            for byte in guid:
                sub.write_bits(byte, 8)
        sub.write_bit(0)                             # no Creator
    w = BitWriter()
    write_packed_u32(w, frame_offset)
    _write_packed_u16(w, sub.num_bits)
    append_bits(w, sub)
    return w


# --- DeclareScript (DS) sync data, after an entity's buckets -------------------
# Recovered 2026-12-21 (project-status/03-player/STEP6_BODY_RECIPE.md, fifth part). Reader:
# FDeclareScriptSyncClientSimJob::ReceiveEntity 148b065c0, then Unpack 148b07e50.
#   Header (body reader): HasDSData(1); SyncMode(2: 0 Remote, 1 Viewed, 2 Simulated); A = small int, the
#   data's frame is the partition frame - A; HasSecondFrame(1) [+ small int]; C = small int (acked frame =
#   frame - C); HasOptional(1) [+ 1 bit w, 16*(2-w) bits, 3 bits]; L = NetId-style int; then L payload bits.
#   Payload: interface data (148b0a630): loop bit, then one more bit; both 0 = none.
#   Then one record per script instance (Alta::FDSSyncInstanceData, 0x160 bytes on the client):
#     More(1); instance id as a delta int from the previous id; HasBaseline(1) [0 = a new instance];
#     ScriptPath = NetId (an index into Alta.adic, e.g. "DR_PlayerBody:RootScript_Compiled");
#     bActive(1); if active: Summary.BranchBits and Summary.VariableScope as generic deltas (one 0 bit
#     each = same as the baseline, which for a new instance is the default); [Simulated only: 148b0b7f0];
#     HasRecipe(1) [+ FGuid, + entry index]; ScriptPlayerId; [bLifetimeBoundByState(1) if that id is set];
#     SourceInstanceId; creation data (148b0aee0): two loops, one 0 bit each = none.
#     HasButtons(1); HasCustomData(1); [Simulated only: timer loop bit].
#   After the last record: 0. [Simulated only: Alta::FDSSyncEntityHistoryData::FDataAtFrame.]
# Only what the minimal case needs is written; anything else raises instead of guessing.
DS_SYNC_REMOTE, DS_SYNC_VIEWED, DS_SYNC_SIMULATED = 0, 1, 2
DS_NODES = {703: 27}                 # how many states and actions a script has, for reading its custom data back
PLAYER_BODY_ROOT_SCRIPT = PLAYER_BODY_RECIPE + ":RootScript_Compiled"
# The main entity is always entity 1 (148b065c0 checks the pair entity 1 / instance 1). Until its root script
# instance exists, the client keeps every other entity's DS data queued (148b04ec0 returns 6).
MAIN_ENTITY_ID = 1
MAIN_ENTITY_RECIPE = "/Game/Alta/Gameplay/GameMode/DR_MainEntity.DR_MainEntity"
# The game's 144 shared script functions (FN_...) are the states of this one script, NetId 5577. Every script that calls
# one looks it up in the instance the main entity's payload names with its last number (READ: 147cfd3a0 looks for entity,
# instance, function number + 1; 148b07e50 stores the pair). With no such instance, or with its only branch bit off, each
# call quietly gives nothing: a placed barrel then has no mesh (SEEN 22 December 2026, runs 141538 and 141917).
SHARED_FUNCTIONS_SCRIPT = "/Game/Alta/Compiled/DeclareFuncSingleton.DeclareFuncSingleton:RootScript_Compiled"


def write_netid(w: BitWriter, v: int) -> None:
    """NetId-style int (148360970, 1483bbbd0): `0`+8 bits, `10`+16, `110`+32; `111` = 0."""
    if v == 0:
        for bit in (1, 1, 1):
            w.write_bit(bit)
    elif v < 1 << 8:
        w.write_bit(0); w.write_bits(v, 8)
    elif v < 1 << 16:
        w.write_bit(1); w.write_bit(0); w.write_bits(v, 16)
    else:
        w.write_bit(1); w.write_bit(1); w.write_bit(0); w.write_bits(v & 0xFFFFFFFF, 32)


def read_netid(r: BitReader) -> int:
    if not r.read_bit():
        return r.read_bits(8)
    if not r.read_bit():
        return r.read_bits(16)
    return 0 if r.read_bit() else r.read_bits(32)


# Numbers for things the shipped dictionary (Alta.adic, 0 to 12280) has no number for: {number: 64-bit asset id, or a
# text}. Every message announces them; the game keeps what it was told and skips what it already has (READ: 148c29c60),
# so a number never changes its meaning. A number the game was never told about crashes it (148b06090), so it goes in
# here before it is used. Taken numbers: project-status/05-entity-sync/ANNOUNCING_NUMBERS.md.
ANNOUNCED: dict[int, int | str] = {}


def _wide_letter(code: int) -> bytes:
    out = [code & 0x7F]
    while code := code >> 7:
        out.insert(0, code & 0x7F | 0x80)
    return bytes(out)


def write_announced(w: BitWriter, numbers: dict[int, int | str]) -> None:
    """The NetId-update block of a message body (READ: 1483cecb0). A 1 before each entry, a 0 after the last. An entry is
    the number and then: 1 = an asset id, two 32-bit halves, the low one first; 0 1 = a text (142a7e910): a 0 for plain
    letters, 16 bits with how many, and the letters, a byte each. With an accent a 1 instead of that 0, 16 bits with how many
    BYTES, and each letter as its number in groups of 7 bits, the high group first, bit 7 on all but the last (READ: 142a7c040, 142a733f0)."""
    for number, thing in numbers.items():
        w.write_bit(1)
        write_netid(w, number)
        if isinstance(thing, str):
            wide = not thing.isascii()
            letters = b"".join(_wide_letter(ord(c)) for c in thing) if wide else thing.encode("ascii")
            for bit in (0, 1, int(wide)):
                w.write_bit(bit)
            w.write_bits(len(letters), 16)
            for letter in letters:
                w.write_bits(letter, 8)
            continue
        w.write_bit(1)
        w.write_bits(thing & 0xFFFFFFFF, 32)
        w.write_bits(thing >> 32 & 0xFFFFFFFF, 32)
    w.write_bit(0)


def read_announced(r: BitReader) -> dict[int, int | str]:
    """What write_announced wrote. The block's other kinds (recipe, Guid) are never sent."""
    out = {}
    while r.read_bit():
        number = read_netid(r)
        if r.read_bit():
            out[number] = r.read_bits(32) | r.read_bits(32) << 32
            continue
        assert r.read_bit() == 1, "NetId-update entry of a kind this server does not send"
        wide, letters, code = r.read_bit(), bytes(r.read_bits(8) for _ in range(r.read_bits(16))), 0
        if not wide:
            out[number] = letters.decode("ascii")
            continue
        out[number] = ""
        for byte in letters:
            code = code << 7 | byte & 0x7F
            if byte < 0x80:
                out[number], code = out[number] + chr(code), 0
    return out


def write_small(w: BitWriter, v: int) -> None:
    """Small int (14602e0b0, 148afb4a0): `0`+4 bits, `10`+8, `110`+32; `111` = 0."""
    if v == 0:
        for bit in (1, 1, 1):
            w.write_bit(bit)
    elif v < 1 << 4:
        w.write_bit(0); w.write_bits(v, 4)
    elif v < 1 << 8:
        w.write_bit(1); w.write_bit(0); w.write_bits(v, 8)
    else:
        w.write_bit(1); w.write_bit(1); w.write_bit(0); w.write_bits(v & 0xFFFFFFFF, 32)


def read_small(r: BitReader) -> int:
    if not r.read_bit():
        return r.read_bits(4)
    if not r.read_bit():
        return r.read_bits(8)
    return 0 if r.read_bit() else r.read_bits(32)


def _read_int_delta(r: BitReader) -> int:
    if not r.read_bit():
        width = 8
    elif not r.read_bit():
        width = 16
    elif r.read_bit():
        return 0
    else:
        width = 32
    neg = r.read_bit()
    v = r.read_bits(width)
    return -v if neg else v


TAG_BITS = 0x42697420   # 'Bit ': a whole bit array follows (149e93810)
TAG_DSAS = 0x44534173   # 'DSAs': an asset follows as its NetId (149e94cc0)
TAG_STR = 0x53747220    # 'Str ': a text follows (149e949e0)
TAG_DSTC = 0x44537463   # 'DStc': a variables type follows (149e939e0)


def encode_spawn_grid_entry(key: tuple, count: int, bits: int, sums: tuple = (0, 0)) -> BitWriter:
    """What one bucket 2 says (Alta::FNSTerrainSpawnInstancingEntry, READ 148c72410 and the running game's type list): which of a
    grid's `count` drawn plants, trees or rocks stand (`bits`), for the grid `key` = (square x, y, z, number in the square,
    RenderHash, Hash), with the grid's two checksums (GridHash, FoliageCombinedHash). Unlike a Movement entry it has no
    baseline bit before it. ds/world/plant_gone.py."""
    if len(key) != 6 or not 0 < count < 4096 or not 0 <= bits < 1 << count:
        raise BucketPayloadUnknown("not a grid's list")
    if any(not -32768 <= v < 32768 for v in key[:4]) or any(not 0 <= v < 1 << 32 for v in (*key[4:], *sums)):
        raise BucketPayloadUnknown("a number of the grid is out of range")
    s = BitWriter()
    s.write_bit(1)                       # the form with type tags
    _write_run(s, 0)                     # the entry changed
    _write_run(s, 0)                     # the element changed
    _write_run(s, 0)                     # ValidIndices changed
    _write_run(s, 0)                     # sent whole
    s.write_bits(TAG_BITS, 32)
    s.write_bits(count, 32)
    for i in range((count + 31) // 32):
        s.write_bits((bits >> (32 * i)) & 0xFFFFFFFF, 32)
    _write_run(s, 0)                     # GridID changed
    _write_run(s, 0)                     # its Data changed
    asked = 0                            # questions answered no since the last yes
    for k, number in enumerate((*key, *sums)):
        if number == 0:
            asked += 1
            continue
        _write_run(s, asked)
        s.write_bits(TAG_PRIM, 32)
        (_write_int16_delta if k < 4 else _write_int_delta)(s, number)
        asked = 0
    _write_run(s, asked)                 # the rest unchanged; the pending "changed" ends the list
    return s


def encode_spawn_grid_bucket(entry: BitWriter, frame_offset: int = 0) -> BitWriter:
    """The bucket 2 payload for one entity (148c72410): FrameOffset, NumBits, the entry. No HasData bit."""
    w = BitWriter()
    write_packed_u32(w, frame_offset)
    n = entry.num_bits
    k = 0 if n < 256 else 1
    w.write_bit(k)
    w.write_bits(n, 8 * (k + 1))
    append_bits(w, entry)
    return w


def write_branch_bits(p: BitWriter, count: int, value: int = 0) -> None:
    """Summary.BranchBits (Alta::FDSBranchBits, one bit-array member) as a generic delta (149e91bf0)
    against an empty baseline: the whole array, `count` bits holding `value`."""
    if count <= 0:
        _write_unchanged(p)              # stays empty
        return
    p.write_bit(1)                       # has changes
    _write_run(p, 0)                     # the struct changed (149e90680)
    _write_run(p, 0)                     # element 0 changed
    _write_run(p, 0)                     # member BranchBits changed
    _write_run(p, 0)                     # sent whole, not word by word
    p.write_bits(TAG_BITS, 32)
    p.write_bits(count, 32)              # 14649e660: int32 count, then the 32-bit words
    for i in range((count + 31) // 32):
        p.write_bits((value >> (32 * i)) & 0xFFFFFFFF, 32)
    _write_run(p, 0)                     # end of the member list (149e90680 wants a pending "changed")


class StructValue:
    """A variable that is a value of a declared struct (Alta::FDSStruct) whose members are assets.
    READ 149e94cc0, 149e939e0, 148b06090. On the wire: the variable changed, its Data changed, its type changed,
    tag DStc, type store, type id; then for each member that is set: the member changed, the asset changed, tag
    DSAs, the asset's NetId. `assets` is {member index: NetId}; the other members keep their default (none)."""

    def __init__(self, type_id: int, members: int, assets: dict, store: int = 0) -> None:
        self.type_id, self.members, self.assets, self.store = type_id, members, dict(assets), store
        if any(not 0 <= i < members for i in self.assets):
            raise BucketPayloadUnknown("a struct value names a member its type does not have")


class Text:
    """A text variable, sent as its number in the game's dictionary (Alta.adic). READ 149e949e0 and 148b063f0: tag
    'Str ', one bit "there is a text", then the number, NetId style."""

    def __init__(self, number: int) -> None:
        if not 0 <= number < 1 << 32:
            raise BucketPayloadUnknown("a text number is out of range")
        self.number = number

    def write_delta(self, p: BitWriter) -> int:
        """After the "variable changed" yes; returns how many "no" answers are still unwritten (none)."""
        p.write_bits(TAG_STR, 32)
        p.write_bit(1)
        write_netid(p, self.number)
        return 0


class NodeHandle:
    """A variable that names one running state of a script (Alta::FDSNodeHandle): which entity, which script instance
    on it, which state. States that make something (a mesh scene, a widget) write their own handle into such a
    variable, and the states that add parts to that thing find it through the variable. In Simulated mode the game
    takes the variables from the server, so an unsent handle is empty and the parts attach to nothing
    (SEEN 22 December 2026, run 020437: both body mesh parts had parent 0/0/0 and no merge was started)."""

    def __init__(self, entity: int, instance: int, node: int) -> None:
        if not (0 <= entity < 1 << 32 and 0 <= instance < 1 << 31 and 0 <= node < 1 << 16):
            raise BucketPayloadUnknown("a node handle number is out of range")
        self.entity, self.instance, self.node = entity, instance, node


def _write_int16_delta(w: BitWriter, delta: int) -> None:
    """A 16-bit whole number as a delta (149e94370 cases 2 and 6, reader 148c96b10, READ): `111` = 0;
    `0` sign + 4 bits; `10` sign + 8 bits; `110` sign + 16 bits."""
    mag = abs(delta)
    if mag == 0:
        prefix, width = (1, 1, 1), 0
    elif mag < 1 << 4:
        prefix, width = (0,), 4
    elif mag < 1 << 8:
        prefix, width = (1, 0), 8
    else:
        prefix, width = (1, 1, 0), 16
    for bit in prefix:
        w.write_bit(bit)
    if width:
        w.write_bit(1 if delta < 0 else 0)
        w.write_bits(mag, width)


def _write_type_ref(p: BitWriter, type_id: int, store: int) -> None:
    if not 0 <= type_id < 65536:
        raise BucketPayloadUnknown("variables type ids above 65535 are not modelled")
    p.write_bits(TAG_DSTC, 32)
    if store == 0:                       # 149e8ec10: `111` = 0, `0` sign + 1 bit
        p.write_bit(1); p.write_bit(1); p.write_bit(1)
    else:
        p.write_bit(0); p.write_bit(0); p.write_bit(store & 1)
    if type_id < 256:
        p.write_bit(0); p.write_bit(0)   # 149e8ee50: `0`, sign, 8 bits
        p.write_bits(type_id, 8)
    else:                                # `10`, sign, 16 bits (the player body's root script: type 264)
        p.write_bit(1); p.write_bit(0); p.write_bit(0)
        p.write_bits(type_id, 16)


def write_variable_scope(p: BitWriter, type_id: int, members: int, store: int = 0,
                         values: dict | None = None) -> None:
    """Summary.VariableScope (Alta::FDSVariableScopeSummary, one member `Variables`) as a generic delta:
    the variables take type `type_id` of the script's own type store (index 0; 1 is the global store)
    and all `members` members of that type keep their default value, except those in `values`
    ({member index: float or bool}; bare number and true/false members only, written like the bare
    members of the movement entry: 'Prim', then 32 raw bits for a number or one bit for true/false)."""
    if type_id < 0:
        _write_unchanged(p)              # no variables type
        return
    if not 0 <= type_id < 65536:
        raise BucketPayloadUnknown("variables type ids above 65535 are not modelled")
    p.write_bit(1)                       # has changes
    _write_run(p, 0)                     # the struct changed
    _write_run(p, 0)                     # element 0 changed
    _write_run(p, 0)                     # member Variables changed
    _write_run(p, 0)                     # its type changed
    _write_type_ref(p, type_id, store)
    prev, skipped = -1, 0                # skipped: "changed?" questions answered no since the last yes
    for index in sorted(values or {}):
        if not 0 <= index < members:
            raise BucketPayloadUnknown(f"variable member {index} is outside the type's {members} members")
        value = values[index]
        _write_run(p, skipped + index - prev - 1)  # the members before it unchanged, this one changed
        prev, skipped = index, 0
        if hasattr(value, "write_delta"):    # item stacks, lists, slot maps: ds/world/inventory.py
            skipped = value.write_delta(p)
            continue
        if isinstance(value, StructValue):
            _write_run(p, 0)             # its Data changed
            _write_run(p, 0)             # the type changed
            _write_type_ref(p, value.type_id, value.store)
            last = -1
            for k in sorted(value.assets):
                _write_run(p, k - last - 1)        # this member changed
                _write_run(p, 0)                   # and the asset in it
                p.write_bits(TAG_DSAS, 32)
                write_netid(p, value.assets[k])
                last = k
            skipped = value.members - last - 1
            continue
        if isinstance(value, NodeHandle):    # NodeId, its Data, then the three numbers; no tag for the structs
            _write_run(p, 0)
            _write_run(p, 0)
            last, numbers = -1, (value.entity, value.instance, value.node)
            for k, number in enumerate(numbers):
                if number:
                    _write_run(p, k - last - 1)
                    p.write_bits(TAG_PRIM, 32)
                    (_write_int16_delta if k == 2 else _write_int_delta)(p, number)
                    last = k
            skipped = 3 - last - 1
            continue
        p.write_bits(TAG_PRIM, 32)
        if isinstance(value, bool):
            p.write_bit(1 if value else 0)
        else:
            _write_float(p, float(value))
    _write_run(p, skipped + members - prev - 1)    # the rest unchanged; the pending "changed" ends the list


def _write_up_to(p: BitWriter, value: int, limit: int) -> None:
    """A number below `limit` (Unreal's SerializeInt): only as many bits as the limit needs."""
    if not 0 <= value < limit:
        raise BucketPayloadUnknown(f"{value} is not below {limit}")
    done, mask = 0, 1
    while done + mask < limit:
        p.write_bit(1 if value & mask else 0)
        done |= value & mask
        mask <<= 1


def _read_up_to(r: BitReader, limit: int) -> int:
    done, mask = 0, 1
    while done + mask < limit:
        done |= mask if r.read_bit() else 0
        mask <<= 1
    return done


def write_creation(p: BitWriter, interfaces) -> None:
    """What a script was given when it was started: [(interface NetId, (record type, its members), {member: value})]. The rest
    of the server gives none. The outer form is READ (148b0aee0); that the record is written as a script's variables are is
    INFERRED (149e91bf0 reads both), and NOT TRIED: the reader starts from a list of members that the interface itself names
    (148ee8750), which is made while the game runs. A wrong guess crashes the game."""
    for interface, (record, members), values in interfaces:
        p.write_bit(1)                   # one more
        p.write_bit(0)                   # named by its number, not by its place in a recipe
        write_netid(p, interface)
        p.write_bit(0)                   # no names
        write_variable_scope(p, record, members, 1, values)
    p.write_bit(0)                       # no more interface entries
    p.write_bit(0)                       # no asset entries


def encode_ds_payload(instances: list[tuple], mode: int = DS_SYNC_VIEWED,
                      main_entity_value: int | None = None) -> BitWriter:
    """The L-bit payload Unpack reads: `instances` is [(instance id, script NetId[, state])], each a new,
    active instance with no recipe guid, no script player and no source. `state` describes the summary
    the script expects in this sync mode: {"branch_bits": count, "branch_value": int, "var_type": id,
    "var_members": count}; without it the summary is left at its default (the client then reports
    "summary-type-mismatch" for a script that has branch bits or variables).
    A script that another script on the same entity started has "parent": that one's instance id in its state.
    "custom_data": {state number: BitWriter} are the notes a state leaves for the other side, such as the list
    of copies of a "for each" (purse.py); "nodes" is how many states and actions that script has.
    `main_entity_value`: entity 1 (the main entity) ends its payload with one more small int, which the
    client stores beside a flag (148b07e50, after the records); pass it for entity 1 only.

    Simulated mode (the client runs the script itself) adds three things, READ from 148b07e50; each is
    written here as "none": a list after the variables (148b0b7f0, `0` ends it), a list after the custom
    data (`0` ends it), and after the instances the data-at-frame record: `0` no earlier record to delta
    from, `001` its entity ids unchanged (type hash 27aa4c90), `0` no bit array (148b09ee0), then one delta
    int (146f1df50, 0)."""
    from .script_state import fitting_values
    sim = mode == DS_SYNC_SIMULATED
    p = BitWriter()
    p.write_bit(0)                       # interface data: none
    p.write_bit(0)                       # ... and no trailing entry
    prev = 0
    for inst in instances:
        inst_id, script = inst[0], inst[1]
        state = inst[2] if len(inst) > 2 and inst[2] else {}
        p.write_bit(1)                   # more instances
        _write_int_delta(p, inst_id - prev)
        prev = inst_id
        start = p.num_bits
        p.write_bit(0)                   # HasBaseline = 0: a new instance
        write_netid(p, script)           # ScriptPath
        p.write_bit(1)                   # bActive
        write_branch_bits(p, state.get("branch_bits", 0), state.get("branch_value", 0))
        write_variable_scope(p, state.get("var_type", -1), state.get("var_members", 0),
                             values=fitting_values(state, script))
        if sim:
            p.write_bit(0)               # Simulated: no entries in the 148b0b7f0 list
        p.write_bit(0)                   # HasRecipe = 0 (guid zero, entry index 0)
        parent = state.get("parent")
        link = state.get("link")         # a procedure's part: its two ends (mail_window.write_link, ALTA_MAIL_WINDOW)
        if link:
            from .mail_window import write_link
            write_link(p, link)
        elif parent:                     # 148b0ad80: reference 0 is this entity, instance 0
            p.write_bit(0)               # ScriptPlayerId.Entity = the reference: this entity
            p.write_bit(1)               # ScriptPlayerId.Instance: not the reference -> delta int
            _write_int_delta(p, parent)
            p.write_bit(0)               # bLifetimeBoundByState
            for _ in range(2):           # SourceInstanceId.Entity, .Instance: not reference 0 (none) but
                p.write_bit(1)           # reference 1, which is the ScriptPlayerId
                p.write_bit(0)
        else:
            p.write_bit(1)               # ScriptPlayerId.Entity: not the reference -> read in full
            p.write_bits(0, 8)           #   SerializeIntPacked(0)
            p.write_bit(1)               # ScriptPlayerId.Instance: not the reference -> delta int
            _write_int_delta(p, 0)
            p.write_bit(0)               # SourceInstanceId.Entity = reference 0 (none)
            p.write_bit(0)               # SourceInstanceId.Instance = reference 0 (none)
        write_creation(p, state.get("creation") or ())
        p.write_bit(0)                   # HasButtons
        custom = sorted((state.get("custom_data") or {}).items())
        p.write_bit(1 if custom else 0)  # HasCustomData
        for k, (node, bits) in enumerate(custom):
            if state["nodes"] > 1:
                _write_up_to(p, node, state["nodes"])
            write_small(p, bits.num_bits)
            append_bits(p, bits)
            p.write_bit(1 if k + 1 < len(custom) else 0)    # more
        if sim:
            p.write_bit(0)               # Simulated: no entries in the per-instance list
        changes.mark(p, inst_id, script, start)
    p.write_bit(0)                       # end of instances
    if sim:
        p.write_bit(0)                   # no earlier data-at-frame record
        _write_unchanged(p)              # FDSSyncEntityIdData (27aa4c90): unchanged
        p.write_bit(0)                   # no bit array (148b09ee0)
        _write_int_delta(p, 0)           # 146f1df50
    if main_entity_value is not None:
        write_small(p, main_entity_value)
    return p


def encode_ds_data(instances: list[tuple], mode: int = DS_SYNC_VIEWED,
                   frame_offset: int = 0, main_entity_value: int | None = None) -> BitWriter:
    """Everything after an entity's buckets when it has DS data (ReceiveEntity)."""
    payload = encode_ds_payload(instances, mode, main_entity_value)
    w = BitWriter()
    w.told = (mode, frame_offset, instances)             # for the decode log
    w.payload, w.last = payload, main_entity_value       # for changes.py
    w.write_bit(1)                       # HasDSData
    w.write_bits(mode & 3, 2)            # DS sync mode
    write_small(w, frame_offset)         # A: frame = partition frame - A
    w.write_bit(0)                       # no second frame
    write_small(w, 0)                    # C
    w.write_bit(0)                       # no optional block
    write_netid(w, payload.num_bits)     # L
    append_bits(w, payload)
    return w


def _read_run(r: BitReader) -> int:
    """Inverse of _write_run: how many queries answer 0 before the one that answers 1."""
    by_bits = {tuple(v): (k, True) for k, v in _RUN_CODES.items()}
    by_bits.update({tuple(v): (k, False) for k, v in _RUN_CONTINUE.items()})
    by_bits[tuple(_RUN_LONG)] = (16, None)
    total = 0
    while True:
        bits: tuple = ()
        while bits not in by_bits:
            bits += (r.read_bit(),)
            if len(bits) > 10:
                raise ValueError("bad run code")
        n, ends = by_bits[bits]
        if ends is None:                 # long run: 16 + x
            if not r.read_bit():
                n += r.read_bits(4)
            elif not r.read_bit():
                n += r.read_bits(8)
            ends = False
        total += n
        if ends:
            return total


def _read_delta_form(r: BitReader) -> bool:
    """Start of a generic delta: True = changed, in the form with type tags; False = unchanged."""
    if r.read_bit():
        return True
    if _read_run(r) != 1:
        raise BucketPayloadUnknown("generic deltas without type tags are not modelled")
    return False


def decode_ds_data(r: BitReader) -> dict:
    """Inverse of encode_ds_data, called after HasDSData = 1 was read."""
    out = {"mode": r.read_bits(2), "frame_offset": read_small(r), "instances": []}
    if r.read_bit():                     # built on an earlier update (changes.py): the frame after that one, counted back
        out["first_offset"] = read_small(r)
    out["acked_offset"] = read_small(r)
    if r.read_bit():
        raise BucketPayloadUnknown("DS data optional block is not modelled")
    length = read_netid(r)
    end = r._pos + length
    sim = out["mode"] == DS_SYNC_SIMULATED
    if r.read_bit() or r.read_bit():
        raise BucketPayloadUnknown("DS interface data is not modelled")
    inst_id = 0
    while r.read_bit():
        inst_id += _read_int_delta(r)
        if r.read_bit():
            raise BucketPayloadUnknown("DS instance baselines are not modelled")
        script = read_netid(r)
        active = bool(r.read_bit())
        state = {}
        if active:
            if _read_delta_form(r):      # BranchBits: whole array
                if [r.read_bit() for _ in range(4)] != [1, 1, 1, 1] or r.read_bits(32) != TAG_BITS:
                    raise BucketPayloadUnknown("DS branch bits sent word by word are not modelled")
                state["branch_bits"] = r.read_bits(32)
                state["branch_value"] = sum(r.read_bits(32) << (32 * i)
                                            for i in range((state["branch_bits"] + 31) // 32))
                if not r.read_bit():
                    raise ValueError("DS branch bits: missing end bit")
            if _read_delta_form(r):      # VariableScope: type, members unchanged
                if [r.read_bit() for _ in range(4)] != [1, 1, 1, 1] or r.read_bits(32) != TAG_DSTC:
                    raise BucketPayloadUnknown("DS variables without a type change are not modelled")
                if [r.read_bit() for _ in range(3)] != [1, 1, 1]:
                    raise BucketPayloadUnknown("DS variables type store is not modelled")
                wide = r.read_bit()
                if (wide and r.read_bit()) or r.read_bit():
                    raise BucketPayloadUnknown("DS variables type ids above 16 bits / negative are not modelled")
                state["var_type"] = r.read_bits(16 if wide else 8)
                state["var_members"] = _read_run(r)
            if sim and r.read_bit():
                raise BucketPayloadUnknown("DS Simulated list (148b0b7f0) is not modelled")
            if r.read_bit():
                raise BucketPayloadUnknown("DS recipe guid is not modelled")
            if not r.read_bit():         # started by another script on this entity
                if not r.read_bit():
                    raise BucketPayloadUnknown("DS script player id is not modelled")
                state["parent"] = _read_int_delta(r)
                if [r.read_bit() for _ in range(5)] != [0, 1, 0, 1, 0]:
                    raise BucketPayloadUnknown("DS source instance is not modelled")
            elif r.read_bits(8) or not r.read_bit() or _read_int_delta(r) or r.read_bit() or r.read_bit():
                raise BucketPayloadUnknown("DS script player id / source instance are not modelled")
            if r.read_bit() or r.read_bit():
                raise BucketPayloadUnknown("DS creation data are not modelled")
        if r.read_bit():
            raise BucketPayloadUnknown("DS buttons are not modelled")
        more = r.read_bit()
        while more:                      # the notes of its states; how many states it has is not on the wire
            if script not in DS_NODES:
                raise BucketPayloadUnknown("DS custom data of this script is not modelled")
            node = _read_up_to(r, DS_NODES[script])
            state.setdefault("custom_data", {})[node] = [r.read_bit() for _ in range(read_small(r))]
            more = r.read_bit()
        if sim and r.read_bit():
            raise BucketPayloadUnknown("DS Simulated per-instance list is not modelled")
        out["instances"].append({"id": inst_id, "script": script, "active": active, **state})
    if sim and (r.read_bit() or _read_delta_form(r) or r.read_bit() or _read_int_delta(r)):
        raise BucketPayloadUnknown("DS Simulated data-at-frame record is not modelled")
    if r._pos < end:
        out["main_entity_value"] = read_small(r)
    assert r._pos == end, "DS payload length mismatch"
    return out


class BucketPayloadUnknown(NotImplementedError):
    """Raised only when a caller asks to emit a non-empty component bucket,
    whose quantisation is capture-gated (ENTITYSYNC_SPEC N1)."""


def try_out(entities) -> None:
    """Write everything these entities will send, once, and throw it away: what is wrong with them shows here and not in
    the middle of a world message. Entities remember what they sent, so make them again afterwards."""
    for e in entities:
        for payload in e.bucket_payloads.values():
            if callable(payload):
                payload(e.appear_frame)
        if callable(e.ds_data):
            e.ds_data(e.appear_frame)


def encode_bucket_payload(entity: Entity, bucket: int, frame: int = 0) -> BitWriter:
    """Returns the payload stored for a bucket: a ready BitWriter, or a function
    of the partition frame that builds one (for payloads that carry a frame
    offset). Anything else is refused rather than invented."""
    pre = entity.bucket_payloads.get(bucket)
    if isinstance(pre, BitWriter):
        return pre
    if callable(pre):
        return pre(frame)
    raise BucketPayloadUnknown(
        f"component bucket {bucket} of entity {entity.entity_id} is capture-gated "
        f"(ENTITYSYNC_SPEC N1); decode a channel-3 capture to get the bytes"
    )


class WorldStateProducer:
    """Emits the EntitySync stream the client's ProcessServerWorldState consumes.

    Framing is recovered; call build/start_replication for the baseline and
    produce_frame for deltas. Entities with bucket_mask != 0 need captured
    component bytes (encode_bucket_payload)."""

    def __init__(self, controller_id: int = 0) -> None:
        self.entities: dict[int, Entity] = {}
        self._shown: set[int] = set()            # entities the game has been sent (see _fit)
        self._crowded: set[int] = set()          # whose script data no message had room for (named once in failures)
        self._held: dict[int, int] = {}          # left out while the rest of its group went -> how many messages in a row
        self._waits: dict[int, int] = {}         # share: a group (by its leader) of which nothing went -> how many messages in a row
        self._parting: set[int] = set()          # leaving marks sent, answer not known yet
        self._data_frame: dict[int, int] = {}    # entity -> the newest message that carried its script data
        self.sent = Sent(0)                      # what the last message carried (see arrived and lost)
        self.failures: list[tuple[int, Exception]] = []      # what the last message had to do without
        self.frame_index = 0
        self.partition_sequence = BASELINE_PARTITION_SEQUENCE
        self.controller_id = controller_id
        # Input acknowledgement (READ, emulator_out/ghidra/out/step6/v2swarm0304/NOTES.md):
        #   P1 = the highest FInputCommand.Frame the server has received (the client stores it as LastAck);
        #   P2 + P3 = that frame minus this message's FrameRange.Last. The client steers its frame clock until
        #   that is 0 or 1, so its input frame sits on the server's frame. Clamped to -5..60: below -5 three
        #   times in a row makes the client jump its clock, which has never been seen running.
        self.last_ack = 0            # set by the server as input commands arrive; never lowered
        self.steer_clock = False     # True: also send P3
        self.oneshot_ack = 0         # P4: Id of the player's newest click the server has; the game repeats each until then
        self.skip = world_skip(switches.text("ALTA_WORLD_SKIP", None))
        self.share = world_share()   # ALTA_WORLD_SHARE
        if self.share:
            self.skip = SKIP_STILL
        self.waits = self.share and switches.on("ALTA_ROOM_WAITS")
        self.own_still = self.skip == SKIP_STILL and (self.waits or switches.on("ALTA_OWN_STILL"))
        self.numbers_once = switches.on("ALTA_NUMBERS_ONCE")
        self.pace = PACE_MOST        # ALTA_ROOM_WAITS
        self._late: dict[int, list] = {}     # ALTA_ROOM_WAITS: entity -> [the frame since which it waits for room, what of it, said as still waiting]
        self._late_notes: list = []          # (frames, entity, what of it, it went) not written to the log yet
        self._late_line = -LATE              # the frame of the last line
        self.scripts = changes.Told()     # ALTA_CHANGES_ONLY, ALTA_CARRIED_CHANGED
        self._numbers: dict = {}     # the announced numbers the game confirmed
        self._told: dict = {}        # entity -> the turn its record last went out (share)
        self.waited: list[int] = []  # had something new, and no room in the last message (share)
        self._written: dict = {}     # entity -> what its newest written record said ("2")
        self.got: dict[int, int] = {}  # entity -> the frame of the first message with its script data that the game says it has (give.there)
        self._known: dict = {}       # entity -> (message frame, what it said) the game confirmed ("still")
        self._turn = 0               # messages made, for "2"
        self.skipped: list[int] = []  # left out of the last message

    def add_entity(self, e: Entity) -> None:
        self.entities[e.entity_id] = e

    # -- taking an entity away again ----------------------------------------------
    # READ (148c28590): the game keeps an entity until a message marks it as leaving. The mark is a record of its own,
    # without buckets; a normal record that follows brings the entity back, so from then on it is not listed at all.
    # The mark goes out once, and again only when the game's packet numbers say that the message was lost: a second
    # mark for an entity that is gone would make the game end it a second time.
    def remove_entity(self, entity_id: int, delay: bool = False) -> bool:
        """Take an entity out of the world. `delay`: the game keeps it for 20 more frames. -> False: no such entity,
        or it is leaving already."""
        e = self.entities.get(entity_id)
        if e is None or e.leaving:
            return False
        self._crowded.discard(entity_id)
        self._held.pop(entity_id, None)
        if entity_id in self._shown:
            e.leaving, e.leaver_delay = True, int(delay)
        else:
            del self.entities[entity_id]                 # the game has never heard of it
        return True

    def arrived(self, sent: Sent) -> None:
        """The game has this message: what it was told to take out is forgotten here too."""
        self.pace = min(PACE_MOST, self.pace + PACE_MORE)
        self._numbers.update(sent.numbers)
        self.scripts.arrived(sent.updates)
        for number, said in sent.said.items():
            if number not in self._known or self._known[number][0] < sent.frame:
                self._known[number] = (sent.frame, said)
        for e in sent.data:
            if self.entities.get(e.entity_id) is e:
                self.got[e.entity_id] = min(sent.frame, self.got.get(e.entity_id, sent.frame))
        for e in sent.leaving:
            self.got.pop(e.entity_id, None)
            if self.entities.get(e.entity_id) is e:
                del self.entities[e.entity_id]
            self._parting.discard(e.entity_id)
            self._shown.discard(e.entity_id)
            self._data_frame.pop(e.entity_id, None)
            self._written.pop(e.entity_id, None)
            self._known.pop(e.entity_id, None)
            self._told.pop(e.entity_id, None)

    def lost(self, sent: Sent) -> None:
        """The game never got this message: what was only in it goes out again with the next one. Script data does
        not when a newer message had it too: that one held everything, and has an answer of its own."""
        self.pace = max(PACE_LEAST, self.pace * 3 // 4)
        self.scripts.lost(sent.updates)
        for e in sent.leaving:
            self._parting.discard(e.entity_id)
        for number in sent.said:                 # not sure any more what the game has of it: it goes out again
            self._known.pop(number, None)
        numbers = {e.entity_id for e in sent.data}
        for e in sent.data:
            if (self.entities.get(e.entity_id) is e and not e.leaving and callable(e.ds_lost)
                    and self._data_frame.get(e.entity_id) == sent.frame):
                # With changes.py the leader's data can have gone out again without this: then nobody else sees to it.
                e.ds_lost(bool(e.ds_leader) and (e.ds_leader not in numbers or self.scripts.on))

    # -- field blocks (ENTITYSYNC_SPEC §7) -----------------------------------
    # Field names follow the client's own record registrar 1468591a0 (overnight
    # team 2026-12-21): P0 lands at record+0x17c = ControllerId, P1 at +0x180 =
    # LastAck, and +0x184 = P1 - B3 = AckedInputFrameAsOfEntry. The spec had
    # P0/P1 one name off. Bit widths are unchanged. Names are GUESS until the
    # decoder 1483cab90 is read; the widths are SEEN.
    @staticmethod
    def build_preamble(controller_id: int = 0, last_ack: int = 0, input_diff: int = 0,
                       diff_adj: int = 0, oneshot_ack: int = 0,
                       first_sim_partition: int = 0, pending_bitmap: int = 0) -> BitWriter:
        p = BitWriter()
        write_packed_u32(p, controller_id)       # P0 ControllerId   (rec+0x17c)
        write_packed_u32(p, last_ack)            # P1 LastAck        (rec+0x180)
        write_packed_u32(p, input_diff)          # P2 LastInputDiff
        write_packed_i32(p, diff_adj)            # P3 adjustment (signed)
        write_packed_u32(p, oneshot_ack)         # P4 OneShotAck
        write_packed_u32(p, first_sim_partition)  # P5 FirstSimulatedPartition
        p.write_bits(pending_bitmap & 0xFF, 8)   # P6 PendingSimulatedPartitionBitmap
        return p

    @staticmethod
    def build_body(partition_id: int, seq: int, frame_first: int, frame_last: int,
                   mode: int, entities: list[Entity], *, prune_frame: int = 0, b3: int = 0,
                   encoded: dict | None = None, numbers: dict | None = None) -> BitWriter:
        b = BitWriter()
        write_packed_u32(b, partition_id)        # B0 partition id
        write_packed_u32(b, seq)                 # B1 PartitionSequence (baseline=1)
        write_packed_i32(b, prune_frame)         # B2 PruneFrame (rec+0x178); >0 deletes manifest frames before it
        write_packed_u32(b, b3)                  # B3 (-> 0 so rec+0x184 == P1)
        b.write_bit(1)                           # HasPayload
        leavers = [e for e in entities if e.leaving]
        write_packed_u32(b, len(leavers))        # LeaverTransitionBits count (spec "BoolCount")
        for ent in leavers:
            b.write_bit(ent.leaver_delay & 1)    # one entry per leaving entity, in entity order
        write_announced(b, ANNOUNCED if numbers is None else numbers)    # NetId-update block
        b.write_bits(frame_first & 0xFFFFFFFF, 32)   # FrameRange.First
        b.write_bits(frame_last & 0xFFFFFFFF, 32)    # FrameRange.Last (server frame)
        b.write_bits(mode & 0xFF, 8)             # EEntitySyncMode
        for ent in entities:
            ready = (encoded or {}).get(ent.entity_id)
            append_bits(b, ready if ready is not None else
                        WorldStateProducer.build_entity(ent, frame_last, WorldStateProducer.script_data(ent, frame_last)))
        b.write_bit(0)                           # end of entities
        return b

    @staticmethod
    def script_data(ent: Entity, frame: int):
        """The entity's script data for this frame, or None. Asking may count as sending it (it goes out once)."""
        if not WRITE_DS_DATA_BIT or ent.leaving:
            return None
        return ent.ds_data(frame) if callable(ent.ds_data) else ent.ds_data

    @staticmethod
    def build_entity(ent: Entity, frame: int, ds) -> BitWriter:
        return WorldStateProducer.finish_record(ent, WorldStateProducer.build_record(ent, frame), ds)

    RECORD_END_BITS = int(WRITE_DS_DATA_BIT) + int(WRITE_VOXEL_BIT)      # after a record without script data

    @staticmethod
    def build_record(ent: Entity, frame: int) -> BitWriter:
        """An entity's part of the message up to its script data. Making it can count as sending it (the body's
        resting place is told three times), so it is made once a message."""
        b = BitWriter()
        b.write_bit(1)                           # MoreEntities
        b.write_bits(ent.entity_id & 0xFFFFFFFF, 32)
        b.write_bit(1 if ent.leaving else 0)     # Leaving (spec "HasBool")
        if ent.leaving:
            return b                             # the client reads no bucket mask for a leaver
        b.write_bits(ent.bucket_mask & 0x7, 3)
        for bucket in range(3):
            if (ent.bucket_mask >> bucket) & 1:
                append_bits(b, encode_bucket_payload(ent, bucket, frame))
        return b

    @staticmethod
    def finish_record(ent: Entity, record: BitWriter, ds) -> BitWriter:
        b = BitWriter()
        append_bits(b, record)
        if ent.leaving:
            return b
        if WRITE_DS_DATA_BIT:
            if ds is None:
                b.write_bit(0)                   # HasDSData = 0 (ReceiveEntity)
            else:
                append_bits(b, ds)               # HasDSData = 1, header and payload (encode_ds_data)
        if WRITE_VOXEL_BIT:
            b.write_bit(0)                       # HasVoxelModification = 0 (148c99360)
        return b

    def _fit(self, entities: list[Entity], frame: int, room: int | None) -> tuple[list[Entity], dict]:
        """The entities that fit in one message with `room` bits for them, with their bits. What the game already has
        always goes in, so its records take their room first. Script data takes what is left, and a newcomer too; what
        does not fit waits for the next message (run 022931 lost a backpack and the body's scripts to a message that
        was too big). It matters most after a loss: everything that was lost is due again in the same message.
        What waits is asked for again, so it carries the date of the message it really goes out in, and entities whose
        data belongs together (Entity.ds_leader) go together or wait together.
        With a limit (the live server) an entity that cannot be written is left out of this message and named in
        `failures`: the game keeps what it has of it, and the others go on. Without one the error is raised."""
        records, groups, data = {}, {}, {}
        resting = set()                          # Entity.quiet: the game has it as it is
        for ent in sorted(entities, key=lambda e: e.entity_id not in self._shown):     # stable: ids stay in order
            try:
                ds = None
                if (ent.quiet and not ent.leaving and ent.entity_id in self._known
                        and self._known[ent.entity_id][0] >= ent.moved_frame):       # it confirmed what it says now
                    ds = self._scripts(ent, frame)
                    if ds is None:
                        resting.add(ent.entity_id)
                        continue
                record, ds = self.build_record(ent, frame), ds if ds is not None else self._scripts(ent, frame)
            except Exception as ex:  # noqa: BLE001 - whatever is wrong with one entity
                if room is None:
                    raise
                self.failures.append((ent.entity_id, ex))
                if callable(ent.ds_lost):
                    ent.ds_lost()
                continue
            records[ent.entity_id] = record
            if ds is not None:
                data[ent.entity_id] = ds
            if ds is not None or ent.entity_id not in self._shown:
                groups.setdefault(ent.ds_leader or ent.entity_id, []).append(ent)
        here, movers, kept_free = {i for i in records if i in self._shown}, [], 0
        self.waited, rested, loose = [], [], set()       # loose: shown, has script data due, and may wait (share)
        late: dict[int, str] = {}                # ALTA_ROOM_WAITS: entity -> what of it finds no room in this message (_say_late)
        if self.share and room is not None:
            for ent in entities:
                i = ent.entity_id
                if i in here and not ent.leaving and (ent.shares and not ent.ds_leader or self.waits and i not in PLAYER_ENTITY_IDS):
                    here.discard(i)              # not sure of a place; one with nothing new needs none
                    if i in data:                # its record goes with the data or waits with it. MEASURED 25 Dec: when after
                        loose.add(i)             # a loss everything is due, the records alone can be more than a message holds
                    elif self._news(ent, records[i], frame):
                        movers.append(ent)
                    else:
                        rested.append(ent)
        left = None if room is None else room - sum(records[i].num_bits + self.RECORD_END_BITS for i in here)
        if movers:
            kept_free = min(sum(records[e.entity_id].num_bits + self.RECORD_END_BITS for e in movers),
                            max(0, left) // SHARE_RESERVE)
            left -= kept_free
        hold = max(0, room - self.pace) if self.waits and room is not None else 0        # only for what is urgent

        def more(ent) -> int:
            """The bits it takes beside what already has its room."""
            i = ent.entity_id
            return ((0 if i in self._shown and i not in loose else records[i].num_bits + self.RECORD_END_BITS)
                    + (data[i].num_bits - 1 if i in data else 0))
        filled = False                           # has script data or a newcomer taken room in this message?
        for leader, group in self._by_wait(groups):
            go = group
            if kept_free and not filled and sum(map(more, group)) > left:
                left, kept_free = left + kept_free, 0        # it needs all there is, or it would never go
            most = left
            if hold and filled and not self._urgent(group):
                most = left - hold
            if left is not None and sum(map(more, group)) > most:
                go, free = [], left
                if not filled:                   # nor will it fit next time, as things are: what does fit goes now
                    # The leader first, then (ALTA_WORLD_SHARE) what waited longest: the body's data can be due in every message
                    # (health that comes back: MEASURED, run 20261226-232043, 60 in a row), and the end of the row would never go.
                    for ent in (group[:1] + sorted(group[1:], key=lambda e: -self._held.get(e.entity_id, 0) if self.share else 0)
                                if more(group[0]) <= free and len(group) > 1 else ()):
                        if more(ent) <= free:
                            go.append(ent)
                            free -= more(ent)
                    rest = [e for e in group if e not in go]
                    if go:                       # they are asked for again, without those that went: it is no fault yet.
                        for ent in rest:         # MEASURED 23 Dec: one message, when a trader's window opens
                            self._held[ent.entity_id] = self._held.get(ent.entity_id, 0) + 1
                        rest = [e for e in rest if self._held[e.entity_id] >= self.HELD_MOST]
                    self._tell_crowded(rest, sum(map(more, group)))
                for ent in group:
                    if ent not in go:
                        late[ent.entity_id] = "its script data" if ent.entity_id in self._shown else "it is new"
                        if callable(ent.ds_lost) and data.pop(ent.entity_id, None) is not None:
                            ent.ds_lost(bool(go))
                        data.pop(ent.entity_id, None)
                        if ent.entity_id in loose and self._news(ent, records[ent.entity_id], frame):
                            movers.append(ent)           # its data waits; where it is now may still find room
            if left is not None:
                left -= sum(map(more, go))
            filled = filled or bool(go)
            if self.share:
                self._waits[leader] = 0 if go else self._waits.get(leader, 0) + 1
            here.update(e.entity_id for e in go)
        if movers:
            left += kept_free                    # 0 when a group took it
            stop = min(hold, max(0, left - kept_free))       # what the pace leaves free; a part is always theirs
            for ent in self._in_turn(movers):
                bits = records[ent.entity_id].num_bits + self.RECORD_END_BITS
                if bits <= left - stop:
                    left -= bits
                    here.add(ent.entity_id)
                else:
                    self.waited.append(ent.entity_id)
                    late.setdefault(ent.entity_id, "where it is")
        for ent in self._unsaid(rested):         # share: said once more when there is room to spare
            left -= records[ent.entity_id].num_bits + self.RECORD_END_BITS
            if left < hold:
                break
            here.add(ent.entity_id)
        chosen = [e for e in entities if e.entity_id in here]
        chosen = self._leave_out_quiet(chosen, records, data, frame)
        for ent in chosen if not self.skip else ():
            if ent.quiet and not ent.leaving and ent.entity_id not in data:
                said = self._dated(ent, records[ent.entity_id], frame)
                if said is not None:             # what `arrived` takes as known
                    self.sent.said[ent.entity_id] = said
        self.skipped = sorted({*self.skipped, *resting}) if resting else self.skipped
        for ent in chosen:
            self._shown.add(ent.entity_id)
            self._told[ent.entity_id] = self._turn
            if ent.leaving:
                self._parting.add(ent.entity_id)
                self.sent.leaving.append(ent)
                self.scripts.forget(ent.entity_id)
            elif ent.entity_id in data:
                self._held.pop(ent.entity_id, None)
                self.sent.data.append(ent)
                self._data_frame[ent.entity_id] = frame
                update = self.scripts.note(ent.entity_id, data[ent.entity_id]) if self.scripts.on else None
                if update is not None:
                    self.sent.updates[ent.entity_id] = update
                if hasattr(data[ent.entity_id], "told"):
                    self.sent.scripts[ent.entity_id] = data[ent.entity_id].told
        self.sent.entities = [e.entity_id for e in chosen]
        if self.waits and (late or self._late or self._late_notes):
            self._say_late(late, here, frame)
        return chosen, {e.entity_id: self.finish_record(e, records[e.entity_id], data.get(e.entity_id)) for e in chosen}

    def _say_late(self, late: dict, went: set, frame: int) -> None:
        """ALTA_ROOM_WAITS: the line of LATE. `late`: entity -> what of it found no room in this message; `went`: who is in it. A wait
        ends when the thing is in a message with nothing of it left behind; one that is taken out of the world before that is forgotten."""
        notes = self._late_notes
        for i in [i for i in self._late if i not in late]:
            since, what, _said = self._late.pop(i)
            if frame - since >= LATE and i in went:
                notes.append((frame - since, i, what, True))
        for i, what in late.items():
            row = self._late.setdefault(i, [frame, what, False])
            if not row[2] and frame - row[0] >= LATE * STILL:
                row[2] = True
                notes.append((frame - row[0], i, row[1], False))
        if not notes or frame - self._late_line < LATE:
            return
        self._late_line = frame
        notes.sort(reverse=True)

        def said(note) -> str:
            frames, i, what, gone = note
            ent = self.entities.get(i)
            name = f"entity {i}" + (f" ({ent.archetype})" if ent is not None and ent.archetype else "")
            return f"{name}, {what}: {frames * FRAME:.1f} s" + ("" if gone else " and it still waits")
        log.info("[ROOM] %d thing(s) waited a second or more for room in a message (the pace is %d bits a message): %s%s", len(notes), self.pace,
                 "; ".join(map(said, notes[:LATE_NAMED])), f"; {len(notes) - LATE_NAMED} more" if len(notes) > LATE_NAMED else "")
        notes.clear()

    def _scripts(self, ent: Entity, frame: int):
        """script_data, with changes.py only what changed of it; None also when the game has it all."""
        ds = self.script_data(ent, frame)
        if ds is None or not self.scripts.on:
            return ds
        return self.scripts.shorten(ent.entity_id, bool(ent.ds_leader), ds, frame)

    @staticmethod
    def _urgent(group: list) -> bool:
        """The player's own, and what has no place of its own in the world: windows, sounds, the flash of a shot."""
        return not all(e.shares for e in group)

    def _by_wait(self, groups: dict) -> list:
        """[(leader, group)] in the order they are asked. When things share, the player's own data may be so much, and due in
        every message, that nothing else finds room beside it: then what waited SHARE_WAIT messages goes first, and the player's
        own waits for one message, all of it together."""
        self._waits = {leader: n for leader, n in self._waits.items() if n and leader in groups}
        long = lambda one: -n if (n := self._waits.get(one[0], 0)) >= SHARE_WAIT else 0      # noqa: E731
        if not self.waits:
            return sorted(groups.items(), key=long)

        def order(one):                          # urgent, then what the game has, then newcomers; each time near things first
            group = one[1]
            if self._urgent(group):              # a long row of waiting things holds the player's own up for two messages at most
                n = self._waits.get(one[0], 0)
                return -10 ** 6 - n if n >= 2 else 0, 0, 0.0
            return long(one), 1 + (group[0].entity_id not in self._shown), min(map(self._far, group))
        return sorted(groups.items(), key=order)

    def _far(self, ent: Entity) -> float:
        body = self.entities.get(PLAYER_ENTITY_IDS[-1])
        x, y = body.position[:2] if body is not None else (0.0, 0.0)
        return math.hypot(ent.position[0] - x, ent.position[1] - y)

    @staticmethod
    def _dated(ent: Entity, record: BitWriter, frame: int):
        """What this record says, with the entries' own frames (record_said), or None."""
        said = record_said(record, ent.bucket_mask)
        return said and (said[0],) + tuple(b if b[1] is None else (b[0], frame - b[1]) + b[2:] for b in said[1:])

    def _news(self, ent: Entity, record: BitWriter, frame: int) -> bool:
        """Does this record say something the game has not confirmed?"""
        said = self._dated(ent, record, frame)
        return said is None or self._known.get(ent.entity_id, (0, None))[1] != said

    def _unsaid(self, entities: list[Entity]) -> list[Entity]:
        """Of these, the few that have not been in a message for the longest time, once that is long (SAY_AGAIN)."""
        old = [e for e in entities if self._turn + 1 - self._told.get(e.entity_id, 0) >= SAY_AGAIN]
        return sorted(old, key=lambda e: self._told.get(e.entity_id, 0))[:SAY_AT_ONCE]

    def _in_turn(self, movers: list[Entity]) -> list[Entity]:
        """Who goes first: what is near, then who has waited longest for how far away it is."""
        def order(ent):
            far = self._far(ent) if ent.shares else 0.0          # ALTA_ROOM_WAITS: the player's own has no place, and goes first
            if far <= SHARE_NEAR:
                return 0, far
            patience = next((n for to, n in SHARE_PATIENCE if far <= to), 8)
            return 1, -(self._turn + 1 - self._told.get(ent.entity_id, 0)) / patience, far
        return sorted(movers, key=order)

    def _leave_out_quiet(self, chosen: list[Entity], records: dict, data: dict, frame: int) -> list[Entity]:
        """ALTA_WORLD_SKIP: take out of `chosen` the records that would tell the game nothing new. Their room was counted
        all the same (the numbers interest.py works with do not change); only fewer bits are written."""
        self.skipped = []
        if not self.skip:
            return chosen
        again = {e.entity_id for e in self._unsaid([e for e in chosen if self._known.get(e.entity_id)])} if self.skip == SKIP_STILL else ()
        self._turn += 1
        keep = []
        for ent in chosen:
            i = ent.entity_id
            said = None
            own = i == PLAYER_ENTITY_IDS[-1] if self.own_still else ent.ds_leader or i in PLAYER_ENTITY_IDS or i == self.controller_id
            if not (ent.leaving or i in data or own):
                said = self._dated(ent, records[i], frame)
            if said is None:
                keep.append(ent)
                continue
            if self.skip == SKIP_ALTERNATE:
                quiet = self._turn % 2 == 0 and self._written.get(i) == said
            else:
                quiet = self._known.get(i, (0, None))[1] == said
            if quiet and i not in again:
                self.skipped.append(i)
                continue
            self._written[i] = said
            self.sent.said[i] = said
            keep.append(ent)
        return keep

    HELD_MOST = 60                               # messages in a row (about a second) before a held one is named a fault
    RECORD_BITS_MOST = 730, 300                  # an entity with a place, a direction and a recipe (MEASURED: 723); no place

    def full_bits(self) -> int:
        """What a message takes in which everything that is in the world now goes out from the start. Only for asking
        before the first message: whoever gave its script data here is told that it did not go out."""
        total = 400                              # the message around them, about 250
        for ent in self.entities.values():
            ds = self.script_data(ent, max(1, ent.appear_frame))
            total += self.RECORD_BITS_MOST[MOVEMENT_BUCKET not in ent.bucket_payloads] + (ds.num_bits if ds is not None else 0)
            if ds is not None and callable(ent.ds_lost):
                ent.ds_lost(True)
        return total

    def _tell_crowded(self, entities: list[Entity], bits: int) -> None:
        """Name once, in `failures`, what no message has room for."""
        new = [e.entity_id for e in entities if e.entity_id not in self._crowded]
        self._crowded.update(new)
        if new:
            self.failures.append((new[0], ValueError(
                f"{bits} bits more do not fit beside what is in the world; {new} wait until something leaves")))

    @staticmethod
    def build_message(preamble: BitWriter, bodies: list[BitWriter]) -> BitWriter:
        m = BitWriter()
        write_packed_u32(m, preamble.num_bits)
        append_bits(m, preamble)
        for body in bodies:
            m.write_bit(1)                       # More
            write_packed_u32(m, body.num_bits)
            append_bits(m, body)
        m.write_bit(0)                           # no more bodies
        return m

    @staticmethod
    def build_chunked(message: BitWriter, oob: bool = False) -> BitWriter:
        """Large-message wrapper (SEEN): u32 Type, u32 NumBits, then the bits."""
        c = BitWriter()
        c.write_uint32(CHUNK_TYPE_OOB if oob else CHUNK_TYPE_DELTA)
        c.write_uint32(message.num_bits)
        append_bits(c, message)
        return c

    # -- high level ----------------------------------------------------------
    def _simulated_entities(self, frame: int | None = None) -> list[Entity]:
        """The entities a message for `frame` carries, in ascending id order."""
        return sorted((e for e in self.entities.values() if e.entity_id not in self._parting
                       and (frame is None or frame >= e.appear_frame)), key=lambda e: e.entity_id)

    def start_replication(self, frame: int = 0) -> bytes:
        """Baseline burst: one partition (seq=1) seating the current entities as
        Simulated. Returns the message bytes (not yet bunch/packet wrapped)."""
        preamble = self.build_preamble(controller_id=self.controller_id,
                                       first_sim_partition=0, pending_bitmap=0)
        body = self.build_body(partition_id=0, seq=BASELINE_PARTITION_SEQUENCE,
                               frame_first=0, frame_last=frame, mode=SYNC_SIMULATED,
                               entities=self._simulated_entities(frame))
        msg = self.build_message(preamble, [body])
        return msg.to_bytes()

    def produce_frame(self, frame: int | None = None) -> bytes:
        """One per-tick delta frame. `frame` is the server frame for
        FrameRange.Last (default: one more than the last frame sent)."""
        return self.produce_frame_bits(frame).to_bytes()

    def produce_frame_bits(self, frame: int | None = None, max_bits: int | None = None) -> BitWriter:
        self.frame_index = self.frame_index + 1 if frame is None else frame
        self.partition_sequence += 1
        self.sent, self.failures = Sent(self.frame_index), []
        lead = 0
        if self.steer_clock and self.last_ack > 0:
            lead = max(-5, min(60, self.last_ack - self.frame_index))
        preamble = self.build_preamble(controller_id=self.controller_id, last_ack=self.last_ack,
                                       diff_adj=lead, oneshot_ack=self.oneshot_ack,
                                       first_sim_partition=0)
        def message(entities, encoded, numbers=None):
            return self.build_message(preamble, [self.build_body(
                partition_id=0, seq=self.partition_sequence, frame_first=0, frame_last=self.frame_index,
                mode=SYNC_SIMULATED, entities=entities, encoded=encoded, numbers=numbers)])
        waiting = self._simulated_entities(self.frame_index)
        room = None
        if max_bits is not None:                 # less what an empty message takes; its size field grows with it
            leaving = [e for e in waiting if e.leaving]
            room = max_bits - 16 - message(leaving, {e.entity_id: BitWriter() for e in leaving}).num_bits
        chosen, encoded = self._fit(waiting, self.frame_index, room)
        numbers = dict(ANNOUNCED)
        if self.numbers_once:
            if not self.sent.data:
                numbers = {n: what for n, what in numbers.items() if self._numbers.get(n) != what}
            self.sent.numbers = numbers
        return message(chosen, encoded, numbers)

    @staticmethod
    def build_inline_bunch_payload(message: BitWriter) -> BitWriter:
        """Channel-3 bunch payload: Inline=1, then the packed-delta message
        (UAltaNetworkChannel::ReceivedBunch 145ffefa0)."""
        w = BitWriter()
        w.write_bit(1)
        append_bits(w, message)
        return w


# --- decoder (framing only; for the round-trip test) ------------------------
@dataclass
class DecodedEntity:
    entity_id: int
    bucket_mask: int
    leaving: bool = False
    leaver_delay: int = 0
    movement_frame_offset: int | None = None
    movement_bits: list | None = None       # the Movement sub-stream, bit by bit
    desire_frame_offset: int | None = None
    desire: dict | None = None              # {"replicating", "recipe", "guid"}
    has_ds_data: bool = False               # the per-entity DeclareScript sync flag (ReceiveEntity)
    has_voxel_data: bool = False            # the per-entity voxel modification flag (148c99360)
    ds: dict | None = None                  # {"mode", "frame_offset", "instances": [{"id", "script", "active"}]}
    grid_frame_offset: int | None = None    # bucket 2: which plants of a grid stand (read_spawn_grid_entry)
    grid_bits: list | None = None


def read_spawn_grid_entry(bits: list) -> dict:
    """Model of the client's read of a bucket 2 sub-stream (148c72410 -> 149e91bf0, 149e93810, 149e94370), in the whole form that
    encode_spawn_grid_entry writes."""
    w = BitWriter()
    for bit in bits:
        w.write_bit(bit)
    r = BitReader(w.to_bytes(), len(bits))

    def number(widths) -> int:
        for k, width in enumerate(widths):
            if not r.read_bit():
                minus, v = r.read_bit(), r.read_bits(width)
                return -v if minus else v
        return 0
    assert r.read_bit() == 1, "the form with type tags"
    for what in ("entry", "element", "ValidIndices", "whole"):
        assert _read_run(r) == 0, what
    assert r.read_bits(32) == TAG_BITS
    count = r.read_bits(32)
    stand = sum(r.read_bits(32) << (32 * i) for i in range((count + 31) // 32))
    assert _read_run(r) == 0 and _read_run(r) == 0, "GridID, Data"
    values, k = [0] * 8, 0
    while True:
        k += _read_run(r)
        if k >= 8:
            break
        assert r.read_bits(32) == TAG_PRIM
        values[k] = number((4, 8, 16) if k < 4 else (8, 16, 32))
        k += 1
    assert k == 8 and r._pos == len(bits), (k, r._pos, len(bits))
    return {"count": count, "bits": stand, "key": tuple(values[:6]), "sums": tuple(values[6:])}


def read_movement_entry(bits: list) -> dict:
    """Model of the client's read of a Movement sub-stream (148c02890 ->
    149e91bf0 -> 149e90680, run codes 149e91dd0) for the default-baseline case.
    Returns {member name: value} for changed members; raises on anything the
    client would reject (bad tag, leftover skip at the end)."""
    import struct as _st
    pos = 0

    def bit():
        nonlocal pos
        b = bits[pos]
        pos += 1
        return b

    def nbits(n):
        return sum(bit() << i for i in range(n))

    st = {"active": True, "skip": 0, "pending": False}

    def query():
        if not st["active"]:
            return False
        if st["skip"]:
            st["skip"] -= 1
            return False
        if st["pending"]:
            st["pending"] = False
            return True
        if bit():
            return True
        for skip in (0, 2, 1, 4, 3):              # b2..b6
            if bit():
                st.update(pending=True, skip=skip)
                return False
        if not bit():                             # b7 = 0
            for skip in (5, 9, 7):                # b8,b9,b10 -> keys 6,10,8
                if bit():
                    st.update(pending=True, skip=skip)
                    return False
            st["skip"] = 12                       # continue code 13
            return False
        if not bit():                             # b7 = 1, b8 = 0
            if bit():                             # b9 = 1 -> key 7
                st.update(pending=True, skip=6)
                return False
            if bit():                             # b10 = 1 -> key 9
                st.update(pending=True, skip=8)
                return False
            st["skip"] = 12                       # continue code 12
            return False
        if not bit():                             # b8 = 1, b9 = 0
            if bit():                             # b10 = 1 -> key 11
                st.update(pending=True, skip=10)
                return False
            st["skip"] = 15                       # continue code 15
            return False
        if bit():                                 # b9 = 1, b10 = 1 -> key 14
            st.update(pending=True, skip=13)
            return False
        extra = 16                                # b10 = 0 -> long run: 16 + x
        if bit():
            extra += 0 if bit() else nbits(8)
        else:
            extra += nbits(4)
        st["skip"] = extra
        return False

    def prim_float():
        if not query():
            return None
        if nbits(32) != TAG_PRIM:
            raise ValueError("missing 'Prim' tag")
        if bit():
            raise ValueError("compressed float forms are not modelled")
        return _st.unpack("<f", _st.pack("<I", nbits(32)))[0]

    if bit():
        raise ValueError("only the default baseline (A=0) is modelled")
    tagged = bit()
    top = query()
    if not tagged:
        if top:
            raise ValueError("the form without type tags is not modelled")
        return {}
    out = {}
    st["active"] = top and query()

    def tag(expected):
        if nbits(32) != expected:
            raise ValueError(f"missing tag {expected:08x}")

    def inside():                                 # a struct, list or clip: its own question gates the ones within
        outer, st["active"] = st["active"], st["active"] and query()
        return outer

    def small_int():                              # 146f1df60
        width = 4 if not bit() else 8 if not bit() else 0 if bit() else 32
        return (-1 if bit() else 1) * nbits(width) if width else 0

    def animation_state():
        """149e94200, 149e94cc0, 149e93de0, 149e950a0: only a list of "this clip at this time"."""
        tag(TAG_OPTN)
        outer = inside()                          # FSyncAnimationState
        clips = []
        whole = inside()                          # Instructions
        count = 0
        if query():
            tag(TAG_ARR)
            count = small_int()
        query()                                   # elements compared from the far end
        for _ in range(count):
            element = inside()
            if not query():
                raise ValueError("an instruction with no kind stops the client's reader")
            tag(TAG_VRNT)
            if small_int() != _SAMPLE_INSTRUCTION:
                raise ValueError("only FSampleInstruction is modelled")
            sample = inside()
            clip = inside()
            pointer = inside()
            if query():
                tag(TAG_WEAK)
                asset = nbits(32) | nbits(32) << 32
            else:
                asset = 0
            st["active"] = pointer
            st["active"] = clip
            when = inside()
            at = prim_float() or 0.0
            st["active"] = when
            st["active"] = sample
            if any([query() for _ in range(4)]):  # Dependencies, BufferIndex, NodeIndex, bIsComplete
                raise ValueError("instruction fields other than the clip are not modelled")
            st["active"] = element
            clips.append((asset, at))
        st["active"] = whole
        if any([query() for _ in range(4)]):      # AnimationEvents, RagdollQuats, PoseYawOffset, PoseSceneOffset
            raise ValueError("AnimationState fields other than Instructions are not modelled")
        st["active"] = outer
        return clips

    for name in ("MovementState", "ParentTransform", "AnimationState"):
        if query():
            if name != "AnimationState":
                raise ValueError(f"{name} changes are not modelled")
            out[name] = animation_state()
    for name in ("TransformLocation", "TransformRotator", "TransformScale3D"):
        outer = st["active"]
        st["active"] = outer and query()
        vec = [prim_float() for _ in range(3)]
        if st["active"]:
            out[name] = tuple(vec)
        st["active"] = outer
    if query():                                   # ControllerId: FEntityId, one uint32
        if query():
            if nbits(32) != TAG_PRIM:
                raise ValueError("missing 'Prim' tag")
            if not bit():                         # 146f1e1b0: packed delta against baseline 0
                width = 8
            elif not bit():
                width = 16
            else:
                width = 0 if bit() else 32
            if width:
                neg = bit()
                value = nbits(width)
                out["ControllerId"] = -value if neg else value
            else:
                out["ControllerId"] = 0
    if query():                                   # TeleportIndex: bare int32, delta vs 0
        if nbits(32) != TAG_PRIM:
            raise ValueError("missing 'Prim' tag")
        if not bit():
            width = 8
        elif not bit():
            width = 16
        else:
            width = 0 if bit() else 32
        if width:
            neg = bit()
            value = nbits(width)
            out["TeleportIndex"] = -value if neg else value
        else:
            out["TeleportIndex"] = 0
    if query():                                   # bIsSynced: bool, one raw bit
        if nbits(32) != TAG_PRIM:
            raise ValueError("missing 'Prim' tag")
        out["bIsSynced"] = bool(bit())
    if query():
        raise ValueError("bIsDisjointHistory changes are not modelled")
    if top and not (st["skip"] == 0 and (st["pending"] or bit())):
        raise ValueError("entry does not end cleanly")
    if pos != len(bits):
        raise ValueError(f"{len(bits) - pos} bits left over")
    return out


@dataclass
class DecodedBody:
    partition_id: int
    sequence: int
    frame_first: int
    frame_last: int
    mode: int
    entities: list


@dataclass
class DecodedMessage:
    preamble_bits: int
    controller_id: int
    last_ack: int
    bodies: list
    diff_adj: int = 0


def decode_message(data: bytes, num_bits: int | None = None) -> DecodedMessage:
    """Inverse of build_message for the minimal (BoolCount=0, no NetId updates,
    bucket_mask=0) baseline/delta. Raises if an entity carries a bucket payload
    (that layout is capture-gated)."""
    r = BitReader(data, num_bits)
    pre_bits = read_packed_u32(r)
    controller_id = read_packed_u32(r)   # P0
    last_ack = read_packed_u32(r)        # P1
    read_packed_u32(r)          # P2
    diff_adj = read_packed_i32(r)   # P3
    read_packed_u32(r)          # P4
    read_packed_u32(r)          # P5
    r.read_bits(8)              # P6
    bodies = []
    while r.read_bit() == 1:
        read_packed_u32(r)      # bodyBits (framing length; we parse directly)
        partition_id = read_packed_u32(r)
        sequence = read_packed_u32(r)
        read_packed_i32(r)      # B2
        read_packed_u32(r)      # B3
        assert r.read_bit() == 1, "HasPayload expected"
        leaver_count = read_packed_u32(r)
        leaver_bits = [r.read_bit() for _ in range(leaver_count)]
        read_announced(r)
        frame_first = r.read_bits(32)
        frame_last = r.read_bits(32)
        mode = r.read_bits(8)
        ents = []
        k = 0
        while r.read_bit() == 1:
            eid = r.read_bits(32)
            if r.read_bit():                  # Leaving: next LeaverTransitionBits entry, no mask
                ents.append(DecodedEntity(eid, 0, True, leaver_bits[k]))
                k += 1
                continue
            mask = r.read_bits(3)
            ent = DecodedEntity(eid, mask)
            for bucket in range(3):
                if not (mask >> bucket) & 1:
                    continue
                if bucket == REPLICATION_DESIRE_BUCKET:
                    ent.desire_frame_offset = read_packed_u32(r)
                    n = r.read_bits(8 * (r.read_bit() + 1))
                    end = r._pos + n
                    ent.desire = {"replicating": bool(r.read_bit()), "recipe": None, "guid": None}
                    if ent.desire["replicating"]:
                        if r.read_bit():
                            raise BucketPayloadUnknown("configured-recipe table index is not modelled")
                        ent.desire["recipe"] = r.read_bits(32) | (r.read_bits(32) << 32)
                        if r.read_bit():
                            ent.desire["guid"] = bytes(r.read_bits(8) for _ in range(16))
                        if r.read_bit():
                            raise BucketPayloadUnknown("Creator is not modelled")
                    assert r._pos == end, "ReplicationDesire sub-stream length mismatch"
                    continue
                if bucket == TERRAIN_SPAWN_INSTANCING_BUCKET:
                    ent.grid_frame_offset = read_packed_u32(r)
                    n = r.read_bits(8 * (r.read_bit() + 1))
                    ent.grid_bits = [r.read_bit() for _ in range(n)]
                    continue
                if r.read_bit():                          # HasData
                    ent.movement_frame_offset = read_packed_u32(r)
                    n = r.read_bits(8 * (r.read_bit() + 1))
                    ent.movement_bits = [r.read_bit() for _ in range(n)]
            if WRITE_DS_DATA_BIT:
                ent.has_ds_data = bool(r.read_bit())
                if ent.has_ds_data:
                    ent.ds = decode_ds_data(r)
            if WRITE_VOXEL_BIT:
                ent.has_voxel_data = bool(r.read_bit())
                if ent.has_voxel_data:
                    raise BucketPayloadUnknown("voxel modification data is not recovered")
            ents.append(ent)
        bodies.append(DecodedBody(partition_id, sequence, frame_first, frame_last, mode, ents))
    return DecodedMessage(pre_bits, controller_id, last_ack, bodies, diff_adj)
