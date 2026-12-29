"""The chat box: script 1335 (DR_Component_UserMessages) on the player's body (22 December 2026). NOT TESTED in the game.

The HUD script (279) makes an empty layer for the chat (state 71, WBP_ChatLayer). The box in it (WBP_UserMessageContainer,
with the lines and the field to type in) is made by script 1335, which this server did not send before. READ from the
script's own rules, its state list (dsscript/all_scripts.json) and data/script_state.json, Simulated mode: 26 branch bits,
variables type 37 with 5 members:
  0 UserMessageParentWidget  the widget the box goes in     3 NewDesireChat
  1 EmoteRequest                                            4 PTTReady
  2 DesireChat               the player wants to type
Branch bits: 0, 1 and 2 are the conditions "chat is on in the settings", "the player is online" and PTTReady; bit 6 is
"the death curtain is falling"; bit 22 is DesireChat, under which the other keys are kept from the game.
INFERRED: which of bits 0 and 1 is which (both are sent, so it does not matter), and that bit 6 off means the HUD's layer.
The chat key (IA_Chat, button bit 30) turns DesireChat over. The box itself reports OnDesireChanged with the new wish when
the player is done typing; what was typed comes as the call ServerSendChatMessage (140) and is shown when the server sends
it back as ClientReceiveChatMessage (102). What is typed is never written to the log.
What the server says by itself ("+2 stone", "You work on a tree") is shown only while server messages are on: /debuginfo turns them
on and off, ALTA_CHAT_MESSAGES says how it starts, and ds.play starts with them off (the owner's wish, 24 December). The answer to a
typed command always comes. The few lines one cannot play without (HINTS) are a short banner while the messages are off.
Switches: ALTA_CHAT=0 sends no chat box; ALTA_CHAT_HELLO is the first line in it ("" for none)."""
from __future__ import annotations

import logging
import os
import re
import time

from .. import switches

log = logging.getLogger("ds.chat")

HUD, CHAT = 279, 1335
CHAT_KEY, ESCAPE = 30, 31                                # button bits, ds/world/input_actions.json
MEMBERS, PARENT_WIDGET, DESIRE_CHAT, PTT_READY = 5, 0, 2, 4
HUD_CHAT_LAYER, BOX = 71, 10                             # the state of 279 that makes the layer, the state of 1335 with the box
SHOWN_BITS, TYPING_BIT, CURTAIN_BIT = 0b111, 1 << 22, 1 << 6
DESIRE_CHANGED = "OnDesireChanged"                       # event of the box, ITF_UI_IUserMessageContainer
HELLO_AFTER = 5.0                                        # seconds after the box was sent
LONGEST = 300                                            # letters of a line that is sent back; one call has a largest size


def enabled() -> bool:
    return switches.on("ALTA_CHAT", True, other=True, empty=True)


# --- the server's own messages ---
_messages: bool | None = None                            # what /debuginfo chose, for every join of this run; None: as it started

