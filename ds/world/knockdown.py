"""Thrown to the ground while alive: the game's reaction "Knockdown". Switch: ALTA_KNOCKDOWN=1 or words: tree, horse. Needs ALTA_DOWNED.
Off: nothing of it happens. NOT SEEN in the game, and A NEW USE OF A SEEN FORM: the words Knockdown and GetUp were sent, and seen, only
for a body that was bleeding or rose from it (downed.py); here the body has health. A hidden run comes first.

WHO KNOCKS THE PLAYER DOWN (READ: every caller of Trigger Reaction, emulator_out/swarm4/game-side/reader/out):
  tree     a felled tree that comes down on somebody: 0.5 x its thickness in damage of the type Crush, and the reaction
           (DR_HarvestableTree; only when it hits from above)
  horse    one's own horse that goes down under one
  not here: another rider's horse, dungeon explosions, elevators, a hanging thing that falls, the pit crate: none of them is on this
           server. Bears, bullets, dynamite and bandits do NOT do it.
READ DR_Player_Reactions: limp until the ground, then a second more; "GetUp" 1.5 s; the weapon away, the keys dead, the voice
AAE_VO_Player_PainMedium. downed.py has the times (KNOCKED_SECONDS, RISE_SECONDS) and tells the body.
OURS: whom the tree hits (within its trunk and 35 units beside it, along 7 tenths of its height, at the moment it is down)."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.knockdown")

SWITCH, WORDS = "ALTA_KNOCKDOWN", ("tree", "horse")
CRUSH = 0.5                                              # READ: of the tree's thickness
BESIDE, LONG, HIGH = 35.0, 0.7, 200.0                    # OURS; the first two as timber.py's


def chosen() -> frozenset:
    said = {w for w in switches.text(SWITCH).strip().lower().replace(" ", ",").split(",") if w}
    return frozenset(WORDS) if any(switches.is_on(w) for w in said) else frozenset(said & set(WORDS))


def knock(server, why: str) -> bool:
    """The player goes down and gets up again. -> False when that is not possible now (lying there already, no ALTA_DOWNED)."""
    health = server.world.health
    downed = health.downed
    if downed is None or downed.down or downed.reeling or downed.getting_up or health.current <= 0:
        return False
    downed.knocked = downed.reeling = True
    downed.since = downed.clock()
    downed.version += 1
    health.version += 1
    hands = getattr(server, "body_anim", None)
    if getattr(hands, "wanted", 0):
        hands.select(0)
    from . import sound
    sound.play(server.world, "AAE_VO_Player_PainMedium")
    log.info("[KNOCKDOWN] %s", why)
    return True


def tree_down(timber, tree, yaw: float, after: float) -> None:
    """HOOK timber.cut: this tree begins to fall that way and lies after so many seconds."""
    if "tree" not in chosen():
        return
    world = timber.w

    def lands() -> None:
        server = timber.server
        if world.player is None or world.health.current <= 0 or getattr(world.health, "down", False):
            return
        x, y, z = world.player.position
        dx, dy, a = x - tree.x, y - tree.y, math.radians(yaw)
        along, aside = dx * math.cos(a) + dy * math.sin(a), abs(dy * math.cos(a) - dx * math.sin(a))
        if not 0.0 <= along <= tree.height * LONG or aside > tree.radius + BESIDE or abs(z - tree.z) > HIGH:
            return
        world.hurt(CRUSH * tree.thick, "a falling tree", "world")
        knock(server, "a tree came down on them")
    world.at(world.clock + after, lands)


def horse_down(riding) -> None:
    """HOOK mounts.step: the horse died under its rider."""
    server = getattr(riding, "server", None)
    if server is not None and "horse" in chosen():
        knock(server, "the horse went down under them")
