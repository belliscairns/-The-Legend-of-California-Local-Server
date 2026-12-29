"""What happens at 0 health: the player bleeds out, may give up, is dead for a moment and gets back up.

    up --0 health--> bleeding --the bar runs out, or Give Up held--> dead --a moment--> up, full health

The server decides it (class Downed) and shows it with the game's own parts (the functions below):
- The bar, BLEEDING OUT and Give Up are one script, DR_IReviveDefault. It has no number in the game's list, so the server
  gives it one (producer.ANNOUNCED). The widget shows as long as the script is on the body.
- The camera: script 225 (weapon manager) goes to third person when its bit 59 is off (SEEN switched there and back while
  playing, run 184311).
- The body: the game makes a real ragdoll by itself, from one word, Character_State (READ from AGV_Player_3P_Male and the
  program): "Knockdown" = falls and stays down; "Crawl" = falls and at once gets up on hands and knees, then crawls;
  "Dead" = falls and stays down. So: Knockdown for KNOCKED_SECONDS, then Crawl, then Dead. "Crawl" is not in the game's
  word list, so it is announced. The server must not send a pose meanwhile: a posed body has no ragdoll.
  From "Knockdown" there is no way straight back to standing: "GetUp" has to come first (READ from the same graph).
- The red screen: script 457 colours it below LowHealthEffectStart, which was 0 because the server never sent it.
READ 22 December 2026, notes in emulator_out/swarm4/downed/*/NOTES.md. SEEN in run 184311, three falls: the screen with its
bar, the view, the red, the body on hands and knees, the clip. SEEN in run 185044, filmed: the ragdoll, and once more when dead.

Not done: the message TOO WOUNDED TO SPRINT, the kill line, the death screen of script 45. Where they get up: respawn.py.
Switch: ALTA_DOWNED, on in a normal start (ds/normal_start.py). 0: health goes back to full after health.DOWN_SECONDS.
"""
from __future__ import annotations

import logging
import os
import time

from . import producer
from .chaser import Chaser
from .. import switches

log = logging.getLogger("ds.downed")

UP, BLEEDING, DEAD = "up", "bleeding", "dead"
GIVE_UP = 25                         # button bit of IA_Interact, ds/world/input_actions.json


def enabled() -> bool:
    return switches.on("ALTA_DOWNED")


def bleed_seconds(usual: float) -> float:
    """ALTA_DOWNED_SECONDS: another time for the bar, for a short test run. Anything but a number above 0 is ignored."""
    try:
        wanted = float(switches.text("ALTA_DOWNED_SECONDS"))
    except ValueError:
        return usual
    return wanted if 0 < wanted < 3600 else usual


RAGDOLL, CRAWL, CLIP = "ragdoll", "crawl", "clip"
KNOCKED_SECONDS = 3.0                # the game's own: 2 s, until it is on the ground, 1 s more (DR_Player_Reactions)
RISE_SECONDS = 1.5                   # its "GetUp" after a knockdown (state 6); standing up from the crawl takes 1.43 s


def ways() -> list[str]:
    """ALTA_DOWNED_BODY: how the body falls. ragdoll (the default) = the ragdoll lies for a moment, then it crawls;
    crawl = it gets up on hands and knees at once; clip = the server sends a falling clip and holds its end, the way
    the bandits fall. Several with commas: one for each fall, the last one from then on, to compare them in one run."""
    named = [w.strip().lower() for w in switches.text("ALTA_DOWNED_BODY").split(",")]
    return [w for w in named if w in (RAGDOLL, CRAWL, CLIP)] or [RAGDOLL]


