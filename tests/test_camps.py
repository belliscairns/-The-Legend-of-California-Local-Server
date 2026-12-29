"""Bandit camps, hideouts and the jobs that lead there, played with the whole server and the settings of run_everything.bat
(ds/world/encounters.py, hideouts.py, bounty.py). Standalone: python tests/test_camps.py [names]"""
import logging
import math
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
BAT = dict(re.findall(r'^set "(ALTA_\w+)=(.*?)"', (ROOT / "switches/base_switches.bat").read_text(encoding="utf-8"), re.M))

from ds import server as SV  # noqa: E402
from ds.world import bounty, encounters as E, hideouts as H, terrain, townsfolk  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

SV.DSProtocol.WORLD_MESSAGE_BITS_MAX = SV.bunch_mod.SPLIT_PIECE_BITS * SV.world_packets(BAT["ALTA_WORLD_PACKETS"])   # read at the import
ON = {**BAT, "ALTA_SPAWNS": "", "ALTA_SAVE": "", "ALTA_HIDEOUTS": "1", "ALTA_CAMP_BOUNTY": "1"}
ON = {k: v for k, v in ON.items() if k not in ("ALTA_SAVE", "ALTA_SAVE_WORLD", "ALTA_CAMP_HERE")}
LAND = terrain.land()


def started(**more):
    from ds.world import progression
    progression._last = None                             # what the test before earned is not this one's
    progression._kept.clear()
    return Started(**{**ON, **more})


def camps(g):
    return next(m for m in g.server.world.life.managers if isinstance(m, E.Camps))


def go(g, x, y, seconds=1.0, z=None):
    w = g.server.world
    w.health.current = 100.0
    w.player_moved((x, y, LAND(x, y) if z is None else z))
    g.play(seconds=seconds)


def kill(g, number):
    thing = g.server.world.things[number]
    thing.health = 0.0
    g.server.combat._die(thing, "front")


def guards(folk, key):
    return [p for p in folk.posts.get(key, ()) if p.what == "guard"]


def den(folk, tier=1, least=2):
    rows = townsfolk.layouts()
    x, y = folk.world.player.position[:2]
    return min((p for p in folk.outposts.places if p.tier == tier and rows.get(p.kind, {}).get("size") == "micro"
                and sum(q.what == "guard" for q in townsfolk.posts_of(p, None)) >= least), key=lambda p: math.dist(p.at[:2], (x, y)))


def clear(g, place):
    """Every man there, however many show themselves at once."""
    folk, n = g.server.world.townsfolk, 0
    for _ in range(12):
        shown = [p for p in guards(folk, place.key) if p.number in g.server.world.things]
        if not shown:
            break
        for p in shown:
            kill(g, p.number)
            n += 1
        g.play(seconds=1.0)
    return n


def test_a_walk_meets_a_camp():
    with started(ALTA_BANDITS="0") as g:
        c, w = camps(g), g.server.world
        x, y = -300_000.0, -130_800.0
        go(g, x, y)
        for _ in range(1200):
            x += 150.0
            go(g, x, y, 0.25)
            if c.camp:
                break
        camp = c.camp
        assert camp and 10_000 < math.dist(camp.middle, (x, y)) < 15_500
        there = (*camp.men, *(camp.boxes or [camp.chest]))        # ALTA_CAMP_CHESTS: the boxes of its layout in place of one chest
        assert all(c._good(*w.things[n].place[:2]) for n in there)
        go(g, x - 30_000, y, 3.0)
        assert not any(n in w.things for n in there), "left behind"
        assert not g.server.world_errors


def test_good_ground():
    with started() as g:
        c = camps(g)
        assert not c._good(-282_037.0, 9e6) and any(c._good(-300_000.0 + k * 1000, -130_800.0) for k in range(20))

        class Up:
            up = {}
        x, y = next((x, -130_800.0) for x in range(-300_000, -270_000, 500) if not c._why_not(x, -130_800.0))
        w = g.server.world
        number = c.loot.add_box("chest_small", (x + 1_000, y, LAND(x + 1_000, y)), 0.0)
        Up.up, keep = {number: "camp_tier1"}, getattr(w, "placing", None)
        w.placing = Up
        assert c._why_not(x, y)
        w.placing = keep


