"""The recipe that is followed (ds/world/track_recipe.py), the job and the mission as boxes (hud_boxes.py), the banner's rules and the calm line
(banner_rules.py), in the whole server with a stand-in for the game. Standalone: `python tests/test_hud_boxes.py [part of a name]`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import banner_rules as R, bunker, chat, crafting, events, hud_boxes as B, hud_status, music_more, producer, progression, purse, \
    red_message, sim, tip_widget, track_recipe as T, world_events  # noqa: E402
from ds.world.inventory import AssetRef  # noqa: E402
from tests.test_craft_window import Bits, half_read  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_rejoin import Clock  # noqa: E402
from tests.test_bunker import ON as MISSION  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402
from tests.test_world_start import KEPT, One  # noqa: E402

sim.load_adic(sim.DEFAULT_ADIC_PATH)
AXE = 3482                                # the crude axe, as the window names it (test_craft_window.py)
HUD = {"ALTA_CRAFT_INSIDE": "menu", "ALTA_HUD_STATUS": "banner", "ALTA_CHAT_MESSAGES": "0", "ALTA_RED_LINE": "own", "ALTA_RED_MESSAGES": "1"}


def forget():
    """What one process keeps between two joins, as a new server has it."""
    for kept in (getattr(progression, "_kept", None), getattr(progression, "_last", None)):
        if hasattr(kept, "clear"):
            kept.clear()
    for number in [n for n in producer.ANNOUNCED if 20000 <= n <= 20099]:
        del producer.ANNOUNCED[number]
    for text in red_message._numbers:
        hud_status._numbers.pop(text, None)
    red_message._numbers.clear()


def body(g):
    """The body's script instances as they go out now: [(instance, script, state)]."""
    entity = g.server.world.producer.entities[3]
    entity.ds_lost()
    return [tuple(one[:3]) for one in entity.ds_data(20_000).told[2]]


def state(g, script):
    return next((st for _, net, st in body(g) if net == script), None)


def row_click(recipe, link, player=3, number=1, frame=2000):
    """The button of a row, bit for bit: part 8 of the crafting manager, exit `link`."""
    b = Bits()
    b.raw(0, 1).q().q().int32(number).q().int32(frame).q(False)
    b.q().q().number(1, (4, 8, 32)).q(False).q()
    b.q().q().int32(3).int32(18).int16(16)
    b.typed(f"_+DR_Component_CraftingManager+RootScript_Proxy8+OutLink{link}").typed("STU_PopulateCraftingListRow_RequestTrackOrFavorite")
    b.entity(player).asset(purse.asset_id(recipe))
    b.q(False) if not link else b.int32(link)
    return half_read(b.q().text)[0]


def click(g, recipe, link, player=3):
    g.server._on_one_shots([dict(row_click(recipe, link, player), Frame={"Value": g.server.input_seen}, Id=1)])


def good(g):
    bad = [x for x in g.faults.lines if any(w in x for w in ("TRACK", "BOXES", "TIP", "RED", "failed", "could not", "NOT sent"))]
    assert not bad and not g.server.world.producer.failures and not g.server.world_errors, (bad, g.server.world.producer.failures)


