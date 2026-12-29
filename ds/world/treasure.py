"""The treasure of a settlement: its Stronghold Chest or Hideout Stash is there in time to be heard, falls silent once it was
opened, and tells how many guards are left (25 December 2026). NOTHING here was in a game yet. Four switches, each by itself;
without them nothing is listened to, nothing is announced, and the server sends the same bytes as before. ALERT and COUNT
are read at the join, FIRST and QUIET also each time a chest is looked at or comes into the game.

  ALTA_TREASURE_FIRST=1    the stash and the Stronghold Chest come into the game from 100 m instead of 50 m, and before every
                           other chest of the place; a number from 51 to 100 is that many metres. Rules only: no new form is sent
  ALTA_TREASURE_QUIET=1    a stash or Stronghold Chest that comes into the game after it was opened is told as "locked" in its
                           first message there (back after 65 m away, a new join, a new start): the game then makes no treasure
                           sound and no fireflies at it. A form that was NEVER SENT (script 2405 with one variable). At the
                           opening itself nothing more is sent: the sound stays until the chest has gone and come again
  ALTA_TREASURE_QUIET=now  that, and at the first opening the chest's whole script data goes once more, with the variable, to
                           the game that has the chest already. A SECOND thing that was never sent for a chest: try =1 first
  ALTA_TREASURE_ALERT=1    the game's own sound of a chest that unlocks, on the player, when the last guard that was asked for
                           falls (needs ALTA_SOUNDS=1). The sound helper's form (SEEN) with one more announced number, 22400
  ALTA_TREASURE_COUNT=1    the HUD says "Defeat 3 more Outlanders" at F on the locked chest and after each guard that counts,
                           and "Stronghold Chest unlocked" at the last. The red line's or the banner's form (SEEN), our numbers

WHO MAKES THE TREASURE SOUND (READ, emulator_out/swarm4/game-side/reader/out/DR_Individual_LootContainer.txt). The game itself.
The root script of the Hideout Stash, the Stronghold Chest and the War Chest is DR_Individual_LootContainer (2405). Its state
[12] is "Client Only": the game runs the part RootScript_Proxy1 by itself, for whoever looks. In it:
  [0] Looted = the place's LootedBy holds the viewer, else GeneratedLootMap holds the viewer
  [2] if loot was made for the viewer and he has not emptied it      (WhileFalse goes on to [3])
  [3] if Looted || IsLocked                                           (WhileFalse goes on to [4] and [5])
  [4] Sound Scene State: at the socket "UI_Interact" of the chest's mesh, Sound_IdleLoop ?? Play_Obj_LootChest_Lp
  [5] Niagara Effect: the recipe's PersonalVFXUnlooted (NS_Fireflies)
So the loop plays for a viewer until loot was made for him, that is from the first opening on. READ all_DCR.txt: the Stronghold
Chest names no loop of its own (the default one), the Hideout Stash names Play_Obj_LootChest_Small_Lp; state [10] of 2405 takes
that name in and runs on the client too (READ swarm4/game-side/06/modes.py), so the server has nothing to send for it.
From how far it is heard is UNKNOWN: that is the sound's own fall-off inside the game's sound bank, which no file here names.
SEEN only by its sign: the pictures of swarm 6 (emulator_out/swarm6/chests: run2a.jpg, run5.jpg, run7.jpg of the runs 122144,
123321, 124642) show yellow dots at
the Stronghold Chest and at the stash and none at other chests. They are state [5], on the same branch as the sound. Nobody
has HEARD it: hidden runs have no sound, and the owner's session of 24 December came near no stash and no Stronghold Chest.

WHAT IS OURS, and why.
  FIRST. The server shows only the nearest chests (town_chests.py: 50 m, 8 or ALTA_CHESTS_SHOWN at once). In a stronghold with
    thirty other chests the Stronghold Chest could be missing until one stands beside it, and a chest that is not in the game
    makes no sound. In the game it is there with the place. 100 m and "first" are OURS.
  QUIET. The game's own lever is GeneratedLootMap (a map of entities, never sent by this server) or the place's LootedBy (a place
    is no entity here). The nearest lever of a SEEN kind is the true/false variable IsLocked, member 14 of 2405 as Remote
    (MEASURED data/script_state.json: 15 members, 14 is one byte of the kind 14d447728). READ: as Remote only state [3] reads
    it; the states of the root that read it run on a server only. So it ends the sound and the fireflies and nothing else. It
    is a stand-in: in the game a looted chest also stands open (animation "Open"), here it stays shut until it is empty and gone.
    Without the switch an opened chest that still holds something keeps its sound; an emptied one is taken away (town_chests.py).
    TWO STEPS, because two things are new. =1 is the variable alone, in a first message, where every script's variables go
    (the torch's, the glider's and the bow's true/false variables go so: torch.py, glider.py, bow.py). =now adds the second:
    script data that goes again to a game which has the entity. The other callers of ds_lost(True) in ds/ (give.py, kept.py,
    producer.py) resend what the game never got. READ: a shot (gunfire.py) and a death (solid.py) send a bandit's whole list
    anew to a game that has him; for a chest that was never done: its scripts 2405 and 468 are then declared a second time
    (866 bits, MEASURED) in the moment the loot panel opens. If a game misbehaves, the word tells which of the two it was.
    In both steps the changed data is written once and thrown away before it takes the place of the old (as add_thing does
    with a new thing): what is wrong with it shows there and the chest stays as it was.
  ALERT. READ DR_CombatPoi.txt action 22: AAE_UI_Alert_LootChest_Unlock on the body of each player in the place when the kills
    reach the number. Here: on the one player.
  COUNT. READ: the chest refuses with DR_Individual_LootContainer.DefeatMore and two arguments, how many are left and the group's
    name (one or many); the group follows the danger of the place (DR_CombatPoi: Outlander, Desperado, Syndicate, LegionSangre;
    all_STUI.txt has "Outlander/Outlanders", "Los Desperado/Los Desperados", "Syndicate"). The English sentence "Defeat {0} more
    {1}" is INFERRED (town_chests.py names it; the game's text file was not read), "Legion Sangre" is the WIKI's name without
    its accent, and "Stronghold Chest unlocked" is OURS. The game shows the count on a plaque of its own (WBP_StrongholdPlaque)
    while one is in the place: that widget is not built, the line after each kill stands in for it.

NUMBERS. Announced 22400 to 22499 are this file's: 22400 the unlock sound; 22401 to 22498 one for each sentence "Defeat N more
<group>" (a number keeps its meaning for as long as a game runs, so each sentence has its own for good); 22499 the unlocked
line. The entities 10540 to 10559 and the instance numbers 20340 to 20359 that were set aside for this work are NOT used."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.treasure")

FIRST, QUIET, ALERT, COUNT = "ALTA_TREASURE_FIRST", "ALTA_TREASURE_QUIET", "ALTA_TREASURE_ALERT", "ALTA_TREASURE_COUNT"
SORTS = ("main", "stash")                                # town_chests.Spot.sort: the two that are looted once and make the sound
REACH = 5_000.0                                          # OURS: so much farther than town_chests.SHOW and HIDE (100 m and 115 m)
LEAD = 10_000_000.0                                      # in the order of the nearest: before every other chest
SCRIPT, MEMBERS, IS_LOCKED = 2405, 15, 14                # DR_Individual_LootContainer as Remote (MEASURED)
ALERT_SOUND, ALERT_NUMBER = "AAE_UI_Alert_LootChest_Unlock", 22400
TEXT_FIRST, UNLOCKED_NUMBER = 22401, 22499
UNLOCKED = "Stronghold Chest unlocked"                   # OURS
GROUPS = {1: ("Outlander", "Outlanders"), 2: ("Los Desperado", "Los Desperados"), 3: ("Syndicate", "Syndicate"),
          4: ("Legion Sangre", "Legion Sangre")}         # READ: DR_CombatPoi by danger; all_STUI.txt DisplayName One / Other
_MOST = {1: 15, 2: 25, 3: 30, 4: 28}                     # READ town_chests.UNLOCK: the most that can be left; danger 4 has 28 numbers
_OFF, _ON = ("", "0", "off", "no", "false"), ("1", "on", "yes", "true")
BACK, NOW = "back", "now"                                # the two steps of QUIET: =1 and =now


# --- FIRST: in the game before the others and from farther --------------------------------------------------------------
def _reach() -> float:
    """Asked four times a second for each stash and Stronghold Chest near: it says nothing. join() names a word it cannot read."""
    word = switches.text(FIRST).strip().lower()
    if word in _ON:
        return REACH
    if word.isdigit() and 51 <= int(word) <= 100:
        from .town_chests import SHOW
        return int(word) * 100.0 - SHOW
    return 0.0


def reach(spot) -> float:
    """HOOK town_chests.step: how much farther than the others this chest comes and goes. 0.0 without the switch."""
    return _reach() if getattr(spot, "sort", "") in SORTS else 0.0


def lead(spot) -> float:
    """HOOK town_chests.step: taken off its distance where the nearest are chosen. 0.0 without the switch."""
    return LEAD if getattr(spot, "sort", "") in SORTS and _reach() else 0.0


# --- QUIET: an opened one makes no sound ----------------------------------------------------------------------------------
def fits(state: dict) -> str:
    """"" when the recorded form of 2405 is what this file was written for; else what is different."""
    from .script_state import BOOL_KIND
    kinds = state.get("var_kinds") or []
    if state.get("var_members") != MEMBERS or len(kinds) != MEMBERS:
        return f"script {SCRIPT} has {state.get('var_members')} variables as Remote, not {MEMBERS}"
    if tuple(kinds[IS_LOCKED])[1:] != (BOOL_KIND,):
        return f"variable {IS_LOCKED} of script {SCRIPT} is of the kind {tuple(kinds[IS_LOCKED])}, not true/false"
    return ""


def quiet() -> str:
    """"" off; BACK (=1): the variable only in the first message of a chest that comes opened; NOW (=now): also at the opening.
    A word that is none of them is off: join() names it."""
    word = switches.text(QUIET).strip().lower()
    return NOW if word == NOW else BACK if word in _ON else ""


def _tried(entity, rows: list) -> None:
    """Everything this chest would send with these rows is written once here and thrown away, as add_thing does with a new
    thing. Raises what a message would raise, and when the variable is not in what was written."""
    from . import spawns
    form = entity.ds_form                                # how build_entity writes this entity's script data
    how = form.get("mode", spawns.SYNC_REMOTE), 0, form.get("guid_index"), form.get("guid_count")
    old, new = spawns.encode_ds_data(entity.ds_instances, *how), spawns.encode_ds_data(rows, *how)
    if new.num_bits <= old.num_bits:
        raise ValueError(f"variable {IS_LOCKED} of script {SCRIPT} is not in what would be sent")


def hush(world, number, again: bool = False) -> bool:
    """The chest with this entity number is told as locked from now on: in the next whole script data that goes to a game.
    `again` (ALTA_TREASURE_QUIET=now only): the game has the chest already, so its script data goes once more.
    -> it is so now. Never raises; a chest whose changed data cannot be written stays as it was."""
    try:
        thing = getattr(world, "things", {}).get(number)
        entity = getattr(thing, "entity", None)
        rows = getattr(entity, "ds_instances", None)
        if not rows:
            return False
        for at, inst in enumerate(rows):
            if inst.get("script") != SCRIPT:
                continue
            state = inst.get("state") or {}
            why = fits(state)
            if why:
                log.warning("[TREASURE] %s is left out: %s", QUIET, why)
                return False
            values = dict(state.get("var_values") or {})
            if values.get(IS_LOCKED) is True:
                return True
            values[IS_LOCKED] = True
            row = dict(inst, state=dict(state, var_values=values))           # a new row: the old one may be another chest's too
            _tried(entity, [*rows[:at], row, *rows[at + 1:]])
            rows[at] = row
            if again and callable(getattr(entity, "ds_lost", None)):
                entity.ds_lost(True)                     # the whole script data of this chest goes once more
                log.info("[TREASURE] entity %d was opened: its script data goes once more and tells it as locked, so the game "
                         "ends its sound and its fireflies", number)
            else:
                log.info("[TREASURE] entity %d was opened before: the game is told it as locked with its first message, so "
                         "it makes no sound and no fireflies", number)
            return True
        return False
    except Exception as ex:  # noqa: BLE001 - the chest comes first
        log.warning("[TREASURE] %s: %s: %s", QUIET, type(ex).__name__, ex)
        return False


# --- COUNT: the words ------------------------------------------------------------------------------------------------------
def defeat(left: int, tier) -> str:
    """The game's refusal with its two arguments: how many are left, and who."""
    one, many = GROUPS[min(max(int(tier or 1), 1), 4)]
    return f"Defeat {int(left)} more {one if int(left) == 1 else many}"


