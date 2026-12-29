"""How long a short hint stays on the screen (26 December 2026, the owner's note 23: "hold f for 5 seconds to skin it message seems to last way
too long"). Rules only: no form that was not SEEN.

  ALTA_HINT_RULES=carcass,ends,short,dark     (or 1: all of them). Off without it: every byte is as before.
      carcass   no banner at a dead animal that has the game's own button "[F] Skin" (ALTA_PROMPTS): not when the player comes near and not when
                the skinning begins. Without a knife the red line says so when F is pressed, not before
      ends      where that banner does come (no button), it goes when the skinning begins, or when no dead animal is in reach any more
      short     every hint of the server (not a challenge, a tier or a reward) stays as long as one needs to read it: 0.08 s a letter, 2.5 s at
                least, never longer than before (6 s)
      dark      no banner while the join's black screen (ALTA_JOIN_FADE) hides it: it waits until the picture is there, and what is said
                meanwhile comes one after the other. MEASURED in run 20261226-203120: "Injured: the next fall kills you at once" was on from
                20:32:18.8 to :22.5, "8 hours went by while you were away" from :27.3 to :30.1, and the picture opened at :30.0. The owner
                died at once 81 s later and had never been shown the first

THE CAUSE. MEASURED in run 20261226-135852: the banner came three times in 44 s (15:17:15.898, :23.478, :59.326), each for 6.0 s
(hud_status.STAY, OURS), the first while the player chopped a tree, the last WHILE he skinned: chat.HINTS gives "Skinning the ...: keep F held" the
same words. In the hunt of 15:24:55 it stood 6 s over a skinning of 5 s.
READ, how the game tells it: DR_AIDeath [9] gives the body InteractPrompt and Duration 5; DR_PlayerBody_Interact Proxy0 [15] draws them as
W_InteractText only while the thing is in front and near. No script plays the big message (DR_HudMessage) for it, nor names the seconds.
OURS: the numbers of `short`."""
from __future__ import annotations

from .. import switches

SWITCH, WORDS = "ALTA_HINT_RULES", ("carcass", "ends", "short", "dark")
A_LETTER, LEAST = 0.08, 2.5                              # OURS: seconds
SKIN = "Hold F for 5 seconds to skin it"                 # chat.HINTS' short words
KNIFE = "You need a skinning knife"


def rule(word: str) -> bool:
    text = switches.text(SWITCH).strip().lower()
    return text in ("1", "on", "yes", "true") or word in {w.strip() for w in text.split(",")}


def has_button(world, number: int) -> bool:
    """HOOK skinning._hint, gathering._feed: the game's own button tells this one, so the server says nothing. The chat lines, where they are
    on, stay."""
    if not rule("carcass"):
        return False
    from . import chat, prompts
    button = prompts.shown(world, number) if prompts.on() and not chat.messages_on() else None
    return button is not None and button.kind == "carcass"


def follow(gather) -> None:
    """HOOK skinning.follow, after every input: is the banner about the dead animal of no use any more?"""
    from . import hud_status
    part = hud_status._now
    if part is None or part.active is None and not part.queue or not rule("ends"):
        return
    ours = {n for n in (hud_status._numbers.get(SKIN), hud_status._numbers.get(KNIFE)) if n is not None and n in part.hints}
    if not ours & {part.active, *part.queue} or gather._skin is None and gather.body() is not None:
        return
    part.queue[:] = [n for n in part.queue if n not in ours]
    if part.active in ours:
        part.over()


def stay(part, usual: float, number: int | None = None) -> float:
    """HOOK hud_status.HudStatus: how long the banner that is on (or the one with this number) stays, and what the game is told of it."""
    number = part.active if number is None else number
    if number not in part.hints or not rule("short"):
        return usual
    from . import hud_status
    text = next((t for t, n in hud_status._numbers.items() if n == number), "")
    return min(usual, max(LEAST, round(A_LETTER * len(text), 1)))


def dark(part) -> bool:
    """HOOK hud_status.HudStatus: is the join's black screen still before the player's eyes? It opens by itself (join_fade.LONGEST at most)."""
    fade = getattr(part.server, "join_fade", None)
    return fade is not None and not fade.open and rule("dark")