def test_follow_a_recipe():
    forget()
    with Started(ALTA_TRACK_RECIPE="1", **HUD) as g:
        assert T.fits() == "" and T._now is not None and state(g, T.TRACKER) is not None
        assert not set(state(g, T.CRAFTER)["var_values"]) & {T.TRACKED, T.FAVORITES}
        g.say("/clearinventory", 1.0)
        key = crafting.recipe_named(purse.asset_id(AXE))
        click(g, AXE, 1)
        assert T._now.recipe == key and T._dictionary_id(key) == AXE
        g.play(seconds=1.5)
        values = state(g, T.CRAFTER)["var_values"]
        assert isinstance(values[T.TRACKED], AssetRef) and values[T.TRACKED].netid == AXE, values
        said = g.say("/recipes track")
        assert "0/" in said, said
        for what in ("/give stone 20", "/give timber_base 40"):
            g.say(what, 1.5)
        assert any(x.startswith("You have everything for") for x in red_message._now.told), red_message._now.told
        click(g, AXE, 0)
        assert T._now.favorites == [key] and T._now.recipe == key
        g.play(seconds=0.5)
        assert [a.netid for a in state(g, T.CRAFTER)["var_values"][T.FAVORITES].items] == [AXE]
        kept = T._now.dump()
        other = T.Tracking(g.server)
        other.load(kept)
        assert other.dump() == kept
        other.load({"recipe": "no such recipe", "favorites": [7, key, key, "x"]})
        assert other.recipe is None and other.favorites == [key]
        other.load(None), other.load([1])
        click(g, AXE, 1, player=77)                      # somebody else's
        click(g, 279, 1)                                 # no recipe
        assert T._now.recipe == key
        click(g, AXE, 1)                                 # the same again takes it off
        assert T._now.recipe is None
        g.play(seconds=0.5)
        assert T.TRACKED not in state(g, T.CRAFTER)["var_values"]
        assert g.say("/recipes track axe").startswith("You follow") and g.say("/recipes track off") == "You follow no recipe."
        good(g)


def test_followed_after_a_rejoin_and_in_a_new_server():
    forget()
    kept = dict(os.environ)
    more = {**switches(), **KEPT, "ALTA_TRACK_RECIPE": "1", "ALTA_SPAWNS": "", "ALTA_TRADE": "1", **HUD}
    try:
        with Clock() as clock:
            v = One("follow", clock, **more).join(seconds=3.0)
            v.s._on_one_shots([dict(row_click(AXE, 1), Frame={"Value": v.s.input_seen}, Id=1)])
            v.s._on_one_shots([dict(row_click(AXE, 0), Frame={"Value": v.s.input_seen}, Id=2)])
            said = T._now.dump()
            assert said["recipe"] and said["favorites"]
            v.play(seconds=1.0)
            v.leave()
            v.join(place=None, seconds=3.0)
            assert T._now.dump() == said
            v.leave()
            assert v.s.keeper.close()
            v = One("follow", clock, **more).join(place=None, seconds=3.0)
            assert T._now.dump() == said
            assert v.s.keeper.close()
    finally:
        os.environ.clear()
        os.environ.update(kept)


def test_steps_and_off():
    forget()
    with Started(ALTA_TRACK_RECIPE="hud", **HUD) as g:
        click(g, AXE, 1)
        g.play(seconds=0.5)
        assert state(g, T.TRACKER) is not None and T.TRACKED not in state(g, T.CRAFTER)["var_values"]
    with Started(ALTA_TRACK_RECIPE="bit", **HUD) as g:
        assert not state(g, T.CRAFTER)["branch_value"] & T.PREDICTED_BIT
        click(g, AXE, 1)
        g.play(seconds=0.5)
        assert state(g, T.CRAFTER)["branch_value"] & T.PREDICTED_BIT
    forget()
    with Started(**HUD) as g:
        st = state(g, T.CRAFTER)
        assert T._now is None and T.with_recipe(T.CRAFTER, st) is st and T.with_tracker("279,1218") == "279,1218"
        click(g, AXE, 1)
        assert state(g, T.TRACKER) is None and T.command("track axe") is None


def test_the_music_goes_out_with_an_update():
    with Started(ALTA_MUSIC="1", ALTA_MUSIC_MORE="zone", **HUD) as g:
        me = music_more._now
        me.until, me.sent, me._next = None, False, 0.0
        assert 8 not in state(g, 298)["var_values"]
        events.tell("discover", what="area", name="Stockton")
        assert state(g, 298)["var_values"][8] is True
        g.play(seconds=2.5)
        assert state(g, 298)["var_values"][8] is False


def boxes(g):
    return {b["key"]: ([producer.ANNOUNCED.get(o["own_text"].number) for o in b["objectives"]], b["counts"], producer.ANNOUNCED.get(b["own_name"].number))
            for b in tip_widget.pinned()}


class Job:
    id, title, done, count = 7, "Hunt 5 coyotes", 2, 5


