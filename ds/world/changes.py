"""Of an entity's script data only what changed since the game last confirmed it. Two switches, both off unless set:

ALTA_CHANGES_ONLY=1   the game's own form for it. NOT SEEN in the game; every bit below is READ in the program.
ALTA_CARRIED_CHANGED=1  no new form: what goes along with the body (the backpack, what is in it, the doll) stays out of a message when
                      the game has exactly this of it already. Also NOT SEEN.

MEASURED in run 20261226-232043: 97 of 100 bits of the script data were word for word what the game had already, 169,000 bits a message, and
of those large messages 7 of 100 were lost (of the small ones 1 in 800).

THE FORM (READ: ReceiveEntity 148b065c0, 148b04ec0, Unpack 148b07e50). An update may name a first frame, base = its own frame - B. The game
then takes it only when it has unpacked the update of exactly the frame base - 1; until then it waits. With a base a script that is
not listed stays as it is (without one it ends: 148b07f9e, 148b09a32), and entity 1's last number is not written (148b09923).
Each listed script has a bit of its own, "I build on your last record of this script". The game does not check that there is one
(148b086cf: slot -1 is read), so THIS SERVER NEVER SETS IT: a script that changed is written whole, just as in every message until now,
and one that ended as a script that is not active (148ae6800 ends it before it looks at anything else). So a mistake here cannot make the
game read a record it does not have; at worst it goes on with what it has until the next whole one (WHOLE_EVERY).

WHAT IT BUILDS ON. Only an update whose message the game confirmed. Every update brings the game to the whole state it was made from. So
of the one built on, and of every one sent after it, whatever became of it, the state is kept, and a script is left out only when ALL of
them have it as it is now. That holds whether those messages arrived, were lost, or came after a value had changed and changed back.

WHOLE AGAIN: at the first time, after the entity left (its number may come back: SETTLED), when its mode or entity 1's number changed,
when its date is not newer than one sent before (the game would drop it: code 3), when the changes are no smaller, when nothing
is confirmed, and every WHOLE_EVERY frames.

LEFT OUT, not even an empty update (ALTA_CARRIED_CHANGED). READ 148c28590, 148b035b0: with every message the game raises the "last heard" frame of ALL
entities of the partition, listed or not, and in a replay its own guesses up to there do not count (148abb6f0). So the server's last word
stands for what was left out too. SEEN only in part: ten messages of that run had the body and 15 of the 17 places of the doll.

THREE MORE SWITCHES (28 December 2026), each by itself, off unless set, and without them not a bit changes. They take single things out
of the two above again and send no new form: a whole update is what every message was before, a listed script is written as a changed one.

ALTA_CONTAINER_ALONG=1  (with ALTA_CARRIED_CHANGED) a thing with an item container (script 24: a backpack, a chest, a place of the doll) is never left out: it goes along with every update of the body, as before.
ALTA_BODY_WHOLE=1       (with ALTA_CHANGES_ONLY) a player's body (it has the animation script 9) is never shortened: every update of it is whole.
ALTA_ANIM_LISTED=1      (with ALTA_CHANGES_ONLY) a body's short update always lists its two animation scripts (9, and its root 976 with the pose switch), changed or not.

WHY: THE GAME'S LINE "(Backpack bug) (ProxyImplementInState) ... (Value: Optional (unset))", 491 times for the backpack on 28 December.
What the line is. READ 1472cb0e0, called by 147310500: a trace of the game's developers. When something the grid's own part of the container
(RootScript_5_ClientOnly, state 4) reads has changed, it prints every value of that part whose text holds "unset" or "18.".
When it comes. MEASURED, sessions of 28 December that changed the backpack: with the six switches of swarm 17 on 3 of 5, without them 0 of
20. In a session that has it EVERY change of the backpack brings it, SHORT OR WHOLE: short updates 281 of 281, whole ones with a changed
container 4 of 4, whole ones with nothing changed 1 of 47. So the short form is NOT what decides, and sending the backpack whole would
not end it. Runs 045256 (3 lines) and 070012 (none) got the same updates of the backpack, bit for bit. Which of the six it is, and
what in the first seconds decides it for the whole session, is NOT KNOWN; that the backpack is no longer repeated then is a GUESS.
What it says. MEASURED: 27 updates came while 18 places were used before and after. The container's own state 23 read 18 each time, the grid's
part printed "unset" and in 26 of them no 18: it was read with its starting values, not with one value missing. SlotCount (30) and the
used places are on the wire in every update of the container.
Harm: none found. After such a line a thing was dropped on place 10 with only 0 to 4 used (15:51:29); READ: with SlotCount unset the
grid draws no place behind the highest used one. The pictures of 045009 and 045256 show all 30 things.

WHY: THE SHADOW of the player's own body moved wildly after joining in that session (note 66). MEASURED bit by bit: at a pose switch a
whole update carries all 77 scripts of the body, the short one carried the root script alone (its 1005 bits are those of the whole update but
for the pose bit); the animation script 9 stays as the game has it. The pose itself went out in every message while the body stood, as
before. Whether the short form is the cause is a GUESS."""
from __future__ import annotations

