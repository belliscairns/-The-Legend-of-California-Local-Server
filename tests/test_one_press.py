"""One press of F is used by one part, and it is for the thing he looks at (28 December 2026: the owner's notes 73 and 79, rows B and F).

MEASURED in his play of that day (logs/respond-20261228-154851/events.txt):
  16:09:25.510  a dead man was searched, and at .517 the same press showed the red line "This land is not known to the server yet";
                the body was 249 units from the reckoned head, so it had no button, and it was searched at once, without its 0.5 s
  15:54:30.310  he looked straight at one sack from 265 units (no button), and the sack beside it opened
  16:11:58.148  the body had its button, but the press came in the first input after a report of his place: the head was reckoned
                68 units too far ahead in that one input, and the press found nothing
  16:19:36.751  F with the back to the stable keeper, looking at the big sled from 4.1 m: the job window answered and the red line came
  16:19:38.612  F at the big sled was answered 0.76 s before the sled had its button
And what an independent review found in the first repair: a press without a button went to things whose own part refused it from there.
The whole server with a stand-in for the game; the stand-in's look is put into its inputs here. Standalone:
`python tests/test_one_press.py [part of a name]`. No game and no port."""
import logging
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds import switches as SW  # noqa: E402
from ds.world import job_window as JW, prompts as Q, shop_window as W  # noqa: E402
from tests.test_body_loot import dead  # noqa: E402
from tests.test_everything import switches  # noqa: E402 - also sets the size of a message as the start file does
from tests.test_trade_play import F, Started  # noqa: E402

# What the owner plays with, as far as F goes (switches\*.bat): the buttons, a tap counts, the body itself is searched.
OWNER = {**switches(), "ALTA_SAVE": "0", "ALTA_ZONE_ANIMALS": "0", "ALTA_BANDIT_CAMPS": "0", "ALTA_PROMPTS": "1", "ALTA_F_HOLD": "0",
         "ALTA_HOLD_COUNTS": "1", "ALTA_BODY_LOOT": "1", "ALTA_UNREAD_SAID": "1", "ALTA_GATHER": "1", "ALTA_JOBS": "1"}
AT_ONCE = {"ALTA_LOOT_WINDOW": "0", "ALTA_LOOT_PANEL": "0"}       # a box gives what it holds at once: then the backpack says which one opened


def look(g, pitch=0.0, yaw=0.0):
    """The stand-in's messages hold only buttons: where he looks is put in here (as tests/test_swarm13_together.py does)."""
    g.looks = (pitch, yaw)
    tracker = g.server.input_tracker
    if getattr(tracker, "with_look", False):
        return
    real, tracker.with_look = tracker.feed, True

    def feed(payload, bits):
        pkt, fresh, lines, err = real(payload, bits)
        for c in fresh:
            c["Input"].update(RotationPitch=int(g.looks[0] * 65536 / 360), RotationYaw=int(g.looks[1] * 65536 / 360))
        return pkt, fresh, lines, err
    tracker.feed = feed


def stand(g, number, far, aside=0.0):
    """He stands so that his head is `far` from this thing's dot, west of it, and looks `aside` degrees beside it. -> pitch, yaw"""
    w = g.server.world
    dx, dy, dz = Q.shown(w, number).place()
    z = w.things[number].place[2]
    flat = math.sqrt(far * far - (z + Q.HEAD - dz) ** 2)
    w.player.position = (dx - flat, dy, z)
    pitch, yaw = math.degrees(math.atan2(dz - z - Q.HEAD, flat)), aside
    look(g, pitch, yaw)
    return pitch, yaw


def away(g):
    """A direction in which nothing stands within 8 m: a press of F there is for a plant, if for anything. -> yaw"""
    w = g.server.world
    x, y, _ = w.player.position
    at = [math.degrees(math.atan2(t.place[1] - y, t.place[0] - x)) for t in w.things.values() if 1.0 < math.dist(t.place[:2], (x, y)) < 800.0]
    return max(range(-180, 180, 5), key=lambda yaw: min((abs((a - yaw + 180.0) % 360.0 - 180.0) for a in at), default=180.0))


def unread(g):
    """This land was not read: F for a plant gets the red line (ALTA_UNREAD_SAID). -> the list of where it was said"""
    g.server.gather.places = None
    return g.server.gather._unread_f


def clean(g):
    """No warning of the parts that are tried here. (The stand-in does not confirm every sound: "[SHOT] ... is not told" is its own.)"""
    bad = [x for x in g.faults.lines if any(word in x for word in ("PROMPT", "LOOT]", "GATHER", "JOB", "HOLD", "failed", "refused", "Traceback"))]
    assert not bad, bad


