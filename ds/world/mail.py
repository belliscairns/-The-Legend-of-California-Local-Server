"""Letters that carry a reward by post. OFF unless ALTA_MAIL is set.

In the real game a job's reward is handed to you as mail: a sender (the job board, the
company) sends a letter with a subject, a line of text and item attachments; a new-mail
icon and a sound tell you it came; you open the mail panel and press Take All, which moves
the attachments into your backpack. This is the small server side of that: a letter with
money and items, kept until you take it, listed and claimed from the chat with "/mail".

READ from the game's own scripts (DR_Mail NetId 189, DR_MailManager NetId 1038,
DR_Player_Mail NetId 1403, DR_Component_Mailbox NetId 1923; all recorded in script_state):
- A letter (DR_Mail) holds MailInfo{Title, Body, Sender, SenderNameOverride, Recipient,
  SendTimer=600, IsDraft} and an item container of 10 slots (InitialSlotCount 10, grid).
  Money is not an attachment: postage is paid in Cash, PostageAmount = 1 + 3*stacks (state 1).
- A letter is "Pending" until its DeliveryTimer reaches SendTimer (default 600 s); then it is
  delivered and shows in the inbox (DR_MailManager state 1: Mail vs PendingMail; CreateMail
  uses DeliveryTimeOverride ?? 600).
- Take All (DR_Mail Proxy2 state 7) moves the attachments into the backpack through
  ITF_IItemReceiver; whatever does not fit stays and a "DR_Mail.InventoryFull" message shows.
  A letter that still HasUnclaimedAttachments cannot be deleted (DR_Player_Mail state 12).
  So nothing is ever lost.
- Mail lives on the player: DR_Player_Mail makes a DR_MailManager (CategoryName "Personal",
  Owners = the player); the panel opens from the HUD (Mail.Show) or a world mailbox
  (DR_Component_Mailbox). A new unread letter shows WBP_StatusIcon_NewMail and plays
  AAE_UI_Alert_Mail_Recieve (DR_Player_Mail states 3, 6).
- Title max 64 chars, Body max 2000 chars; at most 5 drafts (DR_Player_Mail state 4). No
  inbox size cap and no time-to-live were found in the scripts (UNKNOWN).

OURS (server simplifications; nothing here is sent to the game this round):
- A reward's money and recipes are not real mail attachments; we carry them in the letter
  next to the item attachments so a whole reward can travel by post.
- No delivery delay: a letter is in the inbox the moment it is sent. With ALTA_POST=wait (post.py) it takes the
  game's time.
- Items go in one stack at a time through the Giver, which is all-or-nothing per stack
  (ds/world/give.py): a stack that does not fit stays attached, exactly like Take All.
- Recipes: a mailed recipe goes to `teach` (learning.py, ALTA_LEARN); without it the recipe stays noted in `learned`,
  which is saved, and is taught as soon as somebody can.
- `taken` (28 December): what was handed out of a letter is kept beside what it still holds, and saved with it. The game
  keeps the same in the letter's CachedAttachments (READ DR_Mail Proxy1 [2]: every stack at the moment of sending) and draws
  what is no longer in the letter as "already taken" tiles; mail_window.py sends them so with ALTA_MAIL_CONTAINER.
- take_part: one stack out of a letter (a right click or a drag in the game's own grid, mail_window.py). Money and recipes
  have no tile there, so they come with the first thing that is taken out, whichever it is.

Switch: ALTA_MAIL=1 turns it on. Default off, and from_env returns None."""
from __future__ import annotations

import logging
import math
import os
import re

from .. import switches

log = logging.getLogger("ds.mail")

MAIL = re.compile(r"\s*/mail\b\s*(.*?)\s*$", re.I | re.S)
TAKE = re.compile(r"take(?:\s+(\d+))?$", re.I)
MONEY_NAMES = ("cash", "coins")                          # the two currencies a reward may name
FULL = re.compile(r"^(?!no such\b).*(\b(room|full)\b|no numbers are left)", re.I | re.S)      # what give.py says when a thing has no place; all else: it cannot be given


def _on(value: str) -> bool:
    return switches.is_on(value, other=True)


