"""The recipe you follow, with its materials, on the HUD (25 December 2026). NEVER SEEN in a game.

  ALTA_TRACK_RECIPE=hud    TRY ALONE, 1st: script 1405 (the HUD's tracking list) on the body with nothing in it. SEEN without a fault (run
                           093131, ALTA_JOB_WINDOW=hud)
  ALTA_TRACK_RECIPE=1      2nd: and the body's crafting script names the recipe you follow and your favourites
  ALTA_TRACK_RECIPE=bit    3rd, only if 1 shows nothing: and bit 40 of that script ("only when predicted")
Off without it: every byte is as before. It needs ALTA_TRADE=1 and the crafting window. You follow a recipe with the button of its row in that
window, or with /recipes track axe (/recipes track off, /recipes track). One at a time; it is saved with the character.

THE GAME (READ, reader/out). DR_Component_CharacterCrafter (1218, on the body) keeps TrackedRecipe (member 12) and FavoriteRecipes (member 4), saved.
  DR_HUD_TrackingList (1405) has a client-only part that asks for ICharacterCrafter.TrackedRecipe and draws the rest by itself: the title,
  a tile for each material with what you carry and what it takes. When all is there it leaves to the server, which says "ready to craft".
  The row's two buttons leave DR_Component_CraftingManager by its part 8: exit 0 the favourite, exit 1 the recipe to follow, with the record
  PopulateCraftingListRow_RequestTrackOrFavorite {Player, Recipe}. The same recipe again takes it off.
MEASURED (data/script_state.json): 1218 as Simulated has 16 members, 55 bits; member 12 is an asset, member 4 a list of assets, the kinds that
  279 has for its windows (SEEN). A recipe's number is its own in the game's dictionary (trade.json "id").
INFERRED: that state [9] of 1218, "simulation only", hands the variable out in our game; if not, nothing is drawn and nothing breaks.
OURS: the words "You have everything for: Axe" as a line under the compass, once each time it becomes true."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.track_recipe")

SWITCH, LEVELS = "ALTA_TRACK_RECIPE", ("hud", "all", "bit")
HUD, TRACKER, CRAFTER, MEMBERS = 279, 1405, 1218, 16
TRACKER_SHAPE = (2, 7)
FAVORITES, TRACKED, PREDICTED_BIT = 4, 12, 1 << 40
EXITS = {("DR_Component_CraftingManager", 8, 0): "favorite", ("DR_Component_CraftingManager", 8, 1): "track"}
REQUEST = "PopulateCraftingListRow_RequestTrackOrFavorite"
KEPT, LOOK = "tracked_recipe", 1.0

_now: "Tracking | None" = None


def level() -> str:
    text = switches.text(SWITCH).strip().lower()
    return "all" if text in ("1", "on", "yes", "true") else text if text in LEVELS else ""


def fits() -> str:
    from .hud_status import _kind, _shape
    tracker, crafter, hud = _shape(TRACKER), _shape(CRAFTER), _shape(HUD)
    if not tracker or not crafter or not hud:
        return "a layout is not recorded (data/script_state.json)"
    if (tracker.get("var_members"), tracker.get("branch_bits")) != TRACKER_SHAPE:
        return f"script {TRACKER} has another layout"
    if (crafter.get("var_members"), crafter.get("branch_bits")) != (MEMBERS, 55) or _kind(crafter, TRACKED) != (8, "14d394fa0") \
            or _kind(crafter, FAVORITES) != _kind(hud, 3):
        return f"script {CRAFTER} has another layout"
    return ""


def _dictionary_id(recipe: str) -> int | None:
    """The recipe's number, when it really is that recipe's file in the game's dictionary."""
    from . import crafting, sim
    from .hud_status import _shape
    _shape(HUD)                                          # loads the dictionary
    number = (crafting.recipes().get(recipe) or {}).get("id")
    return number if isinstance(number, int) and 0 < number < len(sim.ADIC_RECORDS) and isinstance(sim.ADIC_RECORDS[number], int) else None


