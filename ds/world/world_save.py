"""Everything saves: the parts that had no place in the saved game are registered here (world start split, step 5,
23 December 2026). ds/server.py calls the four functions at their moments of a join. Without a saved game (no ALTA_SAVE,
so no persistence.Keeper on the server) none of them does anything, and no byte to the game depends on any of them.

Two registers lie in the one file of the saved game (progress_save.py):

  the WORLD's      "world.parts"         what stands, burns, lies or was sold in the world, whoever plays in it
      time             persistence.py    the world's age
      daytime          daynight.py       the time of day and the moon (ALTA_DAYNIGHT)
      weather          weather.py        what each region has and how long still (ALTA_WEATHER)
      gathering_sites  progression.py    used-up trees and rocks, seconds left
      storage          storage.py        what the boxes hold, by "key@x,y"
      stations         stations.py       fuel and fires by "key@x,y"; what was dug
      harvest          gameplay.py       carcasses, seconds left
      placed           HERE              health and death of what ALTA_SPAWNS placed, by the item's own text (sim.py)
      shops            HERE              the shelves by shopkeeper "key@x,y", days ago (shops.py)
  the CHARACTER's  "progression.parts"   what the player has, knows and has chosen
      buyback          HERE              what was sold and can be bought back (shops.py)
      fishing          HERE              the bait, the catch, the length of each fish by backpack slot (fishing.py)
      healing          HERE              the wait after a salve, seconds left (healing.py)
      throwing         HERE              what is in the auxiliary slot (throwing.py)
      quick_slots      HERE              what is in the slots Q, E and T, with the light's wear (quick_slots.py)
      pins             HERE              the challenges pinned to the HUD (hud_track.py)
      challenge_tab    HERE              the group the challenge window showed last (challenge_list.py)
      and those that register themselves: tiers, mail, rewards, learning, challenges, jobs, gathering, outposts,
      tutorial (progression.py), survival, durability, equipment, horses, mounts (gameplay.py), weapon_mods,
      collectibles (storage.py)

The camp and the chests are in "local_world" (local_world.py), the backpack, the weapons with the kind of their rounds, the
health, the money and the place in "players" (persistence.py).

A dump never holds a thing's number or a time of the world's clock: names, places, slots, seconds left, days ago. One
part that fails is logged and never stops another one, the join or the player's own save."""
from __future__ import annotations

import logging

from . import progress_save

log = logging.getLogger("ds.save")


def _try(what: str, do) -> None:
    try:
        do()
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[SAVE] %s is not saved in this join: %s: %s", what, type(ex).__name__, ex)


def before_spawns(server) -> None:
    """In _join_world, before the items of ALTA_SPAWNS are planned: which of them died or were hurt."""
    world_parts = progress_save.world_register(server)
    if world_parts is None:
        return

    def placed() -> None:
        world = server.world
        world.placed_on = True
        progress_save.keep(world_parts, "placed", world.placed_state, world.placed_back)
    _try("what was placed", placed)
    from . import daynight
    if daynight.enabled():
        _try("the time of day", lambda: progress_save.keep(world_parts, "daytime", lambda: daynight.dump(server.world),
                                                           lambda saved: daynight.load(server.world, saved)))
    from . import weather
    if weather.enabled():                                # after the time of day: a new part of the day changes the weather
        _try("the weather", lambda: weather.before_spawns(server, world_parts))


def world_made(server) -> None:
    """At the end of _join_world: the shops of this join take their shelves."""
    world_parts = progress_save.world_register(server)
    if world_parts is None:
        return
    shops = getattr(getattr(server, "trade", None), "shops", None)
    if shops is not None:
        _try("the shops", lambda: progress_save.keep(world_parts, "shops", shops.dump, shops.load))


def player_made(server) -> None:
    """At the end of _join_progress (after gameplay.from_env, which may make the character's register)."""
    if getattr(server, "keeper", None) is None:
        return
    mine = progress_save.character_register(server)
    if mine is None:
        return
    world = server.world
    shops = getattr(getattr(server, "trade", None), "shops", None)
    if shops is not None:
        _try("what was sold", lambda: progress_save.keep(mine, "buyback", shops.dump_sold, shops.load_sold))
    fishing = getattr(server, "fishing", None)
    if fishing is not None:
        _try("the fishing", lambda: progress_save.keep(mine, "fishing", lambda: fishing.dump(world.bag),
                                                       lambda saved: fishing.load(saved, world.bag)))
    throwing = getattr(server, "throwing", None)
    if throwing is not None:
        _try("the auxiliary slot", lambda: progress_save.keep(mine, "throwing", throwing.dump, throwing.load))
    quick = getattr(server, "quick_slots", None)
    if quick is not None:                                # ALTA_QUICK_SLOTS; after the auxiliary slot, whose choice it takes over once
        def slots_back() -> None:
            quick.saved = progress_save.keep(mine, "quick_slots", quick.dump, quick.load)
            quick.take_over(throwing, mine)
        _try("the slots Q, E and T", slots_back)
        game = getattr(server, "gameplay", None)
        if game is not None:                             # the wear came back before (gameplay.from_env), the knife in its place only now
            _try("the skinning knife's wear", game.knives_back)
    moves = getattr(server, "item_moves", None)
    if moves is not None and hasattr(moves, "healer"):
        def salve_left() -> dict:
            healer = moves.healing                       # made at the first use: none yet, no wait
            return {"salve_left": round(max(0.0, healer.salve_ready - world.clock), 1) if healer is not None else 0.0}

        def salve_back(saved) -> None:
            left = float(saved.get("salve_left") or 0.0) if isinstance(saved, dict) else 0.0
            if left > 0:
                moves.healer().salve_ready = world.clock + left
        _try("the wait after a salve", lambda: progress_save.keep(mine, "healing", salve_left, salve_back))


def windows_made(server) -> None:
    """At the end of _join_windows (after hud_track.joined and the challenge window's own join)."""
    if getattr(server, "keeper", None) is None:
        return
    mine = progress_save.character_register(server)
    if mine is None:
        return
    from . import challenge_list, hud_track

    def pins_back(saved) -> None:
        for key in saved if isinstance(saved, list) else ():
            if isinstance(key, str) and key not in hud_track.pinned():
                why = hud_track.pin(key)
                if why:
                    log.info("[SAVE] the pinned challenge %s is not pinned again: %s", key, why)
    _try("the pinned challenges", lambda: progress_save.keep(mine, "pins", hud_track.pinned, pins_back))
    _try("the challenge window's group", lambda: progress_save.keep(mine, "challenge_tab", challenge_list.state,
                                                                    challenge_list.restore))
