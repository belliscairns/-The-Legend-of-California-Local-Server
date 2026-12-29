"""The notch in the trunk while a tree is chopped, and its limbs coming down one by one. ALTA_TREE_NOTCH=1; needs ALTA_TREES=fall and
ALTA_PLANT_GONE with tree. Off: not a byte changes (tests/test_tree_notch.py).

NEVER SENT before 26 December 2026: script 996 (DR_HarvestableTree) and its two records. An unknown form can close the game.
At the first blow the drawn tree is hidden (plant_gone.py) and an entity with the game's own tree script takes its place; the game cuts
the notch itself from three numbers. Felled, grown back or far away: the entity goes; what was chopped stays in the save (Site.notch).

READ (reader/out/DR_HarvestableTree.txt, the numbers in brackets are its states and actions):
  * [24] trunk, [25] [26] outside and inside of the notch, [44] stump, [27] the limbs: a part each game runs by itself. A limb's twig comes
    down when health is under its share of HealthMax (Proxy3 [0])
  * Proxy0 [19]: chops to the middle = health at first / damage of the first blow, rounded up, at least 1. [20]: each blow adds the angle
    from the tree to who chops, less 90 - min(60, size * 0.2), where size is the trunk's width
  * the crown, the root, the number of pieces and the width: tree_notch_kinds.py, from each tree's own file
  * the member and type numbers: data/script_state.json, step6/i1items/global_types.json (records 220 and 221)
INFERRED:
  * FoliageMesh_X_seed_01 is the drawn form of X_01: only the plain one has the game's file of a tree that can be chopped, so the plain one
    is sent. MEASURED: the heights of the drawn ones go with the pieces of trunk (34 pieces 51 m, 24: 34 m, 9: 14 m, 2: 4 m)
  * the middle of the notch is the trunk's middle line
OURS: MOST trees at once; a tree with more than CUTS blows is sent with fewer and deeper ones.
A tree without such files (saplings, small pines) shows no notch: the game has none for it either. No notch in the server's own trees."""
from __future__ import annotations

import logging
import math

from .. import switches
from . import loot, spawns, still_piece
from .tree_notch_kinds import KINDS

log = logging.getLogger("ds.timber")

SCRIPT = 996
INFO, ANGLES, BRANCHES, STUMP_AT, TRUNK_AT, MESH, ROOT, HEALTH, HEALTH_MAX, CHOPS, PIECES, SIZE = 0, 2, 9, 12, 13, 16, 17, 18, 19, 23, 25, 27
TRUNK_STATE, STUMP_STATE = 24, 44
BITS = sum(1 << b for b in (8, 15, 20, 21, 33))          # has a mesh; what a tree says of itself; health; the limbs; the stump
CHILD, CHILD_MEMBERS, TIMBER_INFO, INFO_MEMBERS, STUMP_MESH = 220, 6, 221, 11, 3
SOCKETS = (637, 2710, 2797, 2801, 2840, 3063, 3264, 3348, 3486, 3534, 3545, 3603, 3743, 3805, 4101)      # "child0" to "child14"
FOLDER = "/Game/Alta/Gameplay/CompositeMeshes"
FIRST, EACH = 40000, 33                                  # the announced numbers: 33 for each kind, for good
ORDER = {name: i for i, name in enumerate(KINDS)}
MOST, CUTS = 2, 40                                       # OURS
WHOLE_BITS = 7000                                        # MEASURED 6,810: the aspen with 15 limbs, each time it is told anew
ANNOUNCED_BITS = 90                                      # MEASURED about 86: what an announced file takes in every message


def on() -> bool:
    from . import plant_gone, timber
    return switches.on("ALTA_TREE_NOTCH") and "fall" in timber.words() and "tree" in plant_gone.words()


def kind(mesh: str) -> str | None:
    """The tree's name in the game's folder of such trees. None: it has no notch."""
    name = mesh.removeprefix("FoliageMesh_").replace("_seed_", "_")
    return name if name in KINDS and _mesh(name) else None


def _mesh(name: str) -> str | None:
    from . import tree_kinds
    return tree_kinds.path(name)


def width(tree) -> float:
    """The trunk in units, as the game reckons TreeSize."""
    return KINDS[kind(tree.mesh)][3] * tree.scale