def quiet(health) -> bool:
    """ALTA_DOWNED_QUIET=1: the server sends no place of the body while the player is down, nor while they get up.
    Two seconds after a body has come to rest the server tells the game its place (body_report.to_send), and the game goes
    back to a moment in its history and plays on from there. For a standing body that cannot be seen. A body on the ground
    is where its own graph has got to (dropped, rolled over, on its knees), and INFERRED that starts again.
    SEEN in the owner's log of 25 December, both times: the place went out 2.1 s after the fall, before the body was up on
    its knees, and 0.5 s after the death. The hidden runs, where the body did not move and no place was due, lay still.
    With the clip (ALTA_DOWNED_BODY=clip) the server sends the pose, which needs the place."""
    d = health.downed
    return bool(d and (d.down or d.rising) and not d.posing and switches.on("ALTA_DOWNED_QUIET"))


def still(health) -> bool:
    """ALTA_DOWNED_STILL=1: while the player is down or gets up, the body's scripts go out only for what the fall itself changes (the
    phase, the bar, Give Up) and for a window that opens or shuts, not because any other key went down, a weapon was put away or the
    chat was opened; and the word for how they move is Stand. The owner's bug 21 of 26 December ("dead animation replaying leg moving
    when still"). In the log of that fall the scripts went out six times in 1.4 s (Walk, Walk, Walk, Stand, a buff) and again each
    time the chat was opened or shut. All of the body's scripts always go together, dated back, and INFERRED each time the game's graph
    of the fallen body starts again. What was held back goes out when they are up.
    HOW MANY MESSAGES ARE LEFT while somebody bleeds out. MEASURED offline with the switches of all the start files, in the order of
    run_server.bat, swarm17_switches.bat last (tests/test_downed_rest.py):
    - F not touched and no window: two, the fall and the crawl. That is the note's own fall played again (F was not pressed in it);
      without this switch more than ten.
    - F (Give Up): one more for the press and one more for the letting go, so a tap costs two, or one when it is short. Offline (the
      same test): on the knees a tap of 0.13 s cost two (the ring on, the ring off) and a tap of 0.07 s one, without the ring; in the
      ragdoll a tap of 0.44 s cost two and a tap of 0.13 s one, without the ring. READ (feed_input, server.data_now): the press and
      the letting go each ask for a message; when both have come before the server writes it, one message tells what is left of
      them: no ring. Offline that message came 0.1 to 0.4 s after the key. How short a tap must be in the game to cost one: NOT KNOWN.
      MEASURED in the log of the owner's run 232043, which had this switch on: two for a tap of 0.44 s in the ragdoll. He fell at
      00:06:25.884; the scripts went out 0.07 s, 1.28 s (F down at 1.24 s), 1.74 s (F up at 1.68 s) and 3.01 s after. What the owner
      saw of the body there is not known.
      Not held back, on purpose: the ring and its sound are states of the bleeding-out script and cannot be shown without it (READ
      DR_IReviveDefault [24]-[27], [56], [57]: the key counts from the first moment of the fall). In such a message the body's own
      four scripts (9, 12, 225, 457) say what they said before. F that is down at the fall counts only after it was let go, and costs
      nothing until then.
    - each window that opens or shuts (the inventory, the map ...): one more, as the window has to be shown.
    - no other key. The same test taps each of the game's 91 buttons (input_actions.json) once on the knees, the 82 that are
      neither F nor the key of a window one after the other in one fall: none of them sent. F and the keys of eight windows did
      (27, 28, 32, 33, 35, 36, 42, 53). Not in the test: the same in the ragdoll, and each key in a fall of its own (both done once
      with a probe at the recheck of 28 December 2026: the same nine keys sent and no other). With a window open the keys that
      shut it send too (31, 44, 45: panels.py), which is the line above. A probe of the same day, offline, 1.6 s between the taps:
      31 and 45 each sent once with the inventory and with each of the two windows of challenges open, 44 with each of the three.
      The keys 37 and 38 sent nothing with any of those three windows open. The window of key 36 sends about 0.9 s after its key:
      a probe that taps faster than that counts its message to the next key (so 37 and 38 were first written down here as sending).
    - the largest health changes while they are down, which is no key (comfort crosses 0, 100 or 200: Well Rested or a meal runs
      out, they crawl away from a fire, rest.py; something worn, equipment.py): no message of its own since 28 December 2026
      (largest_waits below). Before that it was one more: Well Rested that ran out 5 s after a fall gave a third message at 5.2 s.
      Two such changes between two looks of the server are not told apart from another cause and go out as one message (not met
      offline).
    - a message of the world that was lost or could not be sent goes out again (server.py lost): not held back, not played offline.
    So this switch does NOT rule out a sending while the body lies or kneels. NOT KNOWN: whether a message in which script 9 says the
    same starts the fallen body's graph again. If it does, a tap on F shows the fall again; a hidden run tells: one tap on F a second
    after a fall, filmed closely.
    In the note's log two of the sendings came while the body knelt (6.7 and 8.5 s after the fall, the chat), and "Downed" begins with
    its ragdoll and the getting up (READ): what the note says fits that best (INFERRED). That the legs lie still with this switch is
    NOT SEEN: bug 21 is not proven repaired by it."""
    d = health.downed
    return bool(d and (d.down or d.rising) and not d.posing and not d.reeling and switches.on("ALTA_DOWNED_STILL"))


