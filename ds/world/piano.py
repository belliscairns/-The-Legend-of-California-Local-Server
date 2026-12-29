"""The player piano plays (ALTA_PIANO, off without it): F starts a song, F again stops it.

  ALTA_PIANO=once   SEEN form: the song is told as any sound of sound.py (needs ALTA_SOUNDS=1). It cannot be stopped: DR_OutroSound is made to
                    sound on after its thing is gone (READ: it destroys itself after 1 s). F again says so
  ALTA_PIANO=1      FORM, NEVER SENT: a thing without a picture stands at the piano with the game's script 4528
                    (DR_Component_Vignette_CenterpieceAudio): its state 1 holds the sound in its variable 0 as long as the script lives, at the
                    thing's place. F again takes the thing away, and the state ends (INFERRED that the sound ends with it: that is what a
                    Sound Scene State does where the game uses one, treasure.py's chests)
  ALTA_PIANO_BITS=0 for a hidden run: the branch bit of 4528 (its state 0). 0 as for script 36 and 155, which work without theirs (SEEN)

READ DR_Component_Piano: AAE_MX_Obj_Piano_Song_Random, 100 above the piano, 162 s, then it stops by itself; one second between two uses; the words
of the button "InteractPrompt.Start" and ".Stop". Its keys do not move here (Puppet Mesh AGV_Piano_A_Default: another picture than ours).
OURS: it stops when the piano is taken down or the player is farther than FAR. Nothing is saved: a new join begins in silence."""
from __future__ import annotations

import logging
import math

from .. import switches
from .trade import Refused

log = logging.getLogger("ds.piano")

SWITCH, BITS_SWITCH = "ALTA_PIANO", "ALTA_PIANO_BITS"
KEY = "furniture_piano"
SONG, UP, LASTS, PAUSE = "AAE_MX_Obj_Piano_Song_Random", 100.0, 162.0, 1.0      # READ
NUMBER = 32312                                           # announced: the song
SCRIPT = 4528
FAR, LOOK = 9_000.0, 0.5
_now: "Piano | None" = None


def way() -> str:
    """"", "once" or "held"."""
    if not switches.on(SWITCH, other=True):
        return ""
    return "once" if switches.text(SWITCH).strip().lower() == "once" else "held"


def now() -> "Piano | None":
    return _now if _now is not None and way() and _now.here() else None


def component() -> tuple:
    from .inventory import AssetRef
    try:
        bits = int(switches.text(BITS_SWITCH).strip() or "0", 16) & 1
    except ValueError:
        bits = 0
    return SCRIPT, bits, {0: AssetRef(NUMBER)}


