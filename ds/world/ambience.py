"""Music and the sound of the world: a server-side MOOD, and what the game needs to play it (ALTA_AMBIENCE, off).

WHAT PLAYS, AND WHO DECIDES IT (READ emulator_out/swarm4/game-side/reader/out)
  MUSIC is worked out on the CLIENT. DR_PlayerMusic (298, "sent to clients; the client may predict it") is a client-only
  music machine on the player body. It chooses one Wwise music state (State_MX-State_MX_*) in its own order (READ states
  50-118): death; in a mine (MaxMineLevel); ranch created/return; the zone's music (^CurrentZoneMusic); else time of day -
  sunrise 6.9-7, day 8-18.5, night >19 or <6.5; over all that, stagecoach, a world-defence event, and COMBAT.
  Combat music keys off an ActiveCombatPOI the client FINDS near the player (Find Entity, IPoi+ICombatPoi, 2500-5000) and a
  CombatPhase; intensity rises with ^FiredAtCount and ^KillCount, hero with kills, danger with encroached enemies, and
  ^NumHumanoidTargeters (how many AI aim at the player, SERVER-ONLY interface ITF_IPlayerAITarget). The client reads
  IWorldTime.TimeOfDay, its own IDeath/IPlayerMiner/ILandClaimOwner/IStagecoachPassenger and ILocationManager.Zone. So the
  client decides the STATE and plays it as a Wwise state; MEASURED: the only MX entries in data/sounds.json are the piano
  songs - there is no one-shot "combat music" sound, so the server cannot play music by sending a sound.

  AMBIENCE is also mostly the client. DR_PlayerAudio (1410) + DR_Component_UnitAudio (142): rain/thunder/wind/dust/snow,
  under water, height over ground, round the player (ALTA_PLAYER_AUDIO, body_sounds.py). A placed world object's loop is
  DR_Component_Vignette_CenterpieceAudio (4236, its LoopingSound at itself); the piano is DR_Component_DiegeticMusicPlayer
  (7269), a placed interactable with a Playlist of AAE_MX_Obj_Piano_Song_* learned from sheet-music items. Region/biome
  ambience rides the zone settings and the weather (swarm9 weather.py, ALTA_WEATHER).

WHAT THE SERVER GIVES THE MUSIC (script 298 remote/sim variables, READ its VARIABLES block)
  MusicEnabled (we set it: ALTA_MUSIC, body_sounds.live_state), CurrentZoneMusic (GetZoneSettings(Zone).Music), FiredAtCount,
  KillCount, NumHumanoidTargeters/HumanoidAITargeters, MaxMineLevel, HasVisitedRanch. World time is script 5157 (daynight.py).

WHAT WE SEND TODAY
  ALTA_MUSIC=1 flips MusicEnabled=true so the client's music machine runs (then explore/day/night/sunrise/mine/ranch music
  follows by itself once ALTA_DAYNIGHT sends world time). ALTA_PLAYER_AUDIO sends 1410 for weather ambience round the player.
  We do NOT send FiredAtCount/KillCount/targeters, and the server's own bandit is not an ICombatPoi, so the native COMBAT
  music does not reliably fire from the fights the server runs. Writing those 298 variables is a form that was NEVER SENT.

WHAT THIS MODULE DOES (ALTA_AMBIENCE, off)
  A read-only server-side MOOD from what the server already knows, in priority dead > combat > settlement > night > explore:
  combat = a shot or hit in the last COMBAT_HOLD s (combat.on_alarm, SEEN - the real fight), dead = health/injury, settlement
  = inside one of outposts' own places, night = daynight.sun_phase (works even with ALTA_DAYNIGHT off, from the clock). It
  LOGS each change and offers .mood to a banner/HUD and to the lead. By DEFAULT it sends the game NOTHING (no one-shot in the
  dictionary is the music a mood needs). With ALTA_AMBIENCE including "cue" AND ALTA_SOUNDS=1 it may play one confirmed
  one-shot (COMBAT_CUE, SEEN in sounds.json) when combat begins - a sound.play() that itself no-ops on an unknown name. It
  never sends a looping sound or a music Wwise state, and never writes a 298 variable. HOOK: ds/server.py (see from_env)."""
from __future__ import annotations

import logging
import math
import os

from .. import switches

log = logging.getLogger("ds.ambience")

SWITCH = "ALTA_AMBIENCE"
PARTS = ("mood", "cue")                 # mood = track+log+expose (the default of =1); cue = a one-shot when combat begins
DEAD, COMBAT, SETTLEMENT, NIGHT, EXPLORE = "dead", "combat", "settlement", "night", "explore"
ORDER = (DEAD, COMBAT, SETTLEMENT, NIGHT, EXPLORE)
COMBAT_HOLD = 12.0                      # OURS: seconds of quiet after the last shot/hit before a fight counts as over
COMBAT_CUE = "Play_UI_Ping_Danger"      # SEEN in data/sounds.json: a one-shot, not music; only with "cue" and ALTA_SOUNDS
_SETTLE_MIN = 500.0                     # OURS: at least this far from a place's middle counts as "in" it (as discovery.py)