def files(name: str) -> dict:
    """{number to announce: path} of all that is named for this kind."""
    from . import tree_kinds
    _pieces, limbs, bare, _width = KINDS[name]
    first, start = FIRST + EACH * ORDER[name], f"{FOLDER}/{name}/{name}"
    return {first: f"{start}_stump", first + 1: f"{start}_timber_piece0",
            **{first + 2 + i: f"{start}_child{i}" for i in range(limbs)},
            **{first + 17 + i: f"{start}_child{i}_child0" for i in range(limbs) if i not in bare},
            **({} if name in tree_kinds.NAMES else {first + 32: _mesh(name)})}


def angle(tree, feet) -> float:
    """Where a blow from here cuts, in the tree's own directions."""
    way = math.degrees(math.atan2(feet[1] - tree.y, feet[0] - tree.x)) - tree.yaw
    return (way - (90.0 - min(60.0, width(tree) * 0.2)) + 180.0) % 360.0 - 180.0


def cuts(notch) -> tuple:
    """(chops to the middle, the angles) as they are sent."""
    _health, most, angles = notch
    step = math.ceil(max(most, len(angles)) / CUTS)
    return max(1, math.ceil(most / step)), [float(a) for a in angles[::step]]


def values(tree, health: float, notch, number) -> dict:
    """The script's variables. `number`: (number to announce, path) -> the number to send."""
    from . import tree_kinds
    from .inventory import AssetRef, ListOf, StructOf
    from .producer import Text
    name = kind(tree.mesh)
    pieces, limbs, bare, _width = KINDS[name]
    first, all_files = FIRST + EACH * ORDER[name], files(name)

    def asset(n):
        got = number(n, all_files[n])
        if got is None:
            raise ValueError(f"number {n} means something else")
        return AssetRef(got)

    def limb(n, socket, *more):
        return StructOf(CHILD, CHILD_MEMBERS, {0: asset(n), 1: Text(SOCKETS[socket]), **({5: ListOf(*more)} if more else {})})

    mesh = AssetRef(tree_kinds.number(name)) if name in tree_kinds.NAMES else asset(first + 32)
    out = {INFO: StructOf(TIMBER_INFO, INFO_MEMBERS, {STUMP_MESH: asset(first)}), MESH: mesh, ROOT: asset(first + 1),
           STUMP_AT: spawns.OwnState(STUMP_STATE), TRUNK_AT: spawns.OwnState(TRUNK_STATE), PIECES: float(pieces),
           SIZE: width(tree), **changing(health, notch)}
    if limbs:
        out[BRANCHES] = ListOf(*(limb(first + 2 + i, i, *(() if i in bare else (limb(first + 17 + i, 0),))) for i in range(limbs)))
    return out


def changing(health: float, notch) -> dict:
    from .inventory import ListOf
    most, angles = cuts(notch)
    return {HEALTH: float(health), HEALTH_MAX: float(notch[0]), CHOPS: float(most), ANGLES: ListOf(*angles)}


def begin() -> None:
    """HOOK timber.Timber: a new join shows no tree yet; what the last one announced takes no room any longer."""
    from . import producer
    for number in [n for n in producer.ANNOUNCED if FIRST <= n < FIRST + EACH * len(KINDS)]:
        del producer.ANNOUNCED[number]


def chopped(gather, key: tuple, site, damage: float) -> None:
    """HOOK gathering._work: a blow that did not fell it. Never raises."""
    timber = getattr(gather, "timber", None)
    if timber is None or key[0] != "tree" or not site.steps or site.steps[0][0] != "tree" or not on():
        return
    try:
        tree = timber.native(key, site)
        if tree is None or kind(tree.mesh) is None:
            return
        health = site.steps[0][1]
        if site.notch is None:
            whole = health + damage
            site.notch = [whole, max(1, math.ceil(whole / damage)), []]
        site.notch[2].append(round(angle(tree, gather.feet()), 1))
        if key in timber.notches:
            _tell(timber, key, health, site.notch)
        else:
            _show(timber, key, site, tree)
    except Exception:  # noqa: BLE001 - the wood is won without the notch too
        log.exception("[NOTCH] the notch of %s could not be shown", key[1])
        _drop(timber, key)


