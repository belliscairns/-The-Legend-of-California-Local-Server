"""Rules of a fight that were missing (swarm 13, 25 December 2026). All off unless ALTA_FIGHT names them.

  ALTA_FIGHT=walls,unaware,meals,blade,dummy,sniper,whizz,mods,looted,throw,hands,pull      or =all, or some of them

  walls    a blow with the fists or a tool does not go through a tree, a rock or a house
  unaware  a hit on somebody who does not know of you does more, when something gives you that: the stealth string of the
           recurve bow (+100%), Enchiladas (+40%), the black panther shirt (+100%)
  meals    the pie's bonus counts for blows, and a blow after a shot from the hip no longer gets the omelette's
  blade    the bayonet: a quick blow with that carbine in the hand does 5 times as much
  dummy    the target dummy says what a hit did, and mends by itself
  sniper   a red line and the game's warning sound while a sniper aims at you
  whizz    a bullet that passes near your head is heard (needs ALTA_BANDITS_FIGHT)
  mods     a mod that goes into a gun and has an effect this server cannot give says so on the screen
  looted   a looted or bought gun that the game's tables give random mods has them (needs ALTA_WEAPON_MODS)
  throw    a tool that was thrown does not dig as well
  hands    with ALTA_FISHING=1 the backpack still knows what is worn and which mods sit in the guns
  pull     with ALTA_BOW_PULL=1 the arms draw the bow as long as the pull takes, and a click too early says why nothing flew
No new form is sent by any of them: they are rules, or a red line, a sound or a number of a kind that goes out already.

READ (emulator_out/swarm4/game-side/reader/out)
  walls    MeleeData of every tool and DR_QuickMelee [4]: RequireLineOfSight true.
  unaware  DR_WeaponMod_StealthDamage [1], DR_Lib_PlayerWeapons [5]: Perception_IsEntityAwareOfTarget(victim, attacker) ? 0 :
           the bonus. DR_Component_Damageable: the bonuses are added up, then damage x (1 + their sum). data/food.json,
           data/equipment.json: the stat DamageIncrease_UnawareTarget 0.4 and 1.0. Aware: seen or heard within 10 s.
  meals    DR_Lib_PlayerWeapons MeleeSwing [1]: MeleeDamageMulti of the attacker counts for every swing.
  blade    DR_QuickMelee [4]: 20 x (1 + MeleeDamageMulti of the weapon in the hand); the bayonet's is 4.
  dummy    DR_Component_TargetDummy: "Single Damage: {0}\\nDamage Group: {1}" in the air above it; it heals 1000 a second.
  sniper   DR_AI_Carbine_Sniper [23], [24]: aims 2 s before each shot (tier 5: 1.5 s); while it does the player hears
           AAE_UI_Alert_Sniper_Warning and sees a glint. The glint is a widget nobody has sent: not done.
  whizz    a bullet of an enemy whose way comes within 300 units of the camera is heard at the nearest point; WhizbySound of
           each recipe: pistols Small, carbines and breech loaders Medium, snipers Sniper. Archers name none.
  looted   DR_Component_ItemModManager Proxy3: min(curve(random 0 to 1), the gun's mod slots) mods, each picked evenly from
           those that fit and share no tag with one that is in. The curves are READ (curve.py C_ItemMods_, 25 December 2026); the
           default of MODS_BY is OURS and is used without the word found_mods.
OURS
  unaware  a shot is judged by who knew of you when it left, not by who heard its bang while it flew (UNKNOWN which the
           game's own order is). Somebody whose mind this server does not keep counts as aware.
  throw    READ DR_PlayerWeapon_Throwable part "Attack": the throw comes in the place of the swing.

Who calls: combat.from_env and Combat.joined (join); stations.py, weapons.py, weapon_mods.py and bow.py ask one question
each. Everything here asks the switch at the moment it is used. Nothing here is saved."""
from __future__ import annotations

import logging
import math
import random

from .. import switches
from . import game_numbers, hooks

log = logging.getLogger("ds.fight")

