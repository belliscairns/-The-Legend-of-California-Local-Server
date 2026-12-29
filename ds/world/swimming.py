"""Swimming, breath and drowning. Switch: ALTA_SWIM=1 (all of it) or words: breath, fall, weapon, sounds. Off: nothing is
followed, nothing is hurt, the bytes are the same as before. NOT SEEN in the game.

The game's own body swims by itself (its script DR_CharacterMover runs on the player's side). What the server did not know
was that the body is in the water at all: nobody drowned, and a leap into the sea hurt like one onto rock.

READ, DR_CharacterMover (12), emulator_out/swarm4/game-side/reader/out:
  SwimmingDepth 125 and SwimmingSubmergeDepth 75; the words of MovementState are "SwimSurface" and "SwimSubmerged"
  [61][88]   under water the breath runs from full to empty at a tenth a second: 10 seconds
  [94]       above it comes back at a whole breath a second: 1 second
  [57]-[59], [87]  without breath: after 1 second, and then every second, 10 damage of the type DoT to oneself
  [63]       under water the weapon is put away
  the gasp at the surface: above 0.65 of the breath a light one, above 0.2 a medium one, else a heavy one
INFERRED: the sea's surface is at height 0 (the shore is there on the height map: terrain.LOWEST_GROUND, fishing.py), and a
  body is under water when its feet are 125 + 75 units deep: its eye is then below the surface. For the breath 100 more are
  asked for (MAYBE_LOWER): somebody may dive a metre unpunished, nobody drowns on a beach.
OURS: the red lines; that landing in water deep enough to swim in is no fall; a new join begins with a full breath.
UNKNOWN: the height of rivers and lakes. Nobody drowns there. Told by the size of their strips they are shallow.

WHO IS NOT IN THE WATER: a body whose land under it is not far below the sea; one that is well under that land (a mine, a
cellar); a rider; somebody who lies there. So a fault of the map can only ever leave somebody dry.

Hurting goes through world.hurt(..., "drowning") and through nothing else. Nothing is saved.
HOOKS: server.py joins it by name; health.PlayerHealth.feed_location calls seen()."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.swimming")

SWITCH, WORDS = "ALTA_SWIM", ("breath", "fall", "weapon", "sounds")
SEA = 0.0                                                # INFERRED
MAYBE_LOWER = 100.0                                      # OURS: the true height is not known. Nine of the 1,743 start points in player_starts.json lie at
#   -80 to -108, on the beach: were the sea so low, somebody who wades there would drown at 200. So the head counts as under water
#   only where it is under with the sea as low as that; the swimming itself, which only spares one a fall, goes by SEA
SWIMS, UNDER = 125.0, 200.0                              # READ 125; 125 + 75 (how they add up is INFERRED)
BOBS = 15.0                                              # OURS: a body that floats goes up and down a little
IN_THE_LAND = 60.0                                       # OURS: so far under the height map it is no water: a mine, a cellar
EMPTIES, FILLS = 10.0, 1.0                               # READ: seconds from full to empty, and back
FIRST, EVERY, HURTS = 1.0, 1.0, 10.0                     # READ
LOW = 0.3                                                # OURS: from here on the red line warns
LOOK = 0.25                                              # seconds; a report comes as often
DRY, SURFACE, SUBMERGED = "", "SwimSurface", "SwimSubmerged"
GASPS = ((0.65, "AAE_VO_Player_BreatheLight"), (0.2, "AAE_VO_Player_BreathMedium"), (-1.0, "AAE_VO_Player_BreatheHeavy"))
SPLASH = "AAE_Sts_Underwater_Start_Splash"


def chosen() -> frozenset:
    said = {w for w in switches.text(SWITCH).strip().lower().replace(" ", ",").split(",") if w}
    return frozenset(WORDS) if any(switches.is_on(w) for w in said) else frozenset(said & set(WORDS))


def state_at(place, ground: float | None) -> str:
    """"" (dry, or wading), SwimSurface or SwimSubmerged for feet at this place over this ground."""
    if ground is None or ground > SEA - SWIMS or place[2] < ground - IN_THE_LAND:
        return DRY
    deep = SEA - place[2]
    if deep >= UNDER + MAYBE_LOWER and ground <= SEA - UNDER - MAYBE_LOWER:
        return SUBMERGED
    return SURFACE if deep >= SWIMS - BOBS else DRY


class Swimmer:
    """One player of one join."""

    def __init__(self, server, land=None) -> None:
        self.server, self.world, self.health = server, server.world, server.world.health
        self.words = chosen()
        self._land = land
        self._game = getattr(self.world, "things", None)
        self.state, self.breath = DRY, 1.0
        self.next_hurt: float | None = None              # the world's clock; None: there is breath
        self.hurt = 0                                    # times it hurt, for the log and the tests
        self._at = self.world.clock
        self._ticking = self._warned = False
        self._before = None                              # the movement state the player had when dry

    def here(self) -> bool:
        return getattr(self.server, "swimmer", None) is self and self._game is getattr(self.world, "things", None)

    def _ground(self, x: float, y: float) -> float | None:
        if self._land is None:
            from . import terrain
            self._land = terrain.land()
        return self._land.at(x, y) if self._land is not None else None

    def _busy(self) -> bool:
        riding = getattr(self.server, "riding", None)
        return getattr(riding, "state", "off") != "off"

    # -- where the body is: with every report of the game --
    def seen(self, place, speed):
        """-> the landing speed that counts: None (no landing) for one into water one can swim in."""
        if tuple(place) == (0.0, 0.0, 0.0):              # a join begins
            return speed
        state = DRY if self.health.down or self._busy() else state_at(place, self._ground(place[0], place[1]))
        self._now_in(state)
        if speed is not None and "fall" in self.words and state != DRY:
            log.info("[SWIM] fell into the water: no harm")
            return None
        return speed

    def _now_in(self, state: str) -> None:
        if state == self.state:
            return
        self._pass()                                     # the breath up to now goes by the old state
        was, self.state = self.state, state
        player = self.world.player
        if player is not None:
            if was == DRY:
                self._before = getattr(player, "movement_state", None)
            player.movement_state = state or self._before        # torch.py, harvesting.py and the whistle ask for it
        log.info("[SWIM] %s", state or "out of the water")
        if state == SUBMERGED:
            self._sound(SPLASH)
            hands = getattr(self.server, "body_anim", None)
            if "weapon" in self.words and getattr(hands, "wanted", 0):
                hands.select(0)                          # READ [63]: DesiredSlot -1
            if not self._ticking and "breath" in self.words:
                self._ticking, self._at = True, self.world.clock
                self.world.at(self.world.clock + LOOK, self._tick)
        elif was == SUBMERGED and not self.health.down:
            self._sound(next(name for least, name in GASPS if self.breath > least))

    def _sound(self, name: str) -> None:
        if "sounds" in self.words:
            from . import sound
            sound.play(self.world, name)

    # -- the breath --
    def _pass(self) -> None:
        now, before = self.world.clock, self._at
        self._at = now
        if "breath" not in self.words:
            return
        gone = max(0.0, now - before)
        self.breath = (max(0.0, self.breath - gone / EMPTIES) if self.state == SUBMERGED else min(1.0, self.breath + gone / FILLS))

    def _tick(self) -> None:
        """Four times a second from the moment the head goes under until the breath is whole again."""
        if not self.here():
            return
        now = self.world.clock
        if self.health.down or self.health.current <= 0:     # who lies there does not breathe worse for it (READ [61])
            self._now_in(DRY)
        self._pass()
        if self.state == SUBMERGED:
            self._hold(now)
        else:
            self.next_hurt, self._warned = None, self._warned and self.breath < 1.0
            if self.breath >= 1.0:
                self._ticking = False
                return
        self.world.at(now + LOOK, self._tick)

    def _hold(self, now: float) -> None:
        from . import red_message
        if self.breath <= LOW and not self._warned:
            self._warned = True
            red_message.say("You are running out of breath")
        if self.breath > 1e-6:                           # sums of a tenth of a quarter are never quite nothing
            self.next_hurt = None
            return
        if self.next_hurt is None:
            self.next_hurt = now + FIRST
            red_message.say("You are drowning: swim up")
        elif now + 1e-6 >= self.next_hurt:
            self.next_hurt += EVERY
            self.hurt += 1
            self.world.hurt(HURTS, "drowned", "drowning")

    def __str__(self) -> str:
        return f"{self.state or 'dry'}, breath {self.breath:.0%}"


# --- the hooks -----------------------------------------------------------------------------------------------------------
def joined(server) -> Swimmer | None:
    """HOOK ds/server.py, by name, at every join."""
    server.swimmer = server.world.health.swimmer = None
    if chosen():
        server.swimmer = server.world.health.swimmer = Swimmer(server)
        log.info("[SWIM] on: %s", ", ".join(sorted(server.swimmer.words)))
    return server.swimmer


def seen(health, location, speed):
    """HOOK health.PlayerHealth.feed_location, after the ladders: the landing speed that counts."""
    me = getattr(health, "swimmer", None)
    if me is None or me.health is not health or not me.here():
        return speed
    try:
        return me.seen(location, speed)
    except Exception:  # noqa: BLE001 - then the fall counts as always
        log.exception("[SWIM] a place could not be followed")
        return speed