def test_no_room_is_tried_once():
    with started() as g:
        c, tries = camps(g), []
        c._build = lambda *a: tries.append(a) and False
        c._why_not = lambda x, y: ""
        c._places = lambda *a: [((0, 0, 0), 0.0)]
        c._make(100.0, -300_000.0, -130_800.0, 0.0)
        assert len(tries) == 1 and c.next_try == 100.0 + E.FULL


def test_the_camp_beside_him():
    with started(ALTA_CAMP_HERE="camp site") as g:
        g.play(seconds=8.0)
        camp = camps(g).camp
        assert camp and camp.name == "camp site" and math.dist(camp.middle, g.server.world.player.position[:2]) < 15_000


def test_hideouts_off_is_as_before():
    with started(ALTA_HIDEOUTS="0") as g:
        folk = g.server.world.townsfolk
        for p in folk.outposts.places[:80]:
            off = [(q.what, q.key, q.at) for q in townsfolk.posts_of(p, None)]
            os.environ["ALTA_HIDEOUTS"] = "1"
            on = [(q.what, q.key, q.at) for q in townsfolk.posts_of(p, None)]
            os.environ["ALTA_HIDEOUTS"] = "0"
            # With it the number is the game's (place_men.py, READ); where that is less, as for the snipers of danger 4, the first ones stand there.
            off, on = ([row for row in rows if row[0] != "guard" or "sniper" not in row[1]] for rows in (off, on))
            same = min(len(off), len(on))
            assert on[:same] == off[:same] and (same or not off), p.key
        assert H.seconds(1800.0) == 1800.0


def test_a_hideout_is_cleared_and_filled_again():
    with started(ALTA_HIDEOUT_AGAIN="60", ALTA_BANDITS="0") as g:
        w = g.server.world
        folk, said = w.townsfolk, []
        place = den(folk, 1)
        folk.say = said.append
        go(g, place.at[0], place.at[1], 5.0, place.at[2])
        men = guards(folk, place.key)
        assert 2 <= len(men) and all(p.number for p in men), (place.name, len(men))
        assert clear(g, place) == len(men)
        assert len(said) == 1 and place.name in said[0], said
        g.play(seconds=70.0)
        assert not any(p.number for p in men), "nobody appears before his eyes"
        go(g, place.at[0] + 8_000, place.at[1], 4.0)
        assert all(p.number for p in men)
        assert not g.server.world_errors


def test_a_kept_world_keeps_the_dead():
    with started(ALTA_WORLD_START="1", ALTA_BANDITS="0") as g:
        from ds.world import progression
        s, folk = g.server, g.server.world.townsfolk
        place = den(folk, 1)
        go(g, place.at[0], place.at[1], 4.0, place.at[2])
        n = clear(g, place)
        s.end_join()
        progression.from_env(s)
        assert s.world.townsfolk is folk and sum(p.gone for p in guards(folk, place.key)) == n


def test_the_file_keeps_the_dead():
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    more = {k: v for k, v in ON.items() if k not in ("ALTA_SPAWNS", "ALTA_LOOT")}
    more.update(ALTA_BANDITS="0", ALTA_SAVE_WORLD="1")
    with Clock() as clock:
        v = One("hideouts", clock, **more).join(seconds=2.0)
        g = type("G", (), {"server": v.s, "play": staticmethod(lambda seconds=1.0: v.play(None, seconds))})
        folk = v.world.townsfolk
        place = den(folk, 1)
        v.play((place.at[0], place.at[1], place.at[2]), 4.0)
        men = len(guards(folk, place.key))
        assert clear(g, place) == men
        left = H.dump(folk)["dead"][place.key]
        v.leave()
        w = One("hideouts", clock, **more).join(seconds=0.5)
        again = w.world.townsfolk
        assert again is not folk
        w.play((place.at[0], place.at[1], place.at[2]), 4.0)
        rows = guards(again, place.key)
        assert len(rows) == men and all(p.gone == 1 and p.number is None for p in rows)
        back = H.dump(again)["dead"][place.key]
        assert all(abs(back[n][0] - left[n][0]) < 30 for n in left), (left, back)
        w.leave()


def camp_job(g, tier):
    jobs = g.server.jobs
    jobs.tier, jobs.current, jobs.rest_until = tier, None, -1      # nothing of the test before
    for _ in range(20):
        job = jobs._make("bounty_camp", tier, "test", g.server.world.player.position[:2], [])
        if job:
            jobs.offers = {"test": [job]}
            return job
    raise AssertionError(f"no job of tier {tier}")


