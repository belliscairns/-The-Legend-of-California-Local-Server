"""The blood a hurt animal loses, to follow it by (swarm 13, round 2, worker 1; 25 December 2026). A NEW FORM: never sent to a game. Off.

    ALTA_BLOOD_TRAIL=trail,pool      words; 1 = both; nothing without it. Needs ALTA_COMBAT and animals

READ (reader/out): DR_CritterWounded, on every DCR_AIAgent_Quadruped_Prey: below three quarters of its health (ActivateAtHealthPercentage), while it
lives, it asks its DR_BleedEffects to bleed. That script (191) lets drops fall where it is, one every 0.1 to 0.3 s times C_BleedFrequencyScalar over
10 s, each 10 to 20 units wide and there for 100 to 150 s. DR_AIBleedEffects, on every animal on legs: 1 s after it lies dead and still, one pool of 70
to 95 units for 150 to 200 s. The drops are made by the "Client Only" part of the script: the game makes them by itself, and only needs the
script, its values and DoBleedDecals = true.
MEASURED (data/script_state.json): 191 has 6 branch bits, in Remote mode only bit 0 (that part) may be set; 11 members as Remote. The blood's
pictures and the curve are numbers 305 to 310 of the game's own dictionary.
WHAT IS SENT: for each bleeding animal one entity of its own without a body (as the button of prompts.py, which was SEEN) that is always
where the animal is, with the script 191; for the pool the same with DoDeathDecal, for POOL seconds. At most MOST at once, the nearest first.
INFERRED: the script does not care whose entity it is on: it asks for nothing but Self()'s place. INFERRED: the drops stay when the entity goes:
each is an entity that the game made for itself. UNKNOWN until seen: all of it.
OURS: MOST; an entity beside the animal and not the script on the animal, so that nothing changes about animals that were seen to work.

HIDDEN RUN that would show it: ALTA_BLOOD_TRAIL=1 with the usual switches, ALTA_SPAWNS="doe+@1500,0,0,180"; hit the doe once with a pistol (she lives,
below 75 %) and look at the ground behind her as she trots off: round dark drops 10 to 20 cm wide, several a second. Then kill her: one pool under
the body. Must not happen: a fault in the game's log about script 191, or a stop.

THE NUMBERS. Entities 14400 to 14409."""
from __future__ import annotations

import logging
import math

from . import animals
from .. import switches

log = logging.getLogger("ds.blood_trail")

SWITCH, WORDS = "ALTA_BLOOD_TRAIL", ("trail", "pool")
SCRIPT, REMOTE, RUNS = 191, 0, 1                         # RUNS: branch bit 0, the only one the game takes in this mode
MEMBERS = ("DeathDecalDurationRange", "DeathDecalSizeRange", "DecalSizeRange", "DurationRange", "SecondsBetweenDecalsRange", "DeathDecalAssets",
           "DecalAssets", "BleedFreqScaleCurve", "TimeForMaxBleedFrequencyScalarCurve", "DoBleedDecals", "DoDeathDecal")      # READ
RANGES = {"DecalSizeRange": (10.0, 20.0), "DurationRange": (100.0, 150.0), "SecondsBetweenDecalsRange": (0.1, 0.3),
          "DeathDecalDurationRange": (150.0, 200.0), "DeathDecalSizeRange": (70.0, 95.0)}                                        # READ
DROPS, POOLS, CURVE, LONGEST = (307, 305, 308, 310), (309,), 306, 10.0          # READ: MI_Decal_Blood_Droplet_01 to 04, MI_Blood_Pool_01
WOUNDED, STILL = 0.75, 1.0                               # READ
PREY = frozenset(("Antelope", "BigHornSheep", "Bison", "Deer", "Elk", "Fox", "Rabbit", "Raccoon", "Tortoise"))        # READ: built on _Quadruped_Prey
NUMBERS = range(14400, 14410)
MOST, REACH, LOOK, POOL = 3, 15_000.0, 0.25, 3.0         # OURS


def words() -> frozenset:
    named = frozenset(w.strip() for w in switches.text(SWITCH).lower().split(","))
    return frozenset(WORDS) if any(switches.is_on(w) for w in named) else named & frozenset(WORDS)


def script(pool: bool) -> list:
    """The one script of the entity. ValueError: its layout was never recorded, or is another one."""
    from . import script_state, sim
    from .inventory import AssetRef, ListOf, StructOf
    from .worldmap import RANGE
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    asset = sim.ADIC_RECORDS[SCRIPT] if len(sim.ADIC_RECORDS) > SCRIPT else 0
    state = script_state.state_for(asset, REMOTE) if isinstance(asset, int) else None
    if state is None or tuple(script_state.variable_names(asset, REMOTE)) != MEMBERS or state["var_members"] != len(MEMBERS):
        raise ValueError("the layout of script 191 is not known")
    values = {name: StructOf(*RANGE, {0: low, 1: high}) for name, (low, high) in RANGES.items()}
    values |= {"DecalAssets": ListOf(*map(AssetRef, DROPS)), "DeathDecalAssets": ListOf(*map(AssetRef, POOLS)), "BleedFreqScaleCurve": AssetRef(CURVE),
               "TimeForMaxBleedFrequencyScalarCurve": LONGEST, "DoDeathDecal" if pool else "DoBleedDecals": True}
    return [{"id": 1, "script": SCRIPT, "state": dict(state, branch_value=RUNS, var_values={MEMBERS.index(k): v for k, v in values.items()})}]


