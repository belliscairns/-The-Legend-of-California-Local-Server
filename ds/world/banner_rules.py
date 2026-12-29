"""Which line of the HUD wins, and lines that are no refusals (25 December 2026).

  ALTA_BANNER_RULES=bandits,keys,log,twice   (or 1: all of them). Rules only, no form that was not SEEN:
    bandits   "All the bandits here are dead" comes as the line under the compass (red_message.say) and not as the banner, which lay over a chest's
              "[F] Open" (run 075809). Without ALTA_RED_LINE it is the banner as before
    keys      the build menu's line of keys goes at once when nothing is shown any more; it stayed about 2 s (run 071931). Not as a small line
              (ALTA_SMALL_LINES): that one mostly stays for its time, or until the next line comes (red_message.py, WHAT IS DRAWN MOSTLY STAYS)
    log       "Log dropped" gives way to the next hint: it took the line of the bandage away for its whole use (run 070620)
    twice     "You have no bandage." and "You have no bandage" in one moment (the slot and the chat's table both tell it) are one line: two lines
              have room, so the pair pushed out whatever else was told
  ALTA_CALM_LINES=1     NEVER SEEN. A line that is good news has the type STUI_ESystemMsgType_PositiveNotification (3024) and not Error_PlayerInput
              (1468), so it is not red. Needs ALTA_RED_LINE. READ all_STUI.txt: both have EmphasizeDuplicates, so both go in the same place under the
              compass; the style is the type's own. The member (Type), its kind and the script are those of the red line (SEEN); the number is new
  kind_of() is for ALTA_SMALL_LINES (red_message.py): the type of a text that was the big message. READ, who plays which with PlaySystemMessage:
              refusals and warnings Error_PlayerInput (DR_PlayerContainers, DR_Hunger, the fishing rod's TheFishEscaped and CastMissedWater);
              a recipe learned CustomizationUnlock (DR_Component_CraftingRecipeItem); a job taken, done, given up Notify_PartyInformation;
              a world event WorldEvents; a personal challenge done JournalGoalChallengeComplete (DR_PlayerBody). Whatever has no message in the
              game (keys, the logs, a bandage, a reward) is OURS: PositiveNotification
              "Learned: ..." WHILE A WINDOW IS OPEN is PositiveNotification too (OURS, note 78 of 28 December 2026; a scroll is read with the backpack
              open). READ in the HUD's own layout (W_HUD, emulator_out/swarm5/hudbars/widget.py): the critical place begins 145 from the top of
              1080, the other one at 200, in the same stack as the box of the big message. SEEN: the big message lies behind open windows; the
              windows begin at 124 of 720, that is 186 of 1080, and the three of Tab cover the middle (emulator_out/swarm5/joined-runs/
              044529-tab.png). So a CustomizationUnlock line would be behind the Craft window for its whole time. A PositiveNotification line
              stands at 104 of 720, above every window (SEEN without a window, run 20261228-050205, rod.png). NOT SEEN: both together
Off without them: every byte is as before."""
from __future__ import annotations

import re

from .. import switches

SWITCH, WORDS, CALM_SWITCH = "ALTA_BANNER_RULES", ("bandits", "keys", "log", "twice"), "ALTA_CALM_LINES"
POSITIVE = 3024                                          # STUI_ESystemMsgType_PositiveNotification
UNLOCK, PARTY, WORLD, CHALLENGE = 5625, 2847, 2660, 2495 # ..._CustomizationUnlock, _Notify_PartyInformation, _WorldEvents, _JournalGoalChallengeComplete
# READ all_STUI.txt: of the types this server gives a line, these have EmphasizeDuplicates, so their lines share one place (the critical
# one, red_message.py); the lines of the other types stand in the other place. 1468 is red_message.ERROR
EMPHASIZED = (1468, POSITIVE, PARTY)
KINDS = ((re.compile(r"^(Learned|New recipe learned)"), UNLOCK),
         (re.compile(r"^(Job (taken|done|given up)|New job accepted!)"), PARTY),
         (re.compile(r"Challenge Completed$"), CHALLENGE))
