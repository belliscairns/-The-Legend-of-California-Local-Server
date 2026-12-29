"""ALTA_LOG_CARRY (ds/world/log_holder.py): the log holder, and loading the sled; ALTA_NAMED_WOOD (ds/world/named_wood.py).
In the whole server, offline. `python tests/test_log_holder.py [part of a name]`"""
import json
import os
import random
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import gathering, named_wood as N, timber as T  # noqa: E402
from ds.world.trade import Refused  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_rest import Home, away  # noqa: E402

WOOD = "LootTable_ResourceNode_Wood_LogChunk"


class Yard(Home):
    """Open land with a sled or a holder in front of the player, and logs."""
    def __init__(self, **more):
        super().__init__(**{"ALTA_TIMBER": "1", "ALTA_TREES": "steady", **more})

    def __enter__(self):
        super().__enter__()
        away(self)
        self.t.logs.clear()
        return self

    t = property(lambda self: self.server.timber)

    def log(self, sled=None, stats=None):
        piece = T.Piece((self.home[0] + 900.0, self.home[1], self.home[2]), 0.0, ["log", 60.0, [[WOOD, 1, stats or {}]]], None, sled)
        self.t.logs.append(piece)
        self.t.render(piece)
        return piece

    def key(self, *more):
        """One press of F, as controls() gets it, with the player looking at what stands in front of them."""
        self.server.world.player.position = self.home
        self.t.controls([], 0.0, False, False)
        self.t.controls([T.F, *more], 0.0, False, False)
        self.t.controls([], 0.0, False, False)

    def places(self, number):
        return [tuple(round(v) for v in self.server.world.things[p.number].place) for p in self.t.load_of(number)]


def test_the_holder_takes_eleven_and_gives_the_last_one():
    with Yard(ALTA_LOG_CARRY="holder") as g:
        n, t = g.put("log_holder", 150, 0), g.t
        g.server.world.aimed = None
        g.key()
        assert t.hand is None and t.tow is None, "an empty holder is not pulled away"
        pieces = [g.log() for _ in range(12)]
        for i, piece in enumerate(pieces):
            t.carry(piece)
            g.key()
            assert (piece.sled == n) == (i < 11), i
        assert t.hand is pieces[11] and len(t.load_of(n)) == 11, "the twelfth stays in the arms"
        assert len(set(g.places(n))) == 11, "each has a place of its own"
        t.put(None)
        pieces[11].pos = (g.home[0] + 9000.0, *g.home[1:])
        t.hide(pieces[11])
        try:
            g.server.trade.placing.take(n)
            raise AssertionError("it was taken down with logs in it")
        except Refused as ex:
            assert "logs" in str(ex)
        g.key()
        assert t.hand is pieces[10] and len(t.load_of(n)) == 10
        g.key()
        assert t.hand is None and len(t.load_of(n)) == 11
        # saved, and there again after a restart of the timber
        saved = json.loads(json.dumps(t.dump()))
        t.restore(saved)
        assert len(t.load_of(n)) == 11 and len(t.logs) == 12
        for piece in t.load_of(n):
            t.logs.remove(piece)
            t.hide(piece)
        assert "down" in g.server.trade.placing.take(n)
        assert not g.faults.lines, g.faults.lines


def test_the_sled_is_loaded_from_the_bottom_and_unloaded_from_the_top():
    for words, right in (("sled", True), ("", False)):
        with Yard(ALTA_LOG_CARRY=words) as g:
            n, t = g.put(T.SLED, 150, 0), g.t
            g.server.world.aimed = None
            first, second, third = g.log(), g.log(), g.log()
            for piece in (third, second, first):         # the newest first
                t.carry(piece)
                g.key()
                assert piece.sled == n
            places = g.places(n)
            assert (len(set(places)) == 3) == right, (words, places)
            g.key(T.SHIFT)
            assert (t.hand is first) == right, "the last one that was loaded comes off first"


