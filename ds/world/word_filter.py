"""Hard words become stars in what a player writes: the chat, a sign, the name of a design (ALTA_WORD_FILTER=1, off without it).

READ DR_Component_SignText state 7 and 17: the game asks for the text with FilterText = true, and the filter is a service of the platform,
which this server never talks to. So the list and the rule here are OURS: a word on the list, also with a plain ending, with its letters doubled
or with the usual digits in the place of letters, becomes as many stars. Only whole words: "Scunthorpe", "grass" and "Dickens" stay.
More words: one in a line in data/word_filter.txt (not in Git; "-word" takes one off the list). The list is written turned by 13 letters, so that nobody
has to read it here. Nothing new is sent: other letters in a text that goes out anyway."""
from __future__ import annotations

import codecs
import functools
import logging
import re
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.word_filter")

SWITCH = "ALTA_WORD_FILTER"
FILE = Path(__file__).resolve().parents[2] / "data" / "word_filter.txt"
LIST = ("shpx", "zbgureshpxre", "fuvg", "ohyyfuvg", "phag", "ovgpu", "onfgneq", "nffubyr", "qvpxurnq", "juber", "fyhg", "jnax", "gjng",
        "avttre", "avttn", "snttbg", "snt", "xvxr", "ergneq", "genaal")
ENDINGS = r"(?:s|es|ed|er|ers|ing|in|y|ty|head|heads)?"
DIGITS = {"a": "a4@", "e": "e3", "i": "i1!", "o": "o0", "s": "s5$", "t": "t7"}


def on() -> bool:
    return switches.on(SWITCH, other=True)


@functools.lru_cache(maxsize=1)
def _pattern():
    words = {codecs.decode(w, "rot13") for w in LIST}
    try:
        for line in FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip().lower()
            if line.startswith("-"):
                words.discard(line[1:].strip())
            elif line.isalpha():
                words.add(line)
    except OSError:
        pass
    if not words:
        return None
    each = ("".join(f"[{re.escape(DIGITS.get(c, c))}]+" for c in w) for w in sorted(words, key=len, reverse=True))
    return re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(each) + ")" + ENDINGS + r"(?![A-Za-z0-9])", re.IGNORECASE)


def clean(text: str) -> str:
    """The same text without the switch, and when nothing is wrong with it."""
    if not on() or not text:
        return text
    pattern = _pattern()
    return pattern.sub(lambda m: "*" * len(m[0]), text) if pattern is not None else text