def text_number(left: int, tier) -> int | None:
    """This file's own announced number of that sentence; None where it has none (danger 4, 29 or 30 left)."""
    tier, left = min(max(int(tier or 1), 1), 4), int(left)
    if not 1 <= left <= _MOST[tier]:
        return None
    return TEXT_FIRST + sum(_MOST[t] for t in range(1, tier)) + left - 1


def _say(text: str, number: int | None, calm: bool = False) -> bool:
    """On the HUD, by this file's own number where it has one, so that the others' numbers are not used up."""
    from . import producer, red_message
    from .hud_status import plain
    text = plain(text)
    if number is not None and producer.ANNOUNCED.get(number, text) == text:
        red_message._numbers.setdefault(text, number)    # red_message.number_for and its banner take the number from here
    return red_message.say(text, calm=calm)


def _worded(chests, place, plain):
    """box.locked for a Stronghold Chest: as before without the switch; with it the game's sentence, also on the HUD."""
    def locked() -> str:
        why = plain()
        if not why or not switches.on(COUNT):
            return why
        try:
            left = chests.needs(place) - chests.kills.get(place.key, 0)
            if left <= 0:
                return why
            text = defeat(left, place.tier)
            _say(text, text_number(left, place.tier))
            return text[:1].lower() + text[1:] + " first"        # loot.py puts the chest's name before it
        except Exception as ex:  # noqa: BLE001 - the chest comes first
            log.warning("[TREASURE] %s: %s: %s", COUNT, type(ex).__name__, ex)
            return why
    return locked