def heard(name):
    """The lines one of the server's parts writes, from now on."""
    lines, log = [], logging.getLogger(name)

    class Keep(logging.Handler):
        def emit(self, record):
            lines.append(record.getMessage())
    log.addHandler(Keep(logging.INFO))
    log.setLevel(logging.INFO)
    return lines


def test_the_sled_has_its_button_from_where_its_f_is_heard():
    """16:19:38.612 and 16:19:39.371. ALTA_SLED_BUTTON, off by itself: NOT SEEN in a game.
    The first test of the file: after a server without ALTA_BIG_SLED in the same run of Python the big sled cannot be put up
    (building.py's row for it stays in the shared data; tests/test_big_sled.py has only servers with the switch)."""
    from ds.world import big_sled as S
    from tests.test_company_ranch import Land
    assert "ALTA_SLED_BUTTON" in {row[0] for row in SW.SWITCHES} and Q.KINDS["sled"].heard == 355.0
    with Land(ALTA_BIG_SLED="1") as g:
        s, w = g.server, g.server.world
        n = g.put(S.KEY)
        aim, t = Q.aim(s), s.timber
        assert Q.shown(w, n).kind == "sled"
        x, y, z = w.things[n].place

        def from_here(flat):
            w.player.position = (x - flat, y, z)
            dx, dy, dz = Q.shown(w, n).place()
            ex, ey, ez = aim.eye()
            return math.degrees(math.atan2(dz - ez, math.hypot(dx - ex, dy - ey))), math.degrees(math.atan2(dy - ey, dx - ex))
        pitch, yaw = from_here(300.0)
        s.trade.yaw = s.commands.yaw = t.yaw = 0.0
        assert t.nearby_sled() == n, "its F is heard from here"
        assert not SW.on("ALTA_SLED_BUTTON") and aim.target(pitch, yaw) is None, "off: no button from 3 m, as before"
        aim.down = False
        aim.feed([], pitch, yaw, False), aim.done()
        assert aim.sign.at is None
        os.environ["ALTA_SLED_BUTTON"] = "1"
        assert aim.target(pitch, yaw) == n
        aim.feed([], pitch, yaw, False), aim.done()
        sign = w.producer.entities[aim.sign.number]
        assert aim.sign.at[0] == n and math.dist(sign.position, aim.eye()) <= Q.SEEN_AT + 1.0, "the game looks 200 units far for it"
        assert aim.target(pitch + 20.0, yaw) is None, "only when he looks at it"
        pitch, yaw = from_here(400.0)
        assert t.nearby_sled() is None and aim.target(pitch, yaw) is None, "not from farther than its F is heard"
        pitch, yaw = from_here(150.0)                    # near, the button is where it always was: before the dot
        aim.feed([], pitch, yaw, False), aim.done()
        sign = w.producer.entities[aim.sign.number]
        assert math.dist(sign.position, Q.shown(w, n).place()) <= Q.BEFORE + 4.0
        aim.sign.show(None)
        g.fine()


def aim_at(g, number):
    """He looks straight at this thing's dot from where he stands. -> pitch, yaw"""
    ex, ey, ez = Q.aim(g.server).eye()
    dx, dy, dz = Q.shown(g.server.world, number).place()
    look(g, math.degrees(math.atan2(dz - ez, math.hypot(dx - ex, dy - ey))), math.degrees(math.atan2(dy - ey, dx - ex)))
    return g.looks


