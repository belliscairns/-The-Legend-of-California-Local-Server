"""Who bleeds out and does not move holds still (ds/world/downed.py lies_still, ALTA_DOWNED_REST).

The owner's note 21 of 26 December ("dead animation replaying leg moving when still"). Whether the body moves its legs at rest without this is
NOT proven (see lies_still). What is proven offline, and tested here too: with ALTA_DOWNED_STILL the body's scripts go out for the fall
and for the crawl, as long as F (Give Up) is not pressed and no window is opened. Each press of F, each letting go and each window is
one message more (a short tap on F: one for both). No other of the game's 91 buttons sends while they kneel. A largest health that
changes while they are down (comfort, something worn) is not a key either: it was one more,
and now waits for the next message (downed.largest_waits). What else can send is listed in downed.still; "nothing else" is not claimed.
A stand-in game plays with the switches of all the start files, in the order of run_server.bat (fall below): the player falls, the
ragdoll lies, the body gets up on its knees, rests, crawls on, rests, and is helped up. Looked at: the pose in every place of the body,
and whether the body is switched over to it.
What only the game can show is not tested here: whether its body holds still, and that it goes on crawling after the rest.
Standalone: `python tests/test_downed_rest.py [test_name ...]`."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ds.world import downed as D, looks, producer as P  # noqa: E402
from tests import test_fall_ends_all as T  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_fall_ends_all import FORWARD, word  # noqa: E402

REST = D.still_pose(0.0)[0]


def last_start_file() -> dict:
    """The switches of switches/swarm17_switches.bat, the start file that run_server.bat calls last of all. T.start_switches reads it
    too since 28 December 2026, so this changes nothing any more; it stays so that this file does not lean on that."""
    path = T.ROOT / "switches" / "swarm17_switches.bat"
    found = dict(re.findall(r'^set "(ALTA_\w+)=([^"]*)"', path.read_text(encoding="utf-8"), re.M)) if path.exists() else {}
    return {k: v for k, v in found.items() if "SAVE" not in k and "%" not in v}


def fall(**more):
    """T.fall with the switches of ALL the start files; what a test asks for itself comes last."""
    return T.fall(**{**last_start_file(), **more})


def rests(steps, **more):
    """A fall and `seconds` of keys pressed and let go, then each of `steps`: (seconds, keys...), or a function of the server and then 0.4 s.
    -> for the fall and for each step: (the pose in every place that went out: None or (clip, how far), what the body was told each time:
    (is it switched over to the server's pose, Character_State))."""
    real, poses, told, out = (P.encode_movement_bucket, P.encode_ds_data), [], [], []

    def place(where, *args, **kw):
        if "teleport_index" in kw:
            poses.append(kw.get("pose"))
        return real[0](where, *args, **kw)

    def data(instances, mode, *args, **kw):
        rows = {net: st for _i, net, st in instances}
        if 225 in rows:
            body = rows[looks.BODY_SCRIPT]
            posed = bool(body["branch_value"] >> looks.MALE_BIT & 1) == bool(body["var_values"][looks.IS_MALE_VARIABLE])
            told.append((posed, word(rows[9]["var_values"][D.CHARACTER_STATE])))
        return real[1](instances, mode, *args, **kw)

    def then(server, go, _told, _out):
        out.append((list(poses), list(told)))
        for step in steps:
            del poses[:], told[:]
            if callable(step):
                step(server)
                step = 0.4,
            go(step[0], *step[1:])
            out.append((list(poses), list(told)))
    falls = D.Downed.fall

    def fell(me, now=None):
        del poses[:], told[:]                                # what the standing body was given is not asked here
        return falls(me, now)
    P.encode_movement_bucket, P.encode_ds_data, D.Downed.fall = place, data, fell
    try:
        fall(then=then, **more)
    finally:
        (P.encode_movement_bucket, P.encode_ds_data), D.Downed.fall = real, falls
    return out


def clips(poses):
    return {p[0] if p else None for p in poses}


def test_at_rest_the_body_kneels_and_crawling_it_does_not():
    down, rest, crawl, again, up, stands = rests([(2.0,), (1.0, FORWARD), (2.0,), lambda server: server.health.restore(), (3.0,)],
                                                 seconds=5.5, ALTA_DOWNED_REST="1")
    # the ragdoll, the getting up and the crawl are the game's own: a pose there would cut them off
    assert not down[0] and down[1] == [(False, "Knockdown"), (False, "Crawl")], down
    assert clips(rest[0]) == {REST} and len(rest[0]) > 30, rest[0][:3]
    assert rest[1] == [(True, "Crawl")], ("switched over once and nothing else told", rest[1])
    far = [p[1] for p in rest[0]]
    assert any(0.0 < b - a < 0.1 for a, b in zip(far, far[1:])) and all(0.0 <= f < 1.0 for f in far), "the clip goes on"
    assert not crawl[0][3:] and crawl[1] == [(False, "Crawl")], ("the first key gives the body back to the game", crawl)
    assert clips(again[0]) == {REST} and again[1] == [(True, "Crawl")], again
    assert REST not in clips(up[0]) and up[1] and not any(posed for posed, _w in up[1]), ("getting up is the game's own", up)
    assert stands[0] and REST not in clips(stands[0]) and stands[1][-1] == (True, "Locomotion"), stands[1]
    print("bleeding out and not moving: the kneeling pose; crawling, helped up: the game's own: OK")


def test_the_getting_up_is_not_cut_off():
    """No key from the fall on: the ragdoll 3 s, the getting up 3 s, only then the pose."""
    when = []
    real = D.still_pose
    D.still_pose = lambda now: when.append(now) or real(now)
    fell = []
    keep = D.Downed.fall
    D.Downed.fall = lambda me, now=None: fell.append(me.clock()) or keep(me, now)
    try:
        fall(seconds=0.7, then=lambda server, go, told, out: go(8.0), ALTA_DOWNED_REST="1")
    finally:
        D.still_pose, D.Downed.fall = real, keep
    first = when[0] - fell[0]
    assert D.KNOCKED_SECONDS + D.ON_KNEES_SECONDS <= first < D.KNOCKED_SECONDS + D.ON_KNEES_SECONDS + 1.0, first
    print("the first pose comes %.1f s after the fall: OK" % first)


def test_who_is_dead_gets_no_pose():
    dead, = rests([], seconds=7.0, dead=True, ALTA_DOWNED_REST="1")
    assert not dead[0] and dead[1] and all(told == (False, "Dead") for told in dead[1]), dead


def test_the_fall_of_the_note_is_told_twice_and_no_more():
    """As in the log of the note: running, down, the key held on for a moment, the chat opened 6.6 s after the fall and typed into, a few
    steps of crawling. F (Give Up) was not pressed in that fall and no window was opened. The body's scripts go out for the fall and for
    the crawl. Without ALTA_DOWNED_STILL they go out again and again. What a tap on F costs: the next test."""
    chat = 30

    def told_with(**more):
        seen = []

        def then(_server, go, told, out):
            fell = told[-1][0] - out["told"][-1][0]
            go(5.9)
            go(0.1, chat)
            go(9.0)
            go(1.0, FORWARD)
            go(1.0)
            seen.extend((round(t - fell, 1), w["Character_State"]) for t, w in told if t > fell)
        fall(keys=(FORWARD, T.SHIFT), held=1.0, seconds=0.7, then=then, **more)
        return seen
    seen = told_with()
    assert [w for _t, w in seen] == ["Knockdown", "Crawl"], seen
    before = told_with(ALTA_DOWNED_STILL="0")
    assert len(before) > 10 and any(6.5 < t < 7.0 for t, _w in before), before
    print("the fall of the note: %d messages, without ALTA_DOWNED_STILL %d: OK" % (len(seen), len(before)))


BODY = (D.ANIMATION, D.MOVER, D.CAMERA, D.SCREEN)              # the body's own scripts: what downed.live_state sets
HEALTH = 34                                                    # DR_Component_Health: what the health bar follows (health.component_values)


def plain(value):
    """A state as plain numbers and words, so that two messages can be compared."""
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if hasattr(value, "__dict__"):
        return type(value).__name__, plain(vars(value))
    return value


def bodies(steps, keys=(), **more):
    """A fall with the switches of the start files, `keys` held from 0.3 s before it to 0.7 s after it, then each of `steps`: (seconds,
    keys...), or a function of the server and then 0.4 s.
    -> every message with the body's scripts from the fall on: (seconds since the fall, its words, {script: its state} of BODY, the bar
    and the health)."""
    real, sent, got = P.encode_ds_data, [], []

    def data(instances, mode, *args, **kw):
        if any(net == D.CAMERA for _i, net, _st in instances):
            sent.append({net: plain(st) for _i, net, st in instances if net in BODY or net in (D.NUMBER, HEALTH)})
        return real(instances, mode, *args, **kw)

    def then(server, go, told, out):
        fell = told[-1][0] - out["told"][-1][0]
        for step in steps:
            if callable(step):
                step(server)
                step = 0.4,
            go(step[0], *step[1:])
        assert len(told) == len(sent), (len(told), len(sent))
        got.extend((round(t - fell, 2), words, rows) for (t, words), rows in zip(told, sent) if t > fell)
    P.encode_ds_data = data
    try:
        fall(keys=keys, seconds=0.7, then=then, **more)
    finally:
        P.encode_ds_data = real
    return got


def ring(rows) -> bool:
    """Is the ring of Give Up on in this message?"""
    bar = rows[D.NUMBER]
    return bool(bar["branch_value"] & D.HOLDING_BITS) and D.HOLD in bar["var_values"]


def test_a_tap_on_give_up_is_told_twice_and_says_nothing_new_of_the_body():
    """As in the log of the owner's run 232043, which had ALTA_DOWNED_STILL=1: F down 1.24 s after the fall and up 0.44 s later, while the
    ragdoll lies; here once more on the knees. Each press and each letting go sends all of the body's scripts, because the ring of Give
    Up is one of them. So "the fall and the crawl and no more" holds only while F is left alone. In such a message the body's own four
    scripts say what they said before. Whether the game's fallen body starts again at it only the game can show."""
    give_up = D.GIVE_UP
    got = bodies([(0.54,), (0.44, give_up), (2.5,), (0.3, give_up), (1.0,)])
    when = [t for t, _w, _r in got]
    assert [w["Character_State"] for _t, w, _r in got] == ["Knockdown", "Knockdown", "Knockdown", "Crawl", "Crawl", "Crawl"], \
        [(t, w["Character_State"]) for t, w, _r in got]
    assert when[0] < 0.5 and 1.24 <= when[1] < 1.68 <= when[2] < 2.3 and abs(when[3] - D.KNOCKED_SECONDS) < 0.1 < 3.7 < when[4] < when[5], when
    assert [ring(rows) for _t, _w, rows in got] == [False, True, False, False, True, False], "the ring comes with the key and goes with it"
    for n in (1, 2, 4, 5):                                   # the messages of F
        assert all(got[n][2][net] == got[n - 1][2][net] for net in BODY), ("F changed what the body itself is told", when[n])
    assert got[3][2][D.ANIMATION] != got[2][2][D.ANIMATION], "the check above sees a change: the crawl is one"
    tap = when[1], when[2]
    # F that was down since before the fall is not Give Up until it was let go: nothing goes out for it, nor for the letting go
    got = bodies([(1.0,), (0.3, give_up), (2.0,)], keys=(give_up,))
    when = [t for t, _w, _r in got]
    assert [w["Character_State"] for _t, w, _r in got] == ["Knockdown", "Knockdown", "Knockdown", "Crawl"], [(t, w["Character_State"]) for t, w, _r in got]
    assert when[1] >= 1.7 and [ring(rows) for _t, _w, rows in got] == [False, True, False, False], when
    # a short tap can cost ONE: the press and the letting go have both come before the server writes its message, and it has no ring.
    # 0.13 s in the ragdoll (1.2 s after the fall), 0.07 s on the knees (4.4 s); 0.13 s on the knees costs two again
    got = bodies([(0.5,), (0.13, give_up), (3.07,), (0.07, give_up), (1.2,), (0.13, give_up), (1.0,)])
    short = [(w["Character_State"], ring(rows)) for _t, w, rows in got]
    assert short == [("Knockdown", False), ("Knockdown", False), ("Crawl", False), ("Crawl", False), ("Crawl", True), ("Crawl", False)], \
        [(t, w["Character_State"], ring(rows)) for t, w, rows in got]
    assert 1.2 < got[1][0] < 1.7 and 4.4 < got[3][0] < 4.8, [t for t, _w, _r in got]
    for n in (1, 3, 4, 5):
        assert all(got[n][2][net] == got[n - 1][2][net] for net in BODY), ("F changed what the body itself is told", got[n][0])
    print("a tap on F while down: two messages more, at %.2f and %.2f s; the body's own scripts say the same in them: OK" % tap)
    print("a short tap on F (0.13 s in the ragdoll, 0.07 s on the knees): one message, at %.2f and %.2f s, without the ring: OK"
          % (got[1][0], got[3][0]))


def test_a_window_that_opens_or_shuts_is_told_once():
    """The other thing that is not held back: a window has to be shown. The inventory is opened on the knees and shut again."""
    inventory = 27                                           # IA_Inventory, ds/world/input_actions.json
    got = bodies([(2.8,), (0.2, inventory), (1.0,), (0.2, inventory), (1.0,)])
    assert [w["Character_State"] for _t, w, _r in got] == ["Knockdown", "Crawl", "Crawl", "Crawl"], [(t, w["Character_State"]) for t, w, _r in got]
    for n in (2, 3):
        assert got[n][2][D.ANIMATION] == got[n - 1][2][D.ANIMATION], "the window changed what script 9 says"
    print("a window opened and shut while down: one message each: OK")


# READ ds/world/input_actions.json: IA_Inventory, IA_Map, IA_Crafting, IA_Character, IA_Challenges_Personal, IA_Challenges_Party, IA_Social,
# IA_PrimaryPanels (Tab). Each opens a window of the server's. 44: IA_CloseAll (panels.CLOSE_ALL)
WINDOW_KEYS, CLOSE_ALL = (27, 28, 32, 33, 35, 36, 42, 53), 44
TAP = 0.13                                                     # a finger's tap


def test_no_other_key_sends_while_kneeling():
    """downed.still: "no other key". Each of the game's 91 buttons is tapped once while the body kneels and bleeds out, with the switches
    of all the start files. The 82 that are neither F (Give Up) nor the key of a window are tapped one after the other in ONE fall,
    0.4 s apart: not one message with the body's scripts goes out. This fails when another key starts to send.
    Then, in the same fall, the test shows that it would have seen one: F sends, and each of the eight window keys sends.
    Not tested: the same while the ragdoll lies (3 s are too short for 82 taps), and each key in a fall of its own: a key that sends
    only when no other was tapped before it would be missed. Both were done once with a probe at the recheck of 28 December 2026: the
    same nine keys sent and no other."""
    import json
    actions = json.loads((T.ROOT / "ds" / "world" / "input_actions.json").read_text(encoding="utf-8"))["actions"]
    names = {int(number): name for number, name in actions.items()}
    assert sorted(names) == list(range(91)), "the game's buttons: a new one is to be tapped too"
    assert names[D.GIVE_UP] == "IA_Interact" and names[CLOSE_ALL] == "IA_CloseAll" and names[WINDOW_KEYS[0]] == "IA_Inventory"
    quiet = [b for b in sorted(names) if b != D.GIVE_UP and b not in WINDOW_KEYS]
    assert len(quiet) == 82
    seen = {}

    def then(server, go, told, out):
        fell = told[-1][0] - out["told"][-1][0]

        def tap(button, wait):
            """-> the messages with the body's scripts from this tap until `wait` s after it: [(seconds since the fall, its word)]"""
            before = len(told)
            go(TAP, button)
            go(wait)
            return [(round(t - fell, 2), w["Character_State"]) for t, w in told[before:]]
        go(3.7)                                              # 4.4 s after the fall: up on the knees
        seen["before"] = [w["Character_State"] for t, w in told if t > fell]
        seen["loud"] = [(b, names[b], sent) for b in quiet for sent in [tap(b, 0.4)] if sent]
        seen["late"] = tap(quiet[-1], 1.5)                   # a window that takes its time would show here (the Company window: 0.9 s)
        seen["kneels"] = server.health.downed.phase == D.BLEEDING and not server.health.downed.knocked
        seen["F"] = tap(D.GIVE_UP, 0.6)
        seen["windows"] = {}
        for key in WINDOW_KEYS:
            seen["windows"][key] = tap(key, 1.5)
            seen["shut"] = tap(CLOSE_ALL, 0.6)
        seen["still down"] = server.health.downed.phase == D.BLEEDING
    fall(seconds=0.7, then=then, ALTA_DOWNED_SECONDS="300")
    assert seen["before"] == ["Knockdown", "Crawl"], seen["before"]
    assert seen["loud"] == [] and seen["late"] == [], ("a key that is neither F nor a window's sent the body's scripts", seen["loud"], seen["late"])
    assert seen["kneels"] and seen["still down"], "they bled out on their knees all the time"
    assert len(seen["F"]) == 2, ("the test is not deaf: F sends", seen["F"])
    silent = [(key, names[key]) for key, sent in seen["windows"].items() if not sent]
    assert not silent and seen["shut"], ("and so does each key of a window", silent, seen["shut"])
    print("82 buttons tapped on the knees: no message; F: %d; the 8 window keys: %s: OK"
          % (len(seen["F"]), [len(sent) for sent in seen["windows"].values()]))


def largest(rows) -> float:
    """The largest health this message tells the game."""
    from ds.world import health as H
    state, mark = rows[HEALTH], H.PlayerHealth(7777.0, 1.0)
    told = {state["var_values"][k] for k, v in H.component_values(state["var_members"], mark).items() if v == 7777.0}
    assert len(told) == 1, told
    return told.pop()


def test_a_largest_health_that_changes_while_down_waits_for_the_next_message():
    """Not a key and not a window: Well Rested, got a moment before the fall, runs out 5 s after it, on the knees, and the largest health
    goes back by what the comfort gave. That alone sent all of the body's scripts once more (the third message below, with
    downed.largest_waits taken out in memory). Now it waits: the fall and the crawl, and the first message after they are up has it."""
    from ds.world import health as H, rest
    real, seen = H.PlayerHealth.damage, {}

    def damage(me, amount, why, now=None):
        if why == "test" and "base" not in seen:             # the blow of T.fall
            comfort = rest.now()
            assert comfort is not None, "no comfort with the start files: this test would show nothing"
            seen["base"] = me.maximum
            comfort.rested(next(iter(rest.BEDS)), 5.0)
            seen["rested"], amount = me.maximum, max(amount, me.current + 1.0)
        return real(me, amount, why, now)

    def played():
        seen.clear()
        H.PlayerHealth.damage = damage
        try:
            got = bodies([(6.0,), lambda server: seen.update(down=server.health.maximum), (1.0,),
                          lambda server: server.health.restore(), (2.0,)], ALTA_DOWNED_SECONDS="300")
        finally:
            H.PlayerHealth.damage = real
        assert seen["rested"] > seen["base"] == seen["down"], ("Well Rested did not run out while down", seen)
        down = [(t, w["Character_State"], largest(rows)) for t, w, rows in got if w["Character_State"] in ("Knockdown", "Crawl")]
        return down, [largest(rows) for _t, w, rows in got if w["Character_State"] not in ("Knockdown", "Crawl")]
    down, up = played()
    assert [(w, most) for _t, w, most in down] == [("Knockdown", seen["rested"]), ("Crawl", seen["rested"])], down
    assert up and up[0] == seen["base"], ("up again the game is told the largest health that waited", up)
    held, waits = (seen["rested"], seen["base"]), D.largest_waits
    D.largest_waits = lambda health: None
    try:
        down, up = played()
    finally:
        D.largest_waits = waits
    assert [(w, most) for _t, w, most in down] == [("Knockdown", held[0]), ("Crawl", held[0]), ("Crawl", held[1])], down
    assert 5.0 < down[2][0] < 6.0, down
    print("the largest health went from %g to %g while down: two messages, not three (the third came %.2f s after the fall): OK"
          % (held + (down[2][0],)))


def test_off_nothing_changes():
    """Without the switch: no place and no word goes out while somebody bleeds out at rest, as before."""
    down, rest = rests([(3.0,)], seconds=7.0)
    assert not rest[0] and not rest[1], rest
    print("off by default: nothing goes out at rest: OK")


if __name__ == "__main__":
    run(globals(), sort=False, end="all passed")
