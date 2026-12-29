"""Things from lawless land (ds/world/lawless_marks.py), with the whole server and the settings of run_everything.bat.
Standalone: python tests/test_lawless_marks.py [part of a name]"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ds.world import equipment, hud_status, lawless as X, lawless_marks as M, producer  # noqa: E402
from tests import test_lost_gear as T  # noqa: E402
from tests.test_camps import go, started  # noqa: E402

RECIPE, KNOWN, FIRE = "crafting_recipe_axe_t2", "axe_t2", "processing_station_campfire"


def on(**more):
    return started(**{"ALTA_START_KIT": "test", "ALTA_BANDITS": "0", "ALTA_LAWLESS": "1", M.SWITCH: "1", "ALTA_LOST_GEAR": "1", "ALTA_CHAT_COMMANDS": "1",
                      "ALTA_ITEM_DROP": "1", "ALTA_BUILDING_ITEMS": "1", **more})


class Said:
    """What the red line and the banner were told."""
    def __enter__(self):
        from ds.world import red_message                 # patched too: with worker 3's file it does not go through hint() any more
        self.lines, self.was = [], (hud_status.hint, red_message.say)
        hud_status.hint = lambda text: self.lines.append(text) or True
        red_message.say = lambda text, seconds=3.0: self.lines.append(text) or True
        return self.lines

    def __exit__(self, *_):
        from ds.world import red_message
        hud_status.hint, red_message.say = self.was


def wild(g):
    """Into lawless land, and lawless."""
    from tests.test_lawless import inside
    x, y, z = inside(X.now())
    go(g, x - 1500, y, 9.0, z)
    assert X.active()


def home(g):
    """Back at the start, on a tent's claim."""
    s = g.server
    x, y = s.world.outposts.start[:2]
    go(g, x + 9_000, y, 16.0)
    assert not X.active()


def slot_of(g, key):
    return next(n for n, row in g.server.world.bag.slots.items() if row[1] == key)


def lawless(g, key):
    return sum(M.marked(row[0]) for row in g.server.world.bag.slots.values() if row[1] == key)


def give(g, key, n=1):
    said = g.say(f"/give {key} {n}", 1.0)
    assert key in g.bag(), said


def ok(g):
    assert not g.server.world_errors and not [x for x in g.faults.lines if "LAWLESS" in x or "failed" in x], g.faults.lines


def test_off_is_nothing():
    for more in ({M.SWITCH: ""}, {"ALTA_LAWLESS": ""}):
        with on(**more) as g:
            assert M.now() is None and not hasattr(g.server, "lawless_marks") and M.lost(g.server) is None
            entity = next(iter(g.server.world.bag.slots.values()))[0]
            assert M.marked(entity) == 0 and M.icon(entity) == {} and M.clean("iron_ore", 5) == 5 and M.no_learning(entity) == ""
            assert M.no_bag("iron_ore", 1) == "" and M.body_scripts("1,2") == "1,2" and M.live_state(397, {}) is None


def test_marked_there_and_ours_at_home():
    with on() as g, Said() as said:
        give(g, "iron_ore", 10)
        assert lawless(g, "iron_ore") == 0
        wild(g)
        assert lawless(g, "iron_ore") == 0, "what he brought is his"
        give(g, "iron_ore", 5), give(g, "coal", 3)
        assert lawless(g, "iron_ore") == 5 and lawless(g, "coal") == 3
        assert sum(line.startswith("Lawless:") for line in said) == 1, said
        text = X.now().answer(*g.server.world.player.position[:2])
        assert "Lawless in your bags" in text and "5 " in text and "own land" in text, text
        home(g)
        assert lawless(g, "iron_ore") == 5, "out of it is not enough"
        tent(g)
        g.play(seconds=1.0)
        assert lawless(g, "iron_ore") == 0 and lawless(g, "coal") == 0 and any("yours now" in line for line in said), said
        assert all(len(line) <= hud_status.LETTERS for line in said), said
        ok(g)


def tent(g):
    x, y, _ = g.server.world.player.position
    building = g.server.trade.placing.building
    g.server.giver.give("building_tent", 1)
    g.play(seconds=1.0)
    g.server.trade.placing.put_up("building_tent")
    g.play(seconds=0.5)
    claim = building.claims()[0]
    go(g, *claim.place[:2], 1.0)
    assert building.claim_at(*g.server.world.player.position[:2])


def test_the_older_rule():
    with on(**{M.SWITCH: "out"}) as g:
        wild(g)
        give(g, "coal", 3)
        assert lawless(g, "coal") == 3
        home(g)
        g.play(seconds=0.5)
        assert lawless(g, "coal") == 0