def entity(world, number: int, scripts: list, where, appear: int):
    """A thing without a body that is at where(frame) in every message."""
    from . import producer, spawns
    from .worldmap import ARROW_RECIPE                   # a recipe with a place and nothing to see (SEEN, prompts.py)
    asset = producer.ds_asset_id(ARROW_RECIPE)
    e = producer.Entity(entity_id=number, archetype="DR_NavigationMarker_Player", sync_mode=REMOTE, appear_frame=appear)
    e.bucket_mask = 1 << producer.REPLICATION_DESIRE_BUCKET | 1 << producer.MOVEMENT_BUCKET
    e.bucket_payloads[producer.REPLICATION_DESIRE_BUCKET] = lambda frame: producer.encode_replication_desire_bucket(
        asset, frame_offset=max(0, frame - appear))
    spawns.put(e, where(appear), 0.0, appear)

    def moves(frame):
        spawns.put(e, where(frame), None, frame)
        return producer.encode_movement_bucket(e.position, rotation=e.rotation)
    e.bucket_payloads[producer.MOVEMENT_BUCKET] = moves
    sent = producer.SentOnce()

    def ds_data(frame):
        if not sent.due(frame):
            return None
        sent.note(frame)
        return spawns.encode_ds_data(scripts, REMOTE, frame - sent.first)
    e.ds_data, e.ds_lost, e.ds_leader = ds_data, sent.lost, getattr(world.player, "entity_id", 0) or 3
    return e


class Trail:
    """One for each join."""

    def __init__(self, server, chosen: frozenset) -> None:
        self.server, self.world, self.words = server, server.world, chosen
        self.bleeding: dict = {}                         # an animal's number -> its entity's number
        self.pools: dict = {}                            # a dead animal's number -> (its entity's number, the clock when that goes)
        self.fell: dict = {}                             # a dead animal's number -> since when it lies
        self._next = 0

    # -- who bleeds --
    def hurt(self, combat, thing, mover) -> bool:
        full = combat.full_health(thing)
        folder = str((mover.creature or {}).get("dcr", "")).split("/")
        return len(folder) > 1 and folder[-2] in PREY and full > 0 and thing.health is not None and 0 < thing.health < WOUNDED * full

    def look(self) -> None:
        from . import birds
        combat, world, now = getattr(self.server, "combat", None), self.world, self.world.clock
        if combat is None or world.player is None:
            return
        those = [(math.dist(t.place[:2], world.player.position[:2]), n, t, m) for n, t in list(world.things.items())
                 if (m := getattr(t.entity, "animal", None)) is not None and not isinstance(m, birds.Bird)]
        near = sorted((d, n, t, m) for d, n, t, m in those if d <= REACH and not m.dead and self.hurt(combat, t, m)) if "trail" in self.words else []
        wanted = {n: m for _, n, _, m in near[:MOST]}
        for number in [n for n in self.bleeding if n not in wanted]:
            world.producer.remove_entity(self.bleeding.pop(number))
        for number, mover in wanted.items():
            if number not in self.bleeding and (made := self._make(False, lambda frame, m=mover: m.at(frame)[0])):
                self.bleeding[number] = made
                log.info("[BLOOD] %s (entity %d) bleeds (entity %d)", world.things[number].key, number, made)
        for number in [n for n, (_, until) in self.pools.items() if now >= until]:
            world.producer.remove_entity(self.pools.pop(number)[0])
        if "pool" in self.words:
            self.fell = {n: self.fell.get(n, now) for _, n, _, m in those if m.dead}
            for d, number, thing, mover in those:
                since = self.fell.get(number)
                if since is None or since < 0 or now - since < STILL or d > REACH or len(self.pools) >= MOST:
                    continue
                self.fell[number] = -1.0                 # one for each
                place = tuple(thing.place)
                if made := self._make(True, lambda frame, p=place: p):
                    self.pools[number] = made, now + POOL

    def _make(self, pool: bool, where) -> int | None:
        from . import producer
        prod = self.world.producer
        free = next((n for n in (NUMBERS[(self._next + i) % len(NUMBERS)] for i in range(len(NUMBERS))) if n not in prod.entities), None)
        if free is None:
            return None
        appear, scripts = max(1, prod.frame_index + 1), script(pool)
        producer.try_out([entity(self.world, free, scripts, where, appear)])
        prod.add_entity(entity(self.world, free, scripts, where, appear))
        self._next = free - NUMBERS[0] + 1
        return free

    def step(self) -> None:
        if getattr(self.world, "blood_trail", None) is not self:
            return                                       # another join has its own
        try:
            self.look()
        except Exception as ex:  # noqa: BLE001 - blood is not worth a fault in every look
            log.warning("[BLOOD] there is none from here on: %s: %s", type(ex).__name__, ex)
            self.stop()
            return
        self.world.at(self.world.clock + LOOK, self.step)

    def stop(self) -> None:
        for number in (*self.bleeding.values(), *(n for n, _ in self.pools.values())):
            self.world.producer.remove_entity(number)
        self.bleeding, self.pools = {}, {}


def joined(server) -> Trail | None:
    """HOOK: ds/server.py _join_windows."""
    chosen, world = words(), server.world
    if not chosen:
        if getattr(world, "blood_trail", None) is not None:
            world.blood_trail = None                     # a kept world, and the switch is off in this join
        return None
    try:
        script(False)
    except ValueError as ex:
        log.warning("[BLOOD] %s is left out: %s", SWITCH, ex)
        return None
    made = world.blood_trail = Trail(server, chosen)
    made.fell = {n: -1.0 for n, t in world.things.items() if getattr(getattr(t.entity, "animal", None), "dead", False)}      # those lay there before
    world.at(world.clock + 1.0, made.step)
    log.info("[BLOOD] on: %s (a form that was never sent)", ", ".join(w for w in WORDS if w in chosen))
    return made
