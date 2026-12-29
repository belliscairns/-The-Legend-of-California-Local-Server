"""The hand that reaches when the player picks a thing up (24 December 2026). NOT SEEN: no part of it was in the game yet.

  ALTA_PICKUP_HAND=bare,armed,pose    each part by itself, all off by default (1 = bare; all = the three)
      bare    with empty hands: the arms show the game's word for gathering for a moment
      armed   the same with a weapon in the hand (the game has a gathering clip for each kind of weapon)
      pose    seen from outside while standing still: the body bends down. Only where the server sends the pose (the pose
              switch of the third person start file), and only together with bare or armed: by itself it does nothing
  ALTA_PICKUP_HAND_SECONDS=0.3        how long the word is shown, 0.1 to 5. Over 0.55 is for a test's film only: the arms' clip
                                      is said to be 0.57 s long, and a game that is still told the word when a clip ends plays
                                      it again (SEEN with the punch)

BEFORE: nothing moved. F on wood, a stone, a plant took the thing away and put it into the backpack; the notice and the sound
(pickup.py) came, the arms stayed still.

READ, the game's own way (emulator_out/swarm4/game-side/reader/out/DR_PlayerAnimation.txt, script 9 on the body):
- [4] the player's interacter, [7] "if HarvestType" when the thing asks for an animation, [8] IsHarvesting = true and action [127]
  GatherToggle = !GatherToggle. [30] "IsHarvesting && AnimInfo.HandState != ''" -> [31] HandState = AnimInfo.HandState + "1" or "2".
- all_STUI.txt: STUI_EHarvestingType_PickUp and _PlantPicking both have AnimInfo.HandState "Gather": the words are "Gather1" and
  "Gather2", by turns. Both are in the game's dictionary (data/Alta.adic 2837 and 2805, MEASURED).
- Who asks: DR_Component_Harvestable (the node's own type), DR_Component_Lootable and DR_LootContainer (PickUp), unless the player
  reloads. The weapon is NOT put away. The interaction lasts 0.3 s: all_DCR.txt, DCR_ResourceNode_Gatherable_Base, under
  ITF_IInteractable the line "start Duration: 0.3" (every thing to pick up is built on that recipe; data/gathering.json has
  it as "seconds" of each pick).
- Above it in the same chain: shooting, attack, throw, quick melee, bandage, whistle, riding. They win.
- The clips are in the game's list of names (emulator_out/swarm4/game-side/05/names.txt): first person
  CLP_CHAR_P1P_System_HerbGathering_L and _R, and _Pistol, _Rifle, _Bow, _Melee2H, CLP_CHAR_P1P_Spear_HerbGathering; third
  person CLP_CHAR_C3P_Human_Unarmed_HerbGathering.
NOT CONFIRMED: the clips' lengths, 0.5667 s for the arms and 1.3333 s for the body. The worker wrote them down as READ from
the game's files; where is not written down, and neither the checker nor the repair found it. Nothing that is sent depends on
them: they only say how long the body bends ("pose") and from which length on the word may make the arms' clip play twice.

WHAT IS SENT. Nothing new in kind: member 9 of script 9 (HandState) as a text, the form of "Shoot1" for the punch, which is SEEN.
New is the word. "pose" sends a clip the server never sent in the place of the standing one (the form of body_anim.pose, SEEN).
INFERRED: that the arms' graph plays the gathering clip from the word alone, as it plays the punch from "Shoot1" alone.
NOT sent: IsHarvesting, GatherToggle, HarvestType (members 54, 49, 28) and the branch bits 15 and 39. If the word alone shows
nothing in the game, they are the next step, one at a time.

ONE PICK IS ONE REACH (repaired 25 December 2026). The hand follows the pick itself, not what is handed over afterwards:
- gathering.Gathering._win, called once for each thing that F takes (a loose thing, a plant, a pile; also a seedling that goes
  that way), without a tool, from the ground or a bush;
- beach.Beach.pick, F or "/shore take" at a find of the shore, when the find was taken (with no room in the backpack it stays
  on the sand, and no hand reaches).
It joins both through ds/world/hooks.py (order 40, name "pickup hand"; nobody else hangs there, the place does not matter: it only
watches). Until the repair it listened to the events "gather" and "harvest" and took everything within 0.45 s for one pick: F
at five plants every 0.7 s was one reach, and so were two F 0.43 s apart. A pick while the hand still reaches begins the reach
anew with the other word, as the game's own toggle would. The events are not listened to any more.
NOT covered (no hand): a thrown weapon picked up again (throwing.py, "throw_back"), a built thing taken down, a box or a body
that is looted (the game's word there is "Looting", not "Gather"), skinning (skinning.py has its own).

OURS: the thing is in the backpack at once and the hand comes with it. The slot is body_anim's `work` (as skinning.py), so for
those 0.3 s (with "pose" the 1.3 s of the bend) a press of the quick melee is DROPPED, not kept for later, and a whistle is
refused (body_anim._quick_melee, hands_free). The 0.3 s count from the moment the word is written for the game: the body's data
follows the key by some frames (ds/server.py update_frame). Who goes down or mounts while the hand reaches loses the word and
the bend at once: the word is not written while down (Reach.words), and the next input frees the slot (Reacher.follow).
Nothing is saved: a hand that reaches is over before anybody can leave.

HOOK: ds/server.py calls feed() after body_anim.feed_input, which hangs this join's two hooks."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.pickup_hand")

SWITCH, SECONDS_SWITCH, KNOWN = "ALTA_PICKUP_HAND", "ALTA_PICKUP_HAND_SECONDS", ("bare", "armed", "pose")
WORDS = ("Gather1", "Gather2")                       # READ: GatherToggle is flipped first, so the first reach is "Gather1"
SECONDS, SHORTEST, LONGEST = 0.3, 0.1, 5.0           # READ: the interaction lasts 0.3 s (see the head)
NEVER_TOLD = 2.0                                     # s: a word that was not written for the game by then is given up
SOURCES = ("ground", "bush")                         # gathering._win without a tool from these; a body, a vein, a tree are not picked up
HOOK, ORDER = "pickup hand", 40                      # its name and place in the two hook lists; it only watches
CLIP = ("/Game/Alta/Animations/3P/Weapons/Shared_1H/Unarmed/CLP_CHAR_C3P_Human_Unarmed_HerbGathering", 1.3333)    # length NOT CONFIRMED


def shows() -> frozenset:
    said = [w for w in switches.text(SWITCH).strip().lower().replace("+", ",").replace(" ", ",").split(",") if w]
    if "all" in said:
        return frozenset(KNOWN)
    found = {w for w in said if w in KNOWN}
    if not found - {"pose"} and any(switches.is_on(w) for w in said):
        found.add("bare")                            # ALTA_PICKUP_HAND=1
    return frozenset(found)


def seconds() -> float:
    try:
        return min(LONGEST, max(SHORTEST, switches.number(SECONDS_SWITCH, SECONDS)))
    except ValueError:
        return SECONDS


class Reach:
    """body_anim.BodyAnimation.work while the hand reaches: the word for the arms, the pose for the body.
    `gone()` says why the reach is over at once, whatever its time ("": it is not): the player is down, or mounted."""

    def __init__(self, anim, word: str, bend: bool, gone=None) -> None:
        self.anim, self.word, self.bend, self.since, self.over = anim, word, bend, anim.clock(), False
        self.gone = gone or (lambda: "")
        self.told = None                             # when the word was first written for the game: its time counts from there

    @property
    def words(self) -> dict:
        """What body_anim.live_state lays over its own words. A blow, a shot, a reload win, as in the game's chain; who lies
        there or rides shows no hand at all, also when the reach began before."""
        if self.over or self.gone() or busy(self.anim):
            return {}
        if self.told is None:
            self.told = self.anim.clock()
        return {"HandState": self.word}

    def pose(self) -> tuple[int, float]:
        at = (self.anim.clock() - self.since) / CLIP[1]
        if self.bend and 0.0 <= at < 1.0 and not self.gone() and not busy(self.anim):    # a punch has its own clip (body_anim.pose)
            from .producer import ds_asset_id
            return ds_asset_id(CLIP[0] + "." + CLIP[0].rsplit("/", 1)[1]), min(0.999, at)
        anim = self.anim                             # the body as it stands without this
        kept, anim.work = anim.work, None
        try:
            return anim.pose()
        finally:
            anim.work = kept


def busy(anim) -> bool:
    """The hands show something that goes before gathering: a punch, a swing, a shot, a reload, a weapon that changes."""
    if anim.attacking or anim.fallen:
        return True
    state = getattr(anim, "_hand_state", None)       # weapons.WeaponAnimation
    return bool(state is not None and (state() != ("Idle", "Idle") or anim.reload or anim.thrown or anim.slot != anim.wanted))


class Reacher:
    """One for each join: the body's animation is a new one then, and the world's clock may begin again."""

    def __init__(self, server) -> None:
        self.server, self.anim, self.count, self.refused = server, server.body_anim, 0, 0
        self._hung: dict = {}                        # "beach" / "gather" -> the object whose list this one hangs in
        self._clashed: set = set()                   # objects whose list would not take the hook: said once

    # -- the two places where a thing is picked up --
    def hang(self) -> None:
        """Hangs this join's hooks where they are missing. Cheap: called with every input, for a shore or a gathering that is
        made later than this, or anew. Never raises: without the hook there is no hand, and nothing else changes."""
        from . import hooks
        held = self.server.__dict__
        for where, attribute, heard, kind in (("beach", "pick", self.at_shore, "after"), ("gather", "_win", self.at_gathering, "before")):
            owner = held.get(where)
            if owner is None or self._hung.get(where) is owner or id(owner) in self._clashed:
                continue
            try:
                hooks.on(owner, attribute, f"{where}.{attribute}").add(heard, order=ORDER, name=HOOK, kind=kind, replace=True)
                self._hung[where] = owner
            except Exception as ex:  # noqa: BLE001 - HookClash: another part has the place
                self._clashed.add(id(owner))
                log.warning("[PICKUP_HAND] no hand at %s.%s: %s", where, attribute, ex)

    def at_shore(self, find=None, *more, **named) -> None:
        """HOOK after beach.Beach.pick(find). The find was taken when it has a time to come back: with no backpack, or with
        no room for the first kind of thing in it, it stays on the sand (beach._hand_over sets `back` to None again)."""
        try:
            if not shows():
                return
            if getattr(find, "back", None) is None:
                return log.info("[PICKUP_HAND] no hand: nothing was taken from the shore")
            self.reach()
        except Exception:  # noqa: BLE001 - a hand must never stop a pick
            log.exception("[PICKUP_HAND] the reach at the shore failed")

    def at_gathering(self, won=None, tool="", source="", *more, **named) -> None:
        """HOOK before gathering.Gathering._win(won, tool, source): once for each thing that is taken (not for each kind of
        thing it gives). With a tool it is a blow, from a body it is skinning: no hand of this kind."""
        try:
            if shows() and not tool and source in SOURCES:
                self.reach()
        except Exception:  # noqa: BLE001
            log.exception("[PICKUP_HAND] the reach at a thing failed")

    # -- the reach --
    def _gone(self) -> str:
        """Why a reach that goes on is over at once ("": it is not)."""
        health, world = getattr(self.server, "health", None), getattr(self.server, "world", None)
        if health is not None and health.down:
            return "the player is down"
        from . import saddle
        if world is not None and saddle.sat_on(world) is not None:
            return "in the saddle"
        return ""

    def follow(self) -> None:
        """With every input: a reach of somebody who went down or mounted meanwhile ends now, the slot is free."""
        anim = self.server.body_anim
        reach = getattr(anim, "work", None)
        if isinstance(reach, Reach):
            why = self._gone()
            if why:
                reach.over, reach.bend = True, False
                anim.work = None
                anim.tick()                          # the body's data goes out again, without the word
                log.info("[PICKUP_HAND] the reach ends: %s", why)

    def reach(self) -> str:
        """The hand reaches now. -> the word shown, or "" with the reason in the log."""
        server, ways = self.server, shows()
        anim, world, health = server.body_anim, server.world, server.health
        if not ways or anim is None or world is None:
            return ""
        why = self._why_not(anim, health, world, ways)
        if why:
            self.refused += 1
            log.info("[PICKUP_HAND] no hand: %s", why)
            return ""
        self.count += 1
        word = WORDS[(self.count - 1) % 2]
        again = isinstance(anim.work, Reach)         # the next pick while the hand still reaches: anew, with the other word
        reach = Reach(anim, word, "pose" in ways and anim.posing, self._gone)
        shown = seconds()
        anim.work = reach
        anim.version += again                        # tick() sees no change then: the slot was taken and is taken
        anim.tick()                                  # the body's data goes out again with the word

        def step():
            """The word ends `shown` seconds after it was written for the game (the body's data follows the key by some
            frames, ds/server.py update_frame); the slot is free again when the body no longer bends."""
            if anim.work is not reach:
                return
            now = anim.clock()
            if reach.gone():                         # down or mounted, and no input came since: over, word and bend
                reach.over, reach.bend = True, False
            if not reach.over:
                left = NEVER_TOLD - (now - reach.since) if reach.told is None else shown - (now - reach.told)
                if left > 0.005 and not busy(anim):      # a blow that began meanwhile ends it: no hand after the blow
                    return world.at(world.clock + (min(left, 0.05) if reach.told is None else left), step)
                reach.over = True
                anim.version += 1                    # the word is gone: once more
            left = CLIP[1] - (now - reach.since) if reach.bend else 0.0
            if left > 0.005:
                return world.at(world.clock + left, step)
            anim.work = None
            anim.tick()
        world.at(world.clock + shown, step)
        log.info("[PICKUP_HAND] %s for %.2f s%s (reach %d)", word, shown, ", the body bends for %.2f s" % CLIP[1] if reach.bend else "",
                 self.count)
        return word

    def _why_not(self, anim, health, world, ways) -> str:
        gone = self._gone()
        if gone:
            return gone
        if anim.work is not None and not isinstance(anim.work, Reach):
            return "the hands are at work"
        if busy(anim):
            return "a blow, a shot or a reload goes first"
        kept, anim.work = anim.work, None            # hands_free asks the slot too: its own reach is not in the way
        try:
            free = anim.hands_free
        finally:
            anim.work = kept
        if free:
            return "" if "bare" in ways else "empty hands are not switched on (bare)"
        return "" if "armed" in ways else "a weapon in the hand is not switched on (armed)"


def of(server):
    return server.__dict__.get("pickup_hand") if server is not None else None


def feed(server) -> None:
    """HOOK: ds/server.py, for every input command, after body_anim.feed_input. With the switch off it does nothing."""
    if not shows():
        return
    made = of(server)
    if made is None or made.anim is not server.body_anim:
        made = server.pickup_hand = Reacher(server)  # its hooks take the place of those of the join before (replace)
        log.info("[PICKUP_HAND] on: %s, the word for %.2f s", ", ".join(sorted(shows())), seconds())
    made.hang()
    made.follow()