def test_the_buttons_of_the_logs_do_not_hide_the_sled():
    from ds.world import prompts
    with Yard(ALTA_LOG_CARRY="sled") as g:
        n, t, w = g.put(T.SLED, 150, 0), g.t, g.server.world
        piece = g.log()
        assert prompts.shown(w, piece.number).live
        t.carry(piece)
        assert not prompts.shown(w, piece.number).live
        t.put(n)
        assert piece.sled == n and not prompts.shown(w, piece.number).live
        t.carry(piece)
        t.put(None)
        assert prompts.shown(w, piece.number).live
        t.carry(piece)
        t.put(n)
        w.remove_thing(n)                                # the sled is gone: its log can be had again
        t.scan()
        assert piece.sled is None and prompts.shown(w, piece.number).live


def test_off_the_holder_is_a_piece_of_furniture():
    with Yard() as g:
        n, t = g.put("log_holder", 150, 0), g.t
        piece = g.log()
        t.carry(piece)
        g.key()
        assert piece.sled is None and t.hand is None
        assert "down" in g.server.trade.placing.take(n)


def oak(**stats):
    return {"tier": 3, "damage": 75.0, "stats": {"Lumberjacking_HarvestingDamageMult": 75.0, **stats}}


def test_a_good_axe_makes_oak_logs():
    with Yard(ALTA_NAMED_WOOD="1") as g:
        gather, tree = g.server.gather, SimpleNamespace(
            kind="tree", key="Wood_LiveOak", mesh="live_oak_med_01", thick=60.0, x=0.0, y=0.0, z=0.0, id="oak")
        for tool, key in ((oak(), "log"), (oak(Lumberjacking_ProducesNamedLogs=1.0), "log_named_oak")):
            site, _why = gather._real(tree, tool)
            trunk = next(s for s in site.steps if s[0] == "trunk")
            N.felled(site, trunk, tool)
            steps = [s for s in site.steps if s[0] == "log"]
            assert steps and {N.key_of(s) for s in steps} == {key}
            assert {N.key_of(s) for s in json.loads(json.dumps(site.plain(0.0)))["steps"] if s[0] == "log"} == {key}, "saved"
            assert all(not s[2][0][2].get(N.NAMED) for s in site.steps if s[0] == "stump")
        assert N.words(steps) == "Oak logs"
        site, _why = gather._real(SimpleNamespace(**{**vars(tree), "key": "Wood_Cottonwood"}), oak())
        N.felled(site, ["trunk", 0, []], oak(Lumberjacking_ProducesNamedLogs=1.0))
        assert N.key_of(next(s for s in site.steps if s[0] == "log")) == "log_named_finewood"
        assert gathering.data()["trees"]["Wood_LiveOak"]["logs"] == "Oak"


def test_the_saw_gives_named_wood_for_a_named_log():
    saw, recipe = "processing_station_saw_pedal_powered", "manual_processed_lumber_log"
    for switch, much in (("1", True), ("0", False)):
        with Yard(ALTA_NAMED_WOOD=switch, ALTA_BUILD_LOGS="1", ALTA_BUILDING="1", ALTA_STATIONS="0", ALTA_UPGRADES="0", ALTA_LEARN="0") as g:
            g.put(saw, 200, 0)
            craft, got = g.server.trade.crafting, {}
            craft.trade.rng = random.Random(4)
            craft.trade.hand_over = lambda things: got.update({k: got.get(k, 0) + n for k, n in things.items()}) or ""
            for _ in range(5):
                g.log(stats={"CraftingOutput_Log_IsFineWood": 1.0, N.NAMED: 1.0})
            assert "Making" in craft.start(recipe, 5, near=False)
            assert craft.job.used[0] == ({"log_named_finewood": 1} if much else {"log": 1}) and not g.t.logs
            job = craft.job
            for _ in range(4):
                craft._made(job)
            assert got["lumber_base"] == 160, got
            assert (15 < got.get("timber_special_finewood", 0) < 55) == much, got      # 20 % of 160
            craft.stop()
            assert got.get("log_named_finewood" if much else "log") == 1, "the log that was not sawn comes back as what it was"


if __name__ == "__main__":
    run(globals())
