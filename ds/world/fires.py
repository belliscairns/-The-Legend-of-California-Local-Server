"""Fires and lamps that burn: light, flame, sound, warmth, and F that puts a lamp out (swarm 13, worker 13, 25 December 2026).

Three switches, all off by default. Off: no byte and no rule changes (tests/test_fires.py). Words with commas, "1" = all.
  ALTA_FIRES=lamp,sit     RULES ONLY, no new form.
      lamp  F at a lamp, lantern or candle that was put up puts it out, F again lights it. Kept with the world, by its place
      sit   sitting (the emote Sit Down, ALTA_EMOTES) by a burning fire stores Cozy Fire: it goes on after one walks away
  ALTA_FIRE_LIGHT=light,flame,candle     NEW FORMS, never sent: try them in a hidden run, one word at a time
      light   campfires, camp fires and lamps light up what is around them (scripts 132 and 113)
      flame   a lasting flame on campfires (script 2530 [5], effect NS_Fire_Torch, which was SEEN in the hand)
      candle  the small flame on candles (the same, effect NS_Candle)
  ALTA_PLACED_SOUNDS=fire,lamp   NEW FORM, never sent: they crackle and hum (script 132 [14])
The warmth of a CAMP's fire place is scenery_life.py's (ALTA_SCENERY_LIFE=1), which nobody called before: this module does.

READ (emulator_out/swarm4/game-side/reader/out):
- DR_Campfire.txt (1190): light while it stands and has fuel: Intensity 20000 x (cooking 1, smouldering 0.5), radius 1000,
  MaxDrawDistance 10000, fade 8000, source radius 6 x scale, 2000 K, at (0, 0, 25). Sounds AAE_Obj_Fire_Burning_Lp and
  AAE_Obj_Fire_Smolder_Lp. Cozy Fire within 400. Sitting stores time: 61 s at first, then 10 s for each second, 1200 at most;
  being hurt ends the sitting; it runs down after leaving.
- all_DCR.txt, DCR_Item_Lantern and 15 other lamps: LightSources [0] outside: Intensity 125, radius 1250, exponent 8, 4500 K,
  source radius 32; [1] in a mine: 150, 4000 K, source radius 100. DCR_Item_Candle: 100, radius 1200, 4500 K; in a mine 3500 K.
  PlayerCanToggle: a lamp BURNS until somebody puts it out. SoundLoopWhileUntoggled Play_Amb_Emitter_Lantern_Idle_Lp.
- DR_Component_LightSource.txt: 132 [1] bit 3, [3] bit 4, [4] bit 5 makes part 113, whose bit 1 = "has socket and parent"; off: a
  point light at the thing itself. [10] bit 8 and not bit 9: the sound [14].
- DR_OutroVFX.txt: [1] bit 1, [2] a Wait, [3] bit 3 off -> [5] the effect stays while the wait lasts. The bit of a Wait is 1 when
  it is OVER (MEASURED for script 45, see hud_status.py), so bit 2 stays off here.
OURS: the light is a thing of its own beside the fire, not a part of it: the fire's own form (script 36) was SEEN and stays.
The heights of flames and lamps above their thing; the nearest MOST at a time; the light does not flicker (its light function
was never sent). NOT BUILT: the campfire's own script 1190 with NS_Campfire_Cooking; the Miner's Hat (its script was never
recorded, its socket has no number and this server has no cave).
Numbers: entities 13300 to 13311; announced 23800, 23801."""
from __future__ import annotations

import logging
import math

from . import still_piece
from .. import switches

log = logging.getLogger("ds.fires")

NUMBERS = range(13300, 13312)
MOST, SEEN, GONE = len(NUMBERS), 6000.0, 7000.0          # OURS: how many burn at once, how near they come, how far they go
LOOK = 0.5                                               # OURS: seconds between two looks
FIRST, GROWS, FULL, NEAR = 61.0, 10.0, 1200.0, 400.0     # READ: the time that sitting stores
CAMPFIRE, CAMP_FIRE_MESH = "campfire", 2817              # part of the key; the fire place of a bandits' camp
FIRE_AT, FLAME_AT, LAMP_AT, WICK_AT = 25.0, 12.0, 30.0, 18.0      # READ, OURS, OURS, OURS: above the thing
LIGHT, LIGHT_PART, EFFECT = 132, 113, 2530
LIGHT_ON, SOUND_ON = 1 << 0 | 1 << 3 | 1 << 4 | 1 << 5, 1 << 0 | 1 << 8
FLAME_ON = 1 << 0 | 1 << 1
FLAMES = {"fire": "/Game/Alta/VFX/Particles/Fire/NS_Fire_Torch", "candle": "/Game/Alta/VFX/Particles/Fire/NS_Candle"}
SOUNDS = {"fire": (23800, "/Game/Alta/Audio/Object/Fire/AAE_Obj_Fire_Burning_Lp"),
          "smoulder": (23801, "/Game/Alta/Audio/Object/Fire/AAE_Obj_Fire_Smolder_Lp"),
          "lamp": (None, "/Game/Alta/WwiseAudio/Events/Default_Work_Unit/Ambience/Emitter/Misc/Play_Amb_Emitter_Lantern_Idle_Lp")}
