"""Offline gameplay inputs with the full local launcher settings. Run python -B -m tests.test_bow."""
import math
from unittest.mock import patch

from ds.world.bow import ANIM_PART, ARROW_SCRIPT
from ds.world.weapons import MESH_SCRIPT, MESH_STATE

from ds.world.panels import INVENTORY_KEY
from ds.world.weapons import AIM, FIRE, SHEATHE
from tests.test_everything import switches
from tests.test_trade_play import Started


def game(ammo="0"):
    """The start file turns ALTA_AMMO on: a bow out of the backpack is then empty. The shots here are about the draw, so it is off."""
    return Started(**{**switches(), "ALTA_WILDLIFE": "0", "ALTA_BOW_DRAW": "1", "ALTA_TRACER": "arrow", "ALTA_AMMO": ammo})


def equip(g, bow="wooden_bow"):
    s = g.server
    g.play(seconds=1.5)
    bag = s.world.bag.slots
    if not any(key == bow for _, key, _ in bag.values()):
        bag[next(n for n in range(100) if n not in bag)] = (901, bow, 1.0)
    at = next(n for n, (_, key, _) in bag.items() if key == bow)
    assert s.item_moves.on_equip(bow, bag[at][0], at)
    g.play(seconds=1.5)
    assert s.body_anim.held.word == "Bow" and s.body_anim.ready
    return s, s.body_anim


def test_draw_fire():
    with game() as g:
        s, hands = equip(g)
        frames = []
        pose = s.bow_draw.with_pose

        def capture(instances, body, frame):
            rows = pose(instances, body, frame)
            frames.append((body, rows))
            return rows

        with patch.object(s.bow_draw, "with_pose", capture):
            check_draw(g, s, hands, frames)


def check_draw(g, s, hands, frames):
    g.play(FIRE)
    g.play(FIRE, AIM, seconds=0.1)
    fx = s.combat.tracer
    g.play(FIRE, AIM, seconds=0.6)
    assert hands.aiming and not hands.shots and fx.nocked is None and not fx.arrows
    body, rows = frames[-1]
    mesh, = (i for i, net, state in rows if net == MESH_SCRIPT)
    arrow, = (state for i, net, state in rows if net == ARROW_SCRIPT)
    assert arrow["branch_value"] & 1 and any(net == ANIM_PART for _, net, _ in rows)
    values = arrow["var_values"]
    handle = values[0]
    assert (handle.entity, handle.instance, handle.node) == (body, mesh, MESH_STATE)
    assert values[1].netid == 200 and values[2].entity_id == hands.entity[hands.slot]
    g.play(AIM, seconds=0.1)
    g.play(AIM, FIRE, seconds=0.1)
    assert hands.shots == fx.flown == 1 and hands.rounds[hands.slot] == 0
    assert not any(net == ARROW_SCRIPT for _, net, _ in frames[-1][1])
    n, = fx.arrows
    assert math.dist(s.combat.eye(), s.world.things[n].place) > 100
    g.play(AIM, FIRE, seconds=2.0)
    assert fx.flown == 1 and sum(net == ARROW_SCRIPT for _, net, _ in frames[-1][1]) == 1
    g.play(AIM)
    g.play(AIM, FIRE)
    assert fx.flown == 2
    assert not g.faults.lines and not s.world_errors, g.faults.lines


def test_cancel():
    with game() as g:
        s, hands = equip(g)
        g.play(AIM)
        fx = s.combat.tracer
        assert s.bow_draw.started is not None and fx.nocked is None
        g.play()
        assert s.bow_draw.started is None and not hands.aiming
        g.play(AIM)
        g.play(AIM, FIRE, INVENTORY_KEY)
        assert s.panels.in_window and not fx.nocked and not hands.shots
        g.play(AIM, FIRE)
        g.play(AIM, FIRE, INVENTORY_KEY)
        assert not s.panels.in_window and not hands.shots
        g.play(AIM)
        assert s.bow_draw.started is not None
        g.play(AIM, SHEATHE)
        assert s.bow_draw.started is None and not hands.shots
        g.play(seconds=1.0)
        assert not hands.slot and not g.faults.lines, g.faults.lines


