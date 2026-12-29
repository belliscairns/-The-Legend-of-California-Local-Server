"""The view over the shoulder by the player's own wish: /view (ALTA_VIEW=1, off without it; ALTA_VIEW=key: also the key Home).

What is sent is what downed.py has always sent when the player falls: in the body's script 225 (DR_WeaponManager) bit 59 off and
member 36 (Camera3p) true; back again with bit 59 on and member 36 false. SEEN switched there and back during play, run
184311 (the very same bit and member, nothing else). READ DR_WeaponManager (state 42): bit 59 is the answer to
"!Camera3p && !ToggleView3p". READ too: the game's own key for it (IA_ToggleView, Home) works for players with cheats only.
That the key's press reaches the server is INFERRED (bit 23 of the buttons), so it has its own word.

First person again: at each join, while riding, and while lying there downed.py's view counts. A game that was started in third
person (ALTA_BODY_EXTRA_SCRIPTS) stays as it is.
HOOKS: ds/server.py state_now (view_state, after downed.live_state), the body message (first), the input loop (feed),
_join_windows (joined); gameplay_commands.cmd_view."""
from __future__ import annotations

import logging

from .. import switches
from .downed import CAMERA, CAMERA_3P, FIRST_PERSON_BIT, MEMBERS

log = logging.getLogger("ds.third_person")

SWITCH = "ALTA_VIEW"
KEY = 23                                                 # IA_ToggleView, input_actions.json


def enabled() -> bool:
    return switches.on("ALTA_VIEW", other=True)


def by_key() -> bool:
    return switches.text("ALTA_VIEW").strip().lower() == "key"


class View:
    def __init__(self, server) -> None:
        self.server = server
        self.wanted = False                              # the player asked for third person
        self.sent = False                                # the game was told so: it has to be told when it is over
        self.starts_first: bool | None = None            # the view this game was started in, from script 225; None: not known
        self.held = False                                # the key
        self.asked = False                               # the view the body's scripts were last sent again for

    def showing(self) -> bool:
        """Third person because of this, right now."""
        ride = getattr(self.server, "riding", None)
        return self.wanted and self.starts_first is True and not self.server.health.down and (ride is None or ride.state == "off")

    def again(self) -> None:
        """The body's scripts go out once more, as after a hit. ONCE for each change: an update waits until the player's
        inputs are past the last change (server.update_frame), so asking at every input would hold all of them back for ever."""
        if self.asked != self.showing():
            self.asked = self.showing()
            self.server.health.version += 1

    def turn(self, third: bool | None = None) -> str:
        """None: the other one."""
        third = not self.wanted if third is None else third
        if self.starts_first is False:
            return "This game was started in third person already (ALTA_BODY_EXTRA_SCRIPTS)."
        if third and self.server.health.down:
            return "Not while you are down."
        ride = getattr(self.server, "riding", None)
        if third and ride is not None and ride.state != "off":
            return "Not while you ride."
        self.wanted = third
        self.again()
        return "Third person. /view brings your own eyes back." if third else "First person."


def view_of(server) -> View | None:
    made = getattr(server, "third_person", None)
    return made if isinstance(made, View) and enabled() else None


def view_state(server, netid: int, state: dict) -> dict:
    """Script 225 as it is to be now; every other script, and everything with the switch off, as it came."""
    view = view_of(server)
    if view is None or netid != CAMERA or state.get("var_members") != MEMBERS[CAMERA]:
        return state
    bits = state.get("branch_value", 0)
    if view.starts_first is None and not server.health.down:
        view.starts_first = bool(bits >> FIRST_PERSON_BIT & 1)
    if view.showing():
        view.sent = True
        return dict(state, branch_value=bits & ~(1 << FIRST_PERSON_BIT), var_values={**(state.get("var_values") or {}), CAMERA_3P: True})
    if view.sent and not server.health.down:             # over: as it was (downed.py does the same when it is on)
        view.sent = False
        return dict(state, branch_value=bits | 1 << FIRST_PERSON_BIT, var_values={**(state.get("var_values") or {}), CAMERA_3P: False})
    return state


def feed_view(server) -> None:
    """After the body's scripts went out: which view the game will report from now on (body_report.feed_view)."""
    from . import emotes
    view, health = view_of(server), server.health
    third = view is not None and view.showing() or emotes.outside(server)        # a dance is seen from outside too
    if health.downed and health.downed.first_person:
        server.body_tracker.feed_view(not health.down and not third)
    elif view is not None and view.starts_first:
        server.body_tracker.feed_view(not third)


def feed(server, buttons, in_window: bool) -> None:
    """Each input: the key, and a view that has to change because the player got on a horse."""
    view = view_of(server)
    if view is None:
        return
    pressed = KEY in buttons
    if by_key() and pressed and not view.held and not in_window:
        log.info("[VIEW] key: %s", view.turn())
    view.held = pressed
    if not server.health.down:
        view.again()


def command(server, rest: str) -> str:
    from .commands import Refused
    view = view_of(server)
    if view is None:
        raise Refused("the view over the shoulder is off (ALTA_VIEW=1)")
    word = rest.strip().lower()
    ways = {"": None, "third": True, "3": True, "first": False, "1": False}
    if word not in ways:
        raise Refused("Say /view, /view third or /view first.")
    return view.turn(ways[word])


def joined(server) -> None:
    server.third_person = View(server) if enabled() else None