def test_a_recipe_waits():
    with on() as g, Said() as said:
        wild(g)
        give(g, RECIPE)
        part, bag = g.server.world.learning if hasattr(g.server.world, "learning") else learning_now(), g.server.world.bag
        known = dict(part.book(""))
        assert part.use(bag, slot_of(g, RECIPE)) is None
        assert RECIPE in g.bag() and part.book("") == known and KNOWN not in known
        assert said[-1] == "Recipes cannot be learned while they are lawless", said
        home(g), tent(g), g.play(seconds=1.0)
        assert part.use(bag, slot_of(g, RECIPE)) and KNOWN in part.book("") and RECIPE not in g.bag()


def learning_now():
    from ds.world import learning
    return learning.now()


def test_moves_keep_the_marks():
    """Split, put on, dropped and picked up, stored and taken out: no mark is lost or doubled."""
    with on() as g:
        s = g.server
        bag = s.world.bag
        give(g, "iron_ore", 10)
        wild(g)
        give(g, "iron_ore", 6), give(g, "hat_t3")
        slot = slot_of(g, "iron_ore")
        entity, key, n = bag.slots[slot]
        free = next(k for k in range(99) if k not in bag.slots)
        bag.slots[slot], bag.slots[free] = (entity, key, n - 4), (999_001, key, 4.0)      # as a split
        assert lawless(g, "iron_ore") == 6
        del bag.slots[free]
        bag.slots[slot] = (entity, key, n)
        assert lawless(g, "iron_ore") == 6
        worn = equipment.now()
        worn.equip(slot_of(g, "hat_t3"))
        g.play(seconds=0.5)
        hat = next(e for e, k in worn.worn.values() if k == "hat_t3")
        assert M.marked(hat) == 1
        home(g)
        moves = s.item_moves if hasattr(s, "item_moves") else s.trade.moves
        moves.drop(bag, slot_of(g, "iron_ore"), 0)
        g.play(seconds=0.5)
        left = lawless(g, "iron_ore")
        gone = 6 - left
        assert M.now().loose.get("iron_ore", 0) == gone and gone > 0
        give(g, "iron_ore", 16 - int(g.bag().get("iron_ore", 0)))
        assert lawless(g, "iron_ore") == 6 and not M.now().loose, "picked up again"
        ok(g)


def test_what_does_not_take_them():
    with on() as g, Said() as said:
        s = g.server
        give(g, "iron_ore", 10)
        wild(g)
        give(g, "iron_ore", 6)
        assert M.no_bag("iron_ore", 10) == "" and M.no_bag("iron_ore", 11) and "horse" in said[-1]
        slot = slot_of(g, "iron_ore")
        entity, key, n = s.world.bag.slots[slot]
        s.world.bag.slots[slot] = (entity, key, n - 10)           # ten clean ones went into the horse's bags
        M.clean_went()
        assert lawless(g, "iron_ore") == 6 and M.clean("iron_ore", 6) == 0
        assert M.no_use(entity, "a weapon") == "Lawless things do not go into a weapon" == said[-1]


def test_the_real_bags_fire_and_gun():
    """Through the parts themselves: a horse's bags, the player's own campfire, a gun's mod slot. Refused, and nothing is gone."""
    from ds.world import weapon_mods
    with on(ALTA_STATIONS="1") as g, Said() as said:
        s = g.server
        s.panels.purse.add("cash", 500)
        give(g, "timber_base", 4), give(g, FIRE)
        wild(g)
        s.stable.near_keeper = s.stable.gear_on = None
        s.stable.buy("mule")
        s.stable._in_reach = lambda far: True
        give(g, "timber_base", 5)
        assert "horse" in s.stable.stow("timber_base", 5) and g.bag()["timber_base"] == 9 and not s.stable.animal.bags
        assert "into the bags" in s.stable.stow("timber_base", 3)
        assert g.bag()["timber_base"] == 6 and lawless(g, "timber_base") == 5, "the clean ones went"
        s.trade.placing.put_up(FIRE)
        fire = next(n for n, key in s.trade.placing.up.items() if key == FIRE)
        s.trade.stations.add_fuel(fire, "timber_base", 5)
        assert g.bag()["timber_base"] == 5 and lawless(g, "timber_base") == 5, "only the one that is his"
        try:
            s.trade.stations.add_fuel(fire, "timber_base", 1)
            raise AssertionError("lawless fuel")
        except ValueError as ex:
            assert "own station" in str(ex) and said[-1] == str(ex)
        assert g.bag()["timber_base"] == 5
        mod = next(m for m, row in weapon_mods.mods().items() if row["fits"] == weapon_mods.FITS["rifle_lever_action"][0])
        give(g, mod)
        s.weapon_mods._bench_near = lambda: True
        s.body_anim.select(1), g.play(seconds=1.5)
        try:
            s.weapon_mods.add(mod)
            raise AssertionError("a lawless mod")
        except ValueError as ex:
            assert "lawless" in str(ex).lower(), ex
        assert mod in g.bag()
        ok(g)


