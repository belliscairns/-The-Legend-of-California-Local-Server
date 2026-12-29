"""Crafting, shops and placing in the whole server, with a stand-in for the game: a normal start plus ALTA_TRADE=1.

Every message the server sends is built for real, so a value it cannot write shows here and not in the game.
Standalone: `python tests/test_trade_play.py`."""
import logging
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds import normal_start  # noqa: E402
from ds.world import animals, shops as H  # noqa: E402
from ds.world.producer import decode_ds_data  # noqa: E402,F401  (its faults are what the server would log)
from tests.test_clicks import in_the_world, play  # noqa: E402
from tests.test_crafting import craft_shot  # noqa: E402
from tests.test_move_player import up  # noqa: E402
from tests.test_rejoin import Clock, new_server, view_call  # noqa: E402

F, P, CASH, COINS = 25, 84, 771, 849


class Faults(logging.Handler):
    """Everything the server warns about while the game is on."""

    def __init__(self):
        super().__init__(logging.WARNING)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage()[:300])


class Started:
    def __init__(self, **extra):
        self.extra = {"ALTA_TRADE": "1", "ALTA_SPAWNS": normal_start.TEST_THINGS, **extra}     # shopkeepers and bandits at hand

    def __enter__(self):
        self.kept = dict(os.environ)
        for k in [k for k in os.environ if k.startswith("ALTA_")]:
            del os.environ[k]
        os.environ.update(self.extra)
        normal_start.apply()
        self.clock = Clock().__enter__()
        self.server = new_server()
        self.game = in_the_world(self.server, self.clock)
        self.faults = Faults()
        logging.getLogger("ds").addHandler(self.faults)
        return self

    def __exit__(self, *_):
        logging.getLogger("ds").removeHandler(self.faults)
        self.clock.__exit__()
        os.environ.clear()
        os.environ.update(self.kept)
        animals.own_time.__init__()

    def play(self, *buttons, shots=(), seconds=0.4):
        return play(self.server, self.game, self.clock, buttons, shots, seconds)

    def say(self, text, seconds=0.4):
        said = self.server._command(text)
        self.play(seconds=seconds)
        return said

    def bag(self):
        out = {}
        for _, key, n in self.server.world.bag.slots.values():
            out[key] = out.get(key, 0) + n
        return out


def test_a_whole_visit():
    with Started() as g:
        s = g.server
        assert s.trade is not None and s.item_moves.on_place is not None
        g.say("/clearinventory")
        for what in ("/give stone 20", "/give timber_base 40", "/give tough meat 6"):
            assert not g.say(what, 1.0).startswith("Not done"), what
        assert "Campfire" in g.say("/recipes") or "ampfire" in " ".join(s.panels.chat.lines)
        said = g.say("/craft campfire", 0.5)
        assert said.startswith("Making 1 Campfire"), said
        g.play(seconds=12.0)
        assert g.bag().get("processing_station_campfire") == 1, (g.bag(), list(s.panels.chat.lines))
        many = len(s.world.things)
        assert g.say("/place campfire").startswith("Campfire is up"), g.faults.lines
        assert len(s.world.things) == many + 1
        assert "Charred Meat" in g.say("/craft charred meat 2"), g.faults.lines
        g.play(seconds=60.0)
        assert "food_charred_meat" in " ".join(g.bag()), g.bag()
        (number,) = s.trade.placing.up
        x, y, _ = s.world.things[number].place
        s.commands.look(0.0, math.degrees(math.atan2(y - s.world.player.position[1], x - s.world.player.position[0])))
        s.trade.yaw = s.commands.yaw
        assert s.trade.placing.near() == number
        s.trade.placing.take(number)
        g.play(seconds=1.0)
        assert number not in s.world.things
        assert not [x for x in g.faults.lines if "TRADE" in x or "failed" in x or "refused" in x], g.faults.lines
    print("make a campfire, put it up, cook on it, take it down: OK")