SIT = "SitDown"                                          # emotes.py's key
RULES, LOOKS, LOOPS = ("lamp", "sit"), ("light", "flame", "candle"), ("fire", "lamp")


def _words(name: str, known: tuple) -> frozenset:
    said = switches.text(name).strip().lower()
    if switches.is_on(said):
        return frozenset(known)
    return frozenset(w.strip() for w in said.split(",")) & frozenset(known)


def rules() -> frozenset:
    return _words("ALTA_FIRES", RULES)


def looks() -> frozenset:
    return _words("ALTA_FIRE_LIGHT", LOOKS)


def loops() -> frozenset:
    return _words("ALTA_PLACED_SOUNDS", LOOPS)


def lamp_keys() -> frozenset:
    from . import building
    return frozenset(building.data().get("lights") or ()) | {"candle", "item_lantern", "furniture_light_base"}


# --- what is sent -------------------------------------------------------------------------------------------------------
def light(kind: str, scale: float = 1.0, in_mine: bool = False):
    """The record of one light, with the members of the torch's and the lantern's, which were SEEN (torch_more.py)."""
    from . import torch as T, torch_more as M
    from .animals import Vector
    from .inventory import Optional_, StructOf
    from .party_frame import Color
    if kind == "fire":
        values = {M.PLACE: Vector((0.0, 0.0, FIRE_AT)), M.INTENSITY: 20000.0 * scale, M.RADIUS: 1000.0, M.DRAW: 10000.0,
                  M.FADE: 8000.0, M.SOURCE: 6.0 * scale, M.TEMPERATURE: 2000.0}
    else:
        candle = kind == "candle"
        values = {M.PLACE: Vector((0.0, 0.0, WICK_AT + 4.0 if candle else LAMP_AT)), M.RADIUS: 1200.0 if candle else 1250.0,
                  M.INTENSITY: 100.0 if candle else 150.0 if in_mine else 125.0, M.DRAW: 5000.0,
                  M.FADE: 4600.0 if candle else 4700.0, M.SOURCE: 1.0 if candle else 100.0 if in_mine else 32.0,
                  M.TEMPERATURE: (3500.0 if candle else 4000.0) if in_mine else 4500.0, M.EXPONENT: Optional_(8.0)}
    return StructOf(*T.LIGHT_SOURCE, {**values, M.COLOUR: Color(255, 255, 255)})


def scripts(kind: str, scale: float, in_mine: bool, shows: frozenset, sounds: frozenset) -> list:
    """The scripts of the thing beside a fire ("fire"), a lamp ("lamp") or a candle ("candle"). [] = there is nothing to show."""
    from . import weapons
    from .inventory import AssetRef
    root, more = still_piece.quiet_root(), []
    flame = "flame" if kind == "fire" else "candle" if kind == "candle" else None
    number = weapons.asset_number(FLAMES[kind]) if flame in shows else None
    if number is not None:
        root = (1, EFFECT, dict(root[2], branch_value=FLAME_ON, var_values={4: AssetRef(number)}))
    bits, values = 0, {}
    if "light" in shows:
        bits |= LIGHT_ON
        more.append((3, LIGHT_PART, dict(still_piece.shape(LIGHT_PART, 2, 1), parent=2, branch_value=1,
                                         var_values={0: light(kind, scale, in_mine)})))
    if ("fire" if kind == "fire" else "lamp") in sounds:
        own, path = SOUNDS["lamp" if kind != "fire" else "fire" if scale >= 1.0 else "smoulder"]
        if own is None:                                  # it has a number of the game's own
            loop = weapons.asset_number(path)
        else:
            loop = still_piece.announce(own, path)
        if loop is not None:
            bits, values = bits | SOUND_ON, {2: AssetRef(loop)}
    if bits:
        more.insert(0, (2, LIGHT, dict(still_piece.shape(LIGHT, 19, 4), branch_value=bits, var_values=values)))
    return [root, *more] if more or number is not None else []


