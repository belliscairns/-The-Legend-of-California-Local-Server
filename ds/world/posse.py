"""The Wandering Posse, and its named leader with bonus loot (ALTA_POSSE=1, off without it; needs ALTA_ZONES=1 with its camps).
NOT SEEN in the game yet: offline only (tests/test_posse.py). It walks with ALTA_BANDITS_WALK=1 and stands without it. No new form: the men
are those of the camps, the walk is patrol.py's, the sack is the one every dead bandit leaves, the name is told by the red line.

READ (reader/out: DCR_Vignette_Wander_Human*, DR_Vignette_Behavior_Wander, DataPicker_Vignette, DR_Component_NamedNPC, STUI_LootTable_NamedNPC_*):
  * it takes the turn of a camp. Weights beside 1 for each kind of camp: danger 1 two men (2), from 2 on two to four (2) or six to eight (.5), from
    3 on ten to fourteen (.25); more at night (2, 3, 2; INFERRED that these multiply)
  * the leader walks from place to place and rests a second; the others follow in rows behind him, 400, 400, 300 or 200 units apart, and set off
    again after two or three seconds
  * the first man has a name by his faction's pattern, and one roll of LootTable_NamedNPC_<size> at the area's danger beside what he carries
OURS:
  * eight men at the most, as for the defence of an outpost: ten to fourteen are for more players and need more room in a message
  * he stays within 30 m of where they came into the world (READ: the radius 3000), so that they do not walk off the land that was looked at
  * when he dies the next one leads the walk, without a name
  * the game shows his name over his head (a form that was never sent): here a red line says it when they take up their guns, and when he dies
Not made: a light for every third of them; the packs of animals that wander the same way.

THE NUMBERS. Announced: 22900 to 22939 the lines with a leader's name; when they are used up the lines come without it."""
from __future__ import annotations

import logging
import math
from dataclasses import replace

from . import leader_names, patrol
from .encounters import CAMP_BITS, Camp, MEN
from .world_events import Event
from .. import switches

log = logging.getLogger("ds.events.posse")

SWITCH = "ALTA_POSSE"
KIND = "wandering posse"
WORDS_FIRST, WORDS_LAST = 22900, 22939
MOST = 8                                                 # OURS
#        name       men       weight  at night  dangers  apart   READ; the loot table's last word is the name
SIZES = {"Mini": ((2, 2), 2.0, 1.0, (1, 1), 400.0), "Standard": ((2, 4), 2.0, 2.0, (2, 9), 400.0),
         "Medium": ((6, 8), 0.5, 3.0, (2, 9), 300.0), "Large": ((10, 14), 0.25, 2.0, (3, 9), 200.0)}
TABLE = "LootTable_NamedNPC_"
RADIUS, RESTS, FOLLOWS = 3_000.0, (1.0, 1.0), (2.0, 3.0)  # READ
THERE, LONGEST = 250.0, 1_500.0                          # OURS: near enough to a goal; so far in one go
OFFS = 0.0, 25.0, -25.0, 50.0, -50.0, 80.0, -80.0        # OURS: ways round what stands there, degrees off the straight one
TIRED = 40.0                                             # OURS: seconds after which the leader thinks of another place
FIVE = 5                                                 # the men that encounters.CAMP_BITS is made for
MAN_BITS = CAMP_BITS // FIVE
SACK_AFTER = 3.5                                         # just after his own sack (combat.LOOT_AFTER)
SACK_TRIES = 30


def wanted() -> bool:
    return switches.on(SWITCH)


def _wrap(a: float) -> float:
    return (a + 180.0) % 360.0 - 180.0


class March(patrol.Stroll):
    """A stroll that goes somewhere: `goal()` -> (x, y)."""

    def __init__(self, goal, rests: tuple, *args, **more) -> None:
        self.goal, self.rests = goal, rests
        super().__init__(*args, **more)

    def _stand(self, start: float, at, yaw: float, turn: float = 0.0):
        return patrol._Stand(start, self.random.uniform(*self.rests), self.moves["idle"], at, yaw, turn)

    def _next(self) -> None:
        last = self.steps[-1]
        start, here, yaw, walk = last.start + last.seconds, last.b, last.yaw_b, None
        goal = self.goal() if isinstance(last, patrol._Stand) else None
        far = math.dist(goal, here) if goal is not None else 0.0
        if far > THERE:
            self.home = goal                             # patrol's rule: no step that leads away from it
            look = math.degrees(math.atan2(goal[1] - here[1], goal[0] - here[0]))
            spots = [(x, y, min(clear, math.dist((x, y), here))) for x, y, clear in self.around()]
            rounds = max(1, round(min(far, LONGEST) / (self.moves["walk"]["travel"] * self.size)))
            for off in OFFS:
                walk = patrol._Walk(start, self.moves, rounds, here, yaw, _wrap(look + off - yaw), self.size)
                if self._good(walk, spots):
                    break
                walk = None
        self.steps.append(walk or self._stand(start, here, yaw))
        del self.steps[:-3]