def test_a_visit_to_the_shop():
    with Started() as g:
        s = g.server
        keeper = next(n for n in s.world.things if s.trade.shops.keeper(n) == "stables")
        x, y, z = s.world.things[keeper].place
        s.world.player.position = (x - 200, y, z)
        g.say("/money 500")
        s.trade.yaw = s.commands.yaw = 0.0
        said = g.server._command("/shop")
        assert said.startswith("Stables: "), said
        before = s.panels.purse.amounts[CASH]
        said = g.say("/buy 1", 1.0)
        assert said.startswith("Bought ") and s.panels.purse.amounts[CASH] < before, said
        assert g.say("/sell stone 1", 1.0).startswith("Sold 1 Stone") and s.panels.purse.amounts[COINS] > 0
        assert "is yours again" in g.say("/buyback", 1.0)
        g.play(seconds=20.0)                                 # the chat says its waiting lines first
        shown = []
        s.trade.say = shown.append
        s.trade.placing.up.clear()
        g.play(), g.play(F, seconds=0.2)
        assert any(line.startswith("Stables: ") and "/buy" in line for line in shown), shown
        assert not g.faults.lines or not [x for x in g.faults.lines if "TRADE" in x or "failed" in x], g.faults.lines
    print("buy, sell and take back at the shopkeeper: OK")


def test_the_button_in_the_window():
    with Started() as g:
        s = g.server
        for what in ("/give stone 20", "/give timber_base 40"):
            g.say(what, 1.0)
        shot = dict(craft_shot(3482, 1.0), Frame={"Value": s.input_seen}, Id=1)
        s._on_one_shots([shot])
        assert s.trade.crafting.job is not None, list(s.panels.chat.lines)
        g.play(seconds=20.0)
        assert g.bag().get("axe_t1") == 1, (g.bag(), g.faults.lines)
    print("the button of the game's own window makes it too: OK")


def test_down_and_moved_away():
    """Bleeding out: nothing new can be begun, what is being made goes on. After a move only the new place counts."""
    with Started() as g:
        s = g.server
        for what in ("/give stone 60", "/give timber_base 60", "/give tough meat 6"):
            g.say(what, 1.0)
        assert g.say("/craft campfire").startswith("Making"), g.faults.lines
        g.play(seconds=8.0)
        assert g.say("/place campfire").startswith("Campfire is up")
        (fire,) = s.trade.placing.up
        assert g.say("/craft charred meat 2").startswith("Making 2")
        keeper = next(n for n in s.world.things if s.trade.shops.keeper(n) == "stables")
        x, y, z = s.world.things[keeper].place
        g.say("/kill")
        assert s.health.down
        before, money = g.bag(), dict(s.panels.purse.amounts)
        for what in ("/craft axe", "/shop", "/buy 1", "/sell stone 1", "/buyback"):
            assert "you are down" in s._command(what), what
        s.trade.feed_input([], 0.0), s.trade.feed_input([F, P], 0.0)
        assert g.bag() == before and s.panels.purse.amounts == money and fire in s.world.things
        g.say("/respawn", 3.0)
        assert not s.health.down
        g.game.call(*view_call(*up(s.world.player.position))), g.play(seconds=0.5)        # the game says where it is
        assert s.world.move_player((x - 200, y - 3000, z)), "one step, as after a death"
        g.play(seconds=40.0)
        assert g.bag().get("cooked_food_charred_meat") == 2, (g.bag(), g.faults.lines)
        assert "needs Campfire" in g.server._command("/craft charred meat") and s.trade.placing.near() is None
    print("down: nothing new; moved: what is near the new place counts: OK")


def test_two_games_after_each_other():
    with Started() as g:
        first = g.server.trade
        g.say("/give stone 20", 1.0), g.say("/give timber_base 40", 1.0)
        g.server._command("/craft campfire")
        assert first.crafting.job is not None
    with Started() as g:
        assert g.server.trade is not first and g.server.trade.crafting.job is None and not g.server.trade.placing.up
    print("a new join begins with nothing made and nothing put up: OK")


def test_off():
    with Started(ALTA_TRADE="0") as g:
        assert g.server.trade is None and "switched off" in g.say("/shop") and "switched off" in g.say("/craft axe")
        assert "/craft" in g.say("/help") or "/craft" in " ".join(g.server.panels.chat.lines)
    print("off without ALTA_TRADE: OK")


if __name__ == "__main__":
    logging.basicConfig(level=logging.CRITICAL)
    only = sys.argv[1:]
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test) and (not only or name in only):
            test()