def test_the_own_horse_aside_does_not_take_the_press_from_what_he_looks_at():
    """Found at the merge of 29 December 2026: from 3.3 m the sled and the shopkeeper have no button yet but hear F (355, 350), and a
    press went to the own horse, 1.8 m off beside the look."""
    from ds.world import timber as T
    from tests.test_big_sled import horse
    from tests.test_company_ranch import Land
    kept = {k: v for k, v in OWNER.items() if k != "ALTA_START_KIT"}

    def beside(g, stable, number, far):
        w, side = g.server.world, math.radians(14.0)
        x, y, z = w.things[number].place
        me = (x - far, y, z)
        w.player.position = me
        stable.follow(False)
        at = (me[0] + 180.0 * math.cos(side), me[1] + 180.0 * math.sin(side), z)
        stable._put(at)
        g.play(seconds=0.4)
        stable._put(at)                                  # it had a moment to walk
        w.player.position = me
        dot = Q.shown(w, number).place()
        look(g, math.degrees(math.atan2(dot[2] - z - Q.HEAD, dot[0] - me[0])), 0.0)
        aim = Q.aim(g.server)
        far, off = aim._from_the_head(Q.shown(w, stable.number).place(), *g.looks)
        assert far <= Q.REACH + Q.SLACK and Q.CONE < off < Q.CONE + Q.PRESS_WIDER, ("the horse alone would get the press", far, off)
        return aim
    with Land(**kept) as g:
        n = g.put(T.SLED)
        g.server.stable.needs_stables = lambda key: ""
        horse(g)
        aim = beside(g, g.server.stable, n, 330.0)
        assert aim.pressed_at(*g.looks) == n, (aim.pressed_at(*g.looks), n, g.server.stable.number)
        look(g, 0.0, 14.0)
        assert aim.pressed_at(*g.looks) == g.server.stable.number, "looking at the horse the press is the horse's"
    with Started(**{**kept, "ALTA_SPAWNS": "vendor_outpost+@650,2000,0", "ALTA_WILDLIFE": "0", "ALTA_BANDITS": "0", "ALTA_STAGECOACH": "0"}) as g:
        g.play(seconds=1.0)
        n = next(n for n in g.server.world.things if g.server.trade.shops.keeper(n) is not None)
        g.server.stable.needs_stables = lambda key: ""
        horse(g)
        aim = beside(g, g.server.stable, n, 330.0)
        assert aim.pressed_at(*g.looks) == n, (aim.pressed_at(*g.looks), n, g.server.stable.number)
    print("the own horse aside does not take the press from the sled or the shopkeeper 3.3 m ahead: OK")


def test_a_log_in_the_arms_goes_on_the_sled_he_looks_at():
    """Several logs lie about a sled that is being loaded. F with a log in the arms loads the sled; the press must not go to a log
    that lies there, for he cannot take a second one (then the sled was skipped and the log in his arms fell on the ground)."""
    from ds.world import big_sled as S, timber as T
    from tests.test_company_ranch import Land
    wood = "LootTable_ResourceNode_Wood_LogChunk"
    # the sled, how far it is, how far the other log, how many degrees aside, and whether he looks at that log: so near it would have the button
    for key, far, other_far, aside, down in ((T.SLED, 320.0, 135.0, 5.0, False), (S.KEY, 300.0, 130.0, 10.0, False), (T.SLED, 230.0, 110.0, 0.0, True)):
        with Land(ALTA_BIG_SLED="1", ALTA_LOG_CARRY="holder,sled", ALTA_HOLD_COUNTS="1", ALTA_F_HOLD="0") as g:
            s, w, t = g.server, g.server.world, g.server.timber
            sled = g.put(key)
            x, y, z = w.things[sled].place
            me = (x - far, y, z)

            def log(at):
                piece = T.Piece(at, 0.0, ["log", 60.0, [[wood, 1, {}]]])
                t.logs.append(piece), t.render(piece)
                return piece
            t.logs.clear()
            w.player.position = me
            look(g), g.play(seconds=0.3)
            mine = log((me[0] + 60.0, me[1] - 60.0, z + 16.0))
            t.carry(mine)
            a = math.radians(aside)
            other = log((me[0] + other_far * math.cos(a), me[1] + other_far * math.sin(a), z + 16.0))
            w.player.position = me
            pitch, yaw = aim_at(g, other.number if down else sled)
            g.play(seconds=0.4)
            assert Q.aim(s).target(pitch, yaw) is None, "a second log is nothing for F"
            assert Q.shown(w, other.number).live and t.nearby_sled() == sled and t.hand is mine
            assert Q.aim(s).pressed_at(pitch, yaw) is None, "F has work of its own"
            g.play(F, seconds=0.13), g.play(seconds=0.4)
            assert mine.sled == sled and t.hand is None and other.sled is None, (key, far, mine.sled, t.hand is mine)
            # with empty hands the lying log is what F is for again
            pitch, yaw = aim_at(g, other.number)
            assert Q.aim(s).pressed_at(pitch, yaw) == other.number and (not down or Q.aim(s).target(pitch, yaw) == other.number)
            clean(g)


