"""A thing that stands still beside another one and carries scripts of our choice: for fires.py, log_holder.py and flags.py
(swarm 13, worker 13). No switch of its own: nobody makes one while the switches of those three are off.

It is the effect helper of own_shot.py (recipe DR_OutroVFX, script 2530), whose form was SEEN in run 052704 (seedlings.py),
standing still as the things of plant_gone.py do (Entity.quiet: once the game confirmed it, it takes no room in a message).
Other than there: more scripts can hang on it, written with producer.encode_ds_data, which also writes who their parent is."""
from __future__ import annotations

import logging

log = logging.getLogger("ds.world")


def announce(number: int, path: str) -> int | None:
    """The game's own number of this asset, else `number`, told to the game. None: that number means something else."""
    from . import producer, weapons
    own = weapons.asset_number(path)
    if own is not None:
        return own
    asset = producer.ds_asset_id(weapons._full(path))
    return number if producer.ANNOUNCED.setdefault(number, asset) == asset else None


def forget(number: int, path: str) -> None:
    """Nobody shows it now: while a number is announced it takes room in every message (torch_more._forget)."""
    from . import producer, weapons
    if producer.ANNOUNCED.get(number) == producer.ds_asset_id(weapons._full(path)):
        del producer.ANNOUNCED[number]


def shape(script: int, bits: int, members: int) -> dict:
    """The recorded Remote form of a script. Raises when the game's build has another one."""
    from . import producer, script_state, sim, weapons
    found = script_state.state_for(sim.ADIC_RECORDS[script], producer.DS_SYNC_REMOTE) if weapons.recorded(script) is not None else None
    if found is None or found.get("branch_bits") != bits or found.get("var_members") != members:
        raise ValueError(f"script {script} is not recorded with {bits} bits and {members} variables")
    return dict(found)


def quiet_root() -> tuple:
    """Script 2530 as the helpers of seedlings.py have it before they are told anything: it shows nothing."""
    return 1, 2530, dict(shape(2530, 5, 5), branch_value=0, var_values={})


class Pieces:
    """The things of one module in one join, each with one of its own numbers."""

    def __init__(self, world, numbers) -> None:
        self.world, self.producer = world, world.producer
        self.numbers, self.up = tuple(numbers), {}       # what stands: name -> its number

    def free(self) -> int:
        return sum(n not in self.producer.entities for n in self.numbers)

    def put(self, name, instances: list, spot, yaw: float = 0.0, pitch: float = 0.0) -> bool:
        """It comes into the world. False: no number or no room now. Raises when it cannot be written."""
        from . import own_shot, producer as P, spawns
        world = self.world
        number = next((n for n in self.numbers if n not in self.producer.entities), None)
        if number is None or name in self.up:
            return False
        if world.room_bits is not None and world.used_bits(wild=False) + world.THING_BITS > world.room_bits:
            return False
        recipe = own_shot.PARTS["flash"][0]
        asset = P.ds_asset_id(recipe)
        made = max(1, self.producer.frame_index + 1, getattr(world, "_last_scripted", 0) + spawns.DS_FRAME_STEP)
        place, turn = tuple(float(v) for v in spot), (float(pitch), float(yaw), 0.0)

        def build():
            e = P.Entity(entity_id=number, archetype="DR_OutroVFX", sync_mode=P.SYNC_REMOTE, appear_frame=made)
            e.bucket_mask = (1 << P.REPLICATION_DESIRE_BUCKET) | (1 << P.MOVEMENT_BUCKET)
            e.position, e.rotation, e.moved_frame, e.quiet = place, turn, made, True
            e.bucket_payloads[P.REPLICATION_DESIRE_BUCKET] = lambda frame: P.encode_replication_desire_bucket(
                asset, frame_offset=max(0, frame - made), guid=None)
            e.bucket_payloads[P.MOVEMENT_BUCKET] = lambda frame: P.encode_movement_bucket(
                place, frame_offset=max(0, frame - made), rotation=turn)
            sent = P.SentOnce()

            def ds_data(frame):
                if not sent.due(frame):
                    return None
                sent.note(frame)
                return P.encode_ds_data(instances, P.DS_SYNC_REMOTE)
            e.ds_data, e.ds_lost = ds_data, lambda alone=False: sent.lost(True)
            return e
        P.try_out([build()])                             # what is wrong with it shows here, not in a message
        self.producer.add_entity(build())
        if hasattr(world, "_last_scripted"):
            world._last_scripted = made
        if world.room_bits is not None:
            world.room_bits -= world.THING_BITS
        self.up[name] = number
        return True

    def take(self, name) -> bool:
        number = self.up.pop(name, None)
        if number is None:
            return False
        self.producer.remove_entity(number)
        if self.world.room_bits is not None:
            self.world.room_bits += self.world.THING_BITS
        return True

    def here(self) -> bool:
        """The join it was made in still goes on."""
        return self.world.producer is self.producer

    def clear(self) -> None:
        for name in list(self.up):
            self.take(name)