def _split(reward) -> tuple[dict, list, list]:
    """A reward dict -> (money, items, recipes), each a fresh copy, empty parts dropped."""
    reward = reward or {}
    money = {k: float(v) for k, v in (reward.get("money") or {}).items() if k in MONEY_NAMES and v}
    items = [[k, float(n)] for k, n in (reward.get("items") or []) if n]
    recipes = [k for k in (reward.get("recipes") or []) if k]
    return money, items, recipes


def _add_money(purse, money: dict) -> None:
    """Put the money into the purse, like shops.py: purse.amounts is keyed by currency NetId."""
    from .purse import CURRENCY
    for name, amount in money.items():
        key = CURRENCY.get(name)
        if key is None or not amount:
            continue
        purse.amounts[key] = round(purse.amounts.get(key, 0.0) + float(amount), 2)


def _tell(kind: str, **facts) -> None:
    """Tell the event list, if it is there; never let a counting fault stop the post."""
    try:
        from . import events
        events.tell(kind, **facts)
    except Exception:  # noqa: BLE001 - events may be mid-write by another module; the mail still moves
        log.exception("[MAIL] could not tell %s", kind)


class Letter:
    """One letter. Its attachments shrink as they are handed out; nothing is ever dropped."""

    def __init__(self, number: int, sender: str, subject: str, text: str,
                 money: dict, items: list, recipes: list, read: bool = False, taken=()) -> None:
        self.id = int(number)
        self.sender, self.subject, self.text = str(sender), str(subject), str(text)
        self.money = dict(money)
        self.items = [list(pair) for pair in items]
        self.recipes = list(recipes)
        self.read = bool(read)
        self.taken = [list(pair) for pair in taken]      # [item, how many] that were handed out of it, one row for each kind

    def has_attachments(self) -> bool:
        return bool(self.money or self.items or self.recipes)

    def reward(self) -> dict:
        """What is still attached, in the reward shape."""
        out: dict = {}
        if self.money:
            out["money"] = dict(self.money)
        if self.items:
            out["items"] = [list(pair) for pair in self.items]
        if self.recipes:
            out["recipes"] = list(self.recipes)
        return out

    def view(self) -> dict:
        return {"id": self.id, "sender": self.sender, "subject": self.subject,
                "reward": self.reward(), "text": self.text, "read": self.read}

    def dump(self) -> dict:
        return {"id": self.id, "sender": self.sender, "subject": self.subject, "text": self.text,
                "read": self.read, "money": dict(self.money),
                "items": [list(pair) for pair in self.items], "recipes": list(self.recipes),
                **({"taken": [list(pair) for pair in self.taken]} if self.taken else {})}

    @classmethod
    def load(cls, data: dict) -> "Letter":
        return cls(int(data["id"]), data.get("sender", ""), data.get("subject", ""),
                   data.get("text", ""), data.get("money") or {}, data.get("items") or [],
                   data.get("recipes") or [], bool(data.get("read", False)),
                   [pair for pair in data.get("taken") or () if isinstance(pair, (list, tuple)) and len(pair) == 2])