SWITCH = "ALTA_FIGHT"
WORDS = ("walls", "unaware", "meals", "blade", "dummy", "sniper", "whizz", "mods", "looted", "throw", "hands", "pull")
KNOWS = 10.0                                             # READ: seconds after which who saw or heard you is unaware again
UNAWARE, BLADE = "DamageIncrease_UnawareTarget", "MeleeDamageMulti"
STRING, STRING_MORE = "weapon_mod_recurve_bow_stealth_string", 1.0       # READ all_DCR.txt: DamageMult 1
NOT_A_HIT = 1e5                                          # so much is the chat's /kill (as equipment.py)
AIMS, AIMS_T5 = 2.0, 1.5                                 # READ DR_AI_Carbine_Sniper: AimTime, and tier 5's
LOOK = 0.1                                               # OURS: how often the snipers are looked at
WARNING = "AAE_UI_Alert_Sniper_Warning"
NEAR = 300.0                                             # READ: units from the camera
WHIZZ = "AAE_Whizby_Bullet_"
MENDS = 1000.0                                           # READ DR_Component_TargetDummy [0]
# How many random mods for a random number from 0 to 1. The first two agree with the game's curves (READ: steps at 0, .333, .667 and .5, .667, .833).
MODS_BY = {"C_ItemMods_LinearAlwaysModRandomChance": lambda r: 1 + int(r * 2.999),
           "C_ItemMods_50PercentLinearModChance": lambda r: 0 if r < 0.5 else 1 + int((r - 0.5) * 5.999),
           "default": lambda r: 0 if r < 0.75 else 1}
# READ C_ItemMods_WornItemsRandomModChance: steps at .55, .75, .925. WIKI the same ("May carry mods": 55 none, 45 one for a Common gun; 55, 20, 25 Uncommon; 55, 20, 17.5, 7.5 Rare). Its other row, "at least one", a third
# each, is what the first line above gives already. ALTA_GAME_NUMBERS=found_mods
FOUND_MODS = lambda r: 0 if r < 0.55 else 1 if r < 0.75 else 2 if r < 0.925 else 3      # noqa: E731


def words() -> frozenset:
    said = switches.text(SWITCH).strip().lower()
    if said == "all" or switches.is_on(said):
        return frozenset(WORDS)
    return frozenset(w.strip() for w in said.split(",")) & frozenset(WORDS)


def on(word: str) -> bool:
    return word in words()


def _quietly(fn, back=None):
    """What goes wrong in here never stops a blow, a shot or a step: `back(the same arguments)` in its place."""
    def safely(*args, **named):
        try:
            return fn(*args, **named)
        except Exception:  # noqa: BLE001
            log.exception("[FIGHT] %s failed", getattr(fn, "__name__", fn))
            return back(*args, **named) if back is not None else None
    return safely