def test_a_sack_beside_the_sled_does_not_take_the_press_of_who_loads_or_pulls():
    """With a log in the arms F loads the sled, with the sled on the rope F lets go of it: also when a sack lies near where he looks."""
    from ds.world import timber as T
    from tests.test_company_ranch import Land
    with Land(ALTA_LOG_CARRY="holder,sled", ALTA_HOLD_COUNTS="1", ALTA_F_HOLD="0", ALTA_LOOT="1") as g:
        s, w, t = g.server, g.server.world, g.server.timber
        sled = g.put(T.SLED)
        x, y, z = w.things[sled].place
        w.player.position = me = (x - 300.0, y, z)
        sack = s.loot.drop({"bone": 2.0}, (x - 35.0, y + 25.0, z))
        t.logs.clear()
        mine = T.Piece((me[0] + 60.0, me[1] - 60.0, z + 16.0), 0.0, ["log", 60.0, [["LootTable_ResourceNode_Wood_LogChunk", 1, {}]]])
        t.logs.append(mine), t.render(mine), t.carry(mine)
        pitch, yaw = aim_at(g, sled)
        g.play(seconds=0.4)
        w.player.position = me
        t.hand = None
        near = Q.aim(s)._looked_at(pitch, yaw, (Q.PRESS_FAR, Q.CONE + Q.WIDER), usable=True)
        assert near == sack, "near enough to take the press, if only what stands near were asked"
        assert Q.aim(s).pressed_at(pitch, yaw) == sled, "he looks straight at the sled, and it hears F from here"
        t.hand = mine
        g.play(F, seconds=0.13), g.play(seconds=0.4)
        assert mine.sled == sled and s.loot.boxes[sack].holds and not s.loot.boxes[sack].busy, (mine.sled, t.hand is mine)
        t.tow = sled
        assert Q.aim(s).pressed_at(pitch, yaw) is None
        g.play(F, seconds=0.13), g.play(seconds=0.4)
        assert t.tow is None and s.loot.boxes[sack].holds and not s.loot.boxes[sack].busy
        clean(g)


def test_f_gets_him_off_the_horse_when_he_looks_at_a_sack_he_cannot_open():
    """ALTA_RIDE_F=1, as the owner plays: mounts.f_gets_off leaves F to what has the button. A sack 265 units ahead has none."""
    from ds.world import mounts as M
    with Started(**{**OWNER, **AT_ONCE, "ALTA_RIDE": "1", "ALTA_RIDE_F": "1"}) as g:
        s, w = g.server, g.server.world
        g.play(seconds=1.0)
        x, y, z = w.player.position
        w.player.position = (x + 2000.0, y, z)
        sack = s.loot.drop({"bone": 2.0}, (x + 2265.0, y, z))
        g.play(seconds=0.4)
        ride, off = s.riding, []
        pitch, yaw = aim_at(g, sack)
        assert Q.aim(s).pressed_at(pitch, yaw) == sack, "on foot the press is for the sack"
        ride.dismount, ride._controls, ride._notice = lambda: off.append(1) or "off", lambda *a, **k: None, lambda *a, **k: None
        ride.state, ride._rides_since = M.RIDING, w.clock - 10.0
        assert Q.aim(s).pressed_at(pitch, yaw) is None
        g.play(F, seconds=0.13)
        assert off == [1], "F did not get him off"
        assert not s.loot.boxes[sack].busy and s.loot.boxes[sack].holds, "and the sack was not opened from the saddle"
        near = s.loot.drop({"stone": 2.0}, (x + 2100.0, y, z))           # one that shows its button is before that, as it was
        g.play(seconds=0.4)
        pitch, yaw = aim_at(g, near)
        assert Q.aim(s).target(pitch, yaw) == near
        g.play(F, seconds=0.13)
        assert off == [1]
        ride.state = M.OFF


def test_a_press_is_not_given_to_what_would_refuse_it():
    """All other things are skipped once a press is for one of them: so the part it belongs to has to take the key from there."""
    with Started(**{**OWNER, **AT_ONCE}) as g:
        s, w = g.server, g.server.world
        g.play(seconds=1.0)
        x, y, z = w.player.position
        w.player.position = me = (x + 2000.0, y, z)
        high = s.loot.drop({"bone": 2.0}, (me[0] + 100.0, y, z))
        low = s.loot.drop({"stone": 2.0}, (me[0] + 90.0, y + 10.0, z))
        w.things[high].entity.position = (me[0] + 100.0, y, z + 310.0)      # 310 above his feet: another floor (loot.TOO_HIGH)
        assert w.things[high].place[2] == z + 310.0
        aim = Q.aim(s)
        pitch, yaw = aim_at(g, high)
        assert aim._looked_at(pitch, yaw, (Q.PRESS_FAR, Q.CONE)) == high and aim.pressed_at(pitch, yaw) is None
        assert s.loot.nearest(yaw) == low, "the one at his feet is still there for F"
        # and what each part says of itself: Kind.takes is the reach of the module that hears the key
        from ds.world import gathering, horse_window, jobs, loot, mail_window, placing, shops, storage, trade
        kinds = {k: v.takes for k, v in Q.KINDS.items()}
        assert kinds["vendor"] == (shops.REACH, trade.TOO_HIGH) and kinds["jobs"] == kinds["board"] == (jobs.REACH, trade.TOO_HIGH)
        assert kinds["station"] == kinds["fire"] == (placing.REACH, trade.TOO_HIGH) and kinds["storage"] == (storage.REACH, trade.TOO_HIGH)
        assert kinds["horse"] == kinds["mule"] == (horse_window.REACH, horse_window.TOO_HIGH) and kinds["mailbox"][0] == mail_window.REACH
        assert kinds["carcass"][0] == gathering.REACH and kinds["pick"] == (loot.REACH, loot.TOO_HIGH) and kinds["sled"][0] == Q.KINDS["sled"].heard
        assert s.riding is None or kinds["own_horse"][0] == s.riding.rules["mount_reach"]
        clean(g)


