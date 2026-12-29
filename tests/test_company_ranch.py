"""Company progress, the ranch's page, the stables and the permissions (company_page.py, ranch.py, permission.py) in the whole server:
the switches of run_everything.bat, keys of 0.13 s, clicks as the game's own messages. No port is opened, no save of the owner is
touched. `python tests/test_company_ranch.py [name]`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import building as B, company_page as C, horses, hud_track, permission as M, producer, prompts, ranch as R, red_message, shop_window as W  # noqa: E402
from ds.world.inventory import ITEMS  # noqa: E402
from ds.world.trade import Refused  # noqa: E402
from tests.test_build_menu import Built  # noqa: E402
from tests.test_everything import switches  # noqa: E402

J, F, P = 36, 25, 84
MINE = {"ALTA_RED_MESSAGES": "0", "ALTA_COMPANY_PAGE": "1", "ALTA_COMPANY_REWARDS": "1", "ALTA_RANCH_PAGE": "1", "ALTA_RANCH_NAME": "1", "ALTA_PERMISSION": "1"}
WHO = "Test Rider"


class Land(Built):
    def __init__(self, **more):
        super().__init__(**{**switches(), **MINE, "ALTA_MENUS_NAME": WHO, "ALTA_BUILD_MENU": "0", **more})

    def __enter__(self):
        from ds.world import progression
        progression._kept.clear()                        # what the test before counted
        progression._last = None
        super().__enter__()
        s = self.server
        s.begun_play.character_name = WHO
        self.red, self._say = [], red_message.say
        red_message.say = lambda text, seconds=3.0: self.red.append(text) or True
        self.home = tuple(s.world.player.position)
        return self

    def __exit__(self, *a):
        red_message.say = self._say
        super().__exit__(*a)

    def put(self, key, north=0.0):
        """One of these in front of him, `north` from where he began, a little on when something of the world stands there."""
        s = self.server
        x, y, z = self.home
        for more in range(8):
            s.world.player.position = (x, y + north + 400.0 * more, z)
            self.play(seconds=0.1)
            s.world.player.position = (x, y + north + 400.0 * more, z)
            s.trade.yaw = s.commands.yaw = 0.0
            before = set(self.up)
            try:
                s.trade.placing.put_up(key, paid=True)
            except Refused as ex:
                assert "stands there already" in str(ex), ex
                continue
            self.play(seconds=0.5)
            return next(n for n in self.up if n not in before)
        raise AssertionError("no free spot")

    def ranch(self):
        return self.put(B.RANCH)

    def click(self, start, event=W.RIGHT_CLICK):
        seen = []
        for _ in range(4):                               # so many pages at most
            names = self.names()
            if any(n.startswith(start) for n in names):
                return super().click(start, event)
            seen.append(names)
            if not any(n.startswith("More >") for n in names):
                break
            super().click("More >")
        raise AssertionError((start, seen))

    def before(self, number, off=150.0):
        """Stands before this thing and looks at it."""
        s = self.server
        x, y, _ = s.world.things[number].place
        s.world.player.position = (x - off, y, self.home[2])
        s.trade.yaw = s.commands.yaw = 0.0
        self.play(seconds=0.1)
        s.world.player.position = (x - off, y, self.home[2])

    def open(self, number):
        self.before(number)
        self.tap(F)
        assert self.window.open, self.faults.lines

    def title(self):
        return next((t for t, n in W._texts.items() if n == self.window.title), None)

    def note(self):
        return self.window.note

    def finish(self, tier, many=None):
        """So many of the tier's challenges are done, as the game would count them."""
        c = self.server.challenges
        for one in c.company(tier)[:many]:
            for o in one.objectives:
                c._fill(o, set())
        c._look()
        self.play(seconds=0.5)

    def fine(self):
        assert not self.faults.lines, self.faults.lines


