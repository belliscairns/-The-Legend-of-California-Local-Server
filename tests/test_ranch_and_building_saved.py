"""Everything of the section "ranch and building" switched on together, saved, and back: in a kept world and after a restart.
Run: PYTHONPATH=. python tests/test_ranch_and_building_saved.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import build_far, building as B, home_more as H, ranch_more as X, rest  # noqa: E402
from ds.world.placing import Pose  # noqa: E402
from tests.support import run  # noqa: E402

ON = {"ALTA_REST": "1", "ALTA_BUILD_MENU": "1", "ALTA_WINDOW_PAGES": "1", "ALTA_SHOP_WINDOW": "1", "ALTA_LAND_CLAIM": "0", "ALTA_RANCH_PAGE": "1",
      "ALTA_STAGECOACH": "1", "ALTA_BUILD_SOLID": "1", "ALTA_BUILD_MORE": "1", "ALTA_BUILD_FAR": "1", "ALTA_HOME": "1", "ALTA_RANCH_MORE": "bonus,travel,pack,name"}


def test_all_of_it_is_back():
    from tests.test_world_save import ALL, new_process
    from tests.test_world_start import Clock, One
    for name, restart in (("ranch_kept", False), ("ranch_new", True)):
        B._data = None
        with Clock() as clock:
            new_process()
            settings = {**ALL, **ON}
            v = One(name, clock, **settings).join()
            p, (x, y, z) = v.s.trade.placing, v.world.player.position
            p.land = None                                # the ground of this place is not what is tested

            def at(key, dx, dy):
                before = set(p.up)
                p.put_up(key, paid=True, pose=Pose((x + dx, y + dy, z), 0.0, False, 9e9))
                return next(n for n in p.up if n not in before and p.up[n] == key)
            at("furniture_bedroll", -900, 900)
            plaque, sign = at(H.HEADS, -900, 1500), at(H.BLANK, -900, 2100)
            at("kit_piece_door_double", -900, 3000), at("kit_piece_wall4m", -900, 20000)
            H.now().trophies[H.now().spot(plaque)] = {"key": "trophy_head_boar"}
            H.now().signs[H.now().spot(sign)] = "Home"
            X.now().call("Black Creek")
            v.play(None, 3.0)
            assert len(build_far._now.asleep) == 1, "the wall 200 m away"
            up = sorted(p.up.values())
            v.leave()
            parts = v.file["world"]["parts"]
            assert parts["ranch_more"]["name"] == "Black Creek" and parts["home_more"]["signs"] and parts["home_more"]["trophies"]
            clock.now += 60.0
            if restart:
                new_process()
                H._now = X._now = build_far._now = rest._now = None
                v = One(name, clock, **settings)
            v.join()
            v.play(None, 3.0)
            p, home = v.s.trade.placing, H.now()
            assert sorted(p.up.values()) == up, (sorted(p.up.values()), up)
            assert [r["key"] for r in home.trophies.values()] == ["trophy_head_boar"] and list(home.signs.values()) == ["Home"]
            plaque = next(n for n, k in p.up.items() if k == H.HEADS)
            assert home.trophy(plaque) == 6 and X.now().name == "Black Creek" and len(build_far._now.asleep) == 1
            v.leave()
            new_process()
        B._data = None


if __name__ == "__main__":
    run(globals())
