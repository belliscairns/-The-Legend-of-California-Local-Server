"""Bug 39: the pole showed no movement and no lure at a cast. Played through in the whole server with the switches the owner plays
with (every start file of switches/ in its order), so the game's own keys: hold right, then left click.
Standalone: `python tests/test_fishing_cast.py [part of a name]`."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_fishing_play import AIM, BAIT, FIRE, POLE, SHORE, Play  # noqa: E402
from ds.world import chat, fishing, producer, spawns, weapons  # noqa: E402

FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "switches")
ARMS = "ALTA_FISHING_CAST"
OURS = {18700, 18701, 18702, 18703, 18704, 18705, 18706}


def owners() -> dict:
    """Every fishing switch as the start files leave it, the later one wins (what run_server.bat does)."""
    out: dict = {}

    def read(name):
        for line in open(os.path.join(FOLDER, name), encoding="utf-8", errors="replace"):
            call = re.match(r'(?i)^\s*call\s+"?(?:%~dp0)?(?:switches\\)?([\w.]+\.bat)', line)
            one = re.match(r'(?i)^\s*set\s+"(ALTA_\w*FISH\w*)=([^"]*)"', line)
            if call and os.path.exists(os.path.join(FOLDER, call.group(1))):
                read(call.group(1))
            elif one:
                out[one.group(1)] = one.group(2)
    names = os.listdir(FOLDER)
    for part in ("base", "swarm13", "swarm14", "swarm15", "round2", "playtest"):
        for name in names:
            if name.startswith(part):
                read(name)
    assert out["ALTA_FISHING_GAME_KEYS"] == out["ALTA_FISHING_BOBBER"] == out["ALTA_FISHING_ARMS"] == "1", out
    return {k: v for k, v in out.items() if k != ARMS}


def play(**more):
    return Play(**{**owners(), "ALTA_GUN_ARMS": "1", **more})


def wind(p, seconds):
    p.g.play(AIM, seconds=seconds)


def throw(p, seconds=1.5):
    wind(p, seconds)
    p.g.play(AIM, FIRE, seconds=0.13)


def shown_of(p):
    """fishing._Shown behind the bars' and the held fish's own looks."""
    seen, todo = set(), [p.f.show]
    while todo:
        one = todo.pop()
        if isinstance(one, fishing._Shown):
            return one
        if id(one) in seen:
            continue
        seen.add(id(one))
        for cell in getattr(one, "__closure__", None) or ():
            if callable(cell.cell_contents):
                todo.append(cell.cell_contents)
    raise AssertionError("nothing shows the line")


def spy(p):
    """Every (part 333 or None, HandState's number) the body is sent with, and every pole the game is sent."""
    from ds.world import body_anim, fishing_cast
    arms, told, poles = p.hands.fishing_arms, [], []
    real, items = arms.with_pose, p.hands.item_instances

    def pose(rows, body, frame):
        out = real(rows, body, frame)
        word = next(s for _i, net, s in out if net == 9)["var_values"].get(body_anim.VAR["HandState"])
        told.append((frame, next((s for _i, net, s in out if net == fishing_cast.PART), None), getattr(word, "number", word)))
        return out

    def item(entity, key, body):
        out = items(entity, key, body)
        if key == POLE:
            poles.append(out)
        return out
    arms.with_pose, p.hands.item_instances = pose, item
    return told, poles


def test_the_lure_is_seen_from_the_rod_to_where_it_comes_down():
    """No new switch: ALTA_FISHING_BOBBER, which the owner has on, hid it until it lay in the water."""
    with play() as p:
        shown, many = shown_of(p), len(p.world.things)
        for yaw, wet in ((0.0, False), (180.0, True)):   # inland, as in the owner's game; then the sea
            p.stand(*SHORE)
            p.look(yaw)
            throw(p)
            assert p.phase == "flying", (p.phase, p.banners[-3:])
            cast, seen = p.f.cast, []
            while p.phase == "flying":
                p.g.play(seconds=0.05)
                if p.phase == "flying":
                    assert shown.number in p.world.things, "no lure in the air"
                    seen.append(tuple(p.world.things[shown.number].entity.position))
            x, y, z = p.world.player.position
            assert len(set(seen)) >= 5, seen
            assert abs(seen[0][0] - x) < 700 and max(s[2] for s in seen) > z + 50, (seen[0], "from the head, in an arc")
            out = [abs(s[0] - x) for s in seen]
            assert out == sorted(out) and out[-1] > cast.start * 0.8, out
            if wet:
                assert p.phase == "waiting"
                p.g.play(seconds=0.3)
                assert p.world.things[shown.number].entity.position == (*cast.at, 0.0)
            else:
                assert p.f.cast is None and shown.number is None and len(p.world.things) == many, "READ [133]: it goes"
        p.f.stop()
        p.g.play(seconds=0.5)
        assert shown.number is None and not OURS & set(producer.ANNOUNCED)
        p.well()


def test_the_words_when_a_cast_is_not_possible():
    with play() as p:
        how = "Hold right click to wind up, then left click to cast"
        assert how in p.banners, ("the pole came into the hand", p.banners)
        del p.banners[:]
        p.click(FIRE)                                    # no wind-up
        assert p.f.cast is None and p.banners == [how], p.banners
        p.look(0.0)                                      # inland
        throw(p)
        assert p.until(lambda: p.f.cast is None, 5)
        p.g.play(seconds=0.2)
        assert p.banners[-1] == "No water there! Face it, hold right click, then left click", p.banners
        p.look(180.0)
        x = SHORE[0]
        while not all(p.f.place.wet(x - far, SHORE[1]) for far in range(100, 900, 100)):
            x -= 100.0
        p.stand(x, SHORE[1])                             # at the edge: the water begins under the rod
        p.g.play(seconds=2.0)
        throw(p, 0.4)
        assert p.until(lambda: p.f.cast is None, 5)
        p.g.play(seconds=0.2)
        assert p.banners[-1] == "Too close! Hold right click longer, then left click", p.banners
        assert p.g.bag()[BAIT] == 5
        assert not any("left click to cast" in text and "right click" not in text for text in p.banners), p.banners
        p.well()
    assert all(len(short) <= 60 for _p, short in chat.HINTS)
    for said in ("Something pulls back! Reel it in: keep the left mouse button down.",
                 "Something hangs on the hook. Reel it in: keep the left mouse button down."):
        assert chat.hint_for(said) == "Hold left click to reel it in"


def test_off_the_same_scripts_go_out():
    with play() as p:
        told, poles = spy(p)
        throw(p)
        assert p.until(lambda: p.phase == "waiting", 5)
        assert told and all(part is None for _f, part, _w in told)
        assert poles and all(1147 not in [i["script"] for i in rows] for rows in poles)
        assert 18706 not in producer.ANNOUNCED


def test_the_arms_wind_up_throw_and_reel():
    from ds.world import fishing_cast as C
    with play(**{ARMS: "arms"}) as p:
        told, poles = spy(p)
        slot = p.hands.slot
        wind(p, 1.7)
        rows = [(f, s["var_values"]) for f, s, _w in told if s]
        assert rows, "nothing told the arms that he winds up"
        first = rows[0][1][C.POWER]
        most = fishing.data()["poles"][POLE]["power_time"]
        assert first.target == 1.0 and abs(first.rate - 1.0 / most) < 1e-6 and all(v[C.POWER] == first for _f, v in rows)
        now = told[-1][0]
        assert abs(first.value(now) - p.f.power) < 0.15 or abs(first.value(p.world.producer.frame_index) - p.f.power) < 0.15
        source = p.hands.entity[slot], C.ROOT_AT
        assert all(s["link"][1:] == (source, source) and s["branch_value"] == 0b11000000 for _f, s, _w in told if s)
        assert all(any(i["id"] == C.ROOT_AT and i["script"] == C.ROOT for i in rows) for rows in poles), "the part's script is on the pole"
        del told[:]
        p.g.play(AIM, FIRE, seconds=0.13)                # the throw
        p.g.play(seconds=0.3)
        assert p.phase == "flying"
        thrown = [(s["var_values"], w) for _f, s, w in told if s and w == 18701]
        assert thrown, [w for _f, _s, w in told]
        power = thrown[-1][0][C.POWER]
        assert power.value(10 ** 6) == power.start == p.f.cast.power > 0.4, "READ: over 0.01 and standing still, or 'Hip' stays"
        assert p.until(lambda: p.phase == "waiting", 5)
        p.g.play(seconds=0.4)
        _f, part, word = told[-1]
        assert word == 18702 and part["var_values"][C.POWER].start == 0.0 and part["var_values"][C.PHASE] == 2.0
        assert p.until(lambda: p.phase == "biting", 30)
        del told[:]
        p.click(AIM)
        assert p.phase == "pulling" and p.f.cast.hooked
        p.f.cast.hooked.update(key="fish_trout" if "fish_trout" in fishing.data()["fish"] else next(iter(fishing.data()["fish"])),
                               fish=True, length=20.0)
        for _ in range(400):                             # the game's own way: hold to reel, let go when it is tight
            if p.f.cast is None:
                break
            p.g.play(*((FIRE,) if p.f.cast.tension < 0.6 else ()), seconds=0.25)
        parts = [(s["var_values"], w) for _f, s, w in told if s]
        lines = [v[C.LINE_IN] for v, _w in parts]
        assert {1.0, 2.0} <= set(lines), lines
        assert any(v[C.REEL].rate == 1.0 and v[C.REELS] for v, _w in parts), "the reel turns"
        assert p.f.over[2] == "caught", (p.f.over, p.banners[-3:])
        p.g.play(seconds=0.6)
        lines = [s["var_values"][C.LINE_IN] for _f, s, _w in told if s]
        assert [n for k, n in enumerate(lines) if not k or lines[k - 1] != n][-3:] == [3.0, 4.0, 5.0], lines
        p.g.play(seconds=2.5)
        assert p.f.cast is None and told[-1][1] is None, "afterwards the part is gone"
        assert not OURS & set(producer.ANNOUNCED)
        p.well()


def test_an_empty_hook_and_a_snapped_line_have_their_own_end():
    with play(**{ARMS: "1"}) as p:
        told, _poles = spy(p)
        throw(p)
        assert p.until(lambda: p.phase == "waiting", 5)
        p.click(AIM)                                     # nothing bit
        assert p.until(lambda: p.f.cast is None, 20)
        p.g.play(seconds=0.5)
        assert told[-1][2] == 18704 and producer.ANNOUNCED[18704] == "FishingLineInCancel", told[-1]
        p.g.play(seconds=1.5)
        assert told[-1][1] is None and 18704 not in producer.ANNOUNCED
        throw(p)
        assert p.until(lambda: p.phase == "waiting", 5)
        p.look(0.0)                                      # looks away: it snaps
        p.g.play(seconds=0.3)
        assert p.f.cast is None and told[-1][2] == 18705 and producer.ANNOUNCED[18705] == "FishingLineSnapped", told[-1]
        p.g.play(seconds=1.0)
        assert told[-1][1] is None and not OURS & set(producer.ANNOUNCED)
        p.well()


def test_the_line_hangs_between_the_rod_and_the_bobber():
    from ds.world import fishing_cast as C
    with play(**{ARMS: "arms,line"}) as p:
        shown = shown_of(p)
        _told, poles = spy(p)
        throw(p)
        p.g.play(seconds=0.3)
        assert p.phase == "flying" and not shown.failed
        row = p.world.things[shown.number].entity.ds_instances[-1]
        pole = p.hands.entity[p.hands.slot]
        assert row["script"] == 18706 and producer.ANNOUNCED[18706] == producer.ds_asset_id(C.BOBBER_PATH)
        assert row["state"]["link"][1:] == ((pole, C.ROOT_AT),) * 2
        fits = C_fits(row["state"])
        assert (fits[C.B_MESH].entity, fits[C.B_MESH].instance, fits[C.B_MESH].node) == (shown.number, row["id"], 2)
        gun = next(i for i in poles[-1] if i["script"] == 69)["state"]
        assert gun["branch_value"] & C.G_GIVES
        mesh = C_fits(gun)[C.G_MESH]
        assert (mesh.entity, mesh.instance, mesh.node) == (p.hands.mesh_owner, p.hands.mesh_instance, weapons.MESH_STATE)
        assert spawns.encode_ds_payload([row]).num_bits > 100
        assert p.until(lambda: p.phase == "waiting", 5)
        p.f.stop()
        p.g.play(seconds=0.5)
        assert shown.number is None and not OURS & set(producer.ANNOUNCED)
        p.well()


def C_fits(state):
    from ds.world.script_state import fitting_values
    return fitting_values(state)


if __name__ == "__main__":
    import traceback
    part, wrong = (sys.argv[1:] or [""])[0], 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and part in name:
            try:
                test(); print("ok", name, flush=True)
            except Exception:  # noqa: BLE001
                wrong += 1
                print("WRONG", name); traceback.print_exc(limit=4)
    print("all right" if not wrong else f"{wrong} wrong")
    sys.exit(bool(wrong))