def test_j_opens_the_company():
    with Land() as g:
        g.finish(1, 1)
        g.tap(J)
        assert g.window.open and not g.server.panels.open == C.WINDOW and g.title() == "Test Rider's Company Progress"
        names = g.names()
        rows = g.window.page.lines()
        assert len(rows) == 10 and rows[-1].name.endswith("done 3/3") and " 0/" in rows[0].name, [r.name for r in rows]
        assert "Rewards of this tier >" in names and "The other tiers >" in names and len(names) <= 12, names
        assert g.window.page.hint == "Tier 1 Outlanders: 1 of 10 done", g.window.page.hint
        first = rows[0].name.split(" >")[0]
        g.click(first, W.LEFT_CLICK)
        assert g.title() == first and any(n.startswith("- ") and "0/" in n for n in g.names()), g.names()
        assert "Rewards, by mail:" in g.names() or "It pays nothing by itself" in g.names()
        g.click("< Back to the challenges")
        g.click("Rewards of this tier >")
        assert g.names()[0] == "Unlock Tier 2, at 7 of 10" and "- 100 gold coins" in g.names(), g.names()
        g.click("< Back"), g.click("The other tiers >")
        assert g.names()[0].startswith("Tier 1 Outlanders > 1/10") and ", locked > 0/17" in g.names()[1] and "- 6 more of tier 1 open tier 2" in g.names(), g.names()
        g.click("Tier 3")
        assert g.window.page.hint.startswith("Tier 3 Syndicate, locked: 0 of 14")
        g.tap(J)
        assert not g.window.open and g.server.panels.open is None, "J closes it"
        g.play(seconds=2.5)
        assert not [t for t, n in W._texts.items() if n in producer.ANNOUNCED], "nothing of it is said any more"
        g.tap(J)
        assert g.window.open and C.door(g.server.trade).watched is g.window
        x, y, z = g.home
        g.server.world.player.position = (x + 500, y, z)
        g.play(seconds=2.5)
        assert not g.window.open and not g.window._watching, "who walks away has it closed"
        assert g.say("/window challenges_party").endswith("is open") and g.window.open
        assert g.say("/window challenges_party").endswith("is closed") and not g.window.open
        g.play(seconds=2.5)
        g.tap(J)                                             # and beside the other windows
        g.tap(35)
        assert g.server.panels.open == "challenges_personal"
        g.fine()
    print("J: the challenges, the tiers, the rewards, closing: OK")


def test_j_without_the_page_or_with_the_games_window():
    with Land(ALTA_COMPANY_PAGE="0") as g:
        g.tap(J)
        assert g.server.panels.open == C.WINDOW
    with Land(ALTA_COMPANY="manager") as g:
        g.tap(J)
        assert g.server.panels.open == C.WINDOW, "the game's own window has J when company.py fills it"


def test_a_tier_pays_once():
    with Land() as g:
        s = g.server
        letters = lambda: [(x.sender, x.subject, x.money, x.items) for x in s.mail.letters if x.text in ("Unlock Tier 2", "100% Completion Reward")]  # noqa: E731
        g.finish(1, 6)
        assert not letters() and s.tiers.tier == 1
        g.finish(1, 7)
        assert s.tiers.tier == 2 and [x[3] for x in letters()] == [[["processing_station_industrial_furnace", 1.0]]], letters()
        g.finish(1)
        assert len(letters()) == 2 and letters()[1][2] == {"coins": 100.0} and letters()[1][3] == [["component_weapon_rare_t1_t2_t3", 2.0]]
        assert letters()[0][0] and letters()[0][1], "with the game's sender and subject"
        assert C.pay(s) == 0 and not C.owed(s) and {"challenge:Ranch_Tier1", "challenge:Ranch_Tier1_Full"} <= s.rewards.paid
        s.rewards.load(s.rewards.dump())
        C.joined(s)
        assert len(letters()) == 2, "not again after a load and a join"
        s.rewards.paid -= {"challenge:Ranch_Tier1_Full"}     # a save from before this file: it is owed, and comes at the join
        C.joined(s)
        assert len(letters()) == 3
        for row in [r for t in C.TIERS for r in s.challenges.set_rewards(t)]:
            for item in row["reward"].get("items", ()):
                assert item["key"] in ITEMS or item["key"] == "coins_gold", item
        s.mail.send, s.rewards.paid = None, s.rewards.paid - {"challenge:Ranch_Tier1_Full"}      # no letter can be written: at once
        before = s.panels.purse.amounts.get(849, 0.0)
        C.pay(s)
        assert s.panels.purse.amounts[849] == before + 100.0
    with Land(ALTA_COMPANY_REWARDS="0") as g:
        g.finish(1)
        assert not [x for x in g.server.mail.letters if x.text == "Unlock Tier 2"]
    print("the letters of a tier, once: OK")


