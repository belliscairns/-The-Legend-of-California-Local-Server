"""The bar while one eats or uses a thing (ds/world/use_bar.py, ALTA_USE_BAR) and how long a hint stays (ds/world/hint_rules.py, ALTA_HINT_RULES):
the owner's notes 25 and 23 of 26 December 2026. Offline. Standalone: `python tests/test_eat_bar.py [part of a name ...]`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_prompts import faults                                                      # noqa: E402
from tests.test_trade_play import F, Started                                               # noqa: E402
from ds.world import hint_rules as R, hold_bar as H, hud_status as U, producer, prompts as Q, sim, use_bar as B    # noqa: E402

BODY = [(7, 279, {})]
BAG = "cooked_meal_stew*5,potato*3,bandage_t2*4,consumable_healing_tonic*2,consumable_healing_salve*2"
EAT = dict(ALTA_BAG=BAG, ALTA_HEAL_ITEMS="1", ALTA_HUD_STATUS="1", ALTA_CHAT_MESSAGES="0")
SKIN = dict(ALTA_COMBAT="1", ALTA_ANIMALS="wander", ALTA_GATHER="1", ALTA_SKINNING="1", ALTA_HUD_STATUS="1", ALTA_CHAT_MESSAGES="0",
            ALTA_BAG="skinning_knife_t1")


def fresh():
    B._now, B._broken = None, False
    B._numbers.clear(), B._ended.clear()
    H._now, H._last, H._broken = None, None, False
    for n in (H.PART_NUMBER, *range(B.EATING, B.LAST + 1)):
        producer.ANNOUNCED.pop(n, None)


def click(s, key):
    bag = s.world.bag
    slot = next(n for n, row in bag.slots.items() if row[1] == key)
    return s.item_moves.use(bag, slot)


def clean(g):
    bad = [x for x in g.faults.lines if any(w in x for w in ("USE BAR", "HOLD", "HUD", "PRODUCER", "ITEM", "GATHER"))]
    assert not bad and not faults(g) and not g.server.world_errors, (bad, faults(g), g.server.world_errors)


def count(s, key):
    return sum(row[2] for row in s.world.bag.slots.values() if row[1] == key)


def test_eating_shows_the_bar():
    with Started(ALTA_USE_BAR="1", **EAT) as g:
        fresh()
        s = g.server
        version, before = s.panels.version, count(s, "cooked_meal_stew")
        click(s, "cooked_meal_stew")
        assert B._now is not None and s.panels.version == version + 1, g.faults.lines
        assert producer.ANNOUNCED[H.PART_NUMBER] == producer.ds_asset_id(H.PATH) and producer.ANNOUNCED[B._now.number] == "Eating Stew"
        rows = B.with_parts([*BODY, (99999, 279, {})], 3)
        assert [(i, n) for i, n, _ in rows] == [(7, 279), (21236, 10), (21237, 27000), (99999, 279)]
        thing, part = rows[1][2], rows[2][2]
        assert (thing["branch_value"], part["branch_value"], part["parent"]) == (1 << 19, 1, 21236)
        values = thing["var_values"]
        # the very members of the bar at a lost gear box
        other = H.Bar(s, ("box", 1), 5.0, s.world.clock).rows(3)[0][2]["var_values"]
        assert sorted(values) == sorted(other) and values[27] == 1.5 and values[2].key.number == B._now.number and values[2].file is None
        assert all(type(values[k]) is type(other[k]) for k in values if k != 2)
        base = [(7, 279, dict(U._shape(279), branch_value=0, var_values={}))]
        whole, none = producer.encode_ds_data([*base, *rows[1:3]], 2), producer.encode_ds_data(base, 2)
        said, was = producer.BitWriter(), producer.BitWriter()
        producer.write_announced(said, {n: producer.ANNOUNCED[n] for n in (27000, B._now.number)}), producer.write_announced(was, {})
        bits = whole.num_bits - none.num_bits + said.num_bits - was.num_bits
        print("   bits of a message while it shows:", bits)
        assert bits <= H.BITS + 8 * len("Eating Stew")
        bare = [(i, n, dict(st, var_values={}, start_values={})) for i, n, st in rows[1:3]]
        r = producer.BitReader(producer.encode_ds_data([*base, *bare], 2).to_bytes())
        r.read_bit()
        assert len(producer.decode_ds_data(r)["instances"]) == 3
        g.play(seconds=1.0)
        assert B._now is not None and abs(values[16].value(s.world.producer.frame_index) - 1.0) < 0.15, "it fills in the seconds of the eating"
        g.play(seconds=0.7)
        assert B._now is None and B.with_parts(BODY, 3) is BODY and count(s, "cooked_meal_stew") == before - 1
        g.play(seconds=5.5)
        assert not [n for n in producer.ANNOUNCED if n == H.PART_NUMBER or B.EATING <= n <= B.LAST], "at rest nothing of it is told"
        clean(g)


def test_a_refusal_shows_none():
    with Started(ALTA_USE_BAR="1", **EAT) as g:
        fresh()
        s = g.server
        click(s, "potato")
        bar = B._now
        for key in ("cooked_meal_stew", "consumable_healing_tonic"):
            try:
                click(s, key)
                raise AssertionError("he is still eating")
            except ValueError:
                pass
        assert B._now is bar
        g.play(seconds=2.0)
        try:
            click(s, "consumable_healing_tonic")
            raise AssertionError("he is not injured")
        except ValueError:
            assert B._now is None
        room, s.world.room_bits = s.world.room_bits, s.world.used_bits() + 100
        click(s, "potato")
        assert B._now is None, "no room: eaten without a bar"
        g.play(seconds=2.0)
        assert count(s, "potato") == 1
        s.world.room_bits = room


def test_healing_things():
    with Started(ALTA_USE_BAR="heal,bandage", **EAT) as g:
        fresh()
        s = g.server
        click(s, "potato")
        assert B._now is None, "`eat` is not among the words"
        g.play(seconds=2.0)
        s.world.health.damage(50, "test")
        click(s, "bandage_t2")
        assert B._now.text == "Bandaging" and B._now.seconds == 3.0
        s.item_moves.healing.stop("a test")
        assert B._now is None and count(s, "bandage_t2") == 4, "broken off: the bar goes at once"
        s.item_moves.healing.minor = 1
        click(s, "consumable_healing_tonic")
        assert B._now.text == "Drinking the tonic" and B._now.seconds == 1.5
        g.play(seconds=2.0)
        assert B._now is None and count(s, "consumable_healing_tonic") == 1
        clean(g)
    with Started(ALTA_USE_BAR="1", **EAT) as g:
        fresh()
        g.server.world.health.damage(50, "test")
        click(g.server, "bandage_t2")
        assert B._now is None, "the game has no bar for a bandage: only by its own word"


def test_two_bars_share_one_number():
    """hold_bar.py's bar goes and use_bar.py's stays, and the other way round: the part's number is told as long as one of them needs it."""
    with Started(ALTA_USE_BAR="1", ALTA_HOLD_BAR="1", ALTA_PROMPTS="1", **EAT) as g:
        fresh()
        s = g.server
        H._announce("box")
        H._now = first = H.Bar(s, ("box", 1), 5.0, s.world.clock)
        H._end(first)                                            # its number is taken back in 5 s
        g.play(seconds=4.0)
        click(s, "potato")
        g.play(seconds=1.2)
        assert B._now is not None and H.PART_NUMBER in producer.ANNOUNCED and len(B.with_parts(BODY, 3)) == 3
        g.play(seconds=3.0)
        H._now = second = H.Bar(s, ("box", 1), 5.0, s.world.clock)
        g.play(seconds=0.1)                                      # Aim.done ends it: nobody holds F
        assert H._now is None and second.ended > 0
        g.play(seconds=3.0)
        assert H.PART_NUMBER in producer.ANNOUNCED, "the second went less than 5 s ago"
        g.play(seconds=3.0)
        assert H.PART_NUMBER not in producer.ANNOUNCED
        clean(g)


