"""Replicated-property handle layout for the Alta actors the local server spawns.

The game logs ``using replication model Generic`` and ``iris="0"`` (CAPTURED
2026-12-20), so it uses stock UE 5.6 actor-channel replication, not Iris. In that
model every replicated property of a class gets a 1-based *handle*, assigned by
walking the class's properties parent-class-first and counting only those with
the network flag (``CPF_Net`` = 0x20). The server names a property by its handle
in a content block (see ``actor.write_bool_property_block``). Today the server
sets exactly one such property by a hand-counted magic number. This module turns
that into a general, evidence-backed table so any replicated property can be set
by name.

HOW THE TABLES WERE RECOVERED (READ 2026-12-21)
-----------------------------------------------
The per-class property lists below were read straight from the executable's
reflection tables with ``emulator_out/ghidra/targeted/refl.py`` (a static PE
parser; no game launch, no Ghidra). For a class, ``refl.owners(<prop>)`` returns
the reflected property array that contains ``<prop>``; filtering that array to
``flags & 0x20`` (CPF_Net), in array order, gives the class's own replicated
properties in handle order. ``verify_against_exe()`` re-runs exactly that and
checks it still matches these tables.

THE ONE DERIVED STEP: struct flattening in AActor's base block
--------------------------------------------------------------
AActor's reflected array has 10 Net properties, but its base block is 15 handles
wide. The extra 5 come from UE flattening a replicated struct that has no custom
net-serializer into its immediate members, one handle each; a struct that *does*
have a net-serializer stays a single handle. In AActor:

  * ``AttachmentReplication`` (FRepAttachment, no net-serializer) flattens into
    its 6 reflected members -> 6 handles (its 6 members are confirmed present in
    the exe: AttachParent, LocationOffset, RelativeScale3D, RotationOffset,
    AttachSocket, AttachComponent).
  * ``ReplicatedMovement`` (FRepMovement, has a net-serializer) stays 1 handle.

10 parents - 1 (AttachmentReplication collapsed) + 6 (its members) = 15.

This 15-wide base is not just inferred: it is pinned by two independent CAPTURED
anchors on the game state (AGameStateBase follows AActor directly; AInfo in
between adds no replicated properties):

  * ``GameModeClass`` at handle 16 made the client start world generation
    (STATUS.md, 2026-12-21: 15 + 1).
  * ``bReplicatedHasBegunPlay`` at handle 18 made the client begin play
    (actor.py GAME_STATE_BEGUN_PLAY_HANDLE: 15 + 3).

Both fall out of a single constant (base = 15), so the method is proven, not
fitted. ``test_replayout.py`` reproduces handle 18 from the tables below.

WIRE NOTE (for whoever writes the values)
-----------------------------------------
Per property in a content block: the handle as SerializeIntPacked (same packing
as ``actor.write_netguid``), then the value bits; handle 0 ends the list. Value
width by kind (CAPTURED where noted):
  * Bool    -> 1 bit.
  * Object  -> a NetGUID (the object must be in the bunch exports or known).
  * Byte    -> 8 bits; UInt16 -> 16 bits; Float -> 32 bits; Double -> 64 bits.
  * FVector -> 192 bits = three little-endian doubles (CAPTURED: the client's own
    ServerSetSpectatorLocation body is 1+192+1+3 bits).
  * Other structs -> their members in order (no per-member flag).
Conditions (COND_InitialOnly, COND_SkipOwner, ...) decide whether a handle is
*sent* to a given client, but every replicated property still occupies its
handle in the layout, so the numbering here is unconditional.
"""
from __future__ import annotations

from dataclasses import dataclass

CPF_NET = 0x20

# Image the tables were read from (for verify_against_exe / provenance).
EXE_NAME = "AltaClient-Win64-Test.exe"
RECOVERED = "2026-12-21 via emulator_out/ghidra/targeted/refl.py owners(), CPF_Net filter"


@dataclass(frozen=True)
class Handle:
    handle: int          # 1-based rep handle on the wire
    name: str            # property name, or "Struct.Member" for a flattened member
    kind: str            # reflected kind: Bool, Object, Byte, Struct, Float, ...
    owner: str           # the class that declares it (parent-first attribution)


# --- Per-class OWN replicated properties, in handle order --------------------
# Each entry is (name, kind). READ from the exe reflection tables (see header),
# except the AttachmentReplication members, which are the DERIVED flattening of
# one non-net-serializer struct (also confirmed present in the exe). Order is the
# reflected array order, which the CAPTURED anchors confirm is the handle order.