def test_the_ranchs_page_and_name():
    with Land() as g:
        s = g.server
        said = lambda: producer.ANNOUNCED.get(hud_track._now.numbers[0])  # noqa: E731
        g.play(seconds=1.5)
        region = said()
        assert region and "Ranch" not in region and R.land_name(s.world, *g.home[:2]) is None
        second = hud_track._now.numbers[1]
        post = g.ranch()
        g.play(seconds=1.5)
        assert said() == "Test Rider's Company Ranch" and hud_track._now.numbers[0] in R.NUMBERS and hud_track._now.numbers[1] == second
        state = hud_track._now.location_state({"var_members": 33, "branch_value": 0})
        assert state["var_values"][hud_track.ZONE_NAME].number == hud_track._now.numbers[0] and hud_track.ZONE_TAGS in state["var_values"]
        g.open(post)
        assert g.title() == "Test Rider's Company Ranch", g.title()
        names = [r.name for r in g.window.page.lines()]
        assert "- Size: 80 m by 80 m" in names and "- Members: 1 of 4" in names and "- Houses: 0 of 8" in names and "- Things: 0 of 450" in names, names
        assert not any("Build menu" in n for n in names) and g.window.page.hint == "Company Only"
        g.click("What you may do here >")
        assert len(g.names()) == 8 and all(n.endswith(": yes") for n in g.names()[:7]), g.names()
        g.click("< Back"), g.click("Company progress >")
        assert g.title() == "Test Rider's Company Progress"
        g.click("< Back"), g.click("Manage Stables >")
        assert g.names()[0] == "Purchased horses will appear here"
        x, y, z = g.home
        s.world.player.position = (x + 9000, y, z)
        g.play(seconds=2.5)
        assert not g.window.open and said() != "Test Rider's Company Ranch"
        g.fine()
    with Land(ALTA_BUILD_MENU="1") as g:
        g.open(g.ranch())
        g.click("Build menu >")
        assert g.title() == "Build" or "Walls, floors, roofs >" in g.names(), (g.title(), g.names())
    with Land(ALTA_RANCH_NAME="0") as g:
        g.ranch()
        g.play(seconds=1.5)
        assert not [n for n in R.NUMBERS if n in producer.ANNOUNCED]
    print("the ranch: name, page, permissions: OK")