def test_the_words_run_out_safely():
    fresh()
    numbers = [B._number(f"Eating {n}") for n in range(40)]
    assert len(set(numbers[:29])) == 29 and set(numbers[29:]) == {B.EATING} and min(numbers) >= 27170 and max(numbers) <= 27199
    assert B._number("Eating 3") == numbers[3]
    fresh()


def test_off_the_bar_is_not_there():
    with Started(**EAT) as g:
        fresh()
        s, told = g.server, dict(producer.ANNOUNCED)
        version = s.panels.version
        click(s, "potato")
        assert B._now is None and s.panels.version == version and producer.ANNOUNCED == told and B.with_parts(BODY, 3) is BODY


def visit(stub):
    """Every message the game gets while one eats, heals and skins with both switches off. `stub`: as if this file's two modules were not there."""
    kept = {(m, n): getattr(m, n) for m, n in ((B, "begin"), (B, "end"), (B, "with_parts"), (R, "has_button"), (R, "follow"), (R, "stay"))}
    if stub:
        B.begin, B.end, B.with_parts = lambda *a: False, lambda *a: None, lambda rows, entity: rows
        R.has_button, R.follow, R.stay = lambda *a: False, lambda *a: None, lambda part, usual: usual
    kept_bag = {**EAT, **SKIN, "ALTA_BAG": BAG + ",skinning_knife_t1", "ALTA_HOLD_BAR": "skin", "ALTA_PROMPTS": "1", "ALTA_GATHER_SEED": "7"}
    try:
        with Started(**kept_bag) as g:
            fresh()
            U._numbers.clear(), U._numbers.update({t: n for n, t in U.FIXED.items()})
            s = g.server
            before = len(s.transport.sent)
            click(s, "potato"), g.play(seconds=2.0)
            s.world.health.damage(50, "test")
            click(s, "bandage_t2"), g.play(seconds=1.0)
            s.item_moves.healing.stop("a test")
            dead_doe(g)
            g.play(seconds=1.0), g.play(F, seconds=5.5), g.play(seconds=6.0)
            assert U._now.shown and count(s, "potato") == 2
            return [bytes(row[0]) if isinstance(row, tuple) else bytes(row) for row in s.transport.sent[before:]]
    finally:
        for (m, n), f in kept.items():
            setattr(m, n, f)