def chosen(text: str | None = None) -> frozenset:
    """The parts asked for. =1/on/all = every part; or commas: mood, cue. Off (empty/0/no) = nothing."""
    text = (switches.text(SWITCH) if text is None else text).strip().lower()
    names = {n.strip() for n in text.split(",") if n.strip()} - {"0", "off", "no", "false"}
    if names & {"1", "on", "yes", "true", "all"}:
        return frozenset(PARTS)
    out = names & set(PARTS)
    for bad in sorted(names - set(PARTS) - {"1", "on", "yes", "true", "all"}):
        log.warning("%s: nothing is called %r; there are: %s, or 1 for all", SWITCH, bad, ", ".join(PARTS))
    return frozenset(out)


class Ambience:
    """One join's mood. A manager of life.Life (its step is called with the clock); after combat is made, it hears the
    fight through combat.on_alarm. It changes no bytes to the game unless "cue" is on and ALTA_SOUNDS plays."""

    def __init__(self, world, server=None, combat=None, on: frozenset | None = None) -> None:
        self.world, self.server, self.combat = world, server, combat
        self.on = chosen() if on is None else frozenset(on)
        self.mood = EXPLORE
        self._last_fight = -1e9
        self._listening = False
        self._game = getattr(world, "things", None)      # a new game makes a new one: then this join is over
        self.listen()

    # -- hearing the fight (SEEN: combat.on_alarm fires on every shot and hit) --
    def listen(self) -> None:
        if not self.on or self._listening or self.combat is None or not hasattr(self.combat, "on_alarm"):
            return
        try:
            self.combat.on_alarm(self._heard)
            self._listening = True
        except Exception as ex:  # noqa: BLE001 - no mood is better than no game
            log.warning("[AMBIENCE] could not listen to the fight: %s: %s", type(ex).__name__, ex)

    def _heard(self, kind: str, place, number) -> None:
        self._last_fight = self._clock()

    def here(self) -> bool:
        return getattr(self.world, "things", None) is self._game

    def _clock(self) -> float:
        return float(getattr(self.world, "clock", 0.0) or 0.0)

    # -- the four things the server knows --
    def _dead(self) -> bool:
        """The player is down/dead. Defensive: the exact flag was not confirmed, so an absent one means False, never a crash."""
        try:
            health = getattr(self.world, "health", None)
            if health is None:
                return False
            downed = getattr(health, "downed", None)
            if downed is not None and getattr(downed, "screen", None) is not None:
                return bool(getattr(downed, "down", False) or getattr(downed, "active", False))
            return False
        except Exception:  # noqa: BLE001
            return False

    def _in_combat(self, clock: float) -> bool:
        return clock - self._last_fight < COMBAT_HOLD

    def _settlement(self) -> bool:
        try:
            from . import outposts
            places = outposts.of(self.world)
            player = getattr(self.world, "player", None)
            if places is None or player is None:
                return False
            x, y = player.position[:2]
            reach_cut = getattr(outposts, "FOUND_WITHIN", 0.0)
            for place in getattr(places, "places", ()) or ():
                near = max(_SETTLE_MIN, float(getattr(place, "reach", 0.0) or 0.0) - reach_cut)
                if math.dist(tuple(place.at[:2]), (x, y)) <= near:
                    return True
            return False
        except Exception:  # noqa: BLE001
            return False

    def _night(self) -> bool:
        try:
            from . import daynight, habitat
            hour, _ = daynight.hour_of(habitat.now(self.world))
            return daynight.sun_phase(hour) == 2
        except Exception:  # noqa: BLE001
            return False

    def current(self, clock: float | None = None) -> str:
        clock = self._clock() if clock is None else clock
        if self._dead():
            return DEAD
        if self._in_combat(clock):
            return COMBAT
        if self._settlement():
            return SETTLEMENT
        if self._night():
            return NIGHT
        return EXPLORE

    # -- four times a second --
    def step(self, clock: float, x: float | None = None, y: float | None = None) -> None:
        if not self.on or not self.here():
            return
        self.listen()                                    # combat may have been made after this manager
        mood = self.current(clock)
        if mood != self.mood:
            old, self.mood = self.mood, mood
            log.info("[AMBIENCE] %s -> %s", old, mood)
            self._changed(old, mood)

    def _changed(self, old: str, new: str) -> None:
        if new == COMBAT and "cue" in self.on:
            try:
                from . import sound                       # the cue no-ops unless ALTA_SOUNDS and the name is known (SEEN)
                sound.play(self.world, COMBAT_CUE)
            except Exception as ex:  # noqa: BLE001
                log.warning("[AMBIENCE] the combat cue failed: %s: %s", type(ex).__name__, ex)


def from_env(server) -> Ambience | None:
    """HOOK: ds/server.py, at the join after discovery.joined(self). None when the switch is off. Appends the manager to
    world.life.managers itself (as Discovery does), and finds the join's Combat so it can hear the fight."""
    if not chosen():
        return None
    world = getattr(server, "world", None)
    if world is None:
        return None
    combat = getattr(world, "combat", None) or getattr(server, "combat", None)
    made = Ambience(world, server, combat)
    life = getattr(world, "life", None)
    if life is not None and hasattr(life, "managers") and made not in life.managers:
        life.managers.append(made)
    log.info("[AMBIENCE] on: %s", ", ".join(p for p in PARTS if p in made.on))
    return made