class Mail:
    """The player's inbox. `giver` (ds/world/give.py) puts items in the backpack, `purse`
    (ds/world/purse.py) holds the money, `chat` (ds/world/chat.py) gets the "it arrived" line.
    All three may be None for a test or a plain start; then that part stays attached."""

    def __init__(self, giver=None, purse=None, chat=None) -> None:
        self.giver, self.purse, self.chat = giver, purse, chat
        self.letters: list[Letter] = []                  # oldest first
        self.unknown: set[str] = set()                   # items the giver refused for another reason than a full backpack
        self._next = 1                                   # ids only ever grow
        self.teach = None                                # teach([recipe, ...]): learning.py, given by progression.py
        self.post = None                                 # post.py (ALTA_POST): the time a letter takes, its own words
        self.pending: list[list] = []                    # [letter, seconds it still takes]
        self.learned: list[str] = []                     # recipes that were taken while nobody could teach them (saved)

    # -- sending --
    def send(self, sender: str, subject: str, reward: dict, text: str = "") -> int:
        """A new letter arrives. Returns its id. With ALTA_POST=wait it is on its way for a while first."""
        wait = 0.0
        if self.post is not None:
            sender, subject, text, wait = self.post.words(sender, subject, text)
        money, items, recipes = _split(reward)
        letter = Letter(self._next, sender, subject, text, money, items, recipes)
        self._next += 1
        if wait > 0:
            self.pending.append([letter, float(wait)])
            _tell("mail", state="sent", id=letter.id)    # it is saved now
            log.info("[MAIL] letter %d from %s is on its way for %.0f s: %r", letter.id, letter.sender, wait, letter.subject)
            return letter.id
        return self.arrive(letter)

    def arrive(self, letter: Letter) -> int:
        """It lies in the inbox now."""
        self.letters.append(letter)
        self._announce(letter)
        _tell("mail", state="arrived", id=letter.id)
        log.info("[MAIL] letter %d from %s: %r (%d item stack(s))", letter.id, letter.sender,
                 letter.subject, len(letter.items))
        return letter.id

    def _announce(self, letter: Letter) -> None:
        line = f"New mail from {letter.sender}: {letter.subject}"
        if self.chat is not None:
            try:
                self.chat.lines.append(line)
            except Exception:  # noqa: BLE001 - a missing chat box must not stop the post
                log.exception("[MAIL] could not add the arrival line to the chat")

    # -- reading --
    def waiting(self) -> list[dict]:
        """Every letter in the inbox, oldest first (read ones included: see command() for the
        filtered view the player sees)."""
        return [letter.view() for letter in self.letters]

    # -- taking --
    def take(self, id: int | None = None) -> list[dict]:
        """Hand out the attachments. id None: every letter. Returns one handed-out reward dict
        per letter that gave something; a stack that does not fit stays attached."""
        if id is None:
            targets = list(self.letters)
        else:
            targets = [letter for letter in self.letters if letter.id == id]
        out = []
        for letter in targets:
            handed = self._deliver(letter)
            if handed:
                out.append(handed)
        self.settle()
        return out

    def take_part(self, id: int, key: str, count: float) -> dict:
        """So many of one kind out of one letter (a tile of the game's own grid, mail_window.py), and with it the letter's
        money and recipes, which have no tile. -> what was handed out, {} when nothing was: then nothing has changed."""
        letter = next((one for one in self.letters if one.id == id), None)
        if letter is None or not count > 0:
            return {}
        handed = self._deliver(letter, (str(key), float(count)))
        self.settle()
        return handed

    def _deliver(self, letter: Letter, only: tuple | None = None) -> dict:
        """`only` (item, how many): of the things only so many of this kind; None: all of them."""
        handed: dict = {}
        if letter.money and self.purse is not None:
            _add_money(self.purse, letter.money)
            handed["money"] = dict(letter.money)
            letter.money = {}
        kept, given, left = [], [], only[1] if only else 0.0
        for key, count in letter.items:
            if only is None:
                part = count
            elif key == only[0] and left > 0:
                part = min(float(count), left)
            else:
                kept.append([key, count])
                continue
            if self._give(key, part):
                given.append([key, part])
                left -= part
                if part < count:
                    kept.append([key, count - part])
            else:
                kept.append([key, count])
        letter.items = kept
        for key, part in given:                          # what the letter held and holds no more (see the top: taken)
            row = next((row for row in letter.taken if row[0] == key), None)
            if row is None:
                letter.taken.append([key, float(part)])
            else:
                row[1] = float(row[1]) + float(part)
        if given:
            handed["items"] = given
        if letter.recipes:                               # FOUND 25 Dec: they were handed to a caller that threw them away
            handed["recipes"] = list(letter.recipes)
            self.learned += [key for key in letter.recipes if key not in self.learned]
            letter.recipes = []
            self.settle()
        letter.read = True
        if handed:
            _tell("mail", state="taken", id=letter.id)
            log.info("[MAIL] letter %d taken: %s", letter.id, handed)
        return handed

    def settle(self) -> None:
        """Teach the recipes that were taken out of letters; what cannot be taught now stays noted."""
        if self.learned and self.teach is not None:
            try:
                self.teach(list(self.learned))
                self.learned = []
            except Exception:  # noqa: BLE001 - they stay in the save and are tried again at the next join
                log.exception("[MAIL] the recipes %s could not be taught", self.learned)

    def _give(self, key: str, count: float) -> bool:
        """Put one stack in the backpack. True when it went in; False (kept attached) when it
        did not fit or there is no backpack. Nothing is lost either way."""
        if self.giver is None:
            return False
        try:
            self.giver.give(key, count)
            self.unknown.discard(key)
            return True
        except Exception as ex:  # noqa: BLE001 - give() raises for a full backpack or an unknown item
            if FULL.search(str(ex)):
                self.unknown.discard(key)
                log.info("[MAIL] %g %s stays attached: %s", count, key, ex)
            else:
                self.unknown.add(key)
                log.warning("[MAIL] %g %s cannot be given and stays attached: %s", count, key, ex)
            return False

    # -- chat commands --
    def command(self, text: str) -> str | None:
        """"/mail" lists, "/mail take" takes all, "/mail take 3" takes one. None: not a mail line."""
        m = MAIL.match(text)
        if m is None:
            return None
        rest = m[1]
        if not rest:
            return self._list()
        take = TAKE.match(rest)
        if take is None:
            return "Say /mail to see your mail, or /mail take 3 to take one."
        if take[1] is None:
            return self._took(self.take(None))
        number = int(take[1])
        if not any(letter.id == number for letter in self.letters):
            return f"There is no letter {number}."
        return self._took(self.take(number))

    def _list(self) -> str:
        # The game's default inbox (DR_Player_Mail state 6): unread, or anything with unclaimed
        # attachments; read-and-empty letters are hidden.
        shown = [letter for letter in self.letters if not letter.read or letter.has_attachments()]
        coming = f"{len(self.pending)} on the way, the next in {max(1, math.ceil(min(row[1] for row in self.pending) / 60.0))} min." if self.pending else ""
        if not shown:
            return "No mail." + (" " + coming if coming else "")
        lines = [coming] if coming else []
        for letter in reversed(shown):                   # newest first
            mark = "" if letter.read else "* "
            attach = self._reward_text(letter.reward())
            tail = f" [{attach}]" if attach else ""
            lines.append(f"{mark}{letter.id}. {letter.subject} - {letter.sender}{tail}")
        return "Mail:\n" + "\n".join(lines) + "\n/mail take 3 takes one, /mail take takes all."

    def _took(self, handed: list[dict]) -> str:
        if not handed:
            return self._left(self.letters) or "Nothing to take."
        parts = [self._reward_text(reward) for reward in handed]
        got = "; ".join(part for part in parts if part)
        message = f"Took {got}." if got else "Took your mail."
        return " ".join(part for part in (message, self._left(self.letters)) if part)

    def _left(self, letters: list) -> str:
        """Why something is still attached to these letters, for the player; "" when nothing is."""
        keys = {key for letter in letters for key, _count in letter.items}
        never = sorted(keys & self.unknown)
        said = []
        if keys - self.unknown or any(letter.money or letter.recipes for letter in letters):
            said.append("Some attachments did not fit and stay in your mail.")
        if never:
            said.append(f"This server cannot give {', '.join(never)}: it stays in your mail.")
        return " ".join(said)

    @staticmethod
    def _reward_text(reward: dict) -> str:
        from .trade import name_of
        parts = []
        for name, amount in (reward.get("money") or {}).items():
            parts.append(f"{amount:g} {name}")
        for key, count in reward.get("items") or []:
            parts.append(f"{count:g}x {name_of(str(key))}")
        for key in reward.get("recipes") or []:
            parts.append(f"recipe {name_of(str(key))}")
        return ", ".join(parts)

    # -- saving --
    def dump(self) -> dict:
        return {"next": self._next, "letters": [letter.dump() for letter in self.letters],
                **({"pending": [[letter.dump(), round(left, 1)] for letter, left in self.pending]} if self.pending else {}),
                **({"learned": list(self.learned)} if self.learned else {})}

    def load(self, data: dict) -> None:
        data = data or {}
        self.letters = [Letter.load(d) for d in data.get("letters", [])]
        self.pending = [[Letter.load(d), float(left)] for d, left in data.get("pending") or ()]
        if self.post is None or not self.post.waits():   # the switch is off now: what was on its way is here
            self.letters += [letter for letter, _ in self.pending]
            self.pending = []
        self._next = max(int(data.get("next", 1)),
                         max((letter.id for letter in (*self.letters, *(row[0] for row in self.pending))), default=0) + 1)
        self.learned = [str(key) for key in data.get("learned") or ()]
        # not settle() here: learning.py is loaded after this part and would write its saved book over them (progression.py does it)


def from_env(giver=None, purse=None, chat=None) -> Mail | None:
    if not _on(switches.text("ALTA_MAIL")):
        return None
    return Mail(giver, purse, chat)
