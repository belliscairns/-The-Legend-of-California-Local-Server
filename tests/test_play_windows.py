"""All four panels in the same join, using player key messages and the normal launcher."""
from ds.world import challenge_list, mail_window, shop_window, tip_widget
from ds.world.panels import ESCAPE
from ds.world.windows import WINDOWS
from tests.test_everything import switches
from tests.test_trade_play import F, Started


def test_panels():
    settings = {**switches(), "ALTA_SPAWNS": "vendor_outpost+@180,0,0,180", "ALTA_WILDLIFE": "0",
                "ALTA_LOOT": "chest_small@700,-500", "ALTA_MAILBOX": "270,0"}
    with Started(**settings) as g:
        s = g.server
        g.play(seconds=5)
        assert tip_widget._now.shown and not tip_widget._now.failed
        assert tip_widget._now.level in ("rows", "rowbits")
        g.play(WINDOWS["challenges_personal"].key)
        lists = challenge_list._now
        assert s.panels.open == "challenges_personal" and lists.rows_wanted and lists.wrappers
        assert sum(len(w.rows) for w in lists.wrappers.values()) > 0
        g.play(ESCAPE)
        g.play()
        g.play(F)
        assert s.panels.open == "shop", (s.panels.open, g.faults.lines)
        shop = shop_window._now
        assert shop.rows and shop.open
        g.play(ESCAPE)
        g.play()
        x, y, z = s.world.player.position
        s.world.move_thing(shop.keeper, (x + 900, y, z))
        s.mail.send("The Company", "A reward", {"money": {"cash": 10}, "items": [["stone", 1]]}, "Well done.")
        g.play(seconds=1)
        g.play(F)
        g.play(seconds=1)
        box = mail_window._now
        assert s.panels.open == "mail", (s.panels.open, g.faults.lines)
        assert box.selected in box.rows and s.mail.letters[-1].read
        assert not s.world_errors and not s.errors and not g.faults.lines, g.faults.lines


if __name__ == "__main__":
    test_panels()
    print("Tutorial, Challenges, F at vendor and F at mailbox OK")