def test_a_big_chest_from_where_the_press_found_it():
    """Its five seconds (big_chests.py) end where F's reach ends: that is the same reach for both now."""
    from ds.world import big_chests, town_chests
    with Started(**{**OWNER, **AT_ONCE, "ALTA_BIG_CHEST_HOLD": "1"}) as g:
        s, w = g.server, g.server.world
        g.play(seconds=1.0)
        x, y, z = w.player.position
        chest = s.loot.add_box(town_chests.MAIN, (x + 2000.0, y, z))
        g.play(seconds=0.4)
        x, y, z = w.things[chest].place
        box = s.loot.boxes[chest]
        w.player.position = (x - 256.0, y, z)
        pitch, yaw = aim_at(g, chest)
        assert Q.aim(s).target(pitch, yaw) is None and Q.aim(s).pressed_at(pitch, yaw) == chest
        assert big_chests.needs(s, chest) == 5.0 and s.loot.nearest(yaw) is None, "outside an input it is out of loot.py's own reach"
        for _ in range(4):
            g.play(F, seconds=1.0)
            assert box.holds is None and not box.busy
        g.play(F, seconds=1.6)
        assert box.holds is not None, "broken off although he stood still"
        clean(g)


def test_a_body_too_far_for_its_button_is_not_searched_at_once_and_no_red_line():
    """16:09:25.510: 249 units from the head, 7 degrees beside the middle. The press is for the body: when the key comes up, not before."""
    with Started(**{**OWNER, **AT_ONCE}) as g:
        s, w = g.server, g.server.world
        man, said = dead(g, {"bone": 3.0}), unread(g)
        box = s.loot.boxes[man.number]
        assert not g.bag().get("bone")
        pitch, yaw = stand(g, man.number, 249.0, 7.0)
        g.play(seconds=0.3)
        assert Q.aim(s).target(pitch, yaw) is None, "too far for the button, as it was"
        g.play(F, seconds=0.13)
        assert box.holds and not box.busy and not g.bag().get("bone"), "not in the input of the press: its button asks 0.5 s, a tap ends it"
        hold = Q.aim(s).hold
        assert hold is not None and hold[0] == man.number and s.loot._waits is None, "the press is for the body he looks at, as with its button"
        assert not said, "the same press went on to the gathering"
        g.play(seconds=1.0)
        assert g.bag().get("bone") == 3 and not said, (g.bag(), said)
        look(g, pitch, away(g))                          # nothing there: this one is for a plant, and the line is right
        g.play(seconds=3.0)
        g.play(F, seconds=0.13), g.play(seconds=0.3)
        assert len(said) == 1, "F with nothing to do in land that was not read still says so"
        clean(g)


def test_a_body_at_his_feet_that_he_does_not_look_at():
    """The old "nearest" rule still opens it, but with the seconds its button asks, and the press is the body's alone."""
    with Started(**{**OWNER, **AT_ONCE}) as g:
        s, w = g.server, g.server.world
        man, said = dead(g, {"bone": 3.0}), unread(g)
        box = s.loot.boxes[man.number]
        x, y, z = man.place
        w.player.position = (x - 100.0, y, z)
        look(g, 0.0, 0.0)                                # straight ahead: the body's dot is 52 degrees below the middle
        g.play(seconds=0.3)
        g.play(F, seconds=0.13)
        assert s.loot._waits is not None and box.holds and not box.busy, "searched at once, as on 28 December"
        assert not said, "the same press went on to the gathering"
        g.play(seconds=1.0)
        assert g.bag().get("bone") == 3 and not said and s.loot._waits is None
        man, stones = dead(g, {"stone": 2.0}), g.bag().get("stone", 0)       # and a key that stays down: after the half second
        w.player.position = (man.place[0] - 100.0, man.place[1], man.place[2])
        g.play(seconds=0.3)
        g.play(F, seconds=0.3)
        assert g.bag().get("stone", 0) == stones
        g.play(F, seconds=0.4)
        assert g.bag().get("stone", 0) == stones + 2
        clean(g)