class Fight:
    """One for each combat.Combat; it lives as long (also through the joins of a kept world)."""

    def __init__(self, combat) -> None:
        self.combat, self.world = combat, combat.world
        self.surprised: dict[int, float] = {}            # who did not know of the player when a shot left -> until when it counts
        self.noise: dict[int, float] = {}                # who heard a shot or was hit -> when
        self.last = ""                                   # the last blow that was struck, not thrown
        self.swing = (-math.inf, "", True)               # (when, with what, did the blow itself hear of it)
        self.mended: dict[int, float] = {}               # target dummies: when their health was reckoned last
        self.warned: dict[int, float] = {}               # snipers: the shot they were called out for
        self._looks = None                               # the producer of the join the look for snipers runs in
        hooks.on(combat, "strike").add(self._strike, order=15, name="fight: more damage", kind="around")
        hooks.on(combat, "strike").add(self._dummy, order=95, name="fight: dummy", kind="around")
        hooks.on(combat, "fire").add(_quietly(self._shot), order=15, name="fight: who knows", kind="before")
        hooks.on(combat, "in_reach").add(self._reach, order=75, name="fight: walls", kind="around")
        combat.on_alarm(_quietly(self._alarm))
        if combat.bandits is not None and hasattr(combat.bandits, "_lands"):
            hooks.on(combat.bandits, "_lands", "bandits.lands").add(self._lands, order=60, name="fight: whizz", kind="around")

    def joined(self) -> None:
        self.surprised.clear(), self.noise.clear(), self.warned.clear()
        anim = getattr(self.combat, "anim", None)
        if hasattr(anim, "on_blow"):
            blows = hooks.on(anim, "on_blow")
            # 5: before the throwing (20) can end the swing. 90: behind it and the gathering (30), so only a swing that was
            # not thrown comes here, right before the blow itself. The digging (10, "after") acts when both are over.
            blows.add(_quietly(self._begins), order=5, name="fight: a swing", kind="before", replace=True)
            blows.add(_quietly(self._blow), order=90, name="fight: a blow", kind="before", replace=True)
        if self._looks is not self.world.producer:
            self._looks = self.world.producer
            self.world.at(self.world.clock + LOOK, lambda p=self._looks: self._look(p))

    # -- the swing --
    def _begins(self, how: str) -> None:
        self.swing = (self.world.clock, how, False)

    def _blow(self, how: str) -> None:
        self.swing, self.last = (self.world.clock, how, True), how
        eats = getattr(self.combat, "_meal_owner", None)
        if eats is not None and on("meals"):
            eats._attack = ("blow", False)

    def _reach(self, go, b, ahead):
        found = go(b, ahead)
        if not found or not on("walls"):
            return found
        try:
            return [number for number in found if not self._wall(number)]
        except Exception:  # noqa: BLE001 - then the blow lands as it did
            log.exception("[FIGHT] what stands in the way of a blow could not be asked")
            return found

    def _wall(self, number: int) -> bool:
        from . import cover
        c = self.combat
        if getattr(c, "_fight_cover", None) is None:
            c._fight_cover = getattr(c, "cover", None) or cover.Cover(c)
        foot, eye = self.world.things[number].place, c.eye()
        chest = (foot[0], foot[1], min(eye[2], foot[2] + 100.0))
        met = c._fight_cover.meets(eye, chest, cover.words() or frozenset(cover.WORDS))
        if met is not None:
            log.info("[FIGHT] a blow at entity %d ends at one of the %s", number, met[1])
        return met is not None

    # -- who knows of the player --
    def aware(self, number: int) -> bool | None:
        """Has it seen or heard the player within 10 s? None: this server keeps no mind for it."""
        now, thing = self.world.clock, self.world.things.get(number)
        if now - self.noise.get(number, -math.inf) <= KNOWS:
            return True
        mind = getattr(self.combat.bandits, "minds", {}).get(number) if self.combat.bandits is not None else None
        if mind is not None:
            return bool(mind.alert and now - mind.seen_at <= KNOWS)
        mind = getattr(getattr(getattr(thing, "entity", None), "animal", None), "mind", None)
        if mind is None:
            return None
        return mind.at is not None and now - mind.at <= KNOWS

    def _shot(self, key: str, *_more, **_named) -> None:
        """Before a shot leaves: who does not know of the player yet."""
        self.surprised.clear()
        if not on("unaware"):
            return
        from .combat import LONGEST_FLIGHT
        shot, now = self.combat.shot_of(key), self.world.clock
        if shot is None:
            return
        for number, thing in self.world.things.items():
            if number not in self.combat.dead and self.aware(number) is False:
                far = math.dist(self.combat.eye(), thing.place)
                self.surprised[number] = now + min(LONGEST_FLIGHT, 0.2 + 1.5 * far / shot.speed)

    def _alarm(self, kind: str, place, number) -> None:
        from .bandits import HEARS
        now = self.world.clock
        if kind == "hit":
            self.noise[number] = now
        elif kind == "shot":
            for n, thing in self.world.things.items():
                if math.dist(thing.place, place) <= HEARS:
                    self.noise[n] = now

    def more_unaware(self, shot: bool) -> float:
        """The sum of what the player has against somebody who does not know of them."""
        total, eats = 0.0, getattr(self.combat, "_meal_owner", None)
        if eats is not None and eats.meal:
            total += eats.stat(UNAWARE)
        from . import equipment
        if equipment.now() is not None:
            total += equipment.now().stat(UNAWARE)
        return total + (STRING_MORE if shot and STRING in self._mods(getattr(self.combat, "last_weapon", "")) else 0.0)

    def _mods(self, key: str) -> tuple:
        """The mods of the gun in the hand, when it is this one."""
        from . import weapon_mods
        part = weapon_mods._active
        if part is None:
            return ()
        _slot, held, entity = part.in_hand()
        return tuple(part.on.get(entity) or ()) if held == key else ()

    def _strike(self, go, number, damage, *more, **named):
        try:
            if 0 < damage < NOT_A_HIT:
                damage = damage * self._times(number)
        except Exception:  # noqa: BLE001 - the hit comes first
            log.exception("[FIGHT] what a hit does more could not be reckoned")
        return go(number, damage, *more, **named)

    def _times(self, number: int) -> float:
        from . import weapon_mods
        from .combat import QUICK_MELEE, SHOTS
        c, times, now = self.combat, 1.0, self.world.clock
        weapon, blow = getattr(c, "last_weapon", ""), c.sounds_as == ""             # combat.blow: only the quick blow sounds so
        if blow and self.last == QUICK_MELEE and on("blade"):
            times += sum(weapon_mods.mods()[m]["stats"].get(BLADE, 0.0) for m in self._mods(weapon))
        if on("unaware"):
            shot = weapon in SHOTS and not blow
            if shot:
                surprised = self.surprised.pop(number, -math.inf) >= now
            else:
                surprised = self.aware(number) is False
            bonus = self.more_unaware(shot) if surprised else 0.0
            if bonus > 0:
                log.info("[FIGHT] entity %d does not know of you: %+.0f%%", number, 100 * bonus)
                times *= 1.0 + bonus
        return times

    # -- the target dummy --
    def _dummy(self, go, number, damage, head=False, direction=(1.0, 0.0, 0.0), pellets=1, *more, **named):
        from . import people
        thing = self.world.things.get(number)
        dummy = thing is not None and on("dummy") and people.name_of(thing.key) == "target_dummy" and 0 < damage < NOT_A_HIT
        if dummy:
            full, now = self.combat.full_health(thing), self.world.clock
            if thing.health is not None and number not in self.combat.dead:
                thing.health = min(full, thing.health + MENDS * (now - self.mended.get(number, now)))
            self.mended[number] = now
        landed = go(number, damage, head, direction, pellets, *more, **named)
        if dummy and landed:
            from . import red_message
            red_message.say(f"{damage:.0f} damage" + (f" ({pellets} x {damage / pellets:.0f})" if pellets > 1 else "")
                            + (", in the head" if head else ""))
        return landed

    # -- snipers, and bullets that miss --
    def _look(self, producer) -> None:
        if producer is not self.world.producer:          # another game came in: it has a look of its own
            return
        self.world.at(self.world.clock + LOOK, lambda: self._look(producer))
        if self.combat.bandits is not None and on("sniper"):
            _quietly(self._snipers)()

    def _snipers(self) -> None:
        now, health = self.world.clock, self.world.health
        if self.world.player is None or health.current <= 0 or getattr(health, "down", False):
            return
        for number, mind in self.combat.bandits.minds.items():
            if ("sniper" not in mind.name or not mind.alert or getattr(mind, "phase", "fight") != "fight"
                    or now - mind.seen_at > 0.25 or number in self.combat.dead):
                continue
            left = mind.may_fire - now
            if 0 < left <= (AIMS_T5 if mind.name.endswith("t5") else AIMS) and self.warned.get(number) != mind.fired_at:
                self.warned[number] = mind.fired_at      # once for each shot
                from . import red_message, sound
                sound.play(self.world, WARNING)
                red_message.say("A sniper is aiming at you", 2.0)
                log.info("[FIGHT] %s (entity %d) aims, %.1f s before it may shoot", mind.name, number, left)

    def _lands(self, go, mind, start, ways):
        hits = self.combat.bandits.hits
        result = go(mind, start, ways)
        if self.combat.bandits.hits == hits and on("whizz"):
            _quietly(self._whizz)(mind, start, ways)
        return result

    def _whizz(self, mind, start, ways) -> None:
        kind = ("Sniper" if "sniper" in mind.name else "Shotgun" if "shotgun" in mind.name else "Small" if "pistol" in mind.name
                else "" if "bow" in mind.name else "Medium")
        if not kind or self.world.player is None or self.world.health.current <= 0:
            return
        from . import cover
        from .combat import GRAVITY
        eye, best = self.combat.eye(), None
        for way in ways:
            t = sum(w * (e - s) for w, e, s in zip(way, eye, start)) / mind.shot.speed
            if t <= 0:
                continue
            at = [s + w * mind.shot.speed * t for s, w in zip(start, way)]
            at[2] -= GRAVITY * t * t / 2
            far = math.dist(at, eye)
            if far <= NEAR and (best is None or far < best[0]):
                best = far, tuple(at), way, t
        if best is None or cover.stop(self.combat, start, best[2], mind.shot.speed, best[3]) is not None:
            return
        from . import sound
        sound.play(self.world, WHIZZ + kind, place=best[1])
        log.info("[FIGHT] a bullet of %s passes %.1f m from your head", mind.name, best[0] / 100)


