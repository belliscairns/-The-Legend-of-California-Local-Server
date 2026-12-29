"""Who may enter a claim (ds/world/land_access.py), and what the building tools keep over a restart.
Run: PYTHONPATH=. python tests/test_land_access.py [part of a name]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import building as B, designs as D, land_access as L, permission as M, ranch as R  # noqa: E402
from ds.world.placing import Pose  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_company_ranch import MINE, Land  # noqa: E402

ON = {"ALTA_BUILD_MENU": "1", "ALTA_CLAIM_RULES": "0"}


def test_off():
    with Land(**ON) as g:
        post = g.ranch()
        g.open(post)
        assert g.window.page.hint == "Company Only" and not [r for r in g.window.page.lines() if "Access" in r.name] and L.now() is None


def test_the_ranch_is_public():
    with Land(**ON, ALTA_LAND_ACCESS="1") as g:
        x, y, _ = g.home
        post = g.ranch()
        inside, stranger = (x + 300.0, y), 77
        g.open(post)
        assert not M.allowed("enter", inside, who=stranger)
        g.click("Access: Company Only")
        assert "Access: Public. Make it Company Only" in [r.name for r in g.window.page.lines()]
        assert g.window.page.hint == "Public" and M.allowed("enter", inside, who=stranger)
        for what in ("build", "place", "interact", "mine", "respawn", "move"):
            assert not M.allowed(what, inside, who=stranger) and M.allowed(what, inside), what
        assert L.now().dump() == [L.LandAccess._key(g.server.trade.placing.building.claims()[0])]
        M.COMPANY[3] = M.COMPANY[77] = (77, frozenset({3, 77}))
        try:
            assert not L.rows(g.window.page, g.server.trade.placing.building.claims()[0]), "a member does not change it"
        finally:
            M.COMPANY.clear()
        g.click("Access: Public")
        assert not M.allowed("enter", inside, who=stranger) and L.now().dump() == []
        L.now().load(["ranch@1,2", 5, "house@1,1"])
        assert L.now().dump() == ["ranch@1,2"]
        L.now().change(g.server.trade.placing.building.claims()[0])
        assert len(L.now().dump()) == 1, "one that is gone is forgotten"
        g.fine()


def test_the_tent():
    with Land(**ON, ALTA_LAND_ACCESS="1") as g:
        n = g.put("building_tent")
        claim = next(c for c in g.server.trade.placing.building.claims() if c.kind == "tent")
        assert claim.number == n
        M.COMPANY[3] = M.COMPANY[77] = (3, frozenset({3, 77}))
        try:
            assert not M.allowed("place", claim.place[:2], who=77)
            L.now().change(claim)
            assert M.allowed("place", claim.place[:2], who=77) and not M.allowed("build", claim.place[:2], who=77)
        finally:
            M.COMPANY.clear()


def test_restart():
    from tests.test_world_save import ALL, new_process
    from tests.test_world_start import Clock, One
    more = {**ALL, **MINE, "ALTA_LAND_CLAIM": "0", "ALTA_BUILD_MENU": "1", "ALTA_SHOP_WINDOW": "buy", "ALTA_WINDOW_PAGES": "1",
            "ALTA_LAND_ACCESS": "1", "ALTA_BUILD_TOOLS": "designs", "ALTA_SPAWNS": ""}
    with Clock() as clock:
        new_process()
        v = One("access", clock, **more).join()
        p = v.s.trade.placing
        x, y, z = v.world.player.position
        p.put_up(B.RANCH, paid=True, pose=Pose((x, y + 1000, z), 0.0, False, 9e9))
        p.put_up("kit_piece_foundation_4m", paid=True, pose=Pose((x + 300, y, z), 0.0, False, 9e9))
        p.put_up("kit_piece_wall4m", paid=True, pose=Pose((x + 300, y, z), 0.0, False, 9e9))
        D.now().keep()
        L.now().change(p.building.claims()[0])
        kept = D.now().dump(), L.now().dump()
        assert len(kept[0][0]["pieces"]) == 2 and kept[1]
        v.play(None, 1.0)
        v.leave()
        for restart in (False, True):
            if restart:
                new_process()
                v = One("access", clock, **more)
            v.join()
            v.play(None, 1.0)
            assert (D.now().dump(), L.now().dump()) == kept, restart
            assert L.now().second(v.s.trade.placing.building.claims()[0])
            v.leave()
        new_process()


if __name__ == "__main__":
    run(globals())