def test_the_job_and_the_mission():
    with Started(**{**MISSION, "ALTA_HUD_BOXES": "1", "ALTA_TIP_WIDGET": "rows", "ALTA_JOBS": "1", **HUD}) as g:
        s, me = g.server, B._now
        assert me is not None and tip_widget.pin_level() == "rows"
        s.jobs.current = None
        b = bunker._now
        b.stage, b.credits = 0, 0
        assert boxes(g) == {}
        plain = [r[:2] for r in body(g) if r[1] == tip_widget.TIP_NUMBER]
        s.jobs.current = Job()
        assert boxes(g) == {"job:7": (["Hunt 5 coyotes"], [2], "Current Job")}
        b.step = lambda *a: None                         # the mission stands as the test puts it
        b.credits = 2
        assert boxes(g)["bunker:intel"] == (["Gather intel"], [2], "Doomsday Bunker")
        assert len({x["netid"] for x in tip_widget.pinned()}) == 2
        g.play(seconds=1.5)
        now = [r[:2] for r in body(g) if r[1] == tip_widget.TIP_NUMBER]
        assert len(now) == len(plain) + 2, (plain, now)
        b.stage, b.credits, b.elapsed = 2, 3, 7300.0
        b.charges = [bunker.Charge((0, 0, 0)) for _ in range(3)]
        b.charges[0].held = True
        assert boxes(g)["bunker:charges"][:2] == (["Blast charges held", "Time used (hours)"], [1, 2])
        b.charges[1].since = 17.0
        assert boxes(g)["bunker:hold"][:2] == (["Blast charges held", "Hold it (seconds)", "Time used (hours)"], [1, 10, 2])
        g.play(seconds=1.5)
        rows = [r[2] for r in body(g) if r[1] == tip_widget.OBJECTIVE_NUMBER]
        assert len(rows) >= 4
        b.stage = 3
        assert list(boxes(g)) == ["job:7", "bunker:trigger"]
        b.stage, s.jobs.current = 4, None
        assert boxes(g) == {}
        g.play(seconds=B.KEEPS + 2.0)
        assert not [n for n in producer.ANNOUNCED if 23991 <= n <= 23999], "the texts go when no box names them"
        b.charges, b.stage, b.credits = [], 0, 0
        good(g)


def test_the_defence():
    class Event:
        word, phase, left, taken = "defence", "soon", 600.0, 0.0
    with Started(ALTA_HUD_BOXES="mission", ALTA_TIP_WIDGET="rows", **HUD) as g:
        kept = getattr(g.server.world, "world_events", None)
        event = Event()
        g.server.world.world_events = type("Hub", (), {"events": [event]})()
        assert boxes(g) == {"defence:soon": (["They come after (seconds)"], [300], "Outpost Defence")}
        event.phase, event.left, event.taken = "on", 141.0, 0.37
        assert boxes(g)["defence:on"][:2] == (["Hold it (seconds)", "Taken by bandits (percent)"], [150, 30])
        event.phase = "won"
        assert boxes(g) == {}
        g.server.world.world_events = kept


def test_the_time_left():
    class Event:
        word, phase, left, taken = "defence", "soon", 900.0, 0.0
    with Started(ALTA_HUD_BOXES="mission,left", ALTA_TIP_WIDGET="rows", **HUD) as g:
        kept, event = getattr(g.server.world, "world_events", None), Event()
        g.server.world.world_events = type("Hub", (), {"events": [event]})()
        assert boxes(g)["defence:soon"][:2] == (["Seconds until they come"], [890]), "never full: a full row gets the tick"
        event.left = 600.0
        assert boxes(g)["defence:soon"][:2] == (["Seconds until they come"], [600])
        event.phase, event.left, event.taken = "on", 141.0, 0.37
        assert boxes(g)["defence:on"][:2] == (["Seconds left to hold", "Taken by bandits (percent)"], [150, 30])
        g.play(seconds=1.5)
        assert producer.ANNOUNCED.get(32617) == "Seconds left to hold"
        event.left = 0.0
        assert boxes(g)["defence:on"][1] == [0, 30]
        g.server.world.world_events = kept
        good(g)
    os.environ["ALTA_HUD_BOXES"] = "left"
    try:
        assert B.words() == frozenset(), "alone it asks for nothing"
        os.environ["ALTA_HUD_BOXES"] = "1"
        assert B.words() == {"job", "mission"}, "1 means what it meant"
    finally:
        del os.environ["ALTA_HUD_BOXES"]