class Piano:
    def __init__(self, server) -> None:
        self.server, self.world, self.trade = server, server.world, server.trade
        self.placing, self._game = self.trade.placing, self.world.things
        self.playing: dict[int, tuple] = {}              # the piano -> (the thing that sounds or None, when it ends)
        self.calm: dict[int, float] = {}                 # the piano -> when F counts again

    def here(self) -> bool:
        return self.world.things is self._game

    def use(self, number: int) -> str:
        """F."""
        clock = self.world.clock
        if clock < self.calm.get(number, 0.0):
            return ""
        self.calm[number] = clock + PAUSE
        if number in self.playing:
            if way() == "once":
                raise Refused("it plays to its end")
            self.stop(number)
            return "The piano is silent."
        self.start(number)
        return "The piano plays."

    def start(self, number: int) -> None:
        x, y, z = self.world.things[number].place
        at, thing = (x, y, z + UP), None
        if way() == "once":
            from . import sound
            if not sound.play(self.world, SONG, place=at):
                raise Refused("the piano makes no sound now")
        else:
            from . import loot, producer
            from .sound import table
            path = table()["names"][SONG]
            asset = producer.ds_asset_id(f"{path}.{SONG}")
            if producer.ANNOUNCED.setdefault(NUMBER, asset) != asset:
                raise Refused("the piano makes no sound now")
            try:
                made = self.world.add_thing(loot._spawn(loot.BAG_CARRIER, component(), at, 0.0))
            except ValueError as ex:                     # no room in the messages
                self._quiet()
                log.info("[PIANO] not now: %s", ex)
                raise Refused("too much is around you for music") from None
            made.join = True                             # it goes with the join (kept.py)
            thing = made.number
        self.playing[number] = thing, self.world.clock + LASTS
        self._button(number)
        log.info("[PIANO] entity %d plays (%s)", number, way())

    def stop(self, number: int) -> None:
        thing, _ = self.playing.pop(number)
        if thing is not None:
            self.world.remove_thing(thing)
        self._button(number)
        log.info("[PIANO] entity %d is silent", number)

    def _quiet(self) -> None:
        """The song's number is in every message: only while something names it."""
        from . import producer
        if not any(t is not None for t, _ in self.playing.values()):
            producer.ANNOUNCED.pop(NUMBER, None)

    def _button(self, number: int) -> None:
        from . import prompts
        if number in self.world.things and prompts.on():
            kind = "piano_stop" if number in self.playing and way() != "once" else "piano"
            button = prompts.shown(self.world, number)
            if button is None or button.kind != kind:
                prompts.show(self.world, number, kind)

    def step(self) -> None:
        here = self.world.player.position if self.world.player is not None else None
        for number, (thing, ends) in list(self.playing.items()):
            piano = self.world.things.get(number)
            if piano is None or self.placing.up.get(number) != KEY or self.world.clock >= ends or thing is not None and (
                    thing not in self.world.things or here is None or math.dist(here, piano.place) > FAR):
                self.stop(number)
        for number, key in list(self.placing.up.items()):
            if key == KEY:
                self._button(number)
        self.calm = {n: t for n, t in self.calm.items() if t > self.world.clock}

    def loop(self) -> None:
        if not self.here() or _now is not self:
            return
        try:
            self.step()
        except Exception as ex:  # noqa: BLE001 - only music
            log.warning("[PIANO] %s: %s", type(ex).__name__, ex)
        if not self.playing and self._silent_for(3.0):
            self._quiet()
        self.world.at(self.world.clock + LOOK, self.loop)

    def _silent_for(self, seconds: float) -> bool:
        if self.playing:
            self._since = None
        elif getattr(self, "_since", None) is None:
            self._since = self.world.clock
        return self._since is not None and self.world.clock - self._since >= seconds


def renumbered(world, number: int, new: int) -> None:
    """HOOK build_far.Far.renumber: the piano is there under another number. Else its song would be over, and F began a second one."""
    me = now()
    if me is not None and me.world is world:
        for table in (me.playing, me.calm):
            if number in table:
                table[new] = table.pop(number)
        if new in me.playing:
            me._button(new)


def _hook(placing) -> None:
    if getattr(placing, "_piano_hooked", False):
        return
    placing._piano_hooked, use, greeting = True, placing.use, placing.greeting

    def _use(number: int) -> str:
        me = now()
        return me.use(number) if me is not None and placing.up.get(number) == KEY else use(number)

    def _greeting(number: int) -> str:
        me = now()
        if me is None or placing.up.get(number) != KEY:
            return greeting(number)
        return f"Player Piano: F {'stops it' if number in me.playing and way() != 'once' else 'plays'}, P takes it down"
    placing.use, placing.greeting = _use, _greeting


def fits() -> str:
    from . import script_state, sim
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    shape = script_state.state_for(sim.ADIC_RECORDS[SCRIPT], 0) or {}
    return "" if (shape.get("branch_bits"), shape.get("var_type"), shape.get("var_members")) == (1, 6, 1) else "script 4528 has another layout"


def joined(server) -> None:
    """Called by build_tools.joined, after home_more and storage, whose use() this one wraps."""
    global _now
    _now = None
    from . import producer, prompts
    producer.ANNOUNCED.pop(NUMBER, None)                 # of the join before; its thing went with it
    placing = getattr(getattr(server, "trade", None), "placing", None)
    if not way() or placing is None:
        return
    if way() == "held" and (why := fits()):
        log.warning("[PIANO] left out: %s", why)
        return
    prompts.KINDS.setdefault("piano", prompts.Kind((prompts.GAME, "DR_Component_Piano.InteractPrompt.Start"), dot=(0.0, 0.0, 100.0)))
    prompts.KINDS.setdefault("piano_stop", prompts.Kind((prompts.GAME, "DR_Component_Piano.InteractPrompt.Stop"), dot=(0.0, 0.0, 100.0)))
    _hook(placing)
    _now = Piano(server)
    _now.loop()
