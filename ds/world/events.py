"""What happened in the world, told to whoever wants to count it: challenges, jobs, the tutorial.

One small list, so that combat, crafting, placing and the rest do not have to know who listens.

    from . import events
    events.tell("kill", who="bandit_bow", kind="person", weapon="spear", head=False, place=(x, y, z))
    events.listen(lambda what, facts: ...)          # every event
    events.listen(counter, "kill", "craft")         # only these

Kinds that are told today (23 December 2026): none yet. The names agreed for the progression work:
    kill      who (recipe key), kind ("person" or "animal"), weapon (key or "" for bare hands), head (bool), tier (int), faction, place
    craft     item (key), count
    gather    item (key), count, tool (key), source ("tree", "rock", "bush", "body" ...)
    place     item (key)                          a campfire, a workbench, a crate put up
    discover  what ("outpost", "area", "poi"), name
    buy       item (key), count, price            and "sell"
    loot      item (key), count, source ("sack", "chest", "body")
    equip     item (key), slot
    job       name, state ("taken", "done", "abandoned"), reward (company and personal pay added up, a plain dict), party,
              personal, tier, kind, id, target, count, done, place, giver, mail      pay ONLY on state "done"
    eat       item (key), count
    open      thing (the box's recipe path), id, tier, place   a chest or crate opened for the first time
    fell      what ("tree", "rock"), tool, id     a tree brought down, a rock broken (gathering.py); an ancient tree also
              carries object_type ["Tree_Special", "Tree_Oak"] (its kind); challenges.py counts no rock as a tree
    harvest   what (the plant's recipe), id, place                                    a plant picked (gathering.py)
    consume   item (key), count                   a horse was fed (horses.py); what the player eats is "eat"
    mount_level  type ("horse", "mule"), level    the bond reached a new level (horses.py), once, never on a load
    upgrade   item (the station), level, place    a station was upgraded (upgrades.py, ALTA_UPGRADES)
    build     item, type ("House", "Mine" ...)    a building stands (building.py)
    fish      item, count, tool, bait, spot (in a school), size, rarity, place, zone, night      (fishing.py), and
    cast      tool, bait, spot, distance (units), place
    learn     item, recipe, quality, source       (learning.py, ALTA_LEARN)
    mine_level  level, mine ("Ranch")             a level of the ranch's mine is open, once for each (mine.py, ALTA_MINE); with that
              switch "gather" and "place" also say mine ("Ranch", "Enemy") when it was in or at one, "gather" there also poi_type
    mission   name, state ("intel", "begun", "found", "charge", "held", "lost charge", "done", "failed", "reset"), stage    (bunker.py)
Not told, for the server has no such thing: the fact "pvp" of a place.
    tutorial  name (tip key), state ("done"), left, skipped                           told by tutorial.py
More facts that are told: kill also number (the entity) and no tier (the listener reads it from the recipe); discover also
kind, tier (the server's own area tier, zones.py, not the game's), place, area; gather's source may be "ground" or "debris"
(one event with item "" and count 0 per beach debris pile); loot's source is "chest" (a box with a table) or "body".
    challenge name, set ("company" or "personal"), tier (1..4), state ("done")      told once by challenges.py
Told by the other team's modules (rewards.py, tiers.py, mail.py), for whoever wants to listen:
    tier      tier                                the player reached this tier
    reward    source, what                        something was handed out
    mail      state
A listener must never raise: tell() catches and logs it, because a counting fault must not stop a shot or a craft.
Nothing here is sent to the game."""
from __future__ import annotations

import logging

log = logging.getLogger("ds.events")

_listeners: list = []                    # (function, kinds or None)
_before: list | None = None              # its rows when the newest game connected (join_begins); None: nobody said so.
#                                          One player's, like the list itself (second_player.py SEAT_STATE).


def listen(function, *kinds: str) -> None:
    """`function(what, facts)` is called for each event, or only for the kinds named."""
    _listeners.append((function, frozenset(kinds) or None))


def forget(function=None) -> None:
    """Takes one listener out, or all of them (a new server, a test)."""
    _listeners[:] = [] if function is None else [row for row in _listeners if row[0] != function]     # the rows stay themselves


def join_begins() -> None:
    """A game connects (ds/server.py new_connection). Who listens from here on belongs to the join that is coming, also
    when it listens before progression.py clears the join before: forget_join_before() leaves it in."""
    global _before
    _before = list(_listeners)


def forget_join_before() -> None:
    """For progression.from_env: takes out everybody who listened already when this join began, so that nothing of the
    join before counts a second time, and nobody else. Until 24 December 2026 it was forget(): that took out the parts of
    THIS join too that listen before the progression is made (challenge_list.py put itself in again for that reason).
    When nobody said that a join began since the last call (a test that calls from_env by itself) it is forget(), as before."""
    global _before
    old, _before = _before, None
    _listeners[:] = [] if old is None else [row for row in _listeners if not any(row is one for one in old)]


def tell(what: str, /, **facts) -> None:
    for function, kinds in list(_listeners):
        if kinds is None or what in kinds:
            try:
                function(what, facts)
            except Exception:  # noqa: BLE001 - see the module's text
                log.exception("[EVENT] a listener failed on %s", what)
