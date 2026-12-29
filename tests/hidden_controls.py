"""Local off-screen QA only. Replay buttons in the isolated test server, after decoding.
No desktop input. Never load a character or write a save. Invoked by tools.hidden_run.
"""
import logging
import os
import time

from ds import play
from ds.world import input_decode, gun_arms

log = logging.getLogger("ds.qa")


def main():
    scenario = os.environ.get("ALTA_QA_INPUT")
    if os.environ.get("ALTA_SAVE") != "0" or scenario not in ("stable", "mining", "camp", "timber_view", "timber"):
        raise SystemExit("Use a test scenario with saving disabled")
    inputs = {
        "timber_view": [],
        "timber": [(i,i+.22,0) for i in (3,4,5,6,7,8,11,12,32,33)] + [
            (i,i+.18,25) for i in (14,16,17,18,19,20,23,26,28,30)] + [(27.9,30.3,18)],
        "stable": [(2, 2.2, 26), (3, 3.2, 26), (4, 4.2, 51), (7, 7.2, 26), (10, 10.2, 26),
                   (13, 15, 1), (14, 14.2, 0), (16, 16.2, 2)],
        "mining": [(2+i, 2.2+i, 0) for i in range(12)],
        "camp": [(2+i, 2.2+i, 0) for i in range(24)],
    }[scenario]
    start = None
    before = ()
    def buttons(words):
        nonlocal start, before
        if start is None:
            start = time.monotonic() + 3.0  # allow world streaming before the first press
        elapsed = time.monotonic() - start
        held = tuple(b for begin, end, b in inputs if begin <= elapsed < end)
        if held != before:
            log.info("[QA] %.2fs buttons %s", elapsed, held)
            before = held
        return list(held)

    pose = gun_arms.GunArms.with_pose
    previous = None
    def audit(arms, instances, body, frame):
        nonlocal previous
        result = pose(arms, instances, body, frame)
        state = arms.hands.aiming, arms.hands.reload, any(n == gun_arms.PART for _, n, _ in result)
        if state != previous:
            log.info("[QA] aim=%s reload=%s gun_part=%s", *state)
            previous = state
        return result
    gun_arms.GunArms.with_pose = audit
    input_decode.button_bits = buttons
    if scenario == "timber":
        from ds.world import timber, crafting
        from tests.test_crafting import craft_shot
        original = play.RecordingDS.world_tick
        done = set()
        def grove(s):
            original(s)
            if start is None or not getattr(s,"timber",None) or not s.world.player:
                return
            t = s.timber
            elapsed = time.monotonic()-start
            def due(i):
                if elapsed < i or i in done:
                    return False
                done.add(i)
                return True
            if due(.5):
                t.add_tree(t.ground(timber.offset(t.g.feet(),0,135)))
                accepted = s.trade.crafting.feed(craft_shot(crafting.recipes()["log_sled"]["id"],1.0))
                log.info("[QA] craft sled=%s",accepted)
            if due(13):
                at = next(((i,e) for i,(e,k,n) in s.world.bag.slots.items() if k=="log_sled"),None)
                s.trade.yaw = 10.
                log.info("[QA] place sled=%s",at and t.p.from_bag("log_sled",at[1],at[0]))
            if due(23.4):
                log.info("[QA] pull test started with %s, %d logs",t.tow,len(t.load_of(t.tow)) if t.tow else 0)
                if t.tow:
                    s.world.move_player(t.ground(timber.offset(t.g.feet(),0,-160)))
            if due(24.7):
                log.info("[QA] saved load=%s",[(a[0],a[3]) for a in t.dump()["logs"]])
            if due(31):
                log.info("[QA] after drop %d loose %d loaded",sum(p.sled is None for p in t.logs),sum(p.sled is not None for p in t.logs))
            if due(35):
                log.info("[QA] after split %d loose %d loaded, bag %s",sum(p.sled is None for p in t.logs),sum(p.sled is not None for p in t.logs),[(k,v) for _,k,v in s.world.bag.slots.values()])
        play.RecordingDS.world_tick = grove
    if scenario == "timber_view":
        from ds.world import timber, terrain
        original = play.RecordingDS.world_tick
        spawned = False
        def preview(server):
            nonlocal spawned
            original(server)
            if start is None or spawned or not server.world.player:
                return
            spawned = True
            w = server.world
            x, y, z = w.player.position
            timber.announce()
            for mesh, a, b, h, scale in [(timber.TREE, 720, 80, 0, (.6,)*3), (timber.LOG, 355, -120, 30, None), (3845, 400, 215, 0, None)]:
                pos = (x+a, y+b, terrain.land().at(x+a,y+b)+h)
                n = timber.show(w, mesh, pos, 0, scale)
                log.info("[QA] mesh=%s entity=%s at %s", mesh, n, pos)
        play.RecordingDS.world_tick = preview
    if scenario in ("camp", "mining"):
        from ds.world import crafting, trade
        from tests.test_crafting import craft_shot
        original = play.RecordingDS.world_tick
        previous_counts = None
        tried = False
        def tick(server):
            nonlocal previous_counts, tried
            original(server)
            if start is None or getattr(server, "trade", None) is None or not server.world.bag:
                return
            bag = server.world.bag
            counts = tuple(trade.have(bag, k) for k in ("timber_base", "stone", "spear", "processing_station_campfire"))
            if counts != previous_counts:
                log.info("[QA] wood=%g stone=%g spear=%g fire=%g", *counts)
                previous_counts = counts
            if scenario == "camp" and not tried and counts[0] >= 5:
                tried = True
                ok = server.trade.crafting.feed(craft_shot(crafting.recipes()["spear_wood"]["id"], 1.0))
                log.info("[QA] simulated craft request accepted=%s", ok)
        play.RecordingDS.world_tick = tick
    play.main()


if __name__ == "__main__":
    main()