def rest_on() -> bool:
    return switches.on("ALTA_DOWNED_REST")


def lies_still(health, anim) -> bool:
    """ALTA_DOWNED_REST=1: who bleeds out and does not move holds still on hands and knees: the server sends that pose, as it does for a body
    that stands still (body_anim.py). HOOK server.move_tracked. A second try at the owner's bug 21, beside ALTA_DOWNED_STILL. NOT PROVEN that
    the legs move here at all: the note does not say when they did, and sending again (see still) is not ruled out.
    WHY IT COULD BE (GUESS). READ (AGV_Player_3P_Male, the machine "Downed"): after its getting up the body is in "Idle Crawl" (Downed_Idle)
    and goes on to "Crawl", clips of 1.0 s, when Locomotion_State is Move or Start. The leg controller says that word, this client has none,
    and the graph's own first value is "Move". "Crawl" goes on to "Stop" (1.33 s) when LocalVelocity is shorter than 0.5, and "Stop" back to
    "Crawl" on the same Move. LocalVelocity begins at (0, 100, 0); whether the game gives it here is UNKNOWN. If not, the body crawls on
    the spot; if it does, the two clips take turns, each cut off after its blend of 0.15 s.
    AGAINST IT, SEEN: the body knelt still in run 184311 and, filmed at about three pictures a second, from 5 to 7.9 s in run 185044. No
    crawl of 1.0 s was going on there (a twitch of 0.15 s may be missed at that pace). So film a rest WITHOUT this switch first: only if
    the legs move there is it worth anything.
    WHAT IT COSTS: it works against ALTA_DOWNED_STILL. The body is switched over to the pose and back by its scripts, so all of them go out
    once more at each beginning and end of a rest (MEASURED offline: one message each), and if a sending does start the fallen body's graph
    again, the fall is seen again there. READ (1483e9850): a body with a sent pose is only left out, so INFERRED it goes on in its crawl.
    Not before the graph's own getting up is over, which a pose would cut off: the first 6 s after a fall are not touched. When they move, die
    or are helped up the pose ends at once and the graph shows its own again. NEVER SENT: a hidden run first."""
    d = health.downed
    return bool(d and d.phase == BLEEDING and not d.knocked and not d.posing and anim is not None and anim.still
                and rest_on()
                and d.clock() - d.since >= (KNOCKED_SECONDS if d.way == RAGDOLL else 0.0) + ON_KNEES_SECONDS)


def still_pose(now: float) -> tuple[int, float]:
    """(asset id, how far into the clip from 0 to 1) of who bleeds out and does not move."""
    path, seconds = REST_CLIP
    return producer.ds_asset_id(path + "." + path.rsplit("/", 1)[1]), now / seconds % 1.0