def test_the_stables():
    with Land() as g:
        s = g.server
        g.ranch()
        g.put("building_stables", 1500)
        g.play(seconds=2.6)
        building = s.trade.placing.building
        (table, house), = R.tables(building).items()
        assert g.up[house] == "building_stables" and table in building.parts[house] and prompts.shown(s.world, table).kind == "stables"
        stable = R._stable()
        s.panels.purse.amounts[771] = 9000.0
        stable.near_keeper = None
        assert "bought" in stable.buy("mule")
        a = stable.animal
        g.play(seconds=0.5)
        g.open(table)
        assert g.title() == "Manage Stables" and g.names()[0] == "Mule, mule: ACTIVE", g.names()
        g.click("Feed it")
        assert g.note() == "Your horse is not nearby", g.note()
        a.place = tuple(s.world.player.position)
        g.click("Feed it")
        assert g.note().startswith("You have no") and a.bond == 0, g.note()
        g.click("Name it >")
        assert g.names()[0] == "It can be named from bond level 2 on"
        g.click("< Back"), g.click("Follow me")
        assert a.following
        assert stable.number is not None
        g.click("Put it into the stables")
        assert a.away and stable.number is None and not a.following and g.names()[0] == "Mule, mule: INACTIVE", g.names()
        g.play(seconds=2.0)
        assert stable.number is None, "it stays there"
        kept = stable.dump()
        stable.load(kept)
        a = stable.animal
        g.play(seconds=1.0)
        assert a.away and stable.number is None and "in the stables" in g.say("/horse"), "also after a restart"
        g.click("Make Active")
        assert not a.away and stable.number is not None and not stable.dump()["animal"].get("away")
        a.bond = 0.2 * horses.BOND_MAX
        g.window.fill()
        g.click("Name it >"), g.click("Dusty")
        assert a.name == "Dusty" and g.names()[0] == "Dusty, mule: ACTIVE"
        if stable.gear_on:
            key = next(k for k in stable._gear_data()[0] if stable.slot_for(k) == "saddle" and k in ITEMS)
            g.give(**{key: 1})
            g.click("Saddle, shoes and bags >"), g.click("Put on: ")
            assert a.gear["saddle"]["key"] == key and g.names()[0].startswith("Saddle: "), g.names()
            g.click("Saddle: ")
            assert "saddle" not in a.gear and g.bag().get(key) == 1
            g.click("< Back")
        stable.ridden = True
        g.click("Put it into")
        assert g.note() == "Get off first" and not a.away
        stable.ridden = False
        g.click("Put it into")                               # it stands beside the player: the look would be at it
        g.tap(31)
        g.red.clear()
        g.before(table), g.tap(P)            # P's own way and the refusal both tell it; red_message.say shows the same words once
        assert table in s.world.things and house in g.up and set(g.red) == {"It belongs to the stables"}, g.red
        g.red.clear()
        s.trade.placing.take(house)
        g.play(seconds=0.5)
        assert table not in s.world.things and not R.tables(building), "it goes with the house"
        g.fine()
    print("the stables' table: OK")


def test_a_table_from_the_backpack():
    with Land() as g:
        s = g.server
        g.ranch()
        table = g.put(R.TABLE, 900)
        g.play(seconds=2.5)
        g.open(table)
        assert g.title() == "Manage Stables"
        g.tap(31)
        g.before(table), g.tap(P)
        g.play(seconds=1.0)
        assert table not in g.up and g.bag().get(R.TABLE) == 1 and not g.red, (g.up, g.bag(), g.red)
        g.fine()


def test_what_belongs_to_others():
    with Land() as g:
        s = g.server
        x, y, z = g.home
        from ds.world import loot
        chest = s.world.add_thing(loot._spawn(loot.BAG_CARRIER, loot.placed(R.PICTURE), (x + 100.0, y, z), 0.0)).number
        prompts.show(s.world, chest, "station")
        g.before(chest, 100.0), g.tap(P)
        assert not g.red and chest in s.world.things, "READ, HideWhenDenied: the key is silent"
        assert not M.allowed("pickup", chest) and not M.allowed("upgrade", chest) and M.allowed("interact", chest) and M.allowed("open", chest)
        for other in ("carcass", "chest", "vendor", "pick"):
            prompts.show(s.world, chest, other)
            g.tap(P)
        assert not g.red, "P is nothing at these"
        s.world.remove_thing(chest)
        post = g.ranch()
        assert M.allowed("pickup", post) and M.allowed("move", post) and M.allowed("build", (x + 300.0, y)) and M.allowed("build", (x + 90000.0, y))
        assert not M.allowed("build", (x + 300.0, y), who=77) and not M.allowed("pickup", post, who=77), "somebody else"
        M.COMPANY[3] = M.COMPANY[77] = (3, frozenset({3, 77}))
        try:
            assert M.allowed("build", (x + 300.0, y), who=77) and not M.allowed("move", post, who=77), "a member builds, the leader moves"
        finally:
            M.COMPANY.clear()
        box = g.put("storage_box_common_t1", 600)
        g.give(stone=5)
        g.before(box)
        assert "Put" in g.say("/camp put stone 5")
        g.tap(P)
        assert g.red == [M.INSIDE] and box in g.up, g.red
        g.before(box)
        try:
            s.trade._keys(frozenset({P}))
            raise AssertionError("not refused")
        except Refused as ex:                                # ALTA_RED_MESSAGES tells it too: other words would take the line's place
            assert str(ex) == M.INSIDE == g.red.pop()
        g.before(post), g.tap(P)
        assert g.red == [M.INSIDE, M.REMAIN] and post in g.up, g.red
        g.before(box), g.say("/camp take all"), g.tap(P)
        assert box not in g.up and g.bag().get("storage_box_common_t1") == 1 and g.bag().get("stone") == 5
        g.before(post), g.tap(P)
        assert post not in g.up and len(g.red) == 2
        g.fine()
    with Land(ALTA_PERMISSION="0") as g:
        assert not getattr(g.server.trade, "_permission_hooked", False)
    print("P at what is not mine: OK")