def shown(chests, spot, place) -> None:
    """HOOK town_chests._show: this chest is in the world now and nothing of it was sent yet. Never raises."""
    if getattr(spot, "sort", "") not in SORTS:
        return
    try:
        box = spot.box
        if spot.sort == "main" and box.locked is not None and switches.on(COUNT):
            box.locked = _worded(chests, place, box.locked)
        if box.holds is not None and quiet():
            hush(chests.world, spot.number)              # opened before: it comes back silent
        if _reach():
            log.info("[TREASURE] the %s of %s is in the game, %.0f m away (entity %d)", box.name, place.name,
                     math.dist(spot.at, chests.world.player.position) / 100.0, spot.number)
    except Exception as ex:  # noqa: BLE001 - the chest comes first
        log.warning("[TREASURE] a chest is left as it was: %s: %s", type(ex).__name__, ex)


# --- what a join holds -------------------------------------------------------------------------------------------------------
class Treasure:
    """One for each join. It listens after town_chests.py, which counts the kill first."""

    def __init__(self, server, chests) -> None:
        self.server, self.chests, self.world = server, chests, chests.world
        self.quiet, self.alert, self.count = quiet(), switches.on(ALERT), switches.on(COUNT)
        self.seen = dict(chests.kills)                   # what was counted when this listener last looked
        self.listener = self.heard                       # one object, as events.forget wants it

    def heard(self, what, facts) -> None:
        if what == "open" and self.quiet == NOW:
            self._opened(facts)
        elif what == "kill" and (self.alert or self.count):
            self._killed()

    def kept(self) -> None:
        """At a join in a kept world: the chests that stand in it opened. The game that joins has nothing of them yet, all
        their script data goes to it (kept.py), so this too is a first message: nothing is sent again from here."""
        for spots in self.chests.spots.values():
            for spot in spots:
                if spot.sort in SORTS and spot.number is not None and spot.box is not None and spot.box.holds is not None:
                    hush(self.world, spot.number)

    def _opened(self, facts) -> None:
        ident = facts.get("id")
        for spots in self.chests.spots.values():
            for spot in spots:
                if spot.sort in SORTS and spot.number is not None and spot.box is not None and spot.box.ident == ident:
                    hush(self.world, spot.number, again=True)
                    return

    def _main(self, place):
        """(it has a Stronghold Chest, that chest can still be looted)."""
        from . import town_chests
        if "main" not in (town_chests.layouts().get(place.kind) or {}):
            return False, False
        spots = self.chests.spots.get(place.key)
        if spots is None:                                # nobody came near in this run: what was written down
            row = (self.chests.saved.get(place.key) or {}).get("main") or {}
            return True, not row.get("gone") and not row.get("holds")
        spot = next((s for s in spots if s.sort == "main"), None)
        return spot is not None, spot is not None and not spot.gone and not spot.opened()

    def _killed(self) -> None:
        kills, before = self.chests.kills, self.seen
        self.seen = dict(kills)
        for key, now in kills.items():
            if now <= before.get(key, 0):
                continue
            was = max(before.get(key, 0), now - 1)       # one kill is one more; what a load brought in between is not news
            place = next((p for p in self.chests.places if p.key == key), None)
            if place is None:
                continue
            need = self.chests.needs(place)
            has, shut = self._main(place)
            if need <= 0 or not has or not shut or was >= need:
                continue
            if now >= need:
                log.info("[TREASURE] the Stronghold Chest of %s is unlocked (%d of %d)", place.name, now, need)
                if self.alert:
                    from . import sound
                    sound.play(self.world, ALERT_SOUND)  # on the player
                if self.count:
                    _say(UNLOCKED, UNLOCKED_NUMBER)
            elif self.count:
                # it counts, it refuses nothing: not red (READ: the red one comes at the chest only, here the game's plaque counts)
                _say(defeat(need - now, place.tier), text_number(need - now, place.tier), calm=True)