# --- one join -------------------------------------------------------------------------------------------------------------
class Fires:
    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self.trade = getattr(server, "trade", None)
        self.placing = getattr(self.trade, "placing", None)
        self.rules, self.shows, self.sounds, self.lamps = rules(), looks(), loops(), lamp_keys()
        self.pieces = still_piece.Pieces(self.world, NUMBERS)
        self.said: dict = {}                             # what stands -> what was said of it: (kind, scale, in a mine)
        self.out: set = set()                            # lamps that somebody put out: key@x,y
        self.stored, self.until, self.sits = 0.0, None, False      # Cozy Fire: stored seconds; the clock at which it is over
        self.health, self.last, self.warned = None, self.world.clock, set()
        from . import scenery_life
        self.life = scenery_life.from_env(lambda: getattr(self.world.player, "position", None))

    def here(self) -> bool:
        return _now is self and self.pieces.here()

    # -- lamps --
    def spot(self, number: int) -> str:
        x, y = self.world.things[number].place[:2]
        return f"{self.placing.up[number]}@{round(x)},{round(y)}"

    def is_lamp(self, number) -> bool:
        key = getattr(self.placing, "up", {}).get(number)
        return key in self.lamps and number in self.world.things

    def toggles(self, number) -> bool:
        """F is free there: a bench with a lamp on it keeps its own use, and its lamp burns."""
        return "lamp" in self.rules and self.is_lamp(number) and not self.placing.row(self.placing.up[number]).get("station")

    def toggle(self, number: int) -> str:
        spot = self.spot(number)
        self.out ^= {spot}
        text = "The lamp is out." if spot in self.out else "The lamp is lit."
        from . import red_message
        red_message.say(text)
        self.show()
        return text

    def dump_out(self) -> list:
        return sorted(self.out)

    def load_out(self, saved) -> None:
        if not isinstance(saved, list):
            raise ValueError("no lamps")
        self.out = {str(s) for s in saved}

    # -- what burns --
    def camp_fires(self) -> list:
        """The fire places of the bandits' camps that stand now (encounters.py keeps the numbers of their scenery)."""
        camps = (getattr(m, "camp", None) for m in getattr(getattr(self.world, "life", None), "managers", None) or ())
        camp = next((c for c in camps if getattr(c, "scenery", None)), None)
        return [n for n in getattr(camp, "scenery", None) or () if n in self.world.things and mesh_of(self.world.things[n]) == CAMP_FIRE_MESH]

    def burning(self) -> dict:
        """{number: (kind, how strong, in a mine)} of everything that burns now."""
        from . import mine, stations as fuel
        stations = getattr(self.trade, "stations", None) if fuel.wanted() else None
        up, out, inside = getattr(self.placing, "up", None) or {}, {}, getattr(mine.of(self.trade), "inside", None) if self.trade is not None else None
        for number, thing in self.world.things.items():
            key = up.get(number) or (stations.key_of(number) if stations is not None else None) or thing.key
            if CAMPFIRE in key:
                if stations is not None and not stations.speed(number):
                    continue
                fire = stations.fire(number) if stations is not None else None
                out[number] = ("fire", 1.0 if fire is None or fire.busy(self.world.clock) else 0.5, False)
            elif number in up and key in self.lamps and self.spot(number) not in self.out:
                out[number] = ("candle" if "candle" in key else "lamp", 1.0,
                               bool(callable(inside) and inside(*thing.place[:2])))
        out.update((n, ("fire", 1.0, False)) for n in self.camp_fires())
        return out

    def show(self) -> None:
        if not self.shows and not self.sounds:
            return
        me, things, burn = self.world.player.position, self.world.things, self.burning()
        far = {n: math.dist(things[n].place, me) for n in burn}
        near = [n for n in sorted(burn, key=far.get) if far[n] <= (GONE if n in self.said else SEEN)][:MOST]
        for number in [n for n, said in self.said.items() if n not in near or burn[n] != said[0] or things[n].place != said[1]]:
            self.pieces.take(number)
            del self.said[number]
        for number in near:
            if number in self.said:
                continue
            parts = scripts(*burn[number], self.shows, self.sounds)
            if not parts:
                self.said[number] = burn[number], things[number].place
                continue
            x, y, z = things[number].place
            kind = burn[number][0]
            if any(p[1] == EFFECT and p[2]["branch_value"] for p in parts):          # the flame has no offset of its own
                lift = FLAME_AT if kind == "fire" else WICK_AT
            else:
                lift = 0.0
            if not self.pieces.put(number, parts, (x, y, z + lift)):
                break                                    # no number or no room: at the next look
            self.said[number] = burn[number], things[number].place
        for scale, (own, path) in ((1.0, SOUNDS["fire"]), (0.5, SOUNDS["smoulder"])):
            if "fire" in self.sounds and not any(said[0][:2] == ("fire", scale) for said in self.said.values()):
                still_piece.forget(own, path)

    # -- warmth --
    def by_fire(self) -> bool:
        from . import buffs
        return bool((buffs._now is not None and buffs._now.by_fire()) or (self.life is not None and self.life.near()))

    def warm(self, dt: float) -> None:
        """READ DR_Campfire: sitting stores the time that Cozy Fire goes on for after one has left."""
        from . import buffs, emotes
        clock, near, player = self.world.clock, self.by_fire(), emotes._live()
        health = getattr(getattr(self.server, "health", None), "current", None)
        hurt = None not in (health, self.health) and health < self.health - 1e-6
        self.health = health
        sits = near and player is not None and player.playing == SIT
        if sits and (hurt or (health is not None and health <= 0)):
            player.stop("hurt")
            sits = False
        if near and self.until is not None:              # back at a fire: what is left is kept, not used up
            self.stored, self.until = max(0.0, self.until - clock), None
            buffs.take("fire")
            if self.life is not None:
                self.life.warm = False                   # it gives its own again at its next look
        if sits:
            if not self.sits:
                from . import red_message
                red_message.say("You rest by the fire. Its warmth stays with you.")
            self.stored = min(FULL, max(FIRST, self.stored + GROWS * dt))
        self.sits = sits
        if not near and self.stored > 0:
            if buffs.give("fire", self.stored):
                self.until = clock + self.stored
            self.stored = 0.0
        if self.until is not None and self.until <= clock:
            self.until = None

    def dump_warm(self) -> float:
        return round(self.stored if self.until is None else max(0.0, self.until - self.world.clock), 1)

    def load_warm(self, saved) -> None:
        self.stored = min(FULL, max(0.0, float(saved)))

    # -- the time --
    def step(self, dt: float) -> None:
        if self.life is not None:
            self.life.fires = {n: [self.world.things[n].place[:2]] for n in self.camp_fires()}
            camps = getattr(getattr(getattr(self.server, "combat", None), "bandits", None), "camp_life", None)
            for camp, at in getattr(camps, "fires", {}).items():       # bandit_camps.py's own fires
                self.life.fires["camp", id(camp)] = [tuple(at[:2])]
            self.life.step(dt)
        if "sit" in self.rules:
            self.warm(dt)
        self.show()

    def look(self) -> None:
        if not self.here():
            return
        clock = self.world.clock
        try:
            self.step(max(0.0, clock - self.last))
        except Exception as ex:  # noqa: BLE001 - said once: the player comes first
            if str(ex) not in self.warned:
                self.warned.add(str(ex))
                log.warning("[FIRE] a look failed: %s: %s", type(ex).__name__, ex)
        self.last = clock
        self.world.at(clock + LOOK, self.look)