# --- what the rest of the server calls ------------------------------------------------------------------------------------
def join(combat) -> None:
    """combat.from_env and Combat.joined, at their end."""
    if combat is None or not words():
        return
    try:
        if getattr(combat, "more", None) is None:
            combat.more = combat.world.fight_more = Fight(combat)
        combat.more.joined()
        from . import loot
        gifts = hooks.on(loot, "apply_extras")
        # 8: outside gear.py (10), which gives the gun the quality its number of slots comes from; it hears after it
        gifts.add(_quietly(random_mods), order=8, name="fight: looted mods", kind="after", replace=True)
        log.info("[FIGHT] on: %s", ", ".join(w for w in WORDS if w in words()))
    except Exception:  # noqa: BLE001 - the fight goes on as it was
        log.exception("[FIGHT] could not be hung on the fighting")


def threw(world, how: str) -> bool:
    """stations.py: the swing that is told right now was a throw, so it does not dig."""
    more = getattr(world, "fight_more", None)
    return more is not None and on("throw") and more.swing == (world.clock, how, False)


def random_mods(world, entities, key: str, extras: dict) -> None:
    """After loot.apply_extras: a gun that comes with mods gets them."""
    from . import weapon_mods, weapons
    part, curve = weapon_mods._active, (extras or {}).get("mods")
    gun = weapons.weapon_of(key)
    if not curve or part is None or gun not in weapon_mods.FITS or not on("looted") or part.world is not world:
        return
    rng = random
    how_many = MODS_BY.get(curve, MODS_BY["default"])
    if how_many is MODS_BY["default"] and game_numbers.on("found_mods"):
        how_many = FOUND_MODS
    for entity in entities:
        if part.on.get(entity):
            continue
        own = weapon_mods._own(entity)                   # ALTA_ITEM_QUALITY: a Rare gun has more slots; None without it
        many = min(how_many(rng.random()), weapon_mods.slots_of(gun, own))
        have: list = []
        for _ in range(many):
            fits = sorted(m for m in weapon_mods.mods() if not weapon_mods.why_not(gun, have, m, own))
            if not fits:
                break
            have.append(rng.choice(fits))
        if have:
            part.on[entity] = have
            part._cache.clear()
            log.info("[FIGHT] %s (entity %d) comes with %s", key, entity, ", ".join(have))
            say_mods(gun, have)


