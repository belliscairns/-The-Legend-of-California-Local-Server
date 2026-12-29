"""The post as the game has it: a letter takes its time, says who wrote it, and is heard when it comes.

Off unless ALTA_POST is set (needs ALTA_MAIL). Rules and words only: what is drawn is the mail window's, as before.

  ALTA_POST=1             all of the parts below, or some of them by name: ALTA_POST=wait,text
    wait    a letter is on its way for ten minutes, a letter of the journal's or the company's for five, as the game's data
            says; the time that is left is saved. "/mail" says how many are on the way
    text    the letter for a company challenge has the game's own sender, subject and words, not "The Company" and the
            challenge's inner name
    tent    the first tent brings a letter from The Watcher, once, with a hide and two sinews
  ALTA_POST_SOUND=1       the game's own sound when a letter arrives (needs ALTA_SOUNDS). The sound helper's form (SEEN) with
                          one more announced number, 23400: a step of its own

READ (emulator_out/swarm4/game-side/reader/out):
  * DR_Mail SendTimer 600; DR_MailManager.CreateMail: DeliveryTimeOverride ?? 600; all_STUI.txt: 300 at the letters of the
    company's challenges and of the first tent, none at the personal ones (so 600)
  * STUI_MailCreationInfo_CabinGreeting: DCR_Item_AnimalHide 1, DCR_Item_Sinew 2, 300 seconds
  * DR_Player_Mail state 6 plays AAE_UI_Alert_Mail_Recieve for a letter that is new
The words of the letters are the game's and stay in data/ (challenges.json; letters.json from tools/make_letters.py).
OURS: the line on the HUD when a letter comes; the time runs only while the player is in the world; the letter of the first tent
also comes for a tent that stood before the switch was on."""
from __future__ import annotations

import json
import logging

from . import regular
from .. import switches

log = logging.getLogger("ds.post")

SWITCH, SOUND_SWITCH = "ALTA_POST", "ALTA_POST_SOUND"
PARTS = ("wait", "text", "tent")
SECONDS, SOON = 600.0, 300.0                             # READ
SOUND, SOUND_NUMBER = "AAE_UI_Alert_Mail_Recieve", 23400
TENT = "building_tent"
GREETING = [["animal_hide", 1], ["sinew", 2]]            # READ
WATCHER = {"sender": "The Watcher", "subject": "You're not alone",
           "body": "I saw your camp. There is more on this island than you think: watch it, and watch your back."}      # OURS, without the file


def parts() -> frozenset:
    word = switches.text(SWITCH).strip().lower()
    if not word or not switches.is_on(word, other=True):
        return frozenset()
    if switches.is_on(word):
        return frozenset(PARTS)
    chosen = {w.strip() for w in word.replace("+", ",").split(",") if w.strip()}
    for wrong in sorted(chosen - set(PARTS)):
        log.warning("[POST] %s has no part %r; there are %s", SWITCH, wrong, ", ".join(PARTS))
    return frozenset(chosen & set(PARTS))


def _greeting() -> dict:
    from .challenges import DATA
    try:
        row = json.loads((DATA / "letters.json").read_text(encoding="utf-8"))["CabinGreeting"]
        return {part: str(row[part]) for part in WATCHER}
    except (OSError, ValueError, KeyError, TypeError):
        return dict(WATCHER)


class Post:
    """Hangs on mail.Mail (`mail.post`)."""

    def __init__(self, server, mail, on: frozenset, sound: bool) -> None:
        self.server, self.world, self.mail, self.on, self.sound = server, server.world, mail, on, sound
        self.greeted = False
        self._last: float | None = None
        self._words: dict | None = None

    def waits(self) -> bool:
        return "wait" in self.on

    # -- a letter is written --
    def _known(self) -> dict:
        """(sender, subject) and the challenge's inner name -> that letter of the game: sender, subject, body, seconds."""
        if self._words is None:
            self._words = {}
            from . import challenges
            tracker = getattr(self.server, "challenges", None)
            for name, row in (tracker.data.get("mails", {}) if tracker is not None else {}).items():
                one = {k: challenges._plain(row.get(k)) for k in ("sender", "subject", "body")}
                one["seconds"] = row.get("delivery_seconds")
                self._words[one["sender"], one["subject"]] = self._words[name] = one
            for key, c in (tracker.challenges.items() if tracker is not None else ()):
                mail = (c.reward or {}).get("mail")
                if mail in self._words:
                    self._words[key] = self._words[mail]
        return self._words

    def words(self, sender: str, subject: str, text: str) -> tuple:
        """HOOK mail.send: (sender, subject, text, seconds it takes)."""
        one = self._known().get(subject) or self._known().get((sender, subject))
        if one is not None and "text" in self.on:
            sender, subject, text = one["sender"] or sender, one["subject"] or subject, one["body"] or text
        if not self.waits():
            return sender, subject, text, 0.0
        return sender, subject, text, float((one or {}).get("seconds") or SECONDS)

    # -- time --
    def step(self, clock: float, x: float, y: float) -> None:
        last, self._last = self._last, clock
        dt = max(0.0, min(5.0, clock - last)) if last is not None else 0.0      # a new join has a new clock
        self._tent()
        if not self.mail.pending:
            return
        for row in self.mail.pending:
            row[1] -= dt
        here = [row[0] for row in self.mail.pending if row[1] <= 0]
        if here:
            self.mail.pending = [row for row in self.mail.pending if row[1] > 0]
            for letter in here:
                self.mail.arrive(letter)

    def _tent(self) -> None:
        if self.greeted or "tent" not in self.on:
            return
        placing = getattr(getattr(self.server, "trade", None), "placing", None)
        if TENT not in (getattr(placing, "up", None) or {}).values():
            return
        self.greeted = True
        row = _greeting()
        self._known()[row["sender"], row["subject"]] = {**row, "seconds": SOON}
        self.mail.send(row["sender"], row["subject"], {"items": [list(pair) for pair in GREETING]}, text=row["body"])

    def arrived(self, what: str, facts: dict) -> None:
        """The listener of "mail": it is told on the HUD and heard."""
        if facts.get("state") != "arrived":
            return
        letter = next((one for one in self.mail.letters if one.id == facts.get("id")), None)
        if letter is None:
            return
        if self.on:
            from . import red_message
            red_message.say(f"New mail: {letter.subject}")
        if self.sound:
            from . import sound
            sound.MORE.setdefault(SOUND, SOUND_NUMBER)   # the game's dictionary has no number for it
            sound.play(self.world, SOUND)                # on the player; several at once are one (sound.SAME)

    # -- saving --
    def dump(self) -> dict:
        return {"greeted": self.greeted}

    def load(self, saved) -> None:
        self.greeted = bool((saved or {}).get("greeted"))


def join(server) -> Post | None:
    """Called by progression.from_env right after the mail is made, before the save is read. None without the switches."""
    mail, on, sound = getattr(server, "mail", None), parts(), switches.on(SOUND_SWITCH)
    regular.stop(server.world, "post")
    if mail is None or not (on or sound):
        return None
    made = mail.post = Post(server, mail, on, sound)
    if on:
        regular.every(server.world, "post", 0.5, made.step)
    from . import events
    events.listen(made.arrived, "mail")
    log.info("[POST] on: %s%s", ", ".join(p for p in PARTS if p in on) or "no part", "; the sound" if sound else "")
    return made