def test_a_sack_at_his_feet_opens_at_once_and_the_press_is_used_up():
    """A sack's button asks no seconds: it is opened in the input of the press and is busy from then on, so loot.nearest() leaves it
    out. Who asked nearest() afterwards whether the key was taken heard "no": the red line of 16:09:25.517."""
    with Started(**{**OWNER, **AT_ONCE}) as g:
        s, w = g.server, g.server.world
        g.play(seconds=1.0)
        x, y, z = w.player.position
        w.player.position = (x + 2000.0, y, z)
        sack, said = s.loot.drop({"bone": 2.0}, (x + 2100.0, y, z)), unread(g)
        look(g, 0.0, 0.0)                                # straight ahead: the sack's dot is 52 degrees below the middle
        g.play(seconds=0.5)
        assert Q.aim(s).pressed_at(0.0, 0.0) is None and s.loot.nearest(0.0) == sack
        box = s.loot.boxes[sack]
        g.play(F, seconds=0.13)
        assert box.busy and s.loot._waits is None and s.loot.nearest(0.0) is None, "at once, as before"
        assert not said, "the same press went on to the gathering"
        g.play(seconds=1.0)
        assert g.bag().get("bone") == 2 and not said
        clean(g)


def test_the_sack_he_looks_at_and_not_the_one_beside_it():
    """15:54:30.310: he looked straight at one sack from 265 units, and the sack beside it opened."""
    with Started(**{**OWNER, **AT_ONCE}) as g:
        s, w = g.server, g.server.world
        g.play(seconds=1.0)
        x, y, z = w.player.position
        his = s.loot.drop({"bone": 2.0}, (x + 2000.0, y, z))
        g.play(seconds=0.5)
        pitch, yaw = stand(g, his, 265.0)
        px, py, _ = w.player.position
        other = s.loot.drop({"stone": 2.0}, (px + 100.0, py + 110.0, z))        # nearer, 48 degrees beside where he looks
        g.play(seconds=0.5)
        aim, stones = Q.aim(s), g.bag().get("stone", 0)
        assert aim.target(pitch, yaw) is None and s.loot.nearest(yaw) == other, "no button, and the other one is the nearest"
        g.play(F, seconds=0.13), g.play(seconds=1.0)
        assert g.bag().get("bone") == 2 and g.bag().get("stone", 0) == stones, g.bag()
        assert other in s.loot.boxes and s.loot.boxes[other].holds == {"stone": 2.0}
        clean(g)


def test_the_sack_up_the_slope_with_the_logs_own_numbers():
    """15:54:30.310 as it was: his sack 260 units off on the map and 210 up (272 from the head), 0.8 degrees beside where he looked;
    the other 242 off and 149 up. loot.py's own reach is 250 on the map: the press was his sack's, and nothing opened."""
    with Started(**{**OWNER, **AT_ONCE}) as g:
        s, w = g.server, g.server.world
        g.play(seconds=1.0)
        x, y, z = w.player.position
        me, a = (x + 3000.0, y, z), math.radians(114.5)
        place = (me[0] + 260.0 * math.cos(a), me[1] + 260.0 * math.sin(a), z + 210.0)
        his, other = s.loot.drop({"bone": 2.0}, place), s.loot.drop({"stone": 2.0}, (place[0] + 199.0, place[1] - 12.0, place[2] - 61.0))
        w.player.position = me
        look(g, 17.0, 115.4), g.play(seconds=0.5)
        w.player.position = me
        for n, flat, up in ((his, 260.0, 210.0), (other, 242.0, 149.0)):
            px, py, pz = w.things[n].place
            assert abs(math.hypot(px - me[0], py - me[1]) - flat) < 2.0 and abs(pz - z - up) < 2.0
        assert Q.aim(s).target(17.0, 115.4) is None and s.loot.nearest(115.4) == other
        stones = g.bag().get("stone", 0)
        g.play(F, seconds=0.13), g.play(seconds=1.0)
        assert g.bag().get("bone") == 2, "the sack he looked at did not open"
        assert g.bag().get("stone", 0) == stones and s.loot.boxes[other].holds == {"stone": 2.0}
        clean(g)


def test_the_first_input_after_a_report_of_his_place():
    """16:11:58.148: combat.feet() is the reported place and what was walked since, and the walk is set back only later in the same
    input. So the first input after a report had the new place AND the walk since the report before."""
    with Started(**OWNER) as g:
        s, w = g.server, g.server.world
        g.say("/spawn chest", 1.0)
        chest, aim = next(iter(s.loot.boxes)), Q.aim(s)
        pitch, yaw = stand(g, chest, 177.0)
        g.play(seconds=0.3)
        assert aim.target(pitch, yaw) == chest
        s.combat._report, s.combat._ahead = w.reports, [0.0, 68.0]       # he walked 68 units to here since the last report
        w.player_moved(w.player.position)                                # and the game says where he is now
        assert s.combat._report != w.reports
        assert aim.target(pitch, yaw) == chest, "the head was reckoned 68 units beside where the game had just said it is"
        aim.down = False
        aim.feed([F], pitch, yaw, False)
        assert w.aimed == chest and aim.hold is not None and aim.hold[0] == chest, "the press of that very input found no button"
        aim.done()