class Tracking:
    """One for each join."""

    def __init__(self, server) -> None:
        self.server, self.world, self.level = server, server.world, level()
        self._game = getattr(self.world, "things", None)
        self.recipe: str | None = None
        self.favorites: list[str] = []
        self._ready: bool | None = None                  # everything was there at the last look
        self._next = 0.0

    def here(self) -> bool:
        return _now is self and getattr(self.world, "things", None) is self._game

    # -- kept with the character --
    def dump(self) -> dict:
        return {"recipe": self.recipe, "favorites": list(self.favorites)}

    def load(self, saved) -> None:
        if not isinstance(saved, dict):
            return
        one, more = saved.get("recipe"), saved.get("favorites")
        self.recipe = one if isinstance(one, str) and _dictionary_id(one) else None
        self.favorites = [k for k in dict.fromkeys(more if isinstance(more, list) else ()) if isinstance(k, str) and _dictionary_id(k)]

    # -- what the player asks for --
    def toggle(self, recipe: str) -> bool:
        """-> it is followed now."""
        self.recipe, self._ready = None if recipe == self.recipe else recipe, None
        log.info("[TRACK] the recipe on the HUD: %s", self.recipe or "none")
        self._changed()
        return self.recipe is not None

    def favorite(self, recipe: str) -> bool:
        if recipe in self.favorites:
            self.favorites.remove(recipe)
        else:
            self.favorites.append(recipe)
        self._changed()
        return recipe in self.favorites

    def _changed(self) -> None:
        panels = getattr(self.server, "panels", None)
        if panels is not None:
            panels.version += 1

    def materials(self) -> list:
        """[(name, carried, needed)] of the recipe that is followed."""
        from . import crafting
        trade = getattr(self.server, "trade", None)
        if self.recipe is None or trade is None:
            return []
        out = []
        for keys, need in crafting.recipes()[self.recipe]["costs"]:
            kinds = [keys] if isinstance(keys, str) else list(keys)
            out.append((crafting.name_of(kinds[0]) if len(kinds) == 1 else f"one of {len(kinds)} kinds",
                        max(crafting.have(trade.bag, k) for k in kinds), need))
        return out

    def step(self, clock: float, x: float, y: float) -> None:
        if not self.here() or self.recipe is None or clock < self._next:
            return
        self._next = clock + LOOK
        rows = self.materials()
        ready = bool(rows) and all(have >= need for _, have, need in rows)
        if ready and self._ready is False:               # it became true while it is followed
            from . import crafting, red_message
            red_message.say(f"You have everything for: {crafting.name_of(crafting.recipes()[self.recipe]['item'])}")
        self._ready = ready

    # -- the wire --
    def live(self, state: dict) -> dict:
        from .inventory import AssetRef, ListOf
        values = {m: v for m, v in (state.get("var_values") or {}).items() if m not in (TRACKED, FAVORITES)}
        branch = state.get("branch_value", 0) & ~PREDICTED_BIT
        if self.recipe is not None:
            values[TRACKED] = AssetRef(_dictionary_id(self.recipe))
            if self.level == "bit":
                branch |= PREDICTED_BIT
        if self.favorites:
            values[FAVORITES] = ListOf(*(AssetRef(_dictionary_id(k)) for k in self.favorites))
        return dict(state, branch_value=branch, var_values=values)


# --- the hooks ---------------------------------------------------------------------------------------------------------
def with_tracker(extra: str) -> str:
    """The body's scripts with 1405 at the end. HOOK: ds/server.py, after waymarks.body_scripts."""
    have = {item.strip().partition(":")[0] for item in extra.split(",")}
    if not level() or str(HUD) not in have or str(TRACKER) in have or fits():
        return extra
    return f"{extra},{TRACKER}"


def with_recipe(netid: int, state: dict) -> dict:
    """HOOK: ds/server.py, state_now. Every script but 1218, and all of them without the switch: the same object."""
    if netid != CRAFTER or _now is None or _now.level not in ("all", "bit") or not _now.here() or state.get("var_members") != MEMBERS:
        return state
    try:
        return _now.live(state)
    except Exception as ex:  # noqa: BLE001 - the window comes first
        log.error("[TRACK] could not be written: %s: %s", type(ex).__name__, ex)
        return state


def feed(shot: dict, body: int = 3) -> bool:
    """HOOK: ds/server.py, before job_window.feed: the two buttons of a row of the crafting window. -> True: something changed."""
    if _now is None or not _now.here():
        return False
    from . import crafting, window_actions
    done = False
    for act in crafting.read_again(shot).get("ClientOnlyExitInputs") or ():
        value = act.get("Data") if isinstance(act, dict) else None
        what = EXITS.get(window_actions.exit_of(value)) if isinstance(value, dict) else None
        if what is None:
            continue
        try:
            name, members = window_actions.content(value) or ("", {})
            recipe = crafting.recipe_named(members.get("Recipe")) if name == REQUEST else None
            if recipe is None or _dictionary_id(recipe) is None or members.get("Player") not in (body, 0, None):
                log.info("[TRACK] a row's button names no recipe of the list, or somebody else")
                continue
            _now.toggle(recipe) if what == "track" else _now.favorite(recipe)
            done = True
        except Exception as ex:  # noqa: BLE001 - this is the path of the player's input
            log.warning("[TRACK] a row's button could not be read: %s: %s", type(ex).__name__, ex)
    return done


def command(rest: str) -> str | None:
    """/recipes track [name | off]. None without the switch: then it is a search as before. HOOK: trade_commands.cmd_recipes."""
    word, _, name = rest.strip().partition(" ")
    if _now is None or not _now.here() or word.lower() != "track":
        return None
    from . import crafting
    trade = _now.server.trade
    if name.strip().lower() in ("off", "stop", "none"):
        if _now.recipe is not None:
            _now.toggle(_now.recipe)
        return "You follow no recipe."
    if name.strip():
        recipe = trade.crafting.find(name)
        if _dictionary_id(recipe) is None:
            return "The game has no number for that recipe: it cannot be followed."
        if recipe != _now.recipe:
            _now.toggle(recipe)
    if _now.recipe is None:
        return "You follow no recipe. /recipes track axe"
    title = crafting.name_of(crafting.recipes()[_now.recipe]["item"])
    return f"You follow {title}: " + ", ".join(f"{what} {have:g}/{need:g}" for what, have, need in _now.materials())


def joined(server) -> "Tracking | None":
    """HOOK: ds/server.py _join_windows."""
    global _now
    before, _now = _now, None
    life = getattr(server.world, "life", None)
    if before is not None and life is not None and before in life.managers:
        life.managers.remove(before)
    if not level() or getattr(server, "trade", None) is None:
        return None
    why = fits()
    if why:
        log.warning("[TRACK] %s is left out: %s", SWITCH, why)
        return None
    from . import progress_save
    _now = Tracking(server)
    progress_save.keep(progress_save.character_register(server), KEPT, _now.dump, _now.load)
    if life is not None:
        life.managers.append(_now)
    return _now