def test_a_rejoin_in_lawless_land_clears_nothing():
    """After a join the player is not lawless for 5 s, wherever he stands: that is not the way out, by neither rule."""
    for more in ({M.SWITCH: "out"}, {M.SWITCH: "1", "ALTA_BUILDING": "0"}):
        with on(**more) as g:
            wild(g)
            give(g, "coal", 3)
            s, saved = g.server, M.now().dump()
            X.now().active, X.now()._since = False, None              # as lawless.joined does
            s.lawless_marks = M._now = again = M.Marks(s)
            again.load(saved)
            s.world.at(s.world.clock + M.STEP, again.step)
            g.play(seconds=8.0)
            assert X.active() and lawless(g, "coal") == 3, (more, lawless(g, "coal"))
            home(g)
            g.play(seconds=0.5)
            assert lawless(g, "coal") == 0
            ok(g)


def test_a_marked_bag_with_two_clean_stacks():
    """Both are remembered as lawless, not only the bigger one."""
    with on() as g:
        s, worn = g.server, equipment.now()
        give(g, "coal", 1)
        wild(g)
        give(g, "inventory_expansion_fishing_bag_t2")
        worn.equip(slot_of(g, "inventory_expansion_fishing_bag_t2"))
        pouch, coal = worn.pouches["bag"], s.world.bag.slots.pop(slot_of(g, "coal"))
        M.now().seen.update({coal[0]: ("coal", 4.0), 999_002: ("coal", 6.0)})      # his own, from before
        pouch.slots[0], pouch.slots[1] = (coal[0], "coal", 4.0), (999_002, "coal", 6.0)
        assert M.marked(coal[0]) == 0 and M.marked(999_002) == 0
        T.die(g)
        assert sum(n for key, n, _ in s.lost_gear.rows[-1]["holds"] if key == "coal") == 10 and "bag" not in worn.worn
        assert M.now().loose["coal"] == 10, M.now().loose


def test_a_death_takes_them():
    """Backpack, worn, in the hand: each is in the box once, and comes back, lawless again. What was his before stays."""
    with on() as g:
        s = g.server
        bag, anim = s.world.bag, s.body_anim
        give(g, "iron_ore", 10)
        wild(g)
        give(g, "iron_ore", 6), give(g, "hat_t3"), give(g, X.TOKEN, 4), give(g, "rifle_repeater")
        equipment.now().equip(slot_of(g, "hat_t3"))
        new = max(row[0] for row in bag.slots.values() if row[1] == "rifle_repeater")
        assert M.marked(new) == 1
        at = next(n for n, row in bag.slots.items() if row[0] == new)
        bag_before = dict(g.bag())
        s.item_moves.on_equip("rifle_repeater", new, at) if hasattr(s, "item_moves") else s.trade.moves.on_equip("rifle_repeater", new, at)
        g.play(seconds=1.0)
        assert M.marked(new) == 1 and new in anim.entity.values()
        T.die(g)
        boxed = {}
        for key, n, _ in s.lost_gear.rows[-1]["holds"]:
            boxed[key] = boxed.get(key, 0) + n
        assert boxed["iron_ore"] == 6 and boxed["hat_t3"] == 1 and boxed[X.TOKEN] == 4 and boxed["rifle_repeater"] == 1
        assert g.bag()["iron_ore"] == 10 and X.TOKEN not in g.bag() and not equipment.now().worn.get("hat") and new not in [
            anim.entity[n] for n in anim.slots]
        g.play(seconds=1.0)
        T.wake(g)
        s.lost_gear.take(s.lost_gear.rows[-1])
        g.play(seconds=1.0)
        assert g.bag()["iron_ore"] == 16 and lawless(g, "iron_ore") == 6 and g.bag()[X.TOKEN] == 4 \
            and g.bag()["hat_t3"] == bag_before.get("hat_t3", 0) + 1, "a test before may have left a hat on"
        assert g.bag()["rifle_repeater"] == bag_before["rifle_repeater"] and lawless(g, "hat_t3") == 1 and not s.lost_gear.rows
        ok(g)


def test_a_death_outside_takes_none():
    with on() as g:
        wild(g)
        give(g, "coal", 2)
        home(g)
        assert lawless(g, "coal") == 2
        T.die(g)
        assert g.bag()["coal"] == 2 and all(h[0] != "coal" for row in g.server.lost_gear.rows for h in row["holds"])