class Posse(Event):
    """One at a time, in the place of a camp: encounters.Camps takes it away when the player has left it behind."""
    name, word, exclusive = KIND, "posse", False

    def __init__(self, hub) -> None:
        super().__init__(hub)
        self.camp: Camp | None = None
        self.size, self.leader, self.leads = "", "", 0   # "Medium"; his name; the number of who walks in front
        self.named = 0                                   # the number of who has the name; 0: he is dead
        self.goal: tuple | None = None
        self.goal_left = 0.0
        self.origin = (0.0, 0.0)
        self.met = False
        self.sacks: list = []                            # [seconds, place, contents, extras, tries left]
        self._extra = 0                                  # bits kept free of animals for more than five men

    combat = property(lambda self: getattr(self.hub.server, "combat", None))
    bandits = property(lambda self: getattr(self.combat, "bandits", None))
    phase = property(lambda self: "on" if self.camp is not None else "", lambda self, value: None)

    def _camps(self):
        return next(iter(self.hub.camps()), None)

    def missing(self) -> str:
        return "" if self._camps() is not None else "the wandering posse needs ALTA_ZONES=1 and its camps"

    def joined(self) -> None:
        self.met = False
        camps = self._camps()
        if camps is not None:
            camps.posse = self

    # -- it comes: HOOK encounters.Camps._make --
    def rows(self, tier: int, night: bool) -> dict:
        """{size: weight}"""
        return {name: weight * (dark if night else 1.0) for name, (_, weight, dark, (low, high), _) in SIZES.items() if low <= tier <= high}

    def takes(self, camps, x: float, y: float, tier: int, kinds: int) -> bool:
        """The dice of DataPicker_Vignette: is it a posse and not one of so many kinds of camps? And there it stands."""
        from . import habitat
        rows, rng = self.rows(tier, habitat.sky(habitat.now(self.world)).night), camps.rng
        if self.camp is not None or rng.random() * (sum(rows.values()) + kinds) >= sum(rows.values()):
            return False
        return self._build(camps, (x, y), tier, rng.choices(list(rows), list(rows.values()))[0])

    def _places(self, camps, middle: tuple, count: int, apart: float, yaw: float) -> list | None:
        """The leader, and the rows behind him; who has no good ground there stands anywhere near."""
        ground, out = camps.land.ground, []
        for n in range(count):
            for wide in (0.0, 60.0, 120.0, 200.0, 300.0, 300.0, 400.0, 400.0):
                a, r = camps.rng.uniform(0.0, math.tau), wide
                x, y = self._behind(middle, yaw, n, count, apart)
                x, y = x + r * math.cos(a), y + r * math.sin(a)
                if (camps._good(x, y) and abs(ground(x, y) - ground(*middle)) <= 300.0
                        and all(math.dist((x, y), q[0][:2]) > 150.0 for q in out)):
                    out.append(((x, y, ground(x, y)), yaw))
                    break
            else:
                return None
        return out

    @staticmethod
    def _behind(at: tuple, yaw: float, n: int, count: int, apart: float) -> tuple:
        """READ: a grid as wide as the root of how many follow, one row behind the other. n = 0: himself."""
        if n == 0:
            return at[0], at[1]
        wide = max(1, math.ceil(math.sqrt(max(1, count - 1))))
        row, column = divmod(n - 1, wide)
        back, side = (row + 1) * apart, (column - (min(wide, count - 1) - 1) / 2.0) * apart
        c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        return at[0] - back * c - side * s, at[1] - back * s + side * c

    def _build(self, camps, middle: tuple, tier: int, size: str) -> bool:
        from . import people, spawns
        (low, high), _, _, _, apart = SIZES[size]
        count = min(MOST, camps.rng.randint(low, high))
        places = self._places(camps, middle, count, apart, camps.rng.uniform(-180.0, 180.0))
        if places is None:
            return False
        men = []
        try:
            for place, yaw in places:
                spawn, = spawns.parse_spawns(people.find(camps.rng.choice(MEN[min(max(tier, 1), max(MEN))]), spawns.RECIPES) + "+")
                men.append(self.world.add_thing(replace(spawn, location=place, yaw=yaw)).number)
        except Exception as ex:  # noqa: BLE001 - no room: fewer of them, and nobody instead of one alone
            log.info("[POSSE] %d of %d have room: %s: %s", len(men), count, type(ex).__name__, ex)
            if len(men) < 2:
                for number in men:
                    self.world.remove_thing(number)
                return False
        self.camp = camp = Camp(KIND, middle, tier, men, None)
        camp.over_says = "The posse is dead."
        self.size, self.leader, self.leads, self.named = size, leader_names.roll(tier, camps.rng), men[0], men[0]
        self.goal, self.goal_left, self.origin, self.met = None, 0.0, middle, False
        self._extra = max(0, len(men) - FIVE) * MAN_BITS
        self.world.life.interest.spare_bits += self._extra
        camps.camp = camp
        camps.stand.append(camp)
        log.info("[POSSE] %s leads %d men of danger %d (%s) at %.0f, %.0f", self.leader, len(men) - 1, tier, size, *middle)
        return True

    # -- four times a second --
    def step(self, dt: float, x: float, y: float) -> None:
        camps = self._camps()
        camps.posse = self
        self._leave(dt)
        if self.camp is None:
            return
        if self.camp not in camps.stand:                 # left behind: Camps took them out of the world
            self._forget()
            return
        dead = getattr(self.combat, "dead", ())
        if self.named and self.named in dead:
            self._fell()
        alive = [n for n in self.camp.men if n in self.world.things and n not in dead]
        if not alive:
            return                                       # Camps says so, and makes the pause
        if self.leads not in alive:
            self.leads = alive[0]
        minds = getattr(self.bandits, "minds", {})
        if not self.met and any(getattr(minds.get(n), "alert", False) for n in alive):
            self.met = True
            if self.named in alive:
                self._say("The posse of {}", "A posse")
        self._walk(camps, minds, alive, dt)

    def _walk(self, camps, minds: dict, alive: list, dt: float) -> None:
        things = self.world.things
        self.camp.middle = things[self.leads].place[:2]
        self.goal_left -= dt
        if self.goal is None or self.goal_left <= 0 or math.dist(self.goal, self.camp.middle) <= THERE:
            self.goal, self.goal_left = self._next_goal(camps), TIRED
        for number in alive:
            mind = minds.get(number)
            if mind is None or mind.alert:
                continue
            mind.home = self.camp.middle                 # who fought comes back to the others
            stance = getattr(things[number].entity, "stance", None)
            stroll = getattr(stance, "stroll", None)     # bandits.py began it: so he can walk, and is calm
            # `kind`: a way of bandit_camps.py (to a dead man), which he goes to its end
            # No `steps`: the legs of a fight (bandit_moves.Legs), on which he still goes home, or sees to an animal, without being
            # alert. They are left alone. SEEN in run 135852: this line failed on them, and the whole posse was gone before the player.
            steps = getattr(stroll, "steps", None)
            if not steps or isinstance(stroll, March) or hasattr(stroll, "kind") or not isinstance(steps[-1], patrol._Stand):
                continue
            frame = max(1, self.world.producer.frame_index + 1) + getattr(self.world, "frames_ahead", 0)
            stance.stroll = March(lambda number=number: self._goal_of(number), RESTS if number == self.leads else FOLLOWS, stroll.moves,
                                  mind.home, things[number].place, mind.yaw, frame, stroll.ground, stroll.around, stroll.size,
                                  self.rng.getrandbits(32))

    def _next_goal(self, camps) -> tuple:
        for _ in range(12):
            a, r = self.rng.uniform(0.0, math.tau), RADIUS * math.sqrt(self.rng.random())
            p = self.origin[0] + r * math.cos(a), self.origin[1] + r * math.sin(a)
            if math.dist(p, self.camp.middle) > 2 * THERE and camps._good(*p):
                return p
        return self.origin

    def _goal_of(self, number: int) -> tuple | None:
        """Asked by his March whenever he stands."""
        if self.camp is None or number not in self.camp.men:
            return None
        if number == self.leads:
            return self.goal
        leader = self.world.things.get(self.leads)
        if leader is None:
            return None
        at, yaw = leader.place, (leader.entity.rotation or (0.0, 0.0, 0.0))[1]
        stroll = getattr(getattr(leader.entity, "stance", None), "stroll", None)
        if isinstance(stroll, March):                    # where he is going, not where he is: else they fall ever farther behind
            at, yaw = stroll.steps[-1].b, stroll.steps[-1].yaw_b
        return self._behind(at, yaw, max(1, self.camp.men.index(number)), len(self.camp.men), SIZES[self.size][4])

    # -- the leader --
    def _say(self, text: str, without: str) -> None:
        from . import hud_status, producer, red_message
        line = hud_status.plain(text.format(self.leader))
        numbers = red_message._numbers
        if line not in numbers:
            number = next((n for n in range(WORDS_FIRST, WORDS_LAST + 1) if n not in producer.ANNOUNCED and n not in numbers.values()), None)
            if number is None:
                line = without
            else:
                numbers[line] = number
        log.info("[POSSE] told: %s", line)
        red_message.say(line, 5.0)

    def _fell(self) -> None:
        number, self.named = self.named, 0
        self._say("{} is dead", "The leader of the posse is dead")
        thing, stuff = self.world.things.get(number), getattr(self.combat, "loot", None)
        if thing is None or stuff is None:
            return
        from . import lawless, loot, rest
        stats = {**loot.stats_of(thing.key), **lawless.stats(thing.place)}
        contents, extras = loot.merged(loot.roll_full(TABLE + self.size, self.rng, min(self.camp.tier, 4), rest.with_comfort(stats)))
        turn = math.radians((thing.entity.rotation or (0.0, 0.0, 0.0))[1])
        x, y, z = thing.place
        self.sacks.append([SACK_AFTER, (x - 80.0 * math.cos(turn), y - 80.0 * math.sin(turn), z), contents, extras, SACK_TRIES])

    def _leave(self, dt: float) -> None:
        """What he had more than the others, in a sack of its own behind him."""
        for sack in list(self.sacks):
            sack[0] -= dt
            if sack[0] > 0:
                continue
            _, place, contents, extras, tries = sack
            stuff = getattr(self.combat, "loot", None)
            from . import body_loot
            if body_loot.more(self.combat, place, contents, extras):       # ALTA_BODY_LOOT
                self.sacks.remove(sack)
                continue
            try:
                number = stuff.drop(contents, place, name="What the leader had on him")
            except ValueError as ex:                     # no room for one more thing: when there is
                sack[0], sack[4] = 2.0, tries - 1
                if sack[4] <= 0:
                    log.warning("[POSSE] the leader's sack is given up: %s", ex)
                    self.sacks.remove(sack)
                continue
            self.sacks.remove(sack)
            from . import prompts
            prompts.show(self.world, number, "body")
            stuff.boxes[number].found, stuff.boxes[number].extras = True, extras

    # -- how it ends --
    def _forget(self) -> None:
        if self._extra and self.world.life is not None:
            self.world.life.interest.spare_bits -= self._extra
        self.camp, self._extra, self.named, self.leads = None, 0, 0, 0

    def stop(self) -> None:
        camps, camp = self._camps(), self.camp
        self._forget()
        if camp is None:
            return
        dead = getattr(self.combat, "dead", ())
        for number in camp.men:
            if number in self.world.things and number not in dead:
                self.world.remove_thing(number)
        if camps is not None and camp in camps.stand:
            camps.stand.remove(camp)
            if camps.camp is camp:
                camps._pause(getattr(self.world, "life_clock", self.world.clock))

    # -- the command --
    def start(self, x: float, y: float) -> str:
        """/event posse: one on the first good ground from 60 m on."""
        camps = self._camps()
        if self.camp is not None or camps.camp is not None:
            raise ValueError("somebody has a camp near you already: go 200 m away from it first")
        for far in range(6_000, 14_000, 1_000):
            for n in range(12):
                p = x + far * math.cos(math.tau * n / 12), y + far * math.sin(math.tau * n / 12)
                if camps._why_not(*p):
                    continue
                tier = camps.land.tier(*p)
                rows = self.rows(tier, False)
                if self._build(camps, p, tier, self.rng.choices(list(rows), list(rows.values()))[0]):
                    from .outposts import way
                    return f"{self.leader} and {len(self.camp.men) - 1} more wander {far / 100:.0f} m to the {way((x, y), p)}."
        raise ValueError("there is no good ground for a posse near you")

    def says(self) -> str:
        if self.camp is None:
            return "Wandering posse: none now; it comes in the place of a camp."
        return f"Wandering posse: {self.leader} with {len(self.camp.men) - 1} more."

    def dump(self) -> dict:
        return {}                                        # like a camp: it is not kept

    def load(self, saved: dict) -> None:
        pass