def test_real_ammo():
    """ALTA_AMMO: without an arrow the bow is not drawn; with one it takes it out of the backpack by itself and shoots it."""
    with game(ammo="1") as g:
        s, hands = equip(g)
        bag = s.world.bag.slots
        assert not hands.rounds[hands.slot] and not any("arrow" in key for _, key, _ in bag.values())
        g.play(AIM, seconds=0.6)
        assert s.bow_draw.started is None and not hands.shots
        g.play()
        at = next(n for n in range(100) if n not in bag)
        bag[at] = (900, "arrows_tier1", 2.0)
        g.play(seconds=2.0)
        assert hands.rounds[hands.slot] == 1 and bag[at][2] == 1.0
        g.play(AIM, seconds=0.6)
        assert s.bow_draw.started is not None
        g.play(AIM, FIRE, seconds=0.1)
        assert hands.shots == 1 and not g.faults.lines and not s.world_errors, g.faults.lines


def test_sounds():
    """ALTA_BOW_SOUND: heard at the draw, at the full draw, when it is let down; not without the switch."""
    from ds.world import bow, sound
    for word in ("1", "0"):
        with Started(**{**switches(), "ALTA_WILDLIFE": "0", "ALTA_BOW_DRAW": "1", "ALTA_AMMO": "0", "ALTA_BOW_SOUND": word}) as g:
            s, hands = equip(g)
            heard = []
            with patch.object(sound, "play", lambda world, name, place=None, after=0.0: heard.append(name) or True):
                drawn = lambda: [n for n in heard if n in (bow.DRAW_START, bow.DRAW_FULL, bow.DRAW_END)]
                g.play(AIM, seconds=0.2)
                assert drawn() == [bow.DRAW_START] * (word == "1"), drawn()
                g.play(seconds=1.0)
                assert drawn() == [bow.DRAW_START, bow.DRAW_END] * (word == "1"), drawn()
                heard.clear()
                g.play(AIM, seconds=1.0)
                g.play(AIM, FIRE, seconds=0.1)
                g.play(seconds=0.5)
                assert drawn() == [bow.DRAW_START, bow.DRAW_FULL] * (word == "1") and hands.shots == 1, drawn()
            assert all(sound.number_of(n) is not None for n in (bow.DRAW_START, bow.DRAW_FULL, bow.DRAW_END))
            assert not g.faults.lines, g.faults.lines


def rows_of(g, s, hands, *buttons, seconds):
    """What the body's scripts and the bow's own entity said last while these buttons were held: (part 97's values or None, script 9's
    values, the bow's root values, whether an arrow is on the string, the frame)."""
    last = []
    pose = s.bow_draw.with_pose

    def capture(instances, body, frame):
        rows = pose(instances, body, frame)
        last[:] = [(rows, frame, dict(s.bow_draw.weapon_values()))]
        return rows
    with patch.object(s.bow_draw, "with_pose", capture):
        g.play(*buttons, seconds=seconds)
    if not last:
        return None
    rows, frame, weapon = last[0]
    part = next((state["var_values"] for _, net, state in rows if net == ANIM_PART), None)
    body = next(state["var_values"] for _, net, state in rows if net == 9)
    return part, body, weapon, any(net == ARROW_SCRIPT for _, net, _ in rows), frame


def bow_game(**more):
    return Started(**{**switches(), "ALTA_WILDLIFE": "0", "ALTA_BOW_DRAW": "1", "ALTA_TRACER": "arrow", "ALTA_AMMO": "0", **more})


