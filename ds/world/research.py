"""The research station: one thing goes in, two hours later it is gone, and perhaps its recipe has come out (24 December 2026).
NOT SEEN in the game: tested offline only. Off without its switch, and then nothing here is hooked and no byte changes.

  ALTA_RESEARCH=1     the station works: its page in the shop's window (F, needs ALTA_WINDOW_PAGES), and /research. Needs
                      ALTA_TRADE=1. A recipe scroll that comes out is read with a right click: that is learning.py (ALTA_LEARN)

The station itself was there before: 200 coins at a general store, P puts it up. Everything both stations do alike is salvage.py.
READ, emulator_out/swarm4/game-side/reader/out:
  * DCR_ResearchStation (all_DCR.txt 50450): 1 slot in, 4 out, DefaultTime 7200, one thing at a time, RecipeReturn 0 to 0 %,
    DefaultOwnRecipeChance 35, HigherQualityRecipeChance 10, InstalledModChance 100, SpecialMaterialChance 100. Stopping has to
    be confirmed (Mode.ConfirmStop). It needs a claim and a building round it (placing.py's part, not looked at here).
  * DR_Component_Salvager, when the time is over, in this order:
      1. every mod on the weapon comes out;
      2. OwnRecipeChance (35 %; a gun 25 %, a weapon mod 100 %): the scroll that teaches the thing's own recipe;
      3. else, for a weapon with mod slots, FN_Salvage_ModSlotBonus: alike likely the scroll of a mod that fits it, such a mod,
         or component_weapon_common_t1_t2;
      4. else FN_Salvage_RecipePick: ONE of one ingredient of its recipe, the likelier the more of it the recipe takes;
      5. else, for a thing without such a recipe, the table of its category (LootTable_Research_*).
    So it gives a SCROLL, a thing, and does not teach by itself.
  * FN_Salvage_IsEligible with STUI_SalvageEligibility_Research: only what has a recipe of its own that is learned, whose scroll
    is really sold or found; no food, ammunition, materials, building pieces, named legendaries. data/salvage.json says which.
WIKI (13-wiki-reference/08-crafting.md): two hours; the same.
NOT DONE: HigherQualityRecipeChance (10 % for a scroll of better quality): scrolls have no quality here, so it is the plain one.
OURS: the page's words, and that the two hours are the world's clock: they pass only while the server runs."""
from __future__ import annotations

import logging

from . import salvage

log = logging.getLogger("ds.research")

SWITCH = "ALTA_RESEARCH"
SECONDS, OWN_CHANCE = 7200.0, 35.0                       # DefaultTime, DefaultOwnRecipeChance
COMPONENT = "component_weapon_common_t1_t2"              # ModSlotComponent


def enabled() -> bool:
    return salvage._on(SWITCH)


def _mods_for(gun: str) -> tuple[list, list]:
    """(scrolls, mods) that fit this weapon and have a recipe: the scroll's own first recipe is the mod's (READ: Recipe)."""
    from . import weapon_mods
    fits = weapon_mods.FITS.get(gun)
    if fits is None:
        return [], []
    items = salvage.data()["items"]
    able = sorted(k for k, row in weapon_mods.mods().items() if row["fits"] == fits[0] and "salvage" in items.get(k, {}))
    return sorted({items[k]["research"]["scroll"] for k in able if "research" in items[k]}), able


def pick(rows, rng):
    """One of [(thing, weight)]."""
    roll, total = rng.random() * sum(w for _, w in rows), 0.0
    for key, weight in rows:
        total += weight
        if roll < total:
            return key
    return rows[-1][0]


class Research(salvage.Bench):
    KEY, PART, TAG = "research_station", "research", "RESEARCH"
    SLOTS_IN, SLOTS_OUT, ONE_EACH = 1, 4, True
    COMMAND, WORKING, START, STOP = "/research", "Researching", "Start the research", "Stop the research"
    WHAT = "studies things"

    def fits(self, key: str) -> bool:
        return "research" in salvage.data()["items"].get(key, {})

    def seconds(self, piece) -> float:
        return SECONDS

    def promise(self, piece) -> list[str]:
        chance = salvage.data()["items"][piece.key]["research"].get("chance", OWN_CHANCE)
        return [f"- {chance:g}% for its recipe", "- else a part or a material", "- it is used up, and takes 2 hours"] \
            + (["- its mods come back"] if piece.mods else [])

    def results(self, piece) -> dict[str, float]:
        out: dict[str, float] = {}
        for key in (*piece.mods, self._found(piece)):
            if key is not None:
                out[key] = out.get(key, 0.0) + 1
        return out

    def _found(self, piece) -> str | None:
        row, rng = salvage.data()["items"][piece.key]["research"], self.rng
        if rng.random() * 100 < row.get("chance", OWN_CHANCE):
            return row["scroll"]
        scrolls, mods = _mods_for(piece.key)
        if mods:
            kinds = [k for k in (scrolls, mods, [COMPONENT]) if k]
            return rng.choice(rng.choice(kinds))
        if row["pick"]:
            return pick(row["pick"], rng)
        keeper = self._keeper()
        most = keeper.most(piece.key) if keeper is not None else 0.0
        whole = 100.0 if most <= 0 or piece.now is None else 100.0 * piece.now / most
        table = [(k, w) for k, w, needs in salvage.data()["tables"][row["table"]] if whole >= needs]
        return pick(table, rng) if table else None

    def places(self) -> list[tuple]:
        return []                                        # the game has none standing about


def of(trade) -> Research | None:
    return getattr(trade, Research.PART, None)


def joined(server) -> Research | None:
    """For ds/server.py, by name, after "upgrades"."""
    return salvage.join(server, Research) if enabled() else None
