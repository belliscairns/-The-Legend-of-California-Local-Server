"""The bars of fishing on the screen, with the keys written beside them (swarm 14, worker 13, 25 December 2026).

  ALTA_FISHING_BARS=quiet      the carrying script alone goes out during a fight: nothing is to be seen (the first try)
  ALTA_FISHING_BARS=tension    ... and the bar "Tension"
  ALTA_FISHING_BARS=1          all: tension, the fish's stamina, the wind-up, the time left at a bite, and the keys

Off unless it is set; needs ALTA_FISHING=1. NEVER in a game yet. Nothing goes out before the player winds up or has a bite.

WHAT THE GAME DOES (READ, DR_Component_AttackType_Fishing.txt, its part Proxy2 on the player): [89] the widget W_ProgressBar
with "Tension" (Value ^Tension, Duration 1, white, red at 1), [92] W_ProgressBar_Fish with "Fish Stamina" or "EXHAUSTED"
(green when it is), only while the fish fights or is exhausted; [39][42][55][56][83][84] key hints. There is NO bar for the
power of a cast in the game's scripts: ours is OURS. The part itself (333) is not sent: its conditions ask the pole's own
script, the bobber and the fish as things of the game, and the texts it names have no number.

WHAT IS SENT: the SAME widget W_ProgressBar, through the game's general script for it: script 10 (DR_IInteractableDefault,
recorded, sent for every prompt of prompts.py) and its part RootScript_EachInteractor, whose one state [0] draws the bar at
HUDPanels.WidgetHandles.ProgressBarLayer (links.py sends that handle) with ^InteractingText, ^InteractingTextSecondary,
^ProgressChaser, ^DurationMax and ^ProgressBarColor... Its layout is recorded, its number is announced (as downed.py does,
SEEN for the bleeding-out bar). One pair on the player's body for each bar.
Why the bar should stay (INFERRED): the game runs the scripts of the own body itself. Its state [20] asks !HideProgressBar &&
IsBeingInteractedWith && DurationMax > 0, and only state [12] sets IsBeingInteractedWith, which nobody starts here, so the sent
value stands. InteractComplete is sent as true: then [15] keeps [17] from giving the bar a rate of its own.
RejectInteractors names the player: DR_PlayerBody_Interact [68] then never takes the body itself for something to use with F.
If this is wrong the game takes the bar away again: no bar, and one fishes by the banners as before."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.fishing_hud")

SWITCH, STEPS = "ALTA_FISHING_BARS", ("quiet", "tension")
ROOT, ROOT_SHAPE = 10, (28, 42)                          # script 10 in Simulated form: branch bits, variables
PART, PART_SHAPE = 27300, (1, 0)                         # its part, announced under this number while a bar is there
PART_PATH = ("/Game/Alta/Gameplay/Core/Interfaces/DR_IInteractableDefault.DR_IInteractableDefault"
             ":RootScript_EachInteractor_Compiled")
HUD = 279                                                # without the HUD's script there is no layer to draw in
FIRST_INSTANCE = 21260                                   # two for each bar: the script, its part
# Script 10's variables (READ, the sim column)
TEXT, TEXT_2, INTERACTORS, VALUE, REJECT, DURATION, WHO = 2, 3, 8, 16, 17, 27, 28
ALPHA, BLUE, GREEN, RED, COMPLETE, USED = 29, 30, 31, 32, 35, 36
# Its conditions that are true with these values: [15] complete, [20] the bar, [26] in use, [28] not secondary, [29] complete
BITS = 1 << 15 | 1 << 19 | 1 << 24 | 1 << 26 | 1 << 27
LINKED = 1                                               # the part's one bit: a copy its maker has linked (party_frame.py, SEEN)
WHITE, FULL, TIRED = (1.0, 1.0, 1.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)         # READ [89][92]

# Our own words, each by its announced number, only while a bar names it (an announced text is in every message)
WORDS = {"Tension": 27301, "Fish Stamina": 27302, "EXHAUSTED": 27303, "Cast": 27304, "A bite!": 27305,
         "Left click: cast": 27306, "Right click: catch": 27307,
         "Left click: reel in": 27308, "Left click: stop reeling": 27309, "Left click: brace": 27310,
         "Hold left mouse: reel in": 27311, "Let go: rest the line": 27312, "Hold left mouse: brace": 27313}
BARS = {"tension": 0, "stamina": 1, "power": 2, "bite": 3}       # which pair of instances is whose
OFF_BY = 0.04                                            # OURS: so far the drawn bar may be from the true value
QUIETEST = 0.3                                           # OURS: seconds between two corrections of one bar
FORGET = 5.0                                             # seconds until a word that nothing names is no longer announced


def step() -> str:
    """"" (off), "quiet", "tension" or "all"."""
    said = switches.text(SWITCH).strip().lower()
    if said in STEPS or said == "all":
        return said
    return "all" if said in switches.ON_WORDS else ""


def why_not() -> str:
    """"" when the recorded layouts are the ones this file was written for; else what is different."""
    from . import producer, script_state
    from .hud_status import _shape
    root, part = _shape(ROOT), script_state.state_for(producer.ds_asset_id(PART_PATH), producer.DS_SYNC_SIMULATED)
    for name, have, want in ((f"script {ROOT}", root, ROOT_SHAPE), ("its part for the bar", part, PART_SHAPE)):
        if not have or (have.get("branch_bits"), have.get("var_members")) != want:
            return f"{name} has another layout"
    return ""


class Bar:
    """One bar as the game was last told: it moves by itself from there."""

    def __init__(self, value, rate, words, color, clock) -> None:
        self.value, self.rate, self.words, self.color, self.clock = value, rate, words, color, clock
        self.measured, self.chaser = True, None          # made with the frame of the message that carries it first

    def now(self, clock: float) -> float:
        return max(0.0, min(1.0, self.value + self.rate * (clock - self.clock)))


def wanted(f, now: float) -> dict:
    """{bar: (value 0 to 1, words, second words, color)} for this moment of the fishing. No rules here, only what is."""
    from . import fishing
    c, click, out = f.cast, fishing.clicks(), {}
    if f.down() or f.pole() is None:
        return out
    if c is None:
        if f.power > 0.0 and fishing.AIM in f._held:
            out["power"] = f.power, "Cast", "Left click: cast", WHITE
        return out
    if c.phase == "biting":
        whole = fishing.BITE_SECONDS + (fishing.LATE if click else 0.0)
        out["bite"] = max(0.0, min(1.0, (c.until - now) / whole)), "A bite!", "Right click: catch", WHITE
    elif c.phase == "pulling" and c.hooked is not None and c.hooked["fish"]:
        broken = now < c.broken_until
        if f.reeling:
            key = "Left click: stop reeling" if click else "Let go: rest the line"
        elif c.fighting:                                 # READ [82] to [84]: the hint is "Brace" while the fish fights
            key = "Left click: brace" if click else "Hold left mouse: brace"
        else:
            key = "Left click: reel in" if click else "Hold left mouse: reel in"
        out["tension"] = c.tension, "Tension", key, FULL if c.tension >= 1.0 else WHITE
        if broken:                                       # READ [92]: a full green bar
            out["stamina"] = 1.0, "EXHAUSTED", "", TIRED
        elif c.fighting:
            out["stamina"] = max(0.0, min(1.0, c.stamina)), "Fish Stamina", "", WHITE
    return out


class Bars:
    """For one join: looks at the fishing after each of its steps and says when the body's scripts have to go out again."""

    def __init__(self, server, fishing) -> None:
        self.server, self.world, self.fishing = server, server.world, fishing
        self.bars: dict[str, Bar] = {}
        self._before: dict = {}                          # bar -> (clock, value) of the look before
        self._unused: dict = {}                          # announced number -> when nothing named it any more
        self.sent = 0                                    # how often the game is told: a test and the log
        self.full = self.failed = False

    # -- what is to be seen --
    def look(self, _cast=None) -> None:
        """After every step of the fishing (0.1 s)."""
        how, f, now = step(), self.fishing, self.world.clock
        want = wanted(f, now) if how and not f.ended and not self.failed else {}
        if how in STEPS:
            want = {k: v for k, v in want.items() if k == "tension"}
        changed = False
        for name in [n for n in self.bars if n not in want]:
            del self.bars[name]
            changed = True
        for name, (value, text, second, color) in want.items():
            before, bar = self._before.get(name), self.bars.get(name)
            rate = 0.0
            if before is not None and now - before[0] > 1e-6:
                rate = (value - before[1]) / (now - before[0])
            words = text, second
            if bar is None:
                if not self._room(name, words):
                    continue
            elif bar.words == words and bar.color == color and (
                    abs(bar.now(now) - value) <= OFF_BY or bar.measured and now - bar.clock < QUIETEST):
                continue
            self.bars[name] = bar = Bar(value, rate, words, color, now)
            bar.measured = before is not None            # else its rate is not known yet: the next look may correct it at once
            changed = True
        self._before = {name: (now, row[0]) for name, row in want.items()}
        if changed:
            self.sent += 1
            self._changed()
        self._announce(now)

    def _room(self, name: str, words) -> bool:
        """Is there room for one more bar? Without: no bar, the banners go on."""
        room, used = getattr(self.world, "room_bits", None), getattr(self.world, "used_bits", None)
        if room is None or not callable(used):
            return True
        now = dict(self.bars, **{name: Bar(0.5, 0.1, words, WHITE, self.world.clock)})
        enough = self.cost(now) <= room - used()
        if not enough and not self.full:
            self.full = True
            log.info("[FISH] no bar %s: the messages have no room for it", name)
        return enough

    def _changed(self) -> None:
        panels = getattr(self.server, "panels", None)
        if panels is not None:
            panels.version += 1

    # -- the numbers --
    def _announce(self, now: float) -> None:
        from . import producer
        used = {WORDS[w] for bar in self.bars.values() for w in bar.words if w} | ({PART} if self.bars else set())
        for number in used:
            what = _what(number)
            if producer.ANNOUNCED.setdefault(number, what) != what:
                self.failed = True                       # somebody else has it: nothing is ever sent under it
                self.bars.clear()
                log.warning("[FISH] no bars: the number %d is taken", number)
                return
            self._unused.pop(number, None)
        for number in (PART, *WORDS.values()):
            if number not in used and producer.ANNOUNCED.get(number) == _what(number):
                if now - self._unused.setdefault(number, now) >= FORGET:
                    del producer.ANNOUNCED[number], self._unused[number]

    def parts(self, body: int, frame: int, bars: dict | None = None) -> list:
        """The rows [(instance, script, state)] of the bars, for a message dated `frame`."""
        from . import producer, script_state
        from .chaser import Chaser
        from .hud_status import _shape
        from .inventory import EntityRef, ListOf
        from .red_message import _TextValue
        frame, how, out = max(1, int(frame)), step(), []
        for name, bar in sorted((self.bars if bars is None else bars).items(), key=lambda row: BARS[row[0]]):
            if bar.chaser is None:
                at = bar.now(self.world.clock)
                bar.chaser = (Chaser.towards(frame, at, abs(bar.rate), 1.0 if bar.rate > 0 else 0.0) if abs(bar.rate) > 1e-3
                              else Chaser.still(frame, at))
            words = [_TextValue(None, producer.Text(WORDS[w])) if w else None for w in bar.words]
            red, green, blue = bar.color
            values = {TEXT: words[0], TEXT_2: words[1], INTERACTORS: ListOf(EntityRef(body)), VALUE: bar.chaser,
                      REJECT: ListOf(EntityRef(body)), DURATION: 1.0, WHO: EntityRef(body), ALPHA: 1.0, BLUE: blue,
                      GREEN: green, RED: red, COMPLETE: True, USED: True}
            at = FIRST_INSTANCE + 2 * BARS[name]
            values = {k: v for k, v in values.items() if v is not None and not (isinstance(v, float) and v == 0.0)}
            out.append((at, ROOT, dict(_shape(ROOT), branch_value=BITS, var_values=values)))
            if how != "quiet":
                out.append((at + 1, PART, dict(script_state.state_for(producer.ds_asset_id(PART_PATH), 2), parent=at,
                                               branch_value=LINKED)))
        return out

    def cost(self, bars: dict) -> int:
        """Bits of a message that these bars take, with what is announced for them. MEASURED by writing them."""
        from . import producer
        kept = {name: Bar(b.value, b.rate, b.words, b.color, b.clock) for name, b in bars.items()}
        words = {w for b in kept.values() for w in b.words if w}
        return producer.encode_ds_payload(self.parts(3, 100, kept), 2).num_bits + 112 + sum(40 + 8 * len(w) for w in words)

    def over(self) -> None:
        """Another join: nothing names our numbers any more."""
        from . import producer
        self.bars.clear()
        for number in (PART, *WORDS.values()):
            if producer.ANNOUNCED.get(number) == _what(number):
                del producer.ANNOUNCED[number]