from .. import switches
from ..unreal.bitio import BitWriter

WHOLE_EVERY, WHOLE_SPREAD = 1_250, 625       # OURS, frames (20 s, and up to 10 more so that not all come together)
SETTLED = 40                                 # OURS, frames: a number that left and came back. The game takes a leaver away up to 20 frames later (READ)
KEPT = 240                                   # OURS: unconfirmed updates of one entity, 8 s of them; then it starts anew
CONTAINER = 24                               # DR_Component_ItemContainer (inventory.NETID_COMPONENT_ITEM_CONTAINER)
ANIMATION, BODY_ROOT = 9, 976                # DR_PlayerAnimation (body_anim.ANIMATION_NETID), DR_PlayerBody (looks.BODY_SCRIPT)


class Update:
    """The state one message brought the game to: {script instance: (script, its bits)}."""
    __slots__ = "number", "at", "end", "mode", "last", "scripts", "known", "lost", "whole"

    def __init__(self, at, end, mode, last, scripts) -> None:
        self.number, self.at, self.end, self.mode, self.last, self.scripts = 0, at, end, mode, last, scripts
        self.known = self.lost = False
        self.whole = True


def on() -> tuple[bool, bool]:
    return switches.on("ALTA_CHANGES_ONLY"), switches.on("ALTA_CARRIED_CHANGED")


def kept() -> tuple[bool, bool, bool]:
    """The three switches of 28 December: what is taken out of the two above again (see the top of this file)."""
    return switches.on("ALTA_CONTAINER_ALONG"), switches.on("ALTA_BODY_WHOLE"), switches.on("ALTA_ANIM_LISTED")


def mark(payload: BitWriter, instance: int, script: int, start: int, once: bool = False) -> None:
    """The encoders say where in the payload a script's bits lie, from behind its number to its end. `once`: something in them
    happens (a shot), so the same bits again are not the same."""
    if not hasattr(payload, "rows"):
        payload.rows = []
    payload.rows.append((instance, script, start, payload.num_bits, once))


def scripts_of(payload: BitWriter) -> dict:
    data, out = payload.to_bytes(), {}
    for instance, script, start, end, once in getattr(payload, "rows", ()):
        bits = int.from_bytes(data[start >> 3:(end + 7) >> 3], "little") >> (start & 7) & ((1 << end - start) - 1)
        out[instance] = script, end - start, bits, object() if once else None
    return out


