"""Persistent local camp and loose loot. Save stable names and poses, never connection entity numbers."""
import logging
import math
import os

from . import loot, placing, spawns
from .. import switches

log = logging.getLogger("ds.save")
ROUND_THE_START = 3_100.0                                # units: ALTA_LOOT=around put its chests up to 30 m from it


def pose(thing):
    rotation = thing.entity.rotation
    shut = getattr(thing.entity, "shut_yaw", None)       # an open door (build_menu.py) is kept as a closed one
    return {"place": list(getattr(thing.entity, "home_place", None) or thing.place), "yaw": shut if shut is not None else rotation[1] if rotation else 0.0}


class LocalWorld:
    def __init__(self, state):
        self.state = state
        self.placing = self.loot = None
        self.pending = {"camp": [], "containers": []}

    def restore(self, trade, drops):
        """Restore without consuming a backpack item or awarding another placement objective."""
        self.placing = trade.placing if trade else None
        self.loot = drops
        if self.placing:
            self._restore("camp", self._place)
        if drops:
            self._restore("containers", self._box)

    def _restore(self, name, restore):
        for row in self.state.get(name, []):
            try:
                restore(row)
            except Exception as exc:  # noqa: BLE001 - whatever it is (also a shape of script data that was never recorded,
                # a NotImplementedError): the row stays in the save, and one row never ends the saving of the run.
                # The current server may lack a recipe, mesh or room. Try again on the next join.
                self.pending[name].append(row)
                log.warning("[SAVE] kept an unavailable %s entry in the save: %s", name, exc)

    def _place(self, row):
        p = self.placing
        key = row["key"]
        carrier = key if placing._on("ALTA_PLACE_OWN") and key in spawns.RECIPES else loot.BAG_CARRIER
        spawn = loot._spawn(carrier, placing.picture(p.row(key)), row["place"], row["yaw"])
        if p.row(key).get("scale"):                      # big_sled.py
            spawn.scale = (float(p.row(key)["scale"]),) * 3
        p.up[p.world.add_thing(spawn).number] = key

    def _box(self, row):
        drops = self.loot
        holds = None if row["holds"] is None else dict(row["holds"])      # read first: a row that cannot be read must not
        place, yaw = tuple(float(v) for v in row["place"]), float(row["yaw"])  # leave a box behind AND wait in `pending`
        if len(place) != 3:
            raise ValueError("a place has three numbers")
        if self._was_a_start_chest(row, holds, place):
            log.info("[SAVE] an unopened %s that the server had put at the start is not put back", row["kind"])
            return
        if row.get("kind"):
            n = drops.add_box(row["kind"], place, yaw)
        else:
            n = drops.drop(dict(holds or {}), place, yaw, row["name"])
        box = drops.boxes[n]
        box.holds = holds
        box.tier = row.get("tier")
        box.found = row.get("found", False)
        if isinstance(row.get("stats"), dict):           # what the place says, for the dice of a chest nobody opened yet
            box.stats = dict(row["stats"])
        if isinstance(row.get("extras"), dict):          # item -> worn, quality, mods of what lies in it
            box.extras = {key: dict(v) for key, v in row["extras"].items() if isinstance(v, dict)}

    def _was_a_start_chest(self, row, holds, place) -> bool:
        """Saves from before 24 December 2026 hold the chests of ALTA_LOOT=around. With "drops" nothing is placed at the start,
        so those nobody opened go; what the player opened, dropped or filled comes back as ever."""
        start = getattr(self.loot.world, "start", None)
        return (switches.text("ALTA_LOOT").strip().lower() == "drops" and bool(row.get("kind")) and holds is None
                and start is not None and math.dist(place[:2], start[:2]) <= ROUND_THE_START)

    def snapshot(self):
        out = dict(self.state)
        p = self.placing
        from . import trial_area
        out_of_it = trial_area.kept_out(p.world if p else self.loot.world) if p or self.loot else set()      # /area
        if p:
            out["camp"] = self.pending["camp"] + [
                {"key": key, **pose(p.world.things[n])} for n, key in p.up.items() if n in p.world.things and n not in out_of_it]
        drops = self.loot
        if drops:
            rows = list(self.pending["containers"])
            for n, box in drops.boxes.items():
                thing = drops.world.things.get(n)
                if n in out_of_it or thing is None or (box.holds == {} and not box.stays):
                    continue
                if getattr(box, "of_town", False):
                    continue                             # a settlement's chest: town_chests.py brings it and saves what became of it
                if getattr(box, "of_death", False):
                    continue                             # a box of lost gear (coffin.py): its row is in the character's file
                if getattr(box, "of_camp", False) and box.holds is None:
                    continue                             # the unopened chest of a camp of bandits (encounters.py): the camp is
                    #                                      born again round the player, and its chest with it. Saved as a chest
                    #                                      of the world it would stand there for ever, beside the next camp's
                if getattr(box, "of_camp", False) and box.holds == getattr(box, "untouched", None):
                    continue                             # the same for what is known from the start (animal_scenes.py, the heap of bones)
                rows.append({**pose(thing), "kind": getattr(box, "kind", None), "name": box.name,
                             "holds": box.holds, "tier": box.tier, "found": getattr(box, "found", False),
                             **{name: dict(value) for name in ("stats", "extras")      # only when there is something:
                                if (value := getattr(box, name, None))}})             # a row without them is as before
            out["containers"] = rows
        return out