def test_pull():
    """ALTA_BOW_PULL: the string one sees, the sound of the full draw and the strength take the same second; a weak shot sounds weak."""
    from ds.world import bow, sound, weapons
    with bow_game(ALTA_BOW_PULL="1", ALTA_FIGHT="pull", ALTA_BOW_SOUND="1") as g:
        s, hands = equip(g)
        heard, told = [], []
        own = weapons.own_fire
        with patch.object(sound, "play", lambda world, name, place=None, after=0.0: heard.append((name, s.world.clock)) or True), \
                patch.object(weapons, "own_fire", lambda key, pull=1.0: told.append(own(key, pull)) or own(key, pull)):
            part, body, weapon, arrow, frame = rows_of(g, s, hands, AIM, seconds=0.5)
            assert weapon[24].rate == 1.0 and weapon[24].target == 1.0 and part[8] == 0.5 and arrow
            assert abs(hands.charge - weapon[24].value(s.world.producer.frame_index)) < 0.15, hands.charge
            assert bow.DRAW_FULL not in [n for n, _ in heard]
            g.play(AIM, FIRE, seconds=0.1)
            assert hands.shots == 1 and 0.4 < hands.pull < 0.7 and told[-1] == (3784, None), (hands.pull, told)
            told.clear()
            g.play(AIM, seconds=2.6)
            assert [n for n, _ in heard].count(bow.DRAW_FULL) == 1 and hands.charge == 1.0, (heard, hands.charge)
            began, full = [at for n, at in heard if n == bow.DRAW_START][-1], [at for n, at in heard if n == bow.DRAW_FULL][-1]
            assert 0.95 < full - began < 1.1
            g.play(AIM, FIRE, seconds=0.1)
            assert hands.shots == 2 and hands.pull == 1.0 and told[-1] == (3785, None), told
            g.play(seconds=1.0)
            g.play(AIM, seconds=0.1)
            g.play(AIM, FIRE, seconds=0.05)
            assert hands.shots == 2, "under a fifth of the draw nothing is shot"
        assert own("wooden_bow") == (3785, None) and own("recurve_bow", 0.5) == (8103, None) and own("axe", 0.5) is None
        assert not g.faults.lines and not s.world_errors, g.faults.lines


def test_arms():
    """ALTA_BOW_ARMS: the aim stays up while the next arrow is fetched, the arm that fetches it moves, all comes down slowly."""
    with bow_game(ALTA_BOW_ARMS="1") as g:
        s, hands = equip(g)
        part, body, weapon, arrow, frame = rows_of(g, s, hands, AIM, seconds=0.2)
        assert weapon[66] is True and abs(weapon[16].rate - 1.2) < 0.001 and weapon[24].rate == 1.0 and part[14] and body[48] and arrow
        assert body[0] == weapon[16]
        up = weapon[16]
        g.play(AIM, seconds=1.0)
        part, body, weapon, arrow, frame = rows_of(g, s, hands, AIM, FIRE, seconds=0.7)
        assert hands.shots == 1 and hands.reload == "ReloadLoop" and not hands.aiming
        assert weapon[16] == up and weapon[66] and body[48], "the aim button is still down: the bow stays up"
        assert weapon[24].target == 0.0 and weapon[24].rate == 2.0 and not arrow
        assert part[2].target == part[2].start + 1.0 and abs(part[2].rate - 1 / 0.667) < 0.01 and part[14]
        part, body, weapon, arrow, frame = rows_of(g, s, hands, AIM, seconds=1.0)
        assert hands.aiming and 2 not in part and weapon[24].target == 1.0 and arrow and weapon[16] == up
        part, body, weapon, arrow, frame = rows_of(g, s, hands, seconds=0.2)
        assert not hands.aiming and part[14] is False and body[48] is False and not arrow
        assert weapon[16].target == weapon[24].target == 0.0 and weapon[16].start == 1.0 and weapon[66] is False
        g.play(seconds=1.2)
        rows_of(g, s, hands, AIM, seconds=0.1)
        assert s.bow_draw.aim.target == 1.0 and s.bow_draw.aim.start == 0.0
        g.play(SHEATHE)
        g.play(seconds=1.5)
        assert not hands.slot and s.bow_draw.raised is False and not g.faults.lines and not s.world_errors, g.faults.lines