def empty_hand(health, anim) -> None:
    """HOOK server.data_now, before each message of the body: what was in the hand goes with the message of the fall itself.
    SEEN in run 135852: the axe hung in the air for 3 s after a fall. In its log the weapon was out of the hand 0.46 s after the fall (it
    takes its time to be put away), but with ALTA_DOWNED_STILL nothing goes out until the crawl begins, KNOCKED_SECONDS later: the game was
    told of the empty hand only then. READ DR_HealthDeathReive_Common [22]: the game wishes for no weapon from the fall on; that it goes at
    once, not after its StowTime, is OURS: a message of its own may set the falling body back (INFERRED, see still)."""
    if getattr(anim, "slot", 0) and health.down and still(health):
        anim.let_fall()
    hands_end(health, anim)
    largest_waits(health)


def largest_waits(health) -> None:
    """HOOK empty_hand, so each time before server.data_now looks whether health.version moved. ALTA_DOWNED_STILL: while somebody
    bleeds out or is dead, a change of the largest health alone sends nothing. rest.Rest.fit and equipment.fit_health raise
    health.version with it, and that sent all of the body's scripts once more to a body that knelt (MEASURED offline, see still).
    Who is down has 0 health whatever the largest is: the health bar is empty either way, the red screen stays (0 is under half of
    any largest health, live_state) and the bar of bleeding out does not ask for it (with_bar). So INFERRED nothing is seen late;
    NOT SEEN in the game. The largest health itself is changed as before: only its message waits (the numbers of scripts 34 and
    279, health.py), and goes with the next message of the body, at the latest when they die or are up (each way out of a phase
    raises the version; MEASURED offline, tests/test_downed_rest.py: the first message after getting up has the new number).
    HOW (OURS): the one step of the version is taken back. Only data_now sends for it, and it looks after this hook. A step is taken
    back only when it is exactly one, the largest health changed with it, and neither the phase or Give Up (Downed.version) nor the
    health did: anything else goes out as before. Without the body's animation (ALTA_ANIM=0) the hook is not called and nothing
    waits. No new form: less is sent, nothing else."""
    d = health.downed
    if d is None:
        return
    was, now = d._seen, (health.version, d.version, health.current, health.maximum)
    if was is not None and d.down and now[0] == was[0] + 1 and now[1:3] == was[1:3] and now[3] != was[3] and still(health):
        health.version = was[0]
        now = (was[0],) + now[1:]
        log.info("[DOWNED] the largest health is %g now: told with the next message of the body", health.maximum)
    d._seen = now


def hands_on() -> bool:
    """ALTA_DOWNED_HANDS=1: a fall ends what the hands were doing: the swing, its cry and its swish, a punch, a held fire button.
    READ DR_HealthDeathReive_Common: from the fall on no weapon is wished for ([22]); who is dead holds the primary action at priority 5
    ([34]), who bleeds out too (DR_IReviveDefault), and DR_Unarmed [4] [5] [21] stops at once and takes no fire button without the highest
    priority. The cry and the swish are actions of the swing's own states (DR_Component_AttackType_Tool_Axe): no swing, no sound.
    MEASURED: in run 203120 the player died 0.06 s after a click; the axe's cry and swish came 0.32 s after the death. Offline, the fire
    button still held at the fall threw a punch with the hand that had just become empty, and the message of the fall itself carried it
    ("Attack", "Shoot2"). While nothing more goes out (still) the game would be told of that punch until the crawl, 3 s later."""
    return switches.on("ALTA_DOWNED_HANDS")


def hands_end(health, anim) -> None:
    """HOOK empty_hand, before each message of the body, so before anything can begin with the keys from before the fall."""
    if anim is not None and health.down and hands_on():
        anim.end_hands()