def test_what_had_the_button_keeps_it_a_moment_and_its_going_is_written_down():
    with Started(**OWNER) as g:
        s, w = g.server, g.server.world
        g.say("/spawn chest", 1.0)
        chest, aim = next(iter(s.loot.boxes)), Q.aim(s)
        pitch, yaw = stand(g, chest, 150.0)
        lines = heard("ds.prompts")
        aim.down = False
        aim.feed([], pitch, yaw, False), aim.done()
        assert aim.sign.at is not None and aim.sign.at[0] == chest
        w.clock += 0.1
        aim.feed([], pitch + 20.0, yaw, False)           # 20 degrees aside: no button there, the game's own press still finds it
        assert aim.target(pitch + 20.0, yaw) is None and w.aimed == chest and aim.sign.at[0] == chest, "lost at once"
        aim.done()
        w.clock += Q.KEPT
        aim.feed([], pitch + 20.0, yaw, False)
        assert w.aimed is None and aim.sign.at is None, "not for longer than KEPT"
        aim.done()
        gone = [x for x in lines if "the button is taken away" in x and f"entity {chest} " in x]
        assert gone == [f"[PROMPT] the button is taken away from entity {chest} after {0.1 + Q.KEPT:.2f} s"], lines
        aim.feed([], pitch, yaw, False), aim.done()
        w.clock += 0.05
        aim.feed([], pitch + 40.0, yaw, False)           # where the game's press does not find it either
        assert w.aimed is None
        aim.done()


def test_the_press_looks_wider_and_the_held_key_keeps_what_it_found():
    with Started(**OWNER) as g:
        s, w = g.server, g.server.world
        g.say("/spawn chest", 1.0)
        chest, aim = next(iter(s.loot.boxes)), Q.aim(s)
        assert Q.hold_of("chest") == 0.25 and s.loot.boxes[chest].holds is None
        pitch, yaw = stand(g, chest, 250.0)
        aim.down = False
        aim.feed([], pitch, yaw, False)
        assert w.aimed is None and aim.sign.at is None, "no button from 250 units: the game shows none either"
        aim.done()
        assert F not in aim.feed([F], pitch, yaw, False), "its 0.25 s are counted, as with the button"
        assert w.aimed == chest and aim.hold[0] == chest, "the press is for what he looks at"
        aim.done()
        w.clock += 0.1
        assert F not in aim.feed([F], pitch, yaw, False) and w.aimed == chest, "what the press found stays found while the key is down"
        aim.done()
        w.clock += 0.2
        assert F in aim.feed([F], pitch, yaw, False) and w.aimed == chest
        aim.done()
        aim.feed([], pitch, yaw, False), aim.done()
        w.clock += 1.0
        assert F in aim.feed([F], pitch + 20.0, yaw, False) and w.aimed is None, "from too far only what he looks straight at"
        aim.done()
        aim.feed([], pitch, yaw, False), aim.done()
        pitch, yaw = stand(g, chest, 190.0)              # within the button's reach the press is 15 degrees wider, as the game's
        aim.feed([], pitch + 25.0, yaw, False)
        assert w.aimed is None and aim.sign.at is None
        aim.done()
        w.clock += 1.0
        assert F not in aim.feed([F], pitch + 25.0, yaw, False) and w.aimed == chest
        aim.done()
        aim.feed([], pitch + 25.0, yaw, False), aim.done()
        w.clock += 1.0
        assert F in aim.feed([F], pitch + 35.0, yaw, False) and w.aimed is None, "35 degrees aside: he does not look at it"
        aim.done()
        aim.feed([], pitch, yaw, False), aim.done()
        w.clock += 1.0
        pitch, yaw = stand(g, chest, 320.0)
        assert F in aim.feed([F], pitch, yaw, False) and w.aimed is None, "320 units: too far for a press"
        assert Q.meant(w) == chest, "but it is what the press was meant for"
        aim.done()
        assert Q.meant(w) is None, "only while an input is read"


