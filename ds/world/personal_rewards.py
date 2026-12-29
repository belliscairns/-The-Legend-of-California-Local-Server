"""What a personal challenge pays: money or fish heads by letter, and the clothes, gestures, tunes and recipes it opens.

Off unless ALTA_PERSONAL_REWARDS=1 (needs ALTA_CHALLENGES and ALTA_MAIL). rewards.py pays the company's challenges; for the 170
personal ones nothing was paid and nothing was kept. It sends nothing to the game by itself: the letters are mail.py's.

READ (data/challenges.json, out of the game's files): 164 of the 170 have a letter from the "Journal" ("Bear Hunter I Complete",
10 to 50 dollars or 5 to 100 fish heads); 212 unlocks hang on them (STU_Unlock): 170 looks (Customization_Bundle_*), 17
gestures (Emote_*), 10 piano rolls (MusicPiece_*), 15 recipes (Recipe_*). Six pay unlocks only.
OURS: the unlocks are kept as names in the character's save, for whoever draws a wardrobe or a list of gestures: has(name). Today
every gesture is free (emotes.py) and there is no wardrobe, so they are a list: "/challenges unlocks". A recipe among them is learned
(learning.py, ALTA_LEARN) when the server has it; the eleven for furniture props are not in its list and stay as names.
A challenge that was done before the switch was on is paid at the next join. Each is paid once: its name is noted first."""
from __future__ import annotations

import logging
import re

from .. import switches

log = logging.getLogger("ds.personal_rewards")

SWITCH = "ALTA_PERSONAL_REWARDS"
KINDS = (("Customization_Bundle_", "looks"), ("Emote_", "gestures"), ("MusicPiece_", "piano rolls"), ("Recipe_", "recipes"))
_HEAD = re.compile(r"^STUI?_Unlock_")
_QUALITY = re.compile(r"_(uncommon|rare|epic|legendary)$")


def short(name: str) -> str:
    """STUI_Unlock_Emote_Sorry -> Emote_Sorry"""
    return _HEAD.sub("", str(name))


def recipe_of(name: str) -> tuple[str, str]:
    """Recipe_Axe_T4_Uncommon -> ("axe_t4", "uncommon"), as learning.py calls them."""
    key = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", short(name)[len("Recipe_"):]).lower()
    found = _QUALITY.search(key)
    return (key[:found.start()], found[1]) if found else (key, "common")


def words(name: str) -> str:
    """Customization_Bundle_Shirt_Gunslinger_01 -> "Shirt Gunslinger 01"."""
    text = short(name)
    for head, _ in KINDS:
        if text.startswith(head):
            text = text[len(head):]
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text).replace("_", " ")


class PersonalRewards:
    def __init__(self, server) -> None:
        self.server, self.paid, self.unlocked = server, set(), []        # names of challenges; names of unlocks, in the order they came

    def has(self, name: str) -> bool:
        return short(name) in self.unlocked

    # -- paying --
    def on_event(self, what: str, facts: dict) -> None:
        if facts.get("state") == "done" and facts.get("group") == "personal" and facts.get("name"):
            self.pay(facts["name"], facts.get("title") or facts["name"], facts.get("reward") or {})
        elif facts.get("state") == "done" and facts.get("group") == "events":
            from . import harvest_fest                   # ALTA_HARVEST_FEST: a gesture at 3, 6 and all of its ten
            harvest_fest.pay(self)

    def pay(self, name: str, title: str, reward: dict) -> None:
        if name in self.paid:
            return
        self.paid.add(name)                              # before paying: a fault half way must not pay twice
        self._unlock(title, reward.get("unlocks") or ())
        if not reward.get("items"):
            return
        from .purse import MONEY_ITEMS
        from .rewards import clean
        pay: dict = {"money": {}, "items": []}
        for row in reward["items"]:
            if row.get("key") in MONEY_ITEMS:
                kind, worth = MONEY_ITEMS[row["key"]]
                pay["money"][kind] = pay["money"].get(kind, 0.0) + row["count"] * worth
            elif row.get("key"):
                pay["items"].append([row["key"], row["count"]])
            else:
                log.warning("[PERSONAL] %s: the server does not know %s", name, row.get("asset"))
        pay = clean(pay)
        if pay:
            body = ((self.server.challenges.data.get("mails", {}).get(reward.get("mail")) or {}).get("body") or {}).get("text", "")
            try:
                self.server.mail.send(reward.get("sender") or "Journal", reward.get("subject") or f"{title} Complete", pay, text=body)
            except Exception:                            # nothing was sent: it is paid at the next join
                self.paid.discard(name)
                raise
            log.info("[PERSONAL] %s is paid by letter: %s", name, pay)

    def _unlock(self, title: str, names) -> None:
        new = [short(n) for n in names if short(n) not in self.unlocked]
        if not new:
            return
        self.unlocked += new
        learning = getattr(self.server, "learning", None)
        for name in new:
            if name.startswith("Recipe_") and learning is not None:
                key, quality = recipe_of(name)
                try:
                    if key in learning.recipes():
                        learning.learn_recipes([key], quality, source=title)
                except Exception:  # noqa: BLE001 - the letter with the money comes all the same
                    log.exception("[PERSONAL] the recipe %s could not be taught", key)
        self.server.challenges.say(f"Unlocked by {title}: " + ", ".join(words(n) for n in new))

    def catch_up(self) -> None:
        """Called when the save is read."""
        tracker = self.server.challenges
        for c in tracker.challenges.values():
            if c.group == "personal" and c.key in tracker.done and c.key not in self.paid:
                try:
                    self.pay(c.key, c.title, tracker.reward_of(c))
                except Exception:  # noqa: BLE001 - one of them must not stop the join
                    log.exception("[PERSONAL] %s was not paid", c.key)
        from . import harvest_fest
        harvest_fest.pay(self)

    def listing(self, _word: str = "") -> str:
        """/challenges unlocks"""
        if not self.unlocked:
            return "Your personal challenges have unlocked nothing yet."
        lines = [f"Unlocked by personal challenges: {len(self.unlocked)}"]
        for head, kind in KINDS:
            mine = [words(n) for n in self.unlocked if n.startswith(head)]
            if mine:
                lines.append(f"{len(mine)} {kind}: {', '.join(mine)}")
        return "\n".join(lines)

    # -- saving --
    def dump(self) -> dict:
        return {"paid": sorted(self.paid), "unlocked": list(self.unlocked)}

    def load(self, saved) -> None:
        saved = saved or {}
        paid, unlocked = {str(n) for n in saved.get("paid") or ()}, [str(n) for n in saved.get("unlocked") or ()]
        self.paid, self.unlocked = paid, list(dict.fromkeys(unlocked))


def join(server) -> PersonalRewards | None:
    """Called by progression.from_env after the challenges are made, before the save is read. None without the switch."""
    tracker = getattr(server, "challenges", None)
    if not switches.on(SWITCH) or tracker is None:
        return None
    if getattr(server, "mail", None) is None:
        log.warning("[PERSONAL] left out: %s needs ALTA_MAIL=1", SWITCH)
        return None
    made = PersonalRewards(server)
    tracker.unlocks = made.listing
    from . import events
    events.listen(made.on_event, "challenge")
    return made