def hands_over(world) -> bool:
    """HOOK sound.play, melee_sound.swings, swing.swish: is a sound of the player's own hands that was planned before not to come any more?"""
    health = getattr(world, "health", None)
    return bool(health is not None and hands_on() and getattr(health, "down", False))


# Ends on the back with one knee up (pelvis 10, head 15 above the ground: MEASURED, ragdoll/poses.txt). Length READ.
FALL_CLIP = ("/Game/Alta/Animations/AI/Bow/Death/CLP_CHAR_AI_Bow_Death_Head_Front_03", 2.533)
# The game's own idle on hands and knees, the clip of its "Idle Crawl", and its length (READ, ragdoll/clipinfo.py).
REST_CLIP = ("/Game/Alta/Animations/3P/Systems/Downed/CLP_CHAR_C3P_Human_Downed_Idle", 2.0)
ON_KNEES_SECONDS = 3.0               # OURS: from the word Crawl on. READ: up from the belly takes 2.3 s, from the back 1.77 s, and two blends of 0.3 s
LYING = 0.999                        # the last moment of the clip, held (SEEN with the bandits, run 174538)


class Downed:
    """The phase the player is in. `version` goes up with every change, so the server knows when to tell the game."""

    def __init__(self, bleed_seconds: float, give_up_seconds: float, dead_seconds: float, clock=None) -> None:
        self.bleed_seconds, self.give_up_seconds, self.dead_seconds = bleed_seconds, give_up_seconds, dead_seconds
        self.clock = clock or time.monotonic
        self.phase, self.version, self.falls = UP, 0, 0
        self.since = 0.0                             # when this phase began
        self.held_from: float | None = None          # since when Give Up is held, None: it is not
        self._must_let_go = False                    # it was already down when the player fell
        # What the game was told, in its own frames: it counts on from there by itself.
        self.knocked = False                         # the ragdoll is to stay on the ground still
        self.getting_up = False                      # saved while it lay there: the body needs the word GetUp first
        self.bar: Chaser | None = None
        self.hold: Chaser | None = None
        self._pose_from: float | None = None         # when the falling clip began, see pose()
        self.first_person: bool | None = None        # the view while up, learned from script 225; None: not known
        from . import death
        self.screen = death.Screen() if death.screen_on() else None      # ALTA_DEATH_SCREEN: they wait for a click
        self.on_dead = None                          # lost_gear.py (ALTA_LOST_GEAR): told once for each death
        self.rules, self.recovering, self.crawls = None, False, 1.0      # body_rules.py (ALTA_BODY=wolf,killer)
        self.reeling = False                         # knockdown.py (ALTA_KNOCKDOWN): thrown down, but alive
        self._seen: tuple | None = None              # largest_waits: (health.version, version, the health, the largest) at its last look

    @property
    def down(self) -> bool:
        return self.phase != UP

    def _go(self, phase: str, now: float, why: str) -> None:
        self.phase, self.since, self.held_from = phase, now, None
        self.bar = self.hold = None
        self.getting_up = self.knocked and phase == UP
        self.knocked = self.reeling = False
        self.version += 1
        if self.screen is not None:
            self.screen.begin() if phase == DEAD else self.screen.awake(now) if phase == UP else None
        log.info("[DOWNED] %s (%s)", phase, why)
        if self.rules is not None:
            self.rules.went(self, phase, why)
        if phase == DEAD and self.on_dead is not None:
            try:
                self.on_dead()
            except Exception:  # noqa: BLE001 - dying and waking up go on whatever is wrong with it
                log.exception("[DOWNED] what a death costs could not be taken")

    def fall(self, now: float | None = None) -> None:
        if self.phase == UP:
            self._must_let_go = True
            self.falls += 1
            self._pose_from = None
            if self.rules is not None:
                self.rules.fell(self)
            self._go(BLEEDING, self.clock() if now is None else now, "no health left")
            self.knocked = self.way == RAGDOLL

    def die(self, now: float, why: str) -> None:
        """Dead at once: no bleeding (an injury from before)."""
        if self.phase == BLEEDING:
            self._go(DEAD, now, why)

    def stand(self, why: str = "back on their feet") -> None:
        if self.phase != UP:
            self._go(UP, self.clock(), why)

    def feed_input(self, buttons, now: float | None = None) -> None:
        """The held button bits of one input command. Each press of Give Up and each letting go raises the version, so each sends all of the
        body's scripts once, also with ALTA_DOWNED_STILL (see still): the ring begins and ends with the key, as in the game."""
        now, held = self.clock() if now is None else now, GIVE_UP in buttons
        self._must_let_go = self._must_let_go and held
        if self.phase == DEAD and self.screen is not None:
            self.screen.key(held)
        if self.phase != BLEEDING or self._must_let_go:
            return
        if held and self.held_from is None:
            self.held_from = now
            self.version += 1
        elif not held and self.held_from is not None:
            self.held_from = self.hold = None
            self.version += 1

    @property
    def way(self) -> str:
        """How the body falls this time, see ways()."""
        return ways()[:max(1, self.falls)][-1]

    @property
    def posing(self) -> bool:
        """The server is to send the pose of the body on the ground."""
        return self.down and self.way == CLIP

    @property
    def rising(self) -> bool:
        """Just back up: the game plays the standing up by itself, a pose from the server would cut it short."""
        return self.phase == UP and (self.reeling or self.falls > 0 and self.clock() - self.since < RISE_SECONDS)

    def pose(self) -> tuple[int, float]:
        """(asset id, how far into the clip from 0 to 1): falls over once and stays down."""
        now = self.clock()
        if self._pose_from is None:
            self._pose_from = now
        path, seconds = FALL_CLIP
        return (producer.ds_asset_id(path + "." + path.rsplit("/", 1)[1]),
                min((now - self._pose_from) / seconds, LYING))

    def tick(self, now: float | None = None) -> bool:
        """Moves on when a time is over. -> True when the player is to get up now, with health."""
        now = self.clock() if now is None else now
        if self.knocked and now - self.since >= KNOCKED_SECONDS:
            self.knocked = False
            self.version += 1
            if self.reeling:                         # nobody bled: from the ground straight onto the feet
                self.getting_up, self.since = True, now
        if self.getting_up and now - self.since >= RISE_SECONDS:
            self.getting_up = self.reeling = False
            self.version += 1
        if self.phase == BLEEDING:
            if self.held_from is not None and now - self.held_from >= self.give_up_seconds:
                self._go(DEAD, now, "gave up")
            elif now - self.since >= self.bleed_seconds:
                self._go(DEAD, now, "bled out")
        elif self.phase == DEAD and self.screen is not None:
            self.version += self.screen.tick(now - self.since)
            if self.screen.over(now - self.since):
                self._go(UP, now, "woke up")
                return True
        elif self.phase == DEAD and now - self.since >= self.dead_seconds:
            self._go(UP, now, "got up again")
            return True
        elif self.phase == UP and self.screen is not None:
            self.version += self.screen.light(now)
        return False