def test_my_own_thing_beside_somebody_elses():
    """P took the box down, and then said that he has no permission: for the station behind it (found by the checker)."""
    from ds.world import loot
    with Land() as g:
        s, z = g.server, g.home[2]
        box = g.put("storage_box_common_t1", 600)
        x, y, _ = s.world.things[box].place
        station = s.world.add_thing(loot._spawn(loot.BAG_CARRIER, loot.placed(R.PICTURE), (x + 40.0, y, z), 0.0)).number
        prompts.show(s.world, station, "station")
        g.before(box, 100.0), g.tap(P)
        assert box not in g.up and not g.red, g.red
        g.play(seconds=0.5), g.tap(P)
        assert not g.red and station in s.world.things, g.red
        g.fine()


def test_called_out_of_the_stables():
    with Land() as g:
        s, stable = g.server, R._stable()
        stable.load({})                                      # what the test before bought
        s.panels.purse.amounts[771] = 9000.0
        stable.near_keeper = None
        assert "bought" in stable.buy("mule")
        g.play(seconds=0.5)
        x, y, z = g.home
        stable.animal.place = (x + 1500.0, y, z)
        stable.put_away()
        assert "whistle" in stable.call()
        g.play(seconds=0.5)
        assert stable.number is None, "not first where it was put away"
        g.play(seconds=1.5)
        assert stable.number is not None and not stable.animal.away and abs(stable.animal.place[0] - x) < 400, stable.animal.place
        g.fine()


def test_founding():
    with Land(ALTA_CLAIM_RULES="1") as g:
        s = g.server
        try:
            s.trade.placing.put_up(B.RANCH)
            raise AssertionError("tier 1 has no ranch")
        except Refused as ex:
            assert str(ex) == M.NOT_TIER and g.red == [M.NOT_TIER] and not g.up
        s.tiers.tier = 2
        place = next(p for p in s.world.outposts.places if p.what == "outpost")
        s.world.player.position = (*place.at[:2], g.home[2])
        assert M.founding("building_tent", s.trade) == M.OCCUPIED and not M.founding("storage_box_common_t1", s.trade)
        edge = place.reach - 3000.0 + 1000.0             # its last house, and DistanceFromOutposts past it
        every, s.world.outposts.places = s.world.outposts.places, [place]
        for key, around in (("building_tent", 1181.2 + 200.0), (B.RANCH, 6656.0 + 200.0)):       # READ: the circle round the whole claim
            for more, said in ((-50.0, M.OCCUPIED), (50.0, "")):
                s.world.player.position = (place.at[0] + edge + around + more, place.at[1], g.home[2])
                assert M.founding(key, s.trade) == said, (key, more)
        s.world.outposts.places = every
        s.world.player.position = g.home
        far = min(((p.at[0] - g.home[0]) ** 2 + (p.at[1] - g.home[1]) ** 2) ** .5 - p.reach for p in s.world.outposts.places if p.what == "outpost")
        if far > 6000:
            assert not M.founding(B.RANCH, s.trade)
            g.ranch()
            assert g.up
    print("founding: OK")