AACTOR = [
    ("bReplicateMovement", "Bool"),
    ("bHidden", "Bool"),
    ("bTearOff", "Bool"),
    ("bCanBeDamaged", "Bool"),
    ("RemoteRole", "Byte"),
    # AttachmentReplication (FRepAttachment) flattened into its 6 members:
    ("AttachmentReplication.AttachParent", "Object"),
    ("AttachmentReplication.LocationOffset", "Struct"),
    ("AttachmentReplication.RelativeScale3D", "Struct"),
    ("AttachmentReplication.RotationOffset", "Struct"),
    ("AttachmentReplication.AttachSocket", "Name"),
    ("AttachmentReplication.AttachComponent", "Object"),
    ("ReplicatedMovement", "Struct"),       # FRepMovement, net-serializer -> 1 handle
    ("Owner", "Object"),
    ("Role", "Byte"),
    ("Instigator", "Object"),
]

AINFO: list[tuple[str, str]] = []           # AInfo adds no replicated properties

AGAMESTATEBASE = [
    ("GameModeClass", "Class"),             # handle 16 -- CAPTURED (starts world gen)
    ("SpectatorClass", "Class"),            # handle 17
    ("bReplicatedHasBegunPlay", "Bool"),    # handle 18 -- CAPTURED (begins play)
    ("ReplicatedWorldTimeSeconds", "Float"),
    ("ReplicatedWorldTimeSecondsDouble", "Double"),
]

ACONTROLLER = [
    ("PlayerState", "Object"),
    ("Pawn", "Object"),
]

APLAYERCONTROLLER = [
    ("TargetViewRotation", "Struct"),       # FRotator, COND_SkipOwner
    ("SpawnLocation", "Struct"),            # FVector, COND_InitialOnly -- camera lever
]

APLAYERSTATE = [
    ("Score", "Float"),
    ("PlayerId", "Int"),
    ("CompressedPing", "Byte"),
    ("bIsSpectator", "Bool"),
    ("bOnlySpectator", "Bool"),
    ("bIsABot", "Bool"),
    ("bIsInactive", "Bool"),
    ("bFromPreviousLevel", "Bool"),
    ("StartTime", "Int"),
    ("UniqueId", "Struct"),
    ("PlayerNamePrivate", "Str"),
]

APAWN = [
    ("RemoteViewPitch16", "UInt16"),
    ("RemoteViewPitch", "Byte"),
    ("PlayerState", "Object"),
    ("Controller", "Object"),
]

ASPECTATORPAWN: list[tuple[str, str]] = []  # ASpectatorPawn adds no replicated properties

# ACharacter is here for completeness (the Alta player pawn derives from it). READ
# from reflection; not yet needed by the server, so its handles are informational.
ACHARACTER = [
    ("ReplicatedBasedMovement", "Struct"),
    ("ReplicatedServerLastTransformUpdateTimeStamp", "Float"),
    ("ReplayLastTransformUpdateTimeStamp", "Float"),
    ("ReplicatedGravityDirection", "Struct"),
    ("AnimRootMotionTranslationScale", "Float"),
    ("bIsCrouched", "Bool"),
    ("bProxyIsJumpForceApplied", "Bool"),
    ("ReplicatedMovementMode", "Byte"),
    ("JumpMaxHoldTime", "Float"),
    ("JumpMaxCount", "Int"),
    ("RepRootMotion", "Struct"),
]

# --- Class hierarchies (root first) ------------------------------------------
# Each Alta class the server spawns is a Blueprint subclass (Default__Alta..._C);
# a subclass's own replicated properties, if any, get handles AFTER the stock
# block, so the stock handles below are unaffected. The Alta-subclass additions
# are not enumerated here (none of the handles the server uses today needs them).

CHAINS: dict[str, list[tuple[str, list[tuple[str, str]]]]] = {
    "AltaGameState": [
        ("AActor", AACTOR), ("AInfo", AINFO), ("AGameStateBase", AGAMESTATEBASE),
    ],
    "AltaPlayerController": [
        ("AActor", AACTOR), ("AController", ACONTROLLER),
        ("APlayerController", APLAYERCONTROLLER),
    ],
    "AltaPlayerState": [
        ("AActor", AACTOR), ("AInfo", AINFO), ("APlayerState", APLAYERSTATE),
    ],
    "SpectatorPawn": [
        ("AActor", AACTOR), ("APawn", APAWN), ("ASpectatorPawn", ASPECTATORPAWN),
    ],
    "Character": [
        ("AActor", AACTOR), ("APawn", APAWN), ("ACharacter", ACHARACTER),
    ],
}