# --- the bleeding-out script ------------------------------------------------------------
SCRIPT = "/Game/Alta/Gameplay/Core/Interfaces/DR_IReviveDefault.DR_IReviveDefault:RootScript_Compiled"
NUMBER, CRAWL_NUMBER = 12300, 12302                  # see 05-entity-sync/ANNOUNCING_NUMBERS.md
_STRUCT, _LIST, _NUMBER, _BOOL = "14d394fa0", "14d3f93d0", "14d447968", "14d447728"
# Worked out from the script's file, never recorded in the game. The rules used give the right branch bits for 753 of 753
# and the right type for 786 of 788 other scripts (shape/blind.py). A recorded layout in data/script_state.json goes first.
LAYOUT = {"branch_bits": 48, "branch_value": 0, "var_type": 87, "var_members": 17,
          "var_kinds": [(112, _STRUCT), (16, _STRUCT), (16, _STRUCT), (16, _LIST), (16, _STRUCT), (16, _LIST),
                        (4, _NUMBER), (4, _STRUCT), (4, _NUMBER), (4, _STRUCT), (4, _NUMBER), (4, _NUMBER)]
          + [(1, _BOOL)] * 5}
BAR, HOLD, BAR_SECONDS, DOWNED_HEALTH, HOLD_SECONDS = 1, 2, 6, 8, 10     # its variables
# Its conditions: 2 = the bar is above 0, 26 = DownedHP is above 0; with Give Up held 22 = the key, 25 = its sound.
BLEEDING_BITS, HOLDING_BITS = 1 << 2 | 1 << 26, 1 << 22 | 1 << 25
FIRST_INSTANCE = 1000                                # above every other script on the body; a new one for each fall