def test_arms_off():
    """Without ALTA_BOW_ARMS and ALTA_BOW_PULL the values are the ones of before: 0.2 s, 0.5 s, and gone at the shot."""
    with bow_game() as g:
        s, hands = equip(g)
        part, body, weapon, arrow, frame = rows_of(g, s, hands, AIM, seconds=0.3)
        assert set(part) == {8, 9, 11, 13, 14} and part[8] == 0.5 and part[14] is True and body[48] is True
        assert set(weapon) == {16, 24, 66} and (weapon[16].rate, weapon[24].rate, weapon[66]) == (5.0, 2.0, True)
        part, body, weapon, arrow, frame = rows_of(g, s, hands, AIM, FIRE, seconds=0.1)
        assert hands.shots == 1 and part is None and weapon == {} and not arrow and not s.bow_draw.raised
        assert not g.faults.lines, g.faults.lines


def the_arrow(rows):
    """(its number on the body, the bit that shows it, the mesh it hangs on), or None: it is not there at all."""
    return next(((i, state["branch_value"], state["var_values"][0].instance) for i, net, state in rows if net == ARROW_SCRIPT), None)


def follow(g, s, *steps):
    """Everything that went to the game while these (buttons, seconds) were held: [(rounds, reload, the arrow, whether part 97 was there,
    script 596's values)], only what changed."""
    from ds.world import aim_zoom
    seen, own = [], aim_zoom.with_parts

    def capture(server, instances, body, frame):
        rows = own(server, instances, body, frame)
        zoom = next((state["var_values"] for _, net, state in rows if net == aim_zoom.ZOOM), {})
        hands = s.body_anim
        now = (hands.rounds.get(hands.slot), hands.reload, the_arrow(rows), any(net == ANIM_PART for _, net, _ in rows), zoom)
        if not seen or now != seen[-1]:
            seen.append(now)
        return rows
    with patch.object(aim_zoom, "with_parts", capture):
        for buttons, seconds in steps:
            g.play(*buttons, seconds=seconds)
    return seen


def test_rest():
    """ALTA_BOW_ARROW: a bow that nobody draws has its arrow and its part, which tells the bow's graph how many arrows are left. The part
    stays the same one through draw, shot and reload. Without an arrow anywhere the arrow is not shown."""
    with bow_game(ALTA_BOW_ARMS="1", ALTA_BOW_ARROW="1", ALTA_AMMO="1", ALTA_AMMO_HELD="1") as g:
        s, hands = equip(g)
        rows = lambda *buttons, seconds=0.2: (setattr(hands, "version", hands.version + 1), rows_of(g, s, hands, *buttons, seconds=seconds))[1]
        part, body, weapon, arrow, frame = rows()
        assert not hands.rounds[hands.slot] and part is not None and part[14] is False and body[48] is False
        hands.version += 1
        assert follow(g, s, ((AIM,), 0.3))[-1][2][1] == 0, "no arrow: nothing on the string"
        bag = s.world.bag.slots
        bag[next(n for n in range(100) if n not in bag)] = (900, "arrows_tier1", 1.0)
        g.play(seconds=2.0)
        assert hands.rounds[hands.slot] == 1 and not hands.reload
        part, body, weapon, arrow, frame = rows()
        assert part is not None and part[14] is False and arrow and weapon == {} and s.bow_draw.nocked
        seen = follow(g, s, ((AIM,), 1.2), ((AIM, FIRE), 0.1), ((AIM,), 1.5), ((), 1.5))
        assert hands.shots == 1 and all(part for *_, part, _ in seen), "97 never leaves the body while the bow is in the hand"
        assert seen[-1][0] == 0 and seen[-1][2][1] == 0, ("the last arrow is gone", seen[-1])
        g.play(SHEATHE)
        g.play(seconds=1.5)
        seen = follow(g, s, ((AIM,), 0.3), ((), 0.3))
        assert not hands.slot and all(a is None and not part for _, _, a, part, _ in seen) and not s.bow_draw.nocked
        assert not g.faults.lines and not s.world_errors, g.faults.lines