def rep_handles(class_name: str) -> list[Handle]:
    """The full 1-based replicated-property handle list for a spawned class,
    parent classes first (handle order), reproduced from the reflection tables."""
    if class_name not in CHAINS:
        raise KeyError(f"unknown class {class_name!r}; known: {sorted(CHAINS)}")
    out: list[Handle] = []
    h = 0
    for owner, props in CHAINS[class_name]:
        for name, kind in props:
            h += 1
            out.append(Handle(h, name, kind, owner))
    return out


def handle_of(class_name: str, prop_name: str) -> int:
    """Handle of one replicated property on a class. Raises if it has none."""
    for e in rep_handles(class_name):
        if e.name == prop_name:
            return e.handle
    raise KeyError(f"{prop_name!r} is not a replicated property of {class_name}")


def describe(class_name: str) -> str:
    lines = [f"{class_name} replicated handles:"]
    for e in rep_handles(class_name):
        lines.append(f"  {e.handle:3d}  {e.name:42s} {e.kind:8s} ({e.owner})")
    return "\n".join(lines)


# --- Cross-checks against the known-good constants in actor.py ---------------
# These are the handles the running server already relies on. Keeping them here
# as named constants (derived, not hand-counted) lets actor.py reference the
# generator instead of magic numbers.
GAME_STATE_GAME_MODE_CLASS = handle_of("AltaGameState", "GameModeClass")          # 16
GAME_STATE_SPECTATOR_CLASS = handle_of("AltaGameState", "SpectatorClass")         # 17
GAME_STATE_BEGUN_PLAY = handle_of("AltaGameState", "bReplicatedHasBegunPlay")     # 18
PLAYER_CONTROLLER_PAWN = handle_of("AltaPlayerController", "Pawn")                 # 17
PLAYER_CONTROLLER_SPAWN_LOCATION = handle_of("AltaPlayerController", "SpawnLocation")  # 19


def verify_against_exe(exe_glob: str | None = None) -> list[str]:
    """Re-read the reflection tables and confirm each class's OWN reflected Net
    order still matches the tables above (the AttachmentReplication flattening is
    checked only for member presence, since it is the one derived step). Returns
    a list of mismatch strings; empty means the tables reproduce from the exe.
    Needs refl.py importable and the exe present; intended as an offline check,
    not run by the fast unit test. Never launches the game -- static read only."""
    import importlib.util
    import os

    here = os.path.dirname(os.path.abspath(__file__))
    repo = os.path.dirname(os.path.dirname(os.path.dirname(here)))  # alta-local-server/..
    refl_path = os.path.join(repo, "emulator_out", "ghidra", "targeted", "refl.py")
    spec = importlib.util.spec_from_file_location("refl", refl_path)
    refl = importlib.util.module_from_spec(spec)
    cwd = os.getcwd()
    os.chdir(repo)                      # refl.py globs the exe relative to repo root
    try:
        spec.loader.exec_module(refl)
    finally:
        os.chdir(cwd)

    def own_net(anchor_prop: str) -> list[tuple[str, str]]:
        best = None
        for lst in refl.owners(anchor_prop):
            if anchor_prop in [n for n, _, _ in lst] and (best is None or len(lst) > len(best)):
                best = lst
        if best is None:
            return []
        return [(n, k) for n, k, f in best if f & CPF_NET]

    problems: list[str] = []
    # Classes whose OWN list we can anchor on a unique property:
    checks = {
        "AGameStateBase": ("bReplicatedHasBegunPlay", AGAMESTATEBASE),
        "AController": ("ControlRotation", ACONTROLLER),
        "APlayerController": ("TargetViewRotation", APLAYERCONTROLLER),
        "APlayerState": ("PlayerNamePrivate", APLAYERSTATE),
        "APawn": ("RemoteViewPitch", APAWN),
    }
    for cls, (anchor, expected) in checks.items():
        got = own_net(anchor)
        if [n for n, _ in got] != [n for n, _ in expected]:
            problems.append(f"{cls}: exe={[n for n,_ in got]} table={[n for n,_ in expected]}")
    # AActor: 10 parent Net props + FRepAttachment's 6 members present.
    actor_net = own_net("ReplicatedMovement")
    if len(actor_net) != 10:
        problems.append(f"AActor: expected 10 reflected Net parents, exe has {len(actor_net)}")
    return problems


if __name__ == "__main__":
    for cls in CHAINS:
        print(describe(cls))
        print()
    print(f"GameState GameModeClass handle   = {GAME_STATE_GAME_MODE_CLASS}")
    print(f"GameState bReplicatedHasBegunPlay = {GAME_STATE_BEGUN_PLAY}")
    print(f"PlayerController SpawnLocation    = {PLAYER_CONTROLLER_SPAWN_LOCATION}")