def announce() -> None:
    """Tells the game the numbers of what is not in its list. Before the first message that uses them."""
    producer.ANNOUNCED.setdefault(NUMBER, producer.ds_asset_id(SCRIPT))
    producer.ANNOUNCED.setdefault(CRAWL_NUMBER, "Crawl")


def without_bar(instances: list) -> list:
    return [i for i in instances if i[1] != NUMBER]


def with_bar(downed: Downed | None, instances: list, frame: int) -> list:
    """The body's scripts [(number, script, state)] for this frame, with the bleeding-out script while there is a bar."""
    others = without_bar(instances)
    if downed is None or downed.phase != BLEEDING:
        return others
    from .script_state import state_for
    now, frame = downed.clock(), max(1, frame)
    if downed.bar is None:
        left = max(0.1, downed.bleed_seconds - (now - downed.since))
        downed.bar = Chaser.towards(frame, left, 1.0, 0.0)
    if downed.held_from is not None and downed.hold is None:
        downed.hold = Chaser.towards(frame, 0.0, 1.0, downed.give_up_seconds)
    values = {BAR: downed.bar, BAR_SECONDS: float(downed.bleed_seconds), DOWNED_HEALTH: 100.0,
              HOLD_SECONDS: float(downed.give_up_seconds)}
    if downed.hold:
        values[HOLD] = downed.hold
    state = dict(state_for(producer.ds_asset_id(SCRIPT), 2) or LAYOUT, var_values=values,
                 branch_value=BLEEDING_BITS | (HOLDING_BITS if downed.hold else 0))
    if switches.text("ALTA_DOWNED_SHAPE").strip().lower() == "ask":
        state = {}                                   # test: the game writes the layout it expects in its log, and crashes
    return others + [(FIRST_INSTANCE + downed.falls, NUMBER, state)]


# --- the other scripts of the body ------------------------------------------------------
ANIMATION, MOVER, CAMERA, SCREEN = 9, 12, 225, 457
MEMBERS = {ANIMATION: 67, MOVER: 38, CAMERA: 45, SCREEN: 20}             # Simulated mode; any other count is left alone
FIRST_PERSON_BIT, CAMERA_3P = 59, 36
# Two chains in script 9 give the word, one for Character_State and one for MovementState; 9 = there is something in the hand.
CRAWLING_BITS, DEAD_BITS, HOLDING_BIT = (46, 100), (44, 98), 9
KNOCKED_BIT, GETTING_UP_BIT = 47, 48                 # only in the first chain: MovementState keeps its word
CHARACTER_STATE, MOVEMENT_STATE, IS_CRAWLING, IS_DEAD = 5, 14, 52, 53
SPEED_SCALE, CRAWL_SPEED = 21, 0.25                  # BleedOutMovementSpeedBase
DOWN_BIT, LOW_HEALTH_BIT, IS_LOW_HEALTH = 0, 9, 19
# The start values of 457 that the server never sent: DotPulse, DotStrength, HitFadeIn, HitFadeOut, HitHold,
# LowHealthEffectStart (the red begins at half health), LowHealthPopTime.
SCREEN_START = {8: 0.5, 9: 0.5, 11: 0.08, 12: 1.5, 13: 0.33, 14: 0.5, 15: 0.3}


