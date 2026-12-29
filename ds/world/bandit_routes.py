"""Ways of a calm bandit that lead somewhere: a round of patrol, to a dead man, to the camp fire (swarm 13, for bandit_camps.py).

patrol.Stroll walks anywhere; an Errand is a Stroll that asks its `plan` what comes next. Everything else is the same: the clips, their own
travel (feet that do not slide), who asks where he is, and that any clip somebody else gives him ends it where he stands."""
from __future__ import annotations

import heapq
import math

from . import animals, patrol

NEAR = 60.0                              # OURS: a point so near is left out of a way
LOOKS_AHEAD = 1_000.0                    # OURS: so much of his way the others keep clear of
DETOURS = 250.0, -250.0, 500.0, -500.0, 900.0, -900.0      # OURS: to the side of the straight line, round what is in the way
METRE, LOOKED_AT, LONG, KEPT = 100.0, 6_000, (1e9, 400.0), 200_000     # OURS: round_about: its net; so many points at most; the longest pieces
NARROW, BESIDE = 3.0, 4                                    # OURS: a step along a wall counts so much more; so many metres beside the goal
EAGER = 1.5                                                # OURS: so much the search prefers what lies toward the goal
AT_A_TIME, THINKS = (100, 400), 0.1                        # OURS: so many points of the net, or new questions to the ground, at a time; and he
#                                                            stands so many seconds between
WORTH = 300.0                                              # OURS: a way of which less is free is none
_net: dict = {}


def apart(a: float, b: float) -> float:
    return (a - b + 180.0) % 360.0 - 180.0


def toward(a, b) -> float:
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))


def _turn_to(at, yaw: float, goal, radius: float, side: float) -> float:
    """How far he has to turn on a circle of this radius, to this side, until he looks at the goal. The goal lies outside the circle."""
    a = math.radians(yaw + 90.0 * side)
    middle = at[0] + radius * math.cos(a), at[1] + radius * math.sin(a)
    straight = math.sqrt(max(0.0, math.dist(middle, goal[:2]) ** 2 - radius * radius))
    turn = toward(middle, goal) + side * math.degrees(math.atan2(radius, straight)) - yaw
    turn = turn % 360.0 if side > 0 else -(-turn % 360.0)
    return 0.0 if 360.0 - abs(turn) < 1e-6 else turn


class Way(patrol._Walk):
    """One walk past several points: at each a bend, then straight to the next. It goes in whole rounds of the clip, so it ends up to half
    a round before or after the last point; the end is always checked with the rest of the way."""

    def __init__(self, start: float, moves: dict, here, yaw: float, points, size: float, over: float = math.inf,
                 widest: float = patrol.BENDS[0]) -> None:
        """`over`: so far past the last point he may end at most. `widest`: his bends are no wider."""
        self.bows, gone, at = [], 0.0, tuple(here)        # (from how far on, place, direction, turn, radius)
        for goal in points:
            far = math.dist(at, goal[:2])
            if far < NEAR:
                continue
            radius = min(widest, far / 3.0)
            turn = min((_turn_to(at, yaw, goal, radius, side) for side in (1.0, -1.0)), key=abs)
            bend = math.radians(abs(turn)) * radius
            out = animals.bent(at, yaw, turn, radius, bend)[0]
            self.bows.append((gone, at, yaw, turn, radius))
            gone, at, yaw = gone + bend + math.dist(out, goal[:2]), tuple(goal[:2]), yaw + turn
        begins, round_, ends = (moves[word]["travel"] * size for word in ("walk_start", "walk", "walk_stop"))
        self.long, self.cut = gone, False           # cut: it ends before its last point, for more of it is not free
        self.at_now = 0.0                            # how far on he was when somebody asked last
        rounds = max(1, min(round((gone - begins - ends) / round_), math.floor((gone + min(over, round_) - begins - ends) / round_)))
        if not self.bows:
            self.bows = [(0.0, at, yaw, 0.0, patrol.BENDS[0])]
        super().__init__(start, moves, rounds, here, self.bows[0][2], 0.0, size)

    def point(self, gone: float) -> tuple:
        since, at, yaw, turn, radius = next((bow for bow in reversed(self.bows) if bow[0] <= gone), self.bows[0])
        return animals.bent(at, yaw, turn, radius, gone - since)

    def no_longer_than(self, seconds: float) -> None:
        """Fewer rounds of the same way."""
        (first, _), (walk, rounds), last = self.parts
        fits = int((seconds * self.rate - first["seconds"] - last[0]["seconds"]) / walk["seconds"])
        if fits < rounds:
            self.parts = [(first, 1), (walk, max(1, fits)), last]
            self._reckon()

    def no_farther_than(self, far: float) -> bool:
        """As many rounds as end within that; False: not even one does."""
        (first, _), (walk, rounds), last = self.parts
        fits = math.floor((far / self.size - first["travel"] - last[0]["travel"]) / walk["travel"] + 1e-6)
        if 1 <= fits < rounds:
            self.parts = [(first, 1), (walk, fits), last]
            self._reckon()
        return fits >= 1

    def ahead(self) -> list[tuple]:
        """The places of the next metres."""
        n = max(1, math.ceil(min(LOOKS_AHEAD, self.far - self.at_now) / 100.0))
        end = min(self.far, self.at_now + LOOKS_AHEAD)
        return [self.point(self.at_now + (end - self.at_now) * k / n)[0] for k in range(n + 1)]

    def pose(self, t: float) -> tuple:
        out = super().pose(t)
        self.at_now = min(self.far, self.far * max(0.0, t) / self.seconds)       # near enough for who asks where he goes
        return out