def test_off_every_byte_is_the_same():
    """Each visit in a process of its own with the same dice, one after the other."""
    import subprocess
    env = {**{k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}, "PYTHONHASHSEED": "0", "PYTHONIOENCODING": "utf-8",
           "PYTHONDONTWRITEBYTECODE": "1", "ALTA_WORLD_PACKETS": os.environ.get("ALTA_WORLD_PACKETS", "24")}
    said = []
    for how in ("--stub", "--real"):
        run = subprocess.run([sys.executable, os.path.abspath(__file__), how], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
        said.append([x for x in run.stdout.decode("utf-8", "replace").splitlines() if x.startswith("BYTES")])
        assert run.returncode == 0 and len(said[-1]) == 1, run.stdout[-1500:]
    print("  ", said[0][0])
    assert said[0] == said[1], said


# --- the hint at a dead animal ------------------------------------------------------------------------------------------
def dead_doe(g):
    s = g.server
    g.say("/spawn doe", 1.0)
    doe = next(n for n, t in s.world.things.items() if "doe" in t.key)
    s.combat.dead.add(doe)
    s.gather.body = lambda: doe if doe in s.world.things and doe not in s.gather.skinned else None
    return doe


def shown_now():
    part = U._now
    return next((t for t, n in U._numbers.items() if n == part.active), None) if part.active is not None else None


def test_the_button_is_enough():
    with Started(ALTA_HINT_RULES="carcass", ALTA_PROMPTS="1", **SKIN) as g:
        doe = dead_doe(g)
        assert Q.shown(g.server.world, doe).kind == "carcass"
        before = U._now.shown
        g.play(seconds=2.0), g.play(F, seconds=1.0)
        assert g.server.gather._skin is not None and U._now.shown == before, "neither near it nor while he skins"
        g.play(F, seconds=5.0)
        assert doe in g.server.gather.skinned
        clean(g)
    with Started(ALTA_PROMPTS="1", **SKIN) as g:
        dead_doe(g)
        g.play(seconds=2.0)
        assert shown_now() == R.SKIN, "off: as before"


def test_without_the_button_it_ends():
    with Started(ALTA_HINT_RULES="carcass,ends", **SKIN) as g:
        doe = dead_doe(g)
        g.play(seconds=1.0)
        assert shown_now() == R.SKIN, "no button: the banner is all he has"
        g.play(F, seconds=0.3)
        assert g.server.gather._skin is not None and shown_now() is None, "he does it already"
        g.play(seconds=1.0)
        g.server.gather._hinted.clear()
        g.play(seconds=1.0)
        assert shown_now() == R.SKIN
        g.server.gather.body = lambda: None
        g.play(seconds=0.2)
        assert shown_now() is None, "he walked away"
        assert doe not in g.server.gather.skinned
        clean(g)


def test_a_hint_is_short_and_a_challenge_is_not():
    for rules, first, long in (("short", 2.5, 3.8), ("", 6.0, 6.0)):
        with Started(ALTA_HINT_RULES=rules, ALTA_HUD_STATUS="1") as g:
            part = U._now
            for text, stays in ((R.SKIN, first), ("What you lost lies where you died: go and get it"[:48], long)):
                part.queue.clear(), part.over()
                g.play(seconds=1.0)
                U.hint(text)
                assert part.active is not None and R.stay(part, 6.0) == stays, (rules, text, R.stay(part, 6.0))
                state = part._message_state(U._shape(U.MESSAGE))
                assert state["var_values"][U.ACTIVE].items[0].values[U.TM_DURATION] == stays, "the game is told the same seconds"
                g.play(seconds=stays - 0.3)
                assert part.active is not None
                g.play(seconds=0.6)
                assert part.active is None
            g.play(seconds=1.0)
            part.say("Company Tier 2")
            assert part.active is not None and R.stay(part, 6.0) == 6.0, "a tier is no hint"


if __name__ == "__main__":
    if sys.argv[1:2] in (["--stub"], ["--real"]):
        import hashlib
        from tests.test_coffin import _fixed_dice
        _fixed_dice()
        told = visit(sys.argv[1] == "--stub")
        print(f"BYTES {len(told)} datagrams, {sum(map(len, told))} bytes, {hashlib.sha256(b''.join(told)).hexdigest()[:24]}")
        sys.exit()
    sim.load_adic(sim.DEFAULT_ADIC_PATH)
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or any(a in name for a in sys.argv[1:])):
            test(), print(name, "OK")