def test_shot_after_shot():
    """Bug 45, ALTA_BOW_ARROW: three shots with the aim held, with either bow. The arrow is one thing on the body all the time: hidden at the shot, in the
    hand from the first moment of the reload (the clip's "ShowArrow"), on the string after it. The pace of the aim does not move between
    two arrows, nor does the view, which only the recurve bow narrows (script 596: plain logic, without a switch of its own)."""
    for bow, view in (("wooden_bow", 0.0), ("recurve_bow", 75.0)):
        shots_with(bow, view)


def shots_with(bow, view):
    with bow_game(ALTA_BOW_ARMS="1", ALTA_BOW_PULL="1", ALTA_FIGHT="pull", ALTA_BOW_ARROW="1", ALTA_AIM_ZOOM="1", ALTA_WEAPON_MORE="1") as g:
        s, hands = equip(g, bow)
        assert hands.slots[hands.slot] == bow
        g.play(AIM, seconds=1.3)
        up = None
        for shot in (1, 2, 3):
            seen = follow(g, s, ((AIM, FIRE), 0.1), ((AIM,), 0.3), ((AIM,), 1.9))
            assert hands.shots == shot and hands.rounds[hands.slot] == 1 and not hands.reload
            shown = [(bool(rounds), bool(reload), arrow[1]) for rounds, reload, arrow, _, _ in seen]
            order = [a for n, a in enumerate(shown) if not n or a != shown[n - 1]]
            assert order == [(False, False, 0), (False, True, 1), (True, True, 1), (True, False, 1)], (shot, order)
            assert len({(i, mesh) for _, _, (i, _, mesh), _, _ in seen}) == 1, "one arrow on one mesh, not a new one for each shot"
            zooms = [z for *_, z in seen]
            up = up or zooms[0][0]
            assert up.target == 1.0 and all(z[0] == up and z[8] is True for z in zooms), "the bow never came down"
            assert all(z[1] == view and z[6] == 0.5 for z in zooms), "ZoomFoV and MovementScalar of the bow's recipe"
        seen = follow(g, s, ((), 1.0))
        assert seen[-1][4][0].target == 0.0 and seen[-1][4][8] is False and seen[-1][2][1] == 1
        assert not g.faults.lines and not s.world_errors, g.faults.lines


def test_shot_from_the_hip():
    """The aim is let go right after the shot: the clip of that reload never says "ShowArrow", so the arrow comes when it is over."""
    with bow_game(ALTA_BOW_ARMS="1", ALTA_BOW_ARROW="1", ALTA_AIM_ZOOM="1") as g:
        s, hands = equip(g)
        for shot in (1, 2):
            g.play(AIM, seconds=1.2)
            seen = follow(g, s, ((AIM, FIRE), 0.1), ((), 1.6))
            shown = [(bool(rounds), bool(reload), arrow[1]) for rounds, reload, arrow, _, _ in seen]
            order = [a for n, a in enumerate(shown) if not n or a != shown[n - 1]]
            assert hands.shots == shot
            assert order == [(False, False, 0), (False, True, 0), (True, True, 0), (True, False, 1)], (shot, order)
        assert not g.faults.lines and not s.world_errors, g.faults.lines


if __name__ == "__main__":
    for case in (test_draw_fire, test_cancel, test_real_ammo, test_sounds, test_pull, test_arms, test_arms_off,
                 test_rest, test_shot_after_shot, test_shot_from_the_hip):
        case()
        print(case.__name__, "OK")