class Stand(patrol._Stand):
    """He stands so long, turned to where he shall look; `clip` None: the one he stands in as ever. `phase`: seconds he is in it."""

    def __init__(self, start, seconds, clip, at, yaw, look=None, phase: float = 0.0) -> None:
        super().__init__(start, seconds, clip, at, yaw, 0.0 if look is None else apart(look, yaw))
        self.phase = phase

    def pose(self, t: float) -> tuple:
        at, yaw, clip, _ = super().pose(t)
        return at, yaw, clip, (t + self.phase) / clip["seconds"] % 1.0


class Errand(patrol.Stroll):
    """`plan(errand, start, here, yaw)` -> the next step (Way or Stand), or None: that was all, and `done` says so while he stands.
    A plan that has to look for a way is a generator: he stands on while it looks, a little at a time, and what it returns is the step."""

    def __init__(self, kind: str, plan, moves, place, yaw: float, frame: int, ground, around, size: float, seed=None, phase: float = 0.0) -> None:
        super().__init__(moves, place[:2], place, yaw, frame, ground, around, size, seed)
        self.kind, self.plan, self.done, self.looking = kind, plan, False, None
        self.steps = [Stand(0.0, 0.3, moves["idle"], tuple(place[:2]), yaw, None, phase)]

    def _next(self) -> None:
        last = self.steps[-1]
        start, here, yaw = last.start + last.seconds, last.b, last.yaw_b
        step = None if self.done else self.looking or self.plan(self, start, here, yaw)
        if hasattr(step, "send"):                        # MEASURED: a whole search took up to 0.3 s, and all the world waited for it
            try:
                self.looking = step
                next(step)
                step = Stand(start, THINKS, self.moves["idle"], here, yaw)
            except StopIteration as found:
                self.looking, step = None, found.value
                if step is not None:
                    step.start = start                   # it was planned for the moment when he began to look
        if step is None:
            self.done, step = True, Stand(start, 1.0, self.moves["idle"], here, yaw)
        if isinstance(step, Stand) and step.clip is getattr(last, "clip", None):
            step.phase = getattr(last, "phase", 0.0) + last.seconds      # the same clip goes on
        self.steps.append(step)
        del self.steps[:-3]

    def way(self) -> list[tuple]:
        step = self.steps[-1]
        return step.ahead() if isinstance(step, Way) else [step.b]

    def standing(self) -> bool:
        return not isinstance(self.steps[-1], patrol._Walk)