def mesh_of(thing) -> int | None:
    """The mesh number that a placed thing shows (script 36), or None."""
    from .loot import PLACED_MESH, PLACEABLE
    for inst in getattr(thing.entity, "ds_instances", None) or ():
        if isinstance(inst, dict) and inst.get("script") == PLACEABLE:
            params = (inst["state"].get("var_values") or {}).get(PLACED_MESH)
            return getattr(getattr(params, "values", {}).get(0), "netid", None)
    return None


_now: Fires | None = None


def _hook(placing) -> None:
    """F at a lamp, once for each `placing` (a kept world has the same one at every join)."""
    if placing is None or getattr(placing, "_fires_hooked", False):
        return
    placing._fires_hooked, use, greeting, take = True, placing.use, placing.greeting, placing.take

    def lamp_use(number: int) -> str:
        return _now.toggle(number) if _now is not None and _now.toggles(number) else use(number)

    def lamp_greeting(number: int) -> str:
        if _now is None or not _now.toggles(number):
            return greeting(number)
        return greeting(number) + (", F lights it" if _now.spot(number) in _now.out else ", F puts it out")

    def lamp_take(number: int) -> str:
        spot = _now.spot(number) if _now is not None and _now.is_lamp(number) else None
        said = take(number)                              # raises Refused: then nothing changed
        if spot is not None:
            _now.out.discard(spot)                       # the next one put up there burns
        return said
    placing.use, placing.greeting, placing.take = lamp_use, lamp_greeting, lamp_take


def joined(server) -> Fires | None:
    """HOOK ds/server.py _join_windows, by name, after "buffs", "emotes" and "mine"."""
    global _now
    _now = None
    from . import progress_save, scenery_life
    if not (rules() or looks() or loops() or scenery_life.wanted()):
        return None
    me = _now = Fires(server)
    from . import sitting
    if sitting.enabled():                                # ALTA_SIT banks the same Cozy Fire, by its own key: it counts once
        me.rules = frozenset(me.rules) - {"sit"}
    if "lamp" in me.rules:
        _hook(me.placing)
        progress_save.keep(progress_save.world_register(server), "lamps_out", me.dump_out, me.load_out)
    if "sit" in me.rules:
        progress_save.keep(progress_save.character_register(server), "fire_warmth", me.dump_warm, me.load_warm)
    me.world.at(me.world.clock + LOOK, me.look)
    log.info("[FIRE] on: rules %s, looks %s, sounds %s", sorted(me.rules), sorted(me.shows), sorted(me.sounds))
    return me
