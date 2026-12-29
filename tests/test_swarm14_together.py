"""The switches of swarm 14 together, on one body: every instance has one number, one question at a time (ranch_panel.py, stable_panel.py,
ask_window.py). `python tests/test_swarm14_together.py`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import building as B, ranch_panel as R  # noqa: E402
from tests.test_ranch_panel import F, U, Heard, Ranch  # noqa: E402

ALL = {"ALTA_STATIONS": "1", "ALTA_UPGRADES": "1", "ALTA_SALVAGE": "1", "ALTA_RESEARCH": "1", "ALTA_STORAGE": "1", "ALTA_REST": "1", "ALTA_MINE": "1",
       "ALTA_BUILD_MORE": "1", "ALTA_RANCH_PAGE": "1", "ALTA_PERMISSION": "1", "ALTA_PROMPTS": "1"}


def ranch(g):
    g.key(U), g.press("FoundRanch"), g.look(1000), g.key(F)
    post = next(n for n, k in g.placing.up.items() if k == B.RANCH)
    x, y, _ = g.server.world.things[post].place
    return post, x - g.home[0], y - g.home[1]


NEW = {"ALTA_HORSE_RULES": "several", "ALTA_STABLE_PANEL": "ask", "ALTA_HORSE_NAMING": "field", "ALTA_RIDE_F": "1", "ALTA_SLEEP_HOLD": "1", "ALTA_SLEEP_DARK": "1",
       "ALTA_SLEEP_SOUND": "1", "ALTA_COMFORT_NUMBER": "all", "ALTA_REST_SIGN": "1", "ALTA_GHOST": "tint", "ALTA_BUFFS": "1"}


def test_all_switches_together():
    """The whole body as the server really writes it, with both questions one after the other and stables that were moved."""
    from ds.world import ask_window as A, horse_rules, producer, stable_panel as S
    from ds.world import ranch as page
    sent, real = [], producer.encode_ds_data

    def spy(instances, mode=0, *more, **kw):
        if mode == 2:
            sent.append(list(instances))
        return real(instances, mode, *more, **kw)
    producer.encode_ds_data = spy
    try:
        with Ranch(**ALL, **NEW) as g, Heard():
            s = g.server
            on_body = lambda: {row[1]: (row[0], row[2]) for row in body(sent)}  # noqa: E731
            post, ox, oy = ranch(g)
            stables = g.put("building_stables", ox - 1200, oy)
            g.play(seconds=2.6)
            table, = page.tables(g.b)
            s.panels.purse.amounts[771] = 9000.0
            stable = page._stable()
            stable.near_keeper = None
            assert "You bought" in stable.buy("mule") and "You bought" in stable.buy("mule")
            one, two = horse_rules.owned(stable)
            g.play(seconds=1.0)
            room = s.world.room_bits
            g.go(ox, oy - 1500), g.key(U), g.press("PickupRanch")
            now = on_body()
            assert now[6101][0] == R.ON_BODY[R.DIALOG] and now[6101][1]["parent"] == R.ON_BODY[R.UI], "Pack Up asks"
            assert not A.ask(s, A.REMOVE, lambda _: None) or not {A.ASK_AT, A.BOX_AT} & {r[0] for r in body(sent)}
            A.close()
            g.press("CancelPressed", 21142, 1), g.key(U)
            assert 6101 not in on_body() and s.world.room_bits == room
            x, y, z = s.world.things[table].place
            for _ in range(5):
                s.world.player.position = (x - 200.0, y, g.level)
                if S._now is None:
                    assert S.open_at(s, stable, table) is True
                g.play(seconds=0.4)
            assert s.panels.open == S.NAME
            s.panels.feed_click(3, S.ROWS_AT, 1, S.SELECTED, ()), g.play(seconds=0.2)
            s.panels.feed_click(3, S.UI_AT, S.BODY, S.MAKE_ACTIVE, ()), g.play(seconds=0.2)
            now = on_body()
            assert now[6101][0] == A.ASK_AT and now[6101][1]["parent"] == S.UI_AT == now[27100][0] and now[27100][1]["branch_value"] & 3 == 3
            s.panels.feed_click(3, A.BOX_AT, 1, A.OK, ()), g.play(seconds=0.2)
            assert stable.animal is one and 6101 not in on_body()
            s.panels._show(None), g.play(seconds=4.0)
            assert 27100 not in on_body() and not [n for n in producer.ANNOUNCED if 26700 <= n < 26800 or 27100 <= n < 27200]
            g.key(U), g.key(U)
            g.fine()
    finally:
        producer.encode_ds_data = real
    print("all new switches with the start file's: one question at a time, every instance one number: OK")


def body(sent):
    """The newest message of the player's body; every one of them had each instance once, in order."""
    mine = [rows for rows in sent if any(r[1] == 279 for r in rows)]
    for rows in mine:
        at = [r[0] for r in rows]
        assert at == sorted(set(at)), at
        assert sum(r[1] == 6101 for r in rows) <= 1 and sum(r[1] == 7479 for r in rows) <= 1
        parents = {r[2].get("parent") for r in rows if len(r) > 2 and r[2]} - {None}
        assert parents <= set(at), (parents - set(at))
    return mine[-1]


if __name__ == "__main__":
    names = sys.argv[1:] or [n for n in list(globals()) if n.startswith("test_")]
    for name in names:
        globals()[name]()
    print(f"all {len(names)} tests passed")