def _what(number: int):
    from . import producer
    return producer.ds_asset_id(PART_PATH) if number == PART else next(w for w, n in WORDS.items() if n == number)


# --- the hooks ---------------------------------------------------------------------------------------------------------
def joined(server) -> Bars | None:
    """At each join, by name in ds/server.py _join_windows."""
    old = getattr(server, "fishing_bars", None)
    if old is not None:
        old.over()
    server.fishing_bars = None
    fishing = getattr(server, "fishing", None)
    if not step() or fishing is None or not getattr(server, "panels", None):
        return None
    why = why_not()
    if why:
        log.warning("[FISH] %s is left out: %s", SWITCH, why)
        return None
    server.fishing_bars = bars = Bars(server, fishing)
    shown = fishing.show

    def show(cast) -> None:
        try:
            shown(cast)
        finally:
            bars.look(cast)
    fishing.show = show
    log.info("[FISH] the bars of fishing: %s", step())
    return bars


def with_parts(server, instances: list, body: int, frame: int) -> list:
    """HOOK: ds/server.py, wire_instances: the same list unless a bar is up. Never raises."""
    bars = getattr(server, "fishing_bars", None)
    if bars is None or not bars.bars:
        return instances
    try:
        if not any(row[1] == HUD for row in instances):
            return instances
        return sorted([*instances, *bars.parts(body, frame)], key=lambda row: row[0])
    except Exception as ex:  # noqa: BLE001 - the body comes first
        log.error("[FISH] the bars are left out: %s: %s", type(ex).__name__, ex)
        bars.failed = True
        bars.bars.clear()
        return instances