def test_a_camp_job_leads_to_a_real_place():
    for tier in (2, 3, 4):
        with started(ALTA_BANDITS="0") as g:
            jobs, w = g.server.jobs, g.server.world
            folk, job = w.townsfolk, camp_job(g, tier)
            place = next(p for p in folk.outposts.places if p.key == job.poi)
            assert place.tier == tier and place.name in job.place and place.name in job.text + job.title and "{" not in job.text, job
            jobs.take(job)
            killed = 0
            go(g, place.at[0], place.at[1], 5.0, place.at[2])
            while jobs.current is job and killed < 60:
                shown = [p for p in guards(folk, place.key) if p.number in w.things]
                assert shown, (tier, place.name, job.done, job.count)
                kill(g, shown[0].number)
                killed += 1
                assert job.done == killed
                g.play(seconds=1.0)
            assert jobs.current is None and killed == job.count and jobs.finished == 1
            assert not jobs.mine, "nobody was put there out of nowhere"
            g.play(seconds=2.0)
            letter = next(m for m in g.server.mail.letters if m.text == job.title)
            assert letter.subject == "Job rewards" and letter.money["coins"] == job.reward["coins_gold"]
            assert letter.money["cash"] == job.reward["currency_cash_dollars"]
            before = dict(g.server.panels.purse.amounts)
            g.server.mail.take(letter.id)
            g.server.mail.take(letter.id)
            assert sum(g.server.panels.purse.amounts.values()) - sum(before.values()) == sum(letter.money.values()) or not letter.money
            assert sum(g.server.panels.purse.amounts.values()) > sum(before.values()), "paid"
            assert not g.server.world_errors


def test_a_cleared_place_fills_for_the_job():
    with started(ALTA_BANDITS="0") as g:
        w, jobs = g.server.world, g.server.jobs
        folk, job = w.townsfolk, camp_job(g, 2)
        place = next(p for p in folk.outposts.places if p.key == job.poi)
        go(g, place.at[0], place.at[1], 4.0, place.at[2])
        clear(g, place)
        assert job.done == 0
        jobs.take(job)
        g.play(seconds=12.0)
        assert not any(p.number for p in guards(folk, place.key))
        go(g, place.at[0] + 8_000, place.at[1], 8.0)
        assert sum(p.number is not None for p in guards(folk, place.key)) >= min(job.count, townsfolk.GUARDS)


def test_a_job_is_saved_with_its_place():
    from ds.world import jobs as J
    with started() as g:
        job = camp_job(g, 2)
        g.server.jobs.take(job)
        saved = g.server.jobs.state()
        g.server.jobs.restore(saved)
        assert g.server.jobs.current.poi == job.poi and g.server.jobs.current.radius == job.radius
        old = dict(saved["current"])
        old.pop("poi")
        assert J._job(old).poi == "", "a job from an older file"


def test_an_area_job_calls_a_camp():
    with started(ALTA_BANDITS="0") as g:
        jobs, c, w = g.server.jobs, camps(g), g.server.world
        job = jobs._make("bounty_area", 1, "test", w.player.position[:2], [])
        while job.target != "Outlander":
            job = jobs._make("bounty_area", 1, "test", w.player.position[:2], [])
        x, y = next((job.middle[0] + r * math.cos(a), job.middle[1] + r * math.sin(a)) for r in range(0, 60_000, 4_000)
                    for a in (0, 1, 2, 3, 4, 5, 6) if jobs._inside(job, job.middle[0] + r * math.cos(a), job.middle[1] + r * math.sin(a))
                    and c._good(job.middle[0] + r * math.cos(a), job.middle[1] + r * math.sin(a)))
        jobs.offers = {"test": [job]}
        jobs.take(job)
        go(g, x, y, 1.0)
        for _ in range(60):
            go(g, x, y, 2.0)
            if c.camp:
                break
        assert c.camp and jobs._inside(job, *c.camp.middle) and not jobs.mine
        kill(g, c.camp.men[0])
        assert job.done == 1
        jobs.abandon()
        assert not c.asked(x, y)


if __name__ == "__main__":
    names, bad = sys.argv[1:], 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not names or name in names):
            try:
                test()
                print("ok", name, flush=True)
            except Exception:  # noqa: BLE001
                import traceback
                bad += 1
                print("FAILED", name, flush=True)
                traceback.print_exc()
    sys.exit(bool(bad))
