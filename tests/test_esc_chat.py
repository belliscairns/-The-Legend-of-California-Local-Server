"""Escape that went into the chat box closes the windows all the same (ALTA_ESC_CHAT, ds/world/panels.py). Offline."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_everything import switches                # noqa: E402
from tests.test_trade_play import Started                  # noqa: E402

TAB, CHAT = 53, 30


def test_the_eaten_key():
    for on in ("1", "0"):
        with Started(**{**switches(), "ALTA_SAVE": "0", "ALTA_ESC_CHAT": on}) as g:
            p = g.server.panels
            g.play(seconds=1.0)
            box, off = p.chat._box, "OnDesireChanged"
            assert box and p.chat.typing is False
            p.feed_input({TAB}), p.feed_input(set())
            assert len(p.shown) >= 2
            p.feed_click(*box, off, ('"true"',))
            assert p.chat.typing and p.shown
            p.feed_click(*box, off, ('"false"',))        # done typing: said twice in one message, the windows stay
            p.feed_click(*box, off, ('"false"',))
            assert not p.chat.typing and p.shown
            p.feed_input(set())
            p.feed_click(*box, off, ('"false"',))        # Escape while the box has the keyboard
            assert bool(p.shown) == (on == "0")
            p.feed_click(*box, off, ('"false"',))
            assert not g.faults.lines


if __name__ == "__main__":
    test_the_eaten_key()
    print("ok")