class Told:
    """What one game was told of each entity's scripts, as far as it still matters."""

    def __init__(self) -> None:
        self.changes, self.carried = on()
        self.on = self.changes or self.carried
        self.box_along, self.body_whole, self.anim_listed = kept()
        self._sent: dict[int, list[Update]] = {}         # entity -> the newest confirmed one and all sent after it, oldest first
        self._end: dict[int, int] = {}                   # the newest date sent
        self._floor: dict[int, int] = {}                 # up to this date nothing may be built on
        self._first: dict[int, int] = {}                 # numbers that came back: the frame of their first update
        self._gone: set[int] = set()
        self._whole: dict[int, int] = {}                 # the frame of the last whole one
        self._count = 0

    # --- making one ------------------------------------------------------------------------------------------------------
    def shorten(self, entity: int, bound: bool, ds: BitWriter, frame: int) -> BitWriter | None:
        """What to write in the place of `ds`, or None: the game has it all. `bound`: it goes along with another entity's data."""
        payload = getattr(ds, "payload", None)
        if payload is None:                              # not written by one of the two encoders: nothing is known about it
            return ds
        mode, offset, _ = ds.told
        now = Update(frame, frame - offset, mode, ds.last, scripts_of(payload))
        ds.update = now
        rows = self._sent.get(entity, ())
        fresh = frame - self._whole.get(entity, -WHOLE_EVERY * 2) < WHOLE_EVERY + entity * 37 % WHOLE_SPREAD
        if not rows or not fresh or any(u.mode != mode or u.last != now.last for u in rows):
            return ds
        base = self._base(entity, rows)
        same = all(u.scripts == now.scripts for u in rows)
        kinds = {one[0] for one in now.scripts.values()}
        box, body = CONTAINER in kinds, ANIMATION in kinds
        if self.carried and bound and same and not (box and self.box_along) and (
                base or not self._new(entity) and any(not u.lost for u in rows)):
            return None
        if not self.changes or base is None or now.end <= self._end[entity]:
            return ds
        if body and self.body_whole:
            return ds                                    # ALTA_BODY_WHOLE: as every update was before
        always = (ANIMATION, BODY_ROOT) if body and self.anim_listed else ()
        listed = [i for i, one in now.scripts.items() if one[0] in always or any(u.scripts.get(i) != one for u in rows)]
        ended = {i: one[0] for u in rows for i, one in u.scripts.items() if i not in now.scripts}
        short = encode(mode, offset, now.end, base.end, [(i, now.scripts[i]) for i in listed], ended)
        if short.num_bits >= ds.num_bits:
            return ds
        short.told, short.update, now.whole = ds.told, now, False
        return short

    def _new(self, entity: int) -> bool:
        return entity in self._first or entity in self._gone

    def _base(self, entity: int, rows) -> Update | None:
        settled = self._first.get(entity, -SETTLED) + SETTLED
        good = [u for u in rows if u.known and u.at >= settled and u.end > self._floor.get(entity, -1)]
        return max(good, key=lambda u: (u.end, u.number)) if good and entity not in self._gone else None

    # --- what became of it -----------------------------------------------------------------------------------------------
    def note(self, entity: int, ds: BitWriter) -> Update | None:
        """This goes out. -> what `arrived` and `lost` want back."""
        now = getattr(ds, "update", None)
        if now is None:                                  # unknown bits: whatever the game had, it is not known any more
            self.forget(entity)
            return None
        if entity in self._gone:
            self._gone.discard(entity)
            self._first[entity] = now.at
        rows = self._sent.setdefault(entity, [])
        if len(rows) >= KEPT:
            self._floor[entity] = self._end[entity]
            rows.clear()
        self._count += 1
        now.number = self._count
        rows.append(now)
        self._end[entity] = max(now.end, self._end.get(entity, now.end))
        if now.whole:
            self._whole[entity] = now.at
        return now

    def arrived(self, updates: dict) -> None:
        for entity, update in updates.items():
            rows = self._sent.get(entity, ())
            if not any(u is update for u in rows):
                continue
            update.known = True
            base = self._base(entity, rows)
            if base is not None:
                rows[:] = [u for u in rows if u.number >= base.number or u.end >= base.end]

    @staticmethod
    def lost(updates: dict) -> None:
        for update in updates.values():
            update.lost = True

    def forget(self, entity: int) -> None:
        """It left the game (or nobody knows what the game has of it)."""
        if entity in self._sent:
            self._gone.add(entity)
        for table in (self._sent, self._end, self._floor, self._first, self._whole):
            table.pop(entity, None)


def encode(mode: int, offset: int, end: int, base: int, listed: list, ended: dict) -> BitWriter:
    """The entity's script data against the update dated `base`: what follows its buckets (compare producer.encode_ds_data)."""
    from . import producer as P
    sim = mode == P.DS_SYNC_SIMULATED
    p, before = BitWriter(), 0
    p.write_bits(0, 2)                                   # interface data: none
    for instance, (_script, size, bits, _once) in listed:
        p.write_bit(1)
        P._write_int_delta(p, instance - before)
        before = instance
        p.write_bits(bits, size)                         # from its "I build on your record" = 0 on, word for word as in a whole update
    for instance, script in ended.items():
        p.write_bit(1)
        P._write_int_delta(p, instance - before)
        before = instance
        p.write_bit(0)                                   # not built on a record
        P.write_netid(p, script)
        p.write_bit(0)                                   # not active: it ends, and nothing about its state follows
        p.write_bits(0, 3 if sim else 2)                 # no buttons, no custom data (Simulated: no timers)
    p.write_bit(0)                                       # no more scripts
    if sim:                                              # the record of the frame: as in a whole update, not built on another one
        p.write_bit(0)
        P._write_unchanged(p)
        p.write_bit(0)
        P._write_int_delta(p, 0)
    w = BitWriter()
    w.write_bit(1)                                       # HasDSData
    w.write_bits(mode & 3, 2)
    P.write_small(w, offset)                             # A: this update's frame
    w.write_bit(1)                                       # it has a first frame
    P.write_small(w, end - (base + 1))                   # B: the frame after the one built on
    P.write_small(w, 1)                                  # C: "confirmed" = the one built on. Counts only with a PruneFrame, which is never sent (READ)
    w.write_bit(0)                                       # not compressed
    P.write_netid(w, p.num_bits)
    P.append_bits(w, p)
    return w