# Hints that are a refusal or a warning, beside the words of red_texts.ROWS (OURS: which)
BAD = re.compile(r"^(It got away|Go near the water|You need |You cannot |You own no |You have no |Injured: |One job a day|It cannot stand there|There is no "
                 r"|The coach did not leave|You are entering lawless land|(Log holder|Sled) (is )?(full|empty)|Sled caught)")
GIVES_WAY = "log dropped"                                # timber.py
CALM = re.compile(r"(?i)^(You have everything for: |All the bandits here are dead|Job taken|New job accepted!|Job done: "
                  # what was done as they wanted it, not refused: the chest, the tent's friendly lines, the post, ping.py, second_key.py, ...
                  r"|Stronghold Chest unlocked$|Tent made and folded|Tent folded|You carry a folded tent: |Tent is up: "
                  r"|New mail: |Waypoint (set|taken away)$|[PYZ] (picks up|folds it|sits|opens its page)|Z: sit by the fire$|You sit by the fire$"
                  r"|You rest by the fire|You wear this bag now|Always sprint: |There is more in it: |Company tier \d|Logging out in |You stay$|\d+ hours? went by |In the box: |The shipping bin was |[+]\d+ comfort$"
                  r"|Kill from \d+ m)")                  # challenges.py: how far a kill was, the owner's note 41. It refuses nothing


def rule(word: str) -> bool:
    text = switches.text(SWITCH).strip().lower()
    return text in ("1", "on", "yes", "true") or word in {w.strip() for w in text.split(",")}


def told(text: str) -> bool:
    """HOOK chat.Lines.append, before the banner: the line stands under the compass now."""
    if not text.startswith("All the bandits") or not rule("bandits"):
        return False
    from . import red_message
    return bool(red_message._now is not None and red_message._now.level and red_message.say(text))


def said_already(text: str, told: dict, clock: float, again: float) -> bool:
    """HOOK red_message.Red.say: the same words but for the dot at the end, within `again` seconds."""
    if not rule("twice"):
        return False
    bare = text.rstrip(".").lower()
    return any(clock - at < again - 1e-6 and other.rstrip(".").lower() == bare for other, at in told.items())


def gone(text: str) -> None:
    """HOOK build_menu.stop: this hint is of no use any more."""
    from . import hud_status
    part = hud_status._now
    if part is None or not rule("keys"):
        return
    number = hud_status._numbers.get(hud_status.plain(text))
    if number is None:
        return
    part.queue[:] = [n for n in part.queue if n != number]
    if part.active == number:
        part.over()


def make_way(part) -> None:
    """HOOK hud_status hint(), first: "Log dropped" does not hold up what comes now."""
    from . import hud_status
    number = next((n for t, n in hud_status._numbers.items() if t.lower() == GIVES_WAY), None)
    if number is None or not rule("log"):
        return
    part.queue[:] = [n for n in part.queue if n != number]
    if part.active == number:
        part.over()


def critical(kind: int) -> bool:
    """HOOK red_message.Red._gives_way: a line of this type stands in the critical place; False: in the other one."""
    return kind in EMPHASIZED


def calm_type() -> int | None:
    """HOOK red_message.Red.say: the type of a line that its caller calls no refusal; None: by its text."""
    return POSITIVE if switches.on(CALM_SWITCH) else None


def kind_of(text: str, number: int | None = None) -> int:
    """HOOK hud_status._as_line, ALTA_SMALL_LINES: the type of a text that was the big message (READ, see the top)."""
    from . import red_message, red_texts, sim, world_events
    if text in {row[0] for row in red_texts.ROWS} or BAD.search(text):
        return red_message.ERROR
    kind = next((k for pattern, k in KINDS if pattern.search(text)), POSITIVE)
    if number is not None and world_events.WORDS_FIRST <= number <= world_events.WORDS_LAST:
        kind = WORLD
    if kind == UNLOCK and getattr(getattr(red_message._now, "panels", None), "open", None):
        kind = POSITIVE                                  # its own place lies behind the open windows (see the top)
    return kind if isinstance(sim.ADIC_RECORDS[kind], int) else POSITIVE


def type_of(text: str, usual: int) -> int:
    """HOOK red_message.Line.record: the type of this line."""
    return POSITIVE if CALM.search(text) and switches.on(CALM_SWITCH) else usual