def test_the_games_rule():
    A, O = M.Access, M.Owner
    nobody = O()
    assert M.resolve(nobody, A(), 3) and M.resolve(nobody, A(M.PARTY), 3) and not M.resolve(nobody, A(M.PARTY, True), 3)
    assert not M.resolve(O(3), A(M.NONE), 3) and M.resolve(O(3), A(M.PERSONAL), 3) and not M.resolve(O(3), A(M.PERSONAL), 4)
    assert M.resolve(O(3), A(M.PERSONAL, allow=frozenset({4})), 4) and not M.resolve(O(3), A(block=frozenset({4})), 4)
    assert M.resolve(O(party=3), A(M.LEADER), 3) and not M.resolve(O(party=3), A(M.LEADER), 4)
    for what in (*M.RIGHTS, *M._COMPANY_ONLY):
        assert isinstance(M.why(what, 99999, 3), str)
    try:
        M.why("fly", 1)
        raise AssertionError("unknown")
    except ValueError:
        pass


def test_save_and_restart():
    from tests.test_world_save import ALL, given, new_process, say
    from tests.test_world_start import Clock, One
    for name, restart in (("ranch_kept", False), ("ranch_new", True)):
        with Clock() as clock:
            new_process()
            more = {"ALTA_PROGRESSION": "1", "ALTA_CHALLENGES": "1", "ALTA_REWARDS": "1", "ALTA_MAIL": "1", "ALTA_HORSES": "1"}
            settings = {**ALL, **more, **MINE, "ALTA_LAND_CLAIM": "0"}
            v = One(name, clock, **settings).join()
            v.s.trade.placing.put_up(B.RANCH, paid=True)
            v.play(None, 1.0)
            assert list(v.s.trade.placing.up.values()) == [B.RANCH]
            x, y, z = v.world.player.position
            v.play((x, y + 1500, z), 1.0)
            v.s.trade.placing.put_up(R.STABLES, paid=True)
            v.play(None, 3.0)
            assert len(R.tables(v.s.trade.placing.building)) == 1
            c = v.s.challenges
            for one in c.company(1)[:7]:
                for o in one.objectives:
                    c._fill(o, set())
            c._look()
            v.play(None, 1.0)
            letters = [x.text for x in v.s.mail.letters].count("Unlock Tier 2")
            assert letters == 1
            stable = R._stable()
            stable.near_keeper = None
            v.s.panels.purse.amounts[771] = 9000.0
            assert "bought" in stable.buy("mule")
            stable.put_away()
            v.play(None, 1.0)
            v.leave()
            if restart:
                new_process()
                v = One(name, clock, **settings)
            v.join()
            v.play(None, 3.0)
            assert [x.text for x in v.s.mail.letters].count("Unlock Tier 2") == 1 and v.s.tiers.tier == 2
            assert R._stable().animal.away and R._stable().number is None
            assert sorted(v.s.trade.placing.up.values()) == sorted([B.RANCH, R.STABLES])
            (table, house), = R.tables(v.s.trade.placing.building).items()
            near = [n for n, t in v.world.things.items() if t.place[:2] == v.world.things[table].place[:2]]
            assert near == [table] and v.s.trade.placing.building.parts[house].count(table) == 1, "one table, not two"
            hooks = [f for f in (v.s.trade.placing.take, v.s.trade._keys)]
            assert all(f.__module__ in ("ds.world.ranch", "ds.world.permission") for f in hooks)
            v.leave()
            new_process()


def test_all_off_does_nothing():
    with Land(**dict.fromkeys(MINE, "0")) as g:
        s = g.server
        post = g.ranch()
        g.play(seconds=2.5)
        assert not [n for n in range(20300, 20400) if n in producer.ANNOUNCED] and not hasattr(s.trade.placing, "_ranch_hooked")
        assert not hasattr(s.trade, "_permission_hooked") and C.heard not in [f for f, _ in __import__("ds.world.events", fromlist=["x"])._listeners]
        g.before(post), g.tap(F)
        assert not g.window.open
        g.finish(1)
        assert not C.owed(s) or not [x for x in s.mail.letters if x.text == "Unlock Tier 2"]
        g.tap(P)
        assert not g.red
        g.fine()


if __name__ == "__main__":
    for test in [f for n, f in list(globals().items()) if n.startswith("test_") and (len(sys.argv) < 2 or sys.argv[1] in n)]:
        test()
        print(f"{test.__name__}: OK", flush=True)