def join(server, chests) -> Treasure | None:
    """HOOK town_chests._join, at every join, after its own listener. None, and nothing done, without the switches. Never raises."""
    try:
        from . import events
        old = getattr(chests, "treasure", None)
        if old is not None:
            events.forget(old.listener)
            chests.treasure = None
        word = switches.text(FIRST).strip().lower()
        if word not in _OFF and not _reach():
            log.warning("[TREASURE] %s=%r is none of 0, 1 or 51 to 100 (metres): it stays off", FIRST, word)
        word = switches.text(QUIET).strip().lower()
        if word not in _OFF and not quiet():
            log.warning("[TREASURE] %s=%r is none of 0, 1 or now: it stays off", QUIET, word)
        if not (quiet() or switches.on(ALERT) or switches.on(COUNT)):
            return None
        made = chests.treasure = Treasure(server, chests)
        if made.quiet:
            made.kept()
        if made.alert:
            from . import sound
            sound.MORE.setdefault(ALERT_SOUND, ALERT_NUMBER)     # the game's dictionary has no number for it
        events.listen(made.listener, "open", "kill")
        log.info("[TREASURE] on:%s%s%s", " an opened chest falls silent at once;" if made.quiet == NOW else
                 " an opened chest comes back silent;" if made.quiet else "",
                 " the unlock sound;" if made.alert else "", " the count on the HUD" if made.count else "")
        return made
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[TREASURE] left out: %s: %s", type(ex).__name__, ex)
        return None
