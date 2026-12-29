"""ALTA_JOB_PLACE (the distances of the Jobs window) and `real` together with `track` (the running job in the game's own tracking list)."""
import logging
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, ".."), HERE]
sys.dont_write_bytecode = True

from ds.world import job_window as W, producer, script_state, sim, spawns as S  # noqa: E402
from ds.world.inventory import EntityRef  # noqa: E402
from test_job_window import job_things, shape, step, take, window  # noqa: E402

READER = os.path.join(HERE, "..", "..", "emulator_out", "swarm4", "game-side", "reader")


def bits(ds) -> str:
    w = S.encode_ds_payload(ds["instances"], ds.get("mode", 0), ds["guid_index"], ds["guid_count"])
    raw = w.to_bytes()
    return "".join(str(raw[i // 8] >> i % 8 & 1) for i in range(w.num_bits))


def own_of(ds):
    (_, itf, record, own), = next(i for i in ds["instances"] if i["script"] == W.TASK)["own_interfaces"]
    return itf, record, own


def test_the_place_is_the_games_fifth_question():
    at = (12300.0, -45600.0, 700.0)
    with window("real") as g:
        job = take(g)
        os.environ.pop(W.PLACE_SWITCH, None)
        off = W.job_spawn(job, 12500, at, g.tracker.words).ds
        assert own_of(off)[1] == (3410, 12) and own_of(off)[2][W.I_POSITION].place[:3] == at, "off: as before"
        os.environ[W.PLACE_SWITCH] = "0"
        assert bits(W.job_spawn(job, 12500, at, g.tracker.words).ds) == bits(off)
        try:
            os.environ[W.PLACE_SWITCH] = "1"
            on = W.job_spawn(job, 12500, at, g.tracker.words).ds
            itf, record, own = own_of(on)
            assert (itf, record) == (1398, (3410, 6)) and own[4].place[:3] == at and set(own) <= {1, 4}
            job.night = True
            assert own_of(W.job_spawn(job, 12500, at, g.tracker.words).ds)[2][1] is True
            assert bits(on) != bits(off)
            # without the word nothing is sent, with or without the switch
            plain = W.job_spawn(job, 12500, at, frozenset(("card",))).ds
            assert not any("own_interfaces" in i for i in plain["instances"])
        finally:
            os.environ.pop(W.PLACE_SWITCH)
    print("the place: OK")


def test_the_list_is_in_the_games_files():
    """The members of ITask that the scripts read on the player's side, out of the scripts themselves."""
    if not os.path.isdir(READER):
        return print("the reader is not here: left out")
    sys.path.insert(0, READER)
    try:
        import dslib as D
        mask = 0
        for name in ("DR_Player_LocationManager", "DR_Component_Task", "DR_JobManager", "DR_Lib_Jobs", "DR_JobBoard_Eliminate_Subzone", "DR_HUD_TrackingList"):
            a = D.Asset(D.find(name)[0])
            for e in a.of("UDeclareScriptCompiled"):
                for itf, ref in a.read(e).get("InterfaceRefMap_ClientRead") or []:
                    if str(itf).endswith("/ITF_ITask") and ref["In"]:
                        mask |= ref["In"][0]["MemberRefBitmask"]
    except (ImportError, OSError) as ex:
        return print(f"the game's files are not here ({type(ex).__name__}): left out")
    assert tuple(n for n in range(12) if mask >> n & 1) == W.ITASK_READ
    print("the list of members: OK")


def test_real_and_track():
    """The running job is named to the game's own tracking list, with its title, its picture and its counter."""
    assert W.chosen("real,track") == W.chosen("real") | {"track"} and "track" not in W.chosen("real")
    with window("real") as g:
        take(g)
        step(g.world, 3)
        assert not job_things(g) and W.live_state(W.TRACKER, shape(W.TRACKER)) is None, "real alone: no line for the job"
    with window("real,track") as g:
        job = take(g)
        step(g.world, 3)
        thing, = job_things(g)
        assert W.live_state(W.TRACKER, shape(W.TRACKER))["var_values"] == {W.TRACKED_JOB: EntityRef(thing.number)}
        task = next(i for i in g.world.producer.entities[thing.number].ds_instances if i["script"] == W.TASK)["state"]
        said = task["var_values"]
        assert producer.ANNOUNCED[said[W.TASK_TITLE].number] == W.title_of(job) and said[W.TASK_ICON].netid == W.icon_of(job)
        assert W.TASK_STATUS in said and script_state.fitting_values(task, W.TASK) == said
        g.kill(job)                                      # the count goes on: another thing, and never two named
        step(g.world, 3)
        after, = job_things(g)
        assert after.number != thing.number
        assert W.live_state(W.TRACKER, shape(W.TRACKER))["var_values"] == {W.TRACKED_JOB: EntityRef(after.number)}
    print("real and track: OK")


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    wanted = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and (not wanted or name in wanted):
            test()