def say_mods(gun: str, have) -> None:
    from . import red_message
    from .trade import name_of
    red_message.say(f"{name_of(gun)} with {', '.join(name_of(m) for m in have)}")


def honoured() -> frozenset:
    """weapon_mods.effect_text: the names of its NOT_COUNTED tables that do count now."""
    from . import floored                                # ALTA_FLOORED=limbs
    said = words()
    from . import aim_zoom, recoil                       # ALTA_AIM_ZOOM: zoom, aiming time, walking while aiming; ALTA_RECOIL
    return frozenset(floored.honoured() + aim_zoom.felt() + recoil.felt() + (("recurve_bow_stealth_string",) if "unaware" in said else ())
                     + ((BLADE, "repeater_carbine_bayonet") if "blade" in said else ()))


def mod_went_in(mod: str, lost) -> None:
    """weapon_mods.WeaponMods.add: what of it this server cannot give is said on the screen, not only in the chat."""
    if lost and on("mods"):
        from . import red_message, weapon_mods
        red_message.say(f"{weapon_mods._name(mod).capitalize()}: {' and '.join(lost)} cannot be felt on this server", 5.0)


def keep_hands(bag, anim, hands) -> bool:
    """weapons.equipper, which says what the hands hold. True: it was told to the list that stands there already, and what
    others (paper_doll.py, weapon_mods.py) put around it stays. READ in fishing.py: it calls equipper a second time in a join."""
    if not on("hands"):
        return False
    kept = getattr(bag, "_hands_list", None)
    if kept is not None and kept[0] is anim:
        kept[1].base = hands
        return True
    row = hooks.Hooks("bag.in_hands", hands)
    bag._hands_list, bag.in_hands = (anim, row), row
    return True


def draw_seconds(anim, before: float) -> float:
    """bow.py: how long the arms draw. READ: DR_PlayerWeapon_Firearm's ChargeDuration, the pull's own time."""
    held = getattr(anim, "held", None)
    return held.charge if held is not None and held.charge and getattr(anim, "pulls", False) and on("pull") else before


def too_early() -> None:
    """weapons._attack: a click before the bow is drawn far enough."""
    if on("pull"):
        from . import red_message
        red_message.say("Draw the bow further")