HINTS = [(re.compile(pattern), short) for pattern, short in (     # the first that fits; OURS: the short words, 60 letters at most
    (r"^Dead .*: hold F|keep F held", "Hold F for 5 seconds to skin it"),
    (r"need a skinning knife", "You need a skinning knife"),
    (r"^You cannot skin it while swimming", "You cannot skin it while swimming"),
    (r"^A bite!", "A bite! Click the right mouse button"),
    (r"^It got away|^The fish escaped|^Your fishing line snapped|Nothing was on it", "It got away"),
    (r"^Your cast didn't land in water.* hold the right", "No water there! Face it, hold right click, then left click"),
    (r"^Your cast was too close.* hold the right", "Too close! Hold right click longer, then left click"),
    (r"^Not wound up yet|^Face the water, then hold", "Hold right click to wind up, then left click to cast"),
    (r"keep the left mouse button down", "Hold left click to reel it in"),
    (r"^Face the water|^Your cast (was too close|didn't land in water)", "Go near the water, face it, left click to cast"),
    (r"^Something (pulls back|hangs)|^Reel again", "Left click reels it in, click again to stop"),
    (r"! Reel it in\.$", "The fish is tired: reel it in"),
    (r"^The fish fights!", "The fish fights: let go before the line snaps"),
    (r"^The line is tight", "The line is tight: stop reeling for a moment"),
    (r"^Your .* is broken\.", "What you were using is broken"),
    (r"more of its guards first", "Locked: defeat its guards first"),
    (r"stays in it,|stays there|is lost: |did not go into your backpack|^Still on the ", "Your backpack could not take all of it"),
    (r"^You are injured for", "Injured: the next fall kills you at once"),
    (r"^You are starving", "You are starving: eat something"),
    (r"^You are hungry", "You are hungry: eat something"),
    (r"^Nothing is left of", "Nothing is left here"),
    (r"(?i)^that costs .* and you have", "You cannot pay for that"),
    (r" is sold out", "That is sold out"),
    (r"you still need ", "You do not have the materials for that"),
    (r"^You have a job already", "You have a job: right click again to swap it"),
    (r"^Job taken: ", "Job taken"),
    (r"^The bandits here are dead", "All the bandits here are dead"),
    (r"^Job done: ", "Job done: the pay comes by mail"),
    (r"you finished a job today", "One job a day: come back after sunrise"),
    (r"^[^.]* is full$", "It is full"),
    (r"^You are entering lawless land", "You are entering lawless land"),       # ALTA_LAWLESS, these two
    (r"^You have left lawless land", "You have left lawless land"),
    (r"^What you lost lies where you died","What you lost lies where you died: go and get it"),      # ALTA_LOST_GEAR
    (r"(?i)^get off your horse first$", "Get off your horse first"),            # stagecoach.py
    (r"(?i)^not while you are in a fight$", "Not while you are in a fight"),
    (r"^The coach did not get there", "The coach did not leave: you have your money back"),
)]


def messages_on() -> bool:
    if _messages is not None:
        return _messages
    return switches.on("ALTA_CHAT_MESSAGES", True, other=True, empty=True)


def show_messages(on: bool) -> None:
    global _messages
    _messages = bool(on)


def hint_for(text: str) -> str | None:
    return next((short for pattern, short in HINTS if pattern.search(text)), None)


class Lines(list):
    """What waits to be written in the chat box, oldest first. append and extend are for the server's own messages, which are
    left out while they are off; answer() is for what the player asked for and always comes."""

    def append(self, text: str) -> None:
        from . import red_message                        # ALTA_RED_MESSAGES: a refusal stands under the compass, with the messages on or off
        red = red_message.heard(str(text))
        if messages_on():
            super().append(text)
            return
        if red:
            return
        short = hint_for(str(text))
        if short:
            from . import banner_rules, hud_status       # ALTA_BANNER_RULES=bandits: under the compass, not over a chest's button
            if not banner_rules.told(short):
                hud_status.hint(short)

    def extend(self, texts) -> None:
        for text in texts:
            self.append(text)

    def answer(self, texts) -> None:
        super().extend(texts)


def read_message(params: bytes, bits: int) -> tuple[str, str]:
    """(channel, text) of the call ServerSendChatMessage; ValueError or EOFError when it is something else."""
    from ..unreal.actor import _read_fstring
    from ..unreal.bitio import BitReader
    r = BitReader(params, bits)
    channel, text = (_read_fstring(r) if r.read_bit() else "" for _ in range(2))
    if r.bits_left:
        raise ValueError(f"{r.bits_left} bits left over")
    return channel, text


def read_command(params: bytes, bits: int) -> str:
    """The text of the call ServerScriptSlashCommandExec: a line typed with a slash in front, which is not in it."""
    from ..unreal.actor import _read_fstring
    from ..unreal.bitio import BitReader
    r = BitReader(params, bits)
    text = _read_fstring(r) if r.read_bit() else ""
    if r.bits_left:
        raise ValueError(f"{r.bits_left} bits left over")
    return text.strip()