def test_no_red_line_when_he_looks_at_a_thing_that_is_too_far():
    """16:19:36.751: he looked at the big sled from 4.1 m, 7 degrees beside its dot, and was told that the land is not known."""
    with Started(**OWNER) as g:
        s, w = g.server, g.server.world
        g.say("/spawn chest", 1.0)
        chest, said, lines = next(iter(s.loot.boxes)), unread(g), heard("ds.gather")
        pitch, yaw = stand(g, chest, 410.0, 7.0)
        g.play(seconds=0.3)
        g.play(F, seconds=0.13), g.play(seconds=0.5)
        assert s.loot.boxes[chest].holds is None, "it is out of reach"
        assert not said, "the red line came for a press that was meant for the chest"
        assert any(f"he looks at entity {chest}" in x for x in lines), lines
        look(g, pitch, away(g))
        g.play(seconds=0.3)
        g.play(F, seconds=0.13), g.play(seconds=0.5)
        assert len(said) == 1, "a press with nothing in front is for a plant: the line is right"
        clean(g)


def test_the_job_giver_behind_his_back_does_not_answer():
    """16:19:36.765: every shopkeeper within 3.5 m opened the game's job window, wherever he stood."""
    more = {"ALTA_SPAWNS": "vendor_outpost+@650,2000,0", "ALTA_WILDLIFE": "0", "ALTA_ZONES": "1", "ALTA_BANDITS": "0", "ALTA_JOBS_SEED": "7",
            "ALTA_JOBS_TARGETS": "0", "ALTA_STAGECOACH": "0", "ALTA_JOB_BOARDS": "1", "ALTA_JOB_WINDOW": "real,track", "ALTA_WINDOW_PAGES": "1"}
    with Started(**{**OWNER, **more}) as g:
        s, w = g.server, g.server.world
        s.jobs.rest_until, s.jobs.current = 0, None
        g.play(seconds=1.0)
        keeper, said = next(n for n in w.things if s.trade.shops.keeper(n) is not None), unread(g)
        kx, ky, kz = w.things[keeper].place
        w.player.position = (kx - 120.0, ky, kz)
        look(g, 0.0, 180.0)                              # his back to the keeper
        g.play(seconds=0.5)
        assert s.jobs.near() == keeper and s.jobs.near(True) is None, "the chat's /job still finds him; F is not for him"
        g.play(F, seconds=0.13), g.play(seconds=2.0)
        assert s.panels.open is None and JW._now.stage == "closed" and not W.current(s.trade).open, (s.panels.open, JW._now.stage)
        assert len(said) == 1, "nothing in front: that press was for a plant"
        look(g, 0.0, 0.0)                                # and facing him: the shop, as before
        g.play(seconds=0.5)
        assert s.jobs.near(True) == keeper
        g.play(F, seconds=0.13), g.play(seconds=2.0)
        assert W.current(s.trade).open and s.panels.open != JW.NAME, "F at a shopkeeper is the shop"
        assert len(said) == 1


def test_a_press_the_job_board_took_is_not_the_gatherings():
    """16:19:36.754 and .765: the gathering and the job window answered one press. The jobs are asked first now."""
    more = {"ALTA_SPAWNS": "0", "ALTA_WILDLIFE": "0", "ALTA_ZONES": "1", "ALTA_BANDITS": "0", "ALTA_JOBS_SEED": "7",
            "ALTA_JOBS_TARGETS": "0", "ALTA_STAGECOACH": "0", "ALTA_JOB_BOARDS": "1", "ALTA_JOB_WINDOW": "real,track", "ALTA_WINDOW_PAGES": "1"}
    with Started(**{**OWNER, **more}) as g:
        s, w = g.server, g.server.world
        s.jobs.rest_until, s.jobs.current = 0, None
        g.play(seconds=1.0)
        x, y, z = w.player.position
        board, said = s.jobs.add_board((x + 180.0, y, z + 100.0), 180.0), unread(g)
        look(g, -45.0, 0.0)                              # at the ground before it: the board is in front, nothing has the button
        g.play(seconds=1.0)
        assert Q.aim(s).target(-45.0, 0.0) is None and Q.aim(s).pressed_at(-45.0, 0.0) is None
        g.play(F, seconds=0.13), g.play(seconds=2.0)
        assert s.panels.open == JW.NAME and JW._now.giver == board, (s.panels.open, g.faults.lines)
        assert not said, "the same press went on to the gathering"
        assert g.say("/job close") == "The job window is closed."
        g.play(seconds=1.5)
        look(g, 0.0, 180.0)                              # the board behind him: nothing, and that press is for a plant
        g.play(seconds=0.5)
        g.play(F, seconds=0.13), g.play(seconds=2.0)
        assert s.panels.open is None and len(said) == 1


if __name__ == "__main__":
    from tests.support import run
    run(globals(), sort=False, end="all passed")