def felled(gather, key: tuple, site) -> None:
    """HOOK gathering._work: a step of this tree is done; the falling one stands for it now."""
    site.notch = None
    if key in getattr(getattr(gather, "timber", None), "notches", ()):
        _drop(gather.timber, key)


def scan(timber) -> None:
    """HOOK timber.scan: what is far, felled or grown back goes, what was begun comes back when one is near. Never raises."""
    if not timber.notches and not on():
        return
    try:
        here, sites, run = timber.g.feet(), timber.g.sites, on()
        begun = {k: s for k, s in sites.items() if run and s.notch and s.back is None and s.at is not None
                 and s.steps and s.steps[0][0] == "tree"}
        from .timber import HIDE, SHOW
        for key, (tree, number) in list(timber.notches.items()):
            if key not in begun or number not in timber.w.things or tree.far(*here[:2]) > HIDE:
                _drop(timber, key)
        for key in sorted(begun, key=lambda k: math.dist(here[:2], begun[k].at[:2])):
            if len(timber.notches) >= MOST or math.dist(here[:2], begun[key].at[:2]) > SHOW:
                break
            if key not in timber.notches and key not in timber.trees:
                tree = timber.native(key, begun[key])
                if tree is not None and kind(tree.mesh) is not None:
                    _show(timber, key, begun[key], tree)
    except Exception:  # noqa: BLE001 - the logs go on
        log.exception("[NOTCH] could not be looked after")


def _show(timber, key, site, tree) -> None:
    from . import plant_gone
    grids, world, name = plant_gone.load(), timber.w, kind(tree.mesh)
    if grids is None or not grids.find(site.at) or not tree.sized or key in timber.trees:
        return                                           # the game would draw the real one beside it, or its size is not known
    if len(timber.notches) >= MOST:
        here = timber.g.feet()
        _drop(timber, max(timber.notches, key=lambda k: timber.notches[k][0].far(*here[:2])))
    if world.room_bits is not None and world.used_bits() + WHOLE_BITS + ANNOUNCED_BITS * (len(files(name)) + 1) > world.thing_room:
        return
    try:
        state = values(tree, site.steps[0][1], site.notch, still_piece.announce)
        spawn = loot._spawn(loot.BAG_CARRIER, (SCRIPT, BITS, state), (tree.x, tree.y, tree.z), tree.yaw)
        spawn.scale = (tree.scale,) * 3
        number = world.add_thing(spawn).number
    except ValueError as exc:
        _forget(timber, tree.mesh)
        log.info("[NOTCH] %s stays as it is drawn: %s", key[1], exc)
        return
    world.things[number].join = True
    timber.notches[key] = tree, number
    plant_gone.look(timber.g)
    log.info("[NOTCH] thing %d stands for %s: %.0f of %.0f, %d chops of %d", number, key[1], site.steps[0][1], site.notch[0],
             len(site.notch[2]), site.notch[1])


def _tell(timber, key, health, notch) -> None:
    """One more blow: the same thing with its new numbers."""
    entity = timber.w.things[timber.notches[key][1]].entity
    row = next(r for r in entity.ds_instances if r["script"] == SCRIPT)
    state = row["state"]
    row["state"] = dict(state, var_values={**state["var_values"], **changing(health, notch)})
    entity.ds_lost(True)


def _drop(timber, key) -> None:
    """The thing goes; the drawn tree comes back where it still stands."""
    from . import plant_gone
    gone = timber.notches.pop(key, None)
    if gone is None:
        return
    timber.w.remove_thing(gone[1])
    _forget(timber, gone[0].mesh)
    plant_gone.look(timber.g)


def _forget(timber, mesh: str) -> None:
    """The files of a kind that no tree here shows any more are not announced any longer. A mesh of
    tree_kinds.NAMES has its number there, and tree_kinds.tidy looks after it."""
    from . import tree_kinds
    name = kind(mesh)
    if all(kind(tree.mesh) != name for tree, _number in timber.notches.values()):
        for number, path in files(name).items():
            still_piece.forget(number, path)
        if not tree_kinds.on() and name in tree_kinds.NAMES:
            still_piece.forget(tree_kinds.FIRST + tree_kinds.NAMES.index(name), tree_kinds.path(name))