def test_the_satchel():
    with on() as g:
        s = g.server
        give(g, X.SATCHEL)
        worn = equipment.now()
        worn.equip(slot_of(g, X.SATCHEL))
        wild(g)
        give(g, "coal", 3), give(g, X.TOKEN, 2)
        slot, pouch = next(iter(worn.pouches.items()))
        n = slot_of(g, "coal")
        pouch.slots[0] = s.world.bag.slots.pop(n)
        assert not pouch.accepts(X.TOKEN)
        T.die(g)
        keys = [h[0] for h in s.lost_gear.rows[-1]["holds"]]
        assert "coal" not in keys and X.TOKEN in keys and pouch.slots, keys


def test_saved_and_there_again():
    with on() as g:
        wild(g)
        give(g, "coal", 3), give(g, "hat_t3")
        equipment.now().equip(slot_of(g, "hat_t3"))
        M.now().loose["iron_ore"] = 2.0
        saved = M.now().dump()
        assert sorted(row[0] for row in saved["at"]) == ["bag", "worn"]
        bag = g.server.world.bag
        for slot, (entity, key, n) in list(bag.slots.items()):    # a rejoin deals other numbers
            if key == "coal":
                bag.slots[slot] = (entity + 5_000, key, n)
        g.server.lawless_marks = M._now = again = M.Marks(g.server)
        again.load(saved)
        assert again.dump()["at"], "nothing is lost when it is saved at once"
        g.server.world.at(g.server.world.clock + M.STEP, again.step)
        g.play(seconds=6.0)
        assert lawless(g, "coal") == 3 and again.loose == {"iron_ore": 2.0} and again.dump() == {**saved, "at": again.dump()["at"]}
        assert sorted(map(str, again.dump()["at"])) == sorted(map(str, saved["at"]))


def test_the_file_keeps_them():
    """Written to the saved game, the server started anew, joined again: the same things are lawless, and only those."""
    from tests.test_lawless import ON, beside, inside
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    more = {**ON, "ALTA_PEOPLE": "0", "ALTA_TRADE": "1", M.SWITCH: "1", "ALTA_BUILDING": "1", "ALTA_WORLD_START": "1"}

    def bad(one):
        bag = one.s.world.bag
        return sorted((row[1], M.marked(row[0])) for row in bag.slots.values() if M.marked(row[0]))
    with Clock() as clock:
        v = One("lawless_marks", clock, **more).join(seconds=6.0)
        v.s.giver.give("iron_ore", 4)
        v.play(None, 1.0)
        v.play(beside(inside(X.now()), 1500.0), 9.0)
        assert X.active()
        v.s.giver.give("iron_ore", 3), v.s.giver.give("coal", 2)
        v.play(None, 1.0)
        assert bad(v) == [("coal", 2.0), ("iron_ore", 3.0)], bad(v)
        v.leave()
        w = One("lawless_marks", clock, **more).join(seconds=8.0)
        assert bad(w) == [("coal", 2.0), ("iron_ore", 3.0)], (bad(w), M.now() and M.now().rows)
        have = sum(row[2] for row in w.s.world.bag.slots.values() if row[1] == "iron_ore")
        assert have == 7
        w.leave()


def test_icon_and_sign():
    """Both forms can be written, and only when they are asked for."""
    from ds.world.inventory import _STACK, SlotMap
    with on(**{M.ICON: "1", M.SIGN: "1"}) as g:
        wild(g)
        give(g, "coal", 3)
        row = g.server.world.bag._container_values()
        marked = [stack for ledger in row.values() if isinstance(ledger, SlotMap) for stack in ledger.slots.values()
                  if _STACK.index("TEMP_LawlessCount") in stack.values]
        assert [stack.values[_STACK.index("TEMP_LawlessCount")] for stack in marked] == [3.0]
        from ds.world import script_state, sim
        state = M.live_state(397, script_state.state_for(sim.ADIC_RECORDS[397], 2))
        assert state["branch_value"] == 1 << 4 | 1 << 22 and state["var_values"][5] is True
        assert "397" in M.body_scripts("40,44").split(",")
        g.play(seconds=2.0)
        ok(g)


if __name__ == "__main__":
    asked, bad = sys.argv[1:], 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not asked or any(part in name for part in asked)):
            try:
                test()
                print("ok", name, flush=True)
            except Exception:  # noqa: BLE001
                import traceback
                bad += 1
                print("FAILED", name, flush=True)
                traceback.print_exc()
    sys.exit(bool(bad))