# --- finding a way --------------------------------------------------------------------
def free_for(way, spots, ground) -> float:
    """How far one can go this way: dry, not steep, nothing built and nobody in it. Away from what he stands beside he may go."""
    here, points = way.a, way.points()
    near = [(x, y, min(clear, math.dist((x, y), here) - 1.0)) for x, y, clear in spots]
    for n, ((x, y), yaw) in enumerate(points):
        c, s = -math.sin(math.radians(yaw)) * patrol.WIDE, math.cos(math.radians(yaw)) * patrol.WIDE
        if any(abs(x - a) < clear and abs(y - b) < clear and math.dist((x, y), (a, b)) < clear for a, b, clear in near) \
                or not all(ground.usable(x + c * k, y + s * k) for k in (0, 1, -1)):
            return way.far * n / len(points)
    return way.far


def free(way, spots, ground) -> bool:
    return free_for(way, spots, ground) >= way.far


def _net_of(ground) -> tuple:
    """(one can stand there with a metre round it, and there is room beside it as well) of the net's points, remembered: neither the land nor
    the walls move, and one question to the ground takes up to 20 microseconds."""
    if _net.get("of") is not ground or len(_net["known"]) > KEPT:
        _net.update(of=ground, known={}, good={}, roomy={})
    known, goods, roomys = _net["known"], _net["good"], _net["roomy"]

    def usable(i: int, j: int) -> bool:
        if (i, j) not in known:
            known[i, j] = ground.usable(i * METRE, j * METRE)
        return known[i, j]

    def good(i: int, j: int) -> bool:
        if (i, j) not in goods:
            goods[i, j] = usable(i, j) and usable(i + 1, j) and usable(i - 1, j) and usable(i, j + 1) and usable(i, j - 1)
        return goods[i, j]

    def roomy(i: int, j: int) -> bool:
        if (i, j) not in roomys:
            roomys[i, j] = all(good(i + a, j + b) for a in (-1, 0, 1) for b in (-1, 0, 1))
        return roomys[i, j]
    return known, usable, good, roomy


def round_about(here, goal, spots, ground):
    """The corners of a way through a place full of houses, the last at the goal or as near to it as one can stand (somebody has his post
    there); [] when none is found. One list for each of LONG. A generator: it looks at no more than AT_A_TIME between two steps."""
    # The game has its own net of ways for that. Until 27 December 2026 a way had one corner at most here. MEASURED (bug 58),
    # one stronghold of each kind, 52 men on patrol, 150 s offline: on their rounds they walked 7 % of the time, and 43 of them came no 5 m
    # far. In the owner's run one came 3 m far in a minute.
    (known, usable, open_, wide), shut = _net_of(ground), set()
    for x, y, clear in spots:
        clear = min(clear, math.dist((x, y), here) - 1.0)    # away from what he stands beside he may go
        if clear > 0 and math.dist((x, y), here) < 3 * math.dist(here, goal[:2]) + 2_000.0:
            for i in range(math.ceil((x - clear) / METRE), math.floor((x + clear) / METRE) + 1):
                for j in range(math.ceil((y - clear) / METRE), math.floor((y + clear) / METRE) + 1):
                    if math.dist((i * METRE, j * METRE), (x, y)) < clear:
                        shut.add((i, j))
    tight = {(i + a, j + b) for i, j in shut for a in (-1, 0, 1) for b in (-1, 0, 1)}

    def good(i: int, j: int) -> bool:
        return (i, j) not in shut and open_(i, j)

    def roomy(i: int, j: int) -> bool:
        return (i, j) not in tight and wide(i, j)

    first, last = tuple(round(v / METRE) for v in here), tuple(round(v / METRE) for v in goal[:2])
    last = min(((last[0] + a, last[1] + b) for a in range(-BESIDE, BESIDE + 1) for b in range(-BESIDE, BESIDE + 1)
                if good(last[0] + a, last[1] + b)), key=lambda one: math.dist(one, last), default=None)
    if last is None or last == first:                        # nowhere to stand; or he is as near as he can come
        return []
    todo, came, cost, done = [(math.dist(first, last), first)], {first: None}, {first: 0.0}, set()
    looked, asked = 0, len(known)
    while todo and len(done) < LOOKED_AT:
        _, at = heapq.heappop(todo)
        if at in done:
            continue
        done.add(at)
        if at == last:
            break
        if len(done) - looked >= AT_A_TIME[0] or len(known) - asked >= AT_A_TIME[1]:
            yield
            looked, asked = len(done), len(known)
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            one = at[0] + di, at[1] + dj
            if one in done or not (good(*one) or math.dist(one, first) < 3.0 and one not in shut and usable(*one)):      # out of a narrow corner
                continue
            more = cost[at] + math.hypot(di, dj) * (1.0 if roomy(*one) else NARROW)
            if more < cost.get(one, math.inf):
                cost[one], came[one] = more, at
                heapq.heappush(todo, (more + EAGER * math.dist(one, last), one))
    else:
        return []
    way = []
    while at is not None:
        way.append(at)
        at = came[at]
    way = way[::-1]

    def straight(a, b) -> bool:
        n = max(abs(b[0] - a[0]), abs(b[1] - a[1]))
        return all(roomy(round(a[0] + (b[0] - a[0]) * k / n), round(a[1] + (b[1] - a[1]) * k / n)) for k in range(1, n))
    out = []
    for long in LONG:                                        # the bends swing out: where long pieces do not fit short ones may
        corners, k = [], 0
        while k < len(way) - 1:
            n = k + 1
            while n + 1 < len(way) and math.dist(way[k], way[n + 1]) * METRE <= long and straight(way[k], way[n + 1]):
                n += 1
            corners.append((way[n][0] * METRE, way[n][1] * METRE))
            k = n
        out.append(corners)
    return out


