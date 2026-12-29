"""The name of a mount, by the game's rule and in the game's own field (25 December 2026). OFF BY DEFAULT.

  ALTA_HORSE_NAMING=rule    a mount can be named from bond level 2 on, once, with 26 letters at most. Nothing new is sent.
  ALTA_HORSE_NAMING=field   today the same as "rule": the game's dialog with its field for typing has no caller that could be sent
                            (ask_window.py says why), so nothing of it goes out. Also: 1.
Off: /horse name gives any name at any level, and the page offers its list of eight, as before.

READ DR_Horse.txt: line 556 "Level = 2 ... UnlocksRename"; MaxHorseNameChars = 26; part RootScript_Proxy11 state 11: DisableRename while
it is somebody else's, OR ITS NAME IS NOT THE FIRST ONE ANY MORE, or the bond is too low: a mount is named once. States 5 and 6: the click
on Rename opens the shared dialog with the texts DR_Horse.NameDialog.*; state 10: a name that is too long is told and asked for again.
OURS: the button. In the game it is in the horse's own details (WBP_HorseDetails, a part on the horse), which are not sent: see
stable_panel.py. The second question ("Are you sure you want to name it ...") is not asked: its text is put together by the game (TextFormat),
a form that was never sent. The game's filter of bad words is the game's own and is not asked either: the name stays on this server."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.horse_name")

SWITCH = "ALTA_HORSE_NAMING"
LEVEL, LETTERS = 2, 26                                   # READ


def level() -> str:
    text = switches.text(SWITCH).strip().lower()
    return "field" if text in ("1", "on", "yes", "true") else text if text in ("rule", "field") else ""


def named(animal) -> bool:
    """It has a name of its own (horses.Stable.buy calls it "Mule" or "Horse")."""
    return animal.name != animal.kind.capitalize()


def why_not(animal) -> str:
    from .horses import level_of
    if named(animal):
        return f"{animal.name} has its name already"
    if level_of(animal.bond) < LEVEL:
        return f"It can be named from bond level {LEVEL} on"
    return ""


def give(animal, text: str) -> str:
    """HOOK: horses.Stable.answer and ranch.Name. ValueError: why not."""
    text = " ".join("".join(c for c in text if c.isprintable()).split())
    why = why_not(animal) or ("write a name" if not text else f"a name has {LETTERS} letters at most" if len(text) > LETTERS else "")
    if why:
        raise ValueError(why)
    animal.name = text
    log.info("[HORSE] the %s has a name now (%d letters)", animal.kind, len(text))
    return f"It is called {text} now."


def said(animal, text: str) -> str:
    """The same as a sentence for the chat."""
    try:
        return give(animal, text)
    except ValueError as ex:
        why = str(ex)
        return why[:1].upper() + why[1:] + "."


def rows(page, stable) -> list | None:
    """HOOK: ranch.Stables.lines. None: off, the page has its own row."""
    from .shop_pages import Line
    if not level():
        return None
    why = why_not(stable.animal)
    if why:
        return [] if named(stable.animal) else [Line(f"- Name it: from bond level {LEVEL} on")]
    if level() == "field":
        from . import ask_window, ranch
        number = stable.animal.id
        if ask_window.usable(ranch._now, ask_window.NAME_HORSE):
            return [Line("Name it", act=lambda: _ask(page, stable, number))]
    from .ranch import Name
    return [page.to("Name it >", lambda: Name(page))]


def _ask(page, stable, number: int) -> str:
    from . import ask_window, ranch

    def done(text: str) -> None:
        animal = stable.animal
        if animal is None or animal.id != number or ranch._stable() is not stable:
            return
        try:
            tell = give(animal, text)
        except ValueError as ex:
            tell = str(ex)
        from . import red_message
        red_message.say(tell)
        page.window.fill()
    if not ask_window.ask(ranch._now, ask_window.NAME_HORSE, done):
        raise ValueError("the field cannot be shown: /horse name and the name")
    return "Write its name."