class Chat:
    def __init__(self, changed=None, clock=None) -> None:
        self.changed = changed or (lambda: None)         # told when the game has to be sent the script again
        self.clock = clock or time.monotonic
        self.typing = False
        self._held: frozenset = frozenset()
        self._box: tuple | None = None                   # (entity, instance, state) of the box, once sent
        self._since: float | None = None                 # when the box was first sent
        self._hello = switches.text("ALTA_CHAT_HELLO", "Chat is connected to your local server")
        self.lines = Lines()                             # what the server wants to say (loot.py), oldest first

    def _type(self, typing: bool) -> None:
        if typing != self.typing:
            self.typing = typing
            log.info("[CHAT] %s", "the player opened the chat to type" if typing else "the player is done typing")
            self.changed()

    def feed_input(self, buttons) -> None:
        held = frozenset(buttons)
        pressed, self._held = held - self._held, held
        if self._box is None:                            # no box in the game: the key does nothing
            return
        if CHAT_KEY in pressed:
            self._type(not self.typing)
        elif ESCAPE in pressed:
            self._type(False)

    def feed_click(self, entity: int, instance: int, state: int, event: str, texts=()) -> bool:
        """An event of the box. -> True when it changed something."""
        if event != DESIRE_CHANGED or (entity, instance, state) != self._box:
            return False
        before = self.typing
        # The game sends the word with its quote marks: "false" (SEEN, runs 143225 and 145804).
        self._type(bool(texts) and str(texts[0]).strip().strip('"').lower() in ("1", "true", "yes"))
        return self.typing != before

    def let_go(self, entity: int, instance: int, state: int, event: str, texts=()) -> bool:
        """The box says "not typing" though nobody types: the keyboard was in the box, and it ate Escape or Tab (panels.feed_click)."""
        return (event == DESIRE_CHANGED and (entity, instance, state) == self._box and not self.typing and bool(texts)
                and str(texts[0]).strip().strip('"').lower() == "false")

    def message_sent(self) -> None:
        self._type(False)

    def hello(self) -> str:
        """The first line of the chat, once, a few seconds after the box was sent; "" at all other times."""
        if not messages_on():
            self._hello = ""                             # it is a message of the server's too
        if not self._hello or self._since is None or self.clock() - self._since < HELLO_AFTER:
            ready = self._since is not None and self.clock() - self._since >= HELLO_AFTER
            return self.lines.pop(0) if ready and self.lines else ""
        text, self._hello = self._hello, ""
        return text

    def body_scripts(self, extra: str) -> str:
        """The body's extra scripts plus the chat's. Last, so that the numbers of the others stay."""
        have = {item.strip().partition(":")[0] for item in extra.split(",")}
        return extra if str(CHAT) in have or str(HUD) not in have else f"{extra},{CHAT}:{SHOWN_BITS:x}"

    def live_state(self, netid: int, state: dict, entity: int, instances: dict) -> dict | None:
        """The chat script's state as it is now; None for all other scripts."""
        from .producer import NodeHandle
        if (netid, state.get("var_members")) != (CHAT, MEMBERS) or HUD not in instances:
            return None
        self._box = (entity, instances[CHAT], BOX)
        if self._since is None:
            self._since = self.clock()
        values = {PARENT_WIDGET: NodeHandle(entity, instances[HUD], HUD_CHAT_LAYER), PTT_READY: True}
        if self.typing:
            values[DESIRE_CHAT] = True
        branch = state.get("branch_value", 0) & ~(TYPING_BIT | CURTAIN_BIT) | SHOWN_BITS
        return dict(state, branch_value=branch | (TYPING_BIT if self.typing else 0), var_values=values)