def test_boxes_off():
    with Started(ALTA_TIP_WIDGET="rows", ALTA_JOBS="1", **HUD) as g:
        g.server.jobs.current = Job()
        assert B._now is None and tip_widget.pin_level() == "" and tip_widget.pinned() == []
        given = []
        assert B.with_boxes(given, 4) is given
        g.server.jobs.current = None


def lines_of(g):
    from tests.test_red_message import Read, rows
    return Read(rows(g)[1][-3 if len(red_message._now.lines) == 2 else -2]["custom_data"][red_message.EACH_STATE]).copies()


def test_a_calm_line():
    forget()
    good_news, error = "You have everything for: Axe", sim.ADIC_RECORDS[red_message.ERROR]
    with Started(ALTA_CALM_LINES="1", **HUD) as g:
        assert R.type_of(good_news, 1468) == 3024 and R.type_of("Out of ammo", 1468) == 1468
        assert red_message.say(good_news) and red_message.say("Out of ammo")
        told = lines_of(g)
        assert [t[2] for t in told] == [sim.ADIC_RECORDS[3024], error] and told[0][1][1] == good_news
    forget()
    with Started(**HUD) as g:
        assert red_message.say(good_news)
        told = lines_of(g)
        assert [t[2] for t in told] == [error]
    forget()


def shown():
    now = hud_status._now
    return next((t for t, n in hud_status._numbers.items() if n == now.active), None)


def test_the_banners_rules():
    from ds.world.build_menu import HINT_KEYS
    dead = "The bandits here are dead: the chest can be opened."
    for on in (True, False):
        forget()
        with Started(**({"ALTA_BANNER_RULES": "1"} if on else {}), **HUD) as g:
            g.play(seconds=8.0)
            lines = chat.Lines()
            lines.append(dead)
            assert [x.text for x in red_message._now.lines] == (["All the bandits here are dead"] if on else [])
            assert (shown() == "All the bandits here are dead") is not on
            g.play(seconds=12.0)
            assert hud_status.hint(HINT_KEYS) and shown() == hud_status.plain(HINT_KEYS)
            R.gone(HINT_KEYS)
            assert (shown() is None) is on
            g.play(seconds=12.0)
            assert hud_status._now.say("Log dropped") and shown() == "Log dropped"
            hud_status.hint("Bandaging...")
            g.play(seconds=1.0)
            assert (shown() == "Bandaging...") is on
            good(g)


ALL = {"ALTA_SUBZONES": "1", "ALTA_LAND_ALERT": "1", "ALTA_MUSIC_MORE": "zone", "ALTA_HURT_MARKS": "1", "ALTA_TRACK_RECIPE": "1", "ALTA_HUD_BOXES": "1",
       "ALTA_CALM_LINES": "1", "ALTA_BANNER_RULES": "1"}


def test_with_the_whole_start_file():
    """Every switch of this work beside all that the start file sets: nothing fails, and what the body costs."""
    size = {}
    for name, more in (("without", {}), ("with", ALL)):
        forget()
        with Started(**{**switches(), **more}) as g:
            g.play(seconds=3.0)
            if more:
                click(g, AXE, 1)
            g.server.jobs.current = Job()
            g.play(seconds=2.0)
            entity = g.server.world.producer.entities[3]
            entity.ds_lost()
            size[name] = entity.ds_data(60_000).num_bits
            g.server.jobs.current = None
            good(g)
    print("    the body's scripts whole, once:", size, "bits")
    forget()


if __name__ == "__main__":
    from tests.support import run
    run(globals())