def body_scripts(extra: str) -> str:
    """The body's script list with the one that colours the screen; weapons.py has it in for the hit mark already."""
    if not enabled() or not extra or any(x.partition(":")[0].strip() == str(SCREEN) for x in extra.split(",")):
        return extra
    return f"{extra},{SCREEN}:100"                   # bit 8: it is day


def _bits(value: int, on=(), off=()) -> int:
    for bit in off:
        value &= ~(1 << bit)
    for bit in on:
        value |= 1 << bit
    return value


def live_state(netid: int, state: dict, health) -> dict | None:
    """One of the body's script states as it is to be now; None for the scripts that have nothing to do with it. The
    state it gets is the one sent last, so everything is set back here too."""
    downed = health.downed
    if downed is None or MEMBERS.get(netid) != state.get("var_members"):
        return None
    bits, values = state.get("branch_value", 0), dict(state.get("var_values") or {})
    knocked, bleeding, dead = downed.knocked, downed.phase == BLEEDING and not downed.knocked, downed.phase == DEAD
    if netid == CAMERA:
        if downed.first_person is None and not downed.down:
            downed.first_person = bool(bits >> FIRST_PERSON_BIT & 1)
        if not downed.first_person:
            return None                              # it is third person all the time (ALTA_BODY_EXTRA_SCRIPTS)
        bits = _bits(bits, off=[FIRST_PERSON_BIT]) if downed.down else _bits(bits, on=[FIRST_PERSON_BIT])
        values[CAMERA_3P] = downed.down
    elif netid == ANIMATION:
        bits = _bits(bits, off=CRAWLING_BITS + DEAD_BITS + (KNOCKED_BIT, GETTING_UP_BIT))    # weapons.py puts bit 9 back
        values[IS_CRAWLING], values[IS_DEAD] = bleeding, dead
        from .body_anim import dictionary_number
        if knocked or downed.getting_up:
            bits = _bits(bits, on=[KNOCKED_BIT if knocked else GETTING_UP_BIT], off=[HOLDING_BIT])
            values[CHARACTER_STATE] = producer.Text(dictionary_number("Knockdown" if knocked else "GetUp"))
        elif downed.down:
            bits = _bits(bits, on=CRAWLING_BITS if bleeding else DEAD_BITS, off=[HOLDING_BIT])
            word = producer.Text(CRAWL_NUMBER if bleeding else dictionary_number("Dead"))
            values[CHARACTER_STATE] = values[MOVEMENT_STATE] = word
        if downed.down and still(health):
            from .body_anim import VAR
            stand = producer.Text(dictionary_number("Stand"))
            values[VAR["BaseMovementState"]], values[VAR["IsSprinting"]] = stand, False
            if knocked:
                values[MOVEMENT_STATE] = stand
    elif netid == MOVER:
        values[SPEED_SCALE] = CRAWL_SPEED * downed.crawls if bleeding else 0.0 if downed.down or downed.reeling else 1.0
    elif netid == SCREEN:
        low = health.current < health.maximum * SCREEN_START[14] or health.wounded      # READ DR_Player_3P [8]
        bits = _bits(bits, on=[b for b, yes in ((DOWN_BIT, downed.down), (LOW_HEALTH_BIT, low)) if yes],
                     off=[b for b, yes in ((DOWN_BIT, downed.down), (LOW_HEALTH_BIT, low)) if not yes])
        values.update(SCREEN_START)
        values[IS_LOW_HEALTH] = low
    return dict(state, branch_value=bits, var_values=values)