def _vias(at, goal, far: float, a: float, corners):
    """(The points to go by from here to there, how wide the bends are), the simplest way first."""
    for widest in patrol.BENDS:
        yield from ((via, widest) for via in corners)
    for off in DETOURS:
        if abs(off) <= far:
            yield [((at[0] + goal[0]) / 2 + off * math.cos(a), (at[1] + goal[1]) / 2 + off * math.sin(a)), goal], patrol.BENDS[0]


def finding(start: float, moves, here, yaw: float, goals, spots, ground, size: float, over: float = math.inf):
    """Looks for a way past as many of `goals` as can be reached in this order. A generator, for a plan of an Errand: `yield from` it.
    -> (Way or None, the goals it gave up, the first corner of a way that he has no room to walk from here or None)."""
    points, at, turn, lost, best, corner, narrow = [], tuple(here), yaw, [], None, None, patrol.BENDS[0]
    for goal in goals:
        far = math.dist(at, goal[:2])
        if far < NEAR:
            continue

        def leg(via, widest):
            # As many rounds of the clip as come nearest to the end; else fewer: half a round too far may be in a wall.
            for less in (over, 0.0):
                if not points or free(Way(start, moves, at, turn, via, size, less, widest), spots, ground):
                    whole = Way(start, moves, here, yaw, [*points, *via], size, less, min(widest, narrow))
                    if free(whole, spots, ground):
                        return whole
            return None
        via, widest, corners = [goal], patrol.BENDS[0], []
        whole = leg(via, widest)
        if whole is None:
            yield
            corners = yield from round_about(at, goal, spots, ground)
            for via, widest in _vias(at, goal, far, math.radians(toward(at, goal) + 90.0), corners):
                yield
                whole = leg(via, widest)
                if whole is not None:
                    break
        if whole is not None:
            points, best, narrow = [*points, *(tuple(p[:2]) for p in via)], whole, min(widest, narrow)
            at, turn = points[-1], whole.point(whole.long)[1]
            yield
            continue
        if not corners:
            lost.append(goal)                                # one cannot go there
            continue
        if best is None:                                     # there is a way, but somewhere a bend swings into a wall: he goes as far as he can
            for via, widest in ((via, widest) for widest in patrol.BENDS for via in corners):
                yield
                way = Way(start, moves, here, yaw, via, size, 0.0, widest)
                room = free_for(way, spots, ground)
                if room >= WORTH and way.no_farther_than(room) and (best is None or way.far > best.far):
                    way.cut, best = True, way
            corner = corners[0][0]
        break                                                # what comes after that goal comes after it still
    return best, lost, corner


def find(*args):
    """The same at once: (Way, how many goals it gave up), or (None, all of them)."""
    looks = finding(*args)
    while True:
        try:
            next(looks)
        except StopIteration as found:
            way, lost, corner = found.value
            return way, len(lost) + (way is None and corner is not None)
