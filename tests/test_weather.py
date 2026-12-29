"""The weather (ALTA_WEATHER, ALTA_WEATHER_SEND; ds/world/weather.py). Offline. Standalone: `python tests/test_weather.py`."""
import logging
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import weather as W, zones  # noqa: E402
from ds.world.commands import NOT_YET  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

RIVER_LAND = (-209_764.0, -458_354.0)                    # the middle of Mount Shasta, region 7
picture = zones.Zones.load((0.0, 0.0))


def test_the_data():
    d = W.data()
    assert len(d["kinds"]) == 25 and sum(k["wet"] for k in d["kinds"].values()) == 8 and len(d["tables"]) == 13 and len(d["regions"]) == 56
    assert {int(n) for n in d["regions"]} == set(picture.areas), "the regions of the weather are the areas of the map"
    for n, row in d["regions"].items():
        assert max(abs(a - b) for a, b in zip(row["middle"], picture.areas[int(n)]["middle"])) < 1500, (n, row)
    assert picture.at(*RIVER_LAND) == 7 and d["regions"]["7"]["table"] == "Klamath_MtShasta"
    assert len({k["number"] for k in d["kinds"].values()} | {k["sky"] for k in d["kinds"].values()}) == 50
    print("25 kinds, 13 tables, 56 regions: OK")


def test_the_rules():
    part = [0]
    a, b = (W.Weather(picture, "1", 0.0, lambda: part[0]) for _ in range(2))
    seen, changes = Counter(), 0
    for second in range(0, 200_000, 5):
        before = a.regions[2].n, a.regions[2].kind, a.regions[2].since
        a.advance(float(second))
        if a.regions[2].n != before[0]:
            changes += 1
            seen[a.regions[2].kind] += 1
            assert 600 <= a.regions[2].since - before[2] <= 1200 or before[2] == 0.0, "it lasts 10 to 20 minutes"
    assert changes > 150 and set(seen) <= {r[0] for r in W.data()["tables"]["Klamath"]}
    for second in range(0, 200_000, 1000):               # looked at more seldom: the same comes out
        b.advance(float(second))
    b.advance(199_995.0)
    assert {n: (r.kind, r.n) for n, r in a.regions.items()} == {n: (r.kind, r.n) for n, r in b.regions.items()}, "same seed, same weather"
    assert {r.kind for r in W.Weather(picture, "2").regions.values()} and any(
        x.kind != y.kind for x, y in zip(W.Weather(picture, "2").regions.values(), W.Weather(picture, "1").regions.values()))
    # the chances over many first rolls
    rolls = Counter(W.Weather(picture, str(n)).regions[2].kind for n in range(1500))
    assert abs(rolls["Light_Rain"] / 1500 - 20 / 102) < 0.04 and abs(rolls["Foggy_Rain"] / 1500 - 3 / 102) < 0.02, rolls
    assert a.at(-800_000.0, -800_000.0) is None, "the sea has none"
    # another part of the day: about half of those that are more than half over
    c = W.Weather(picture, "3", 0.0, lambda: part[0])
    c.advance(1.0)
    old = {n: r.n for n, r in c.regions.items()}
    part[0] = 1
    c.advance(2.0), c.advance(10.0)
    assert {n: r.n for n, r in c.regions.items()} == old, "less than half is over: all stay"
    c.advance(590.0)
    old, ripe = {n: r.n for n, r in c.regions.items()}, {n for n, r in c.regions.items() if (590.0 - r.since) > r.lasts / 2 + 5}
    part[0] = 2
    c.advance(591.0), c.advance(595.0)
    new = {n for n, r in c.regions.items() if r.n != old[n] and r.since > 591.0}
    assert new <= ripe | {n for n, r in c.regions.items()} and 0.2 * len(ripe) < len(new) < 0.8 * len(ripe), (len(ripe), len(new))
    # saved and back
    d = W.Weather(picture, "9", 50.0)
    d.load(c.dump())
    assert d.seed == "3" and all((d.regions[n].kind, d.regions[n].n) == (r.kind, r.n)
                                 and abs((d.regions[n].until - 50.0) - (r.until - 595.0)) < 0.2 for n, r in c.regions.items())
    try:
        d.load({"regions": {"1": ["Frogs", 900, 10, 1]}})
        raise SystemExit("a kind that does not exist was taken")
    except ValueError:
        pass
    print("tables, times, the part of the day, the same with the same seed, saved: OK")


def quiet(g):
    return [x for x in g.faults.lines if "WEATHER" in x or "weather" in x or "entity 97" in x or "failed" in x]


def test_a_game_with_weather():
    with Started(ALTA_WEATHER="1", ALTA_WEATHER_SEED="1", ALTA_FISHING="chat") as g:
        s = g.server
        x, y, z = s.world.player.position
        s.world.player.position = (*RIVER_LAND, z)
        assert "only the server knows" in g.say("/weather").lower()
        assert g.say("/weather snow").startswith("Snowy in Mount Shasta") and "bite now" in g.say("/weather")
        assert W.wet(s.world, RIVER_LAND) and W.current(s.world, RIVER_LAND).name == "Snowy"
        assert s.fishing.catch_stats().get("Precipitation") == 1.0 and "really" in s.fishing.command("rain off", 0.0)
        assert ", rain" in s.fishing.bites_here()
        assert g.say("/weather clear").startswith("Partly Cloudy Alpine in Mount Shasta") and "Precipitation" not in s.fishing.catch_stats()
        assert W.wet(s.world, (-800_000.0, -800_000.0)) is False, "no rain on the sea"
        no = g.say("/weather light rain")
        assert no.startswith("Not done") and "Mount Shasta never has light rain" in no and "/tp" in no, no
        assert "Rain" not in W.current(s.world, RIVER_LAND).name
        g.say("/weather light rain anyway")
        assert W.wet(s.world, (-800_000.0, -800_000.0), RIVER_LAND), "but a line from the shore has the weather of the shore"
        assert "there is no weather 'frogs'" in g.say("/weather frogs") and W.current(s.world, RIVER_LAND).name == "Light Rain"
        assert "Blizzard 5%" in g.say("/weather list") and not g.say("/weather next").startswith("Not done")
        assert not [n for n in s.world.producer.entities if n in W.NUMBERS], "nothing is sent without the second switch"
        assert not quiet(g), g.faults.lines
    print("/weather, the fish and a refusal in the whole server: OK")


def test_each_area_has_its_own():
    """The owner's wish: a weather only where the game has it. The tables are the game's; the wiki has the same (compare_wiki.py)."""
    d, high = W.data(), {"Klamath_MtShasta", "Modoc_WarnerMountainPlateaus", "Mojave_BigBear", "Mojave_SanJacinto", "Sierra_MtWhitney"}
    where = {k: {t for t, rows in d["tables"].items() if any(r[0] == k for r in rows)} for k in d["kinds"]}
    assert all(where[k] == high for k in ("Light_Snow", "Snowy", "Blizzard")) and all(where[k] == {"Mojave"} for k in ("Dusty", "Light_Dust", "Duststorm"))
    assert all(W.kind_in(n, W.WORDS["clear"]) for n in map(int, d["regions"]) if n != 69), "only the Old Forest has no fine weather"
    with Started(ALTA_WEATHER="1", ALTA_WEATHER_SEED="1") as g:
        s = g.server
        z = s.world.player.position[2]
        for name, gets, never in (("The Bay Delta", {"rain": "Light Fog Light Rain", "fog": "Foggy", "clear": "Clear"}, ("snow", "dust", "storm")),
                                  ("Mount Shasta", {"snow": "Snowy", "storm": "Blizzard", "clear": "Partly Cloudy Alpine"}, ("rain", "dust")),
                                  ("Death Valley", {"dust": "Dusty", "storm": "Duststorm", "clear": "Clear"}, ("rain", "snow", "fog")),
                                  ("Old Forest", {"fog": "Light Fog OldForest"}, ("clear", "rain", "snow"))):
            n = next(k for k, r in d["regions"].items() if r["name"] == name)
            x, y = d["regions"][n]["middle"]
            if name == "The Bay Delta":
                x, y = s.world.player.position[:2]
            s.world.player.position = (x, y, z)
            assert W.of(s.world).picture.at(x, y) == int(n), (name, W.of(s.world).picture.at(x, y))
            for word, kind in gets.items():
                assert g.say("/weather " + word).startswith(f"{kind} in {name}"), (name, word, g.say("/weather"))
            for word in never:
                before, no = W.current(s.world, (x, y)).kind, g.say("/weather " + word)
                assert f"{name} never has {word}" in no and "The nearest place" in no and W.current(s.world, (x, y)).kind == before, no
                to = no.partition("/tp ")[2].partition(")")[0].split()
                assert W.kind_in(W.of(s.world).picture.at(float(to[0]), float(to[1])), W.WORDS[word]), no
            for k, r in W.of(s.world).regions.items():
                assert W.kind_in(k, (r.kind,)), "a neighbour got what it never has"
        assert not quiet(g), g.faults.lines
    print("each area has its own weather, and /weather keeps to it: OK")


def test_the_sky():
    sent, told = [], W.log
    ear = logging.Handler()
    ear.emit = lambda record: sent.append(record.getMessage())
    was = told.level
    told.addHandler(ear), told.setLevel(logging.INFO)
    try:
        with Started(ALTA_WEATHER="1", ALTA_WEATHER_SEED="1", ALTA_WEATHER_SEND="1") as g:
            s = g.server
            assert W.misfit() == "" and s.sky is not None, sent
            g.play(seconds=12.0)
            prod, first = s.world.producer, dict(s.sky.shown)
            here = s.world.weather.picture.at(*s.world.player.position[:2])
            assert 1 <= len(first) <= W.MOST and here in first, first
            for n, row in first.items():
                assert row[0] in prod.entities and row[0] in W.NUMBERS and row[2] is not None, (n, row)
                values = row[3]
                assert values[W.REGION] == n and values[W.FADE].target == 1.0
            from ds.world.producer import try_out
            entity = prod.entities[first[here][0]]
            entity.ds_lost()
            bits = entity.ds_data(prod.frame_index + 1)
            assert bits.num_bits < W.ROOM - s.world.THING_BITS, bits.num_bits
            print("script data of a region:", bits.num_bits, "bits")
            told_state = bits.told[2][0]["state"]
            assert told_state["branch_value"] == W.BITS and not told_state["branch_value"] & W.NEVER
            from ds.world.script_state import fitting_values
            assert set(fitting_values(told_state, 593)) == set(told_state["var_values"]), "every value fits its variable"
            old = s.world.weather.regions[here].kind
            other = "rain" if old != "Rainy" else "clear"
            assert "does not follow" not in g.say("/weather " + other + " anyway")
            row = s.sky.shown[here]
            assert row[3][W.OLD_SKY].netid == W.data()["kinds"][old]["sky"] and row[3][W.FADE].start < 0.1
            assert sum(r[1] != s.world.weather.regions[n].n for n, r in s.sky.shown.items()) >= len(first) - 1 - 3, "one in a look"
            g.play(seconds=8.0)
            assert all(r[2] is not None and r[1] == s.world.weather.regions[n].n for n, r in s.sky.shown.items()), "all changes went out"
            s.world.player.position = (*RIVER_LAND, 0.0)
            g.play(seconds=12.0)
            assert 7 in s.sky.shown and here not in s.sky.shown, s.sky.shown
            gone = prod.entities.get(first[here][0])     # the made-up game does not answer: then it is still leaving
            assert gone is None or gone.leaving
            try_out([prod.entities[s.sky.shown[7][0]]])
            assert not quiet(g), g.faults.lines
        assert any("Rainy" in x or "Clear" in x for x in sent)
    finally:
        told.removeHandler(ear), told.setLevel(was)
    print("the regions near the player go to the game and leave again: OK")


def test_over_a_join_and_a_restart():
    from tests import test_world_start as T
    was = dict(os.environ)
    try:
        for name, more in (("saved", {}), ("kept", {"ALTA_WORLD_START": "1"})):
            with T.Clock() as clock:
                on = dict(ALTA_WEATHER="1", ALTA_WEATHER_SEND="1", ALTA_DAYNIGHT="1", **more)
                v = T.One("weather_" + name, clock, **on)
                v.s.start_world_early()
                v.join(T.START, 2.0)
                v.s._command("/weather duststorm anyway")
                v.play(T.START, 3.0)
                here = W.current(v.world, v.world.player.position)
                assert here.kind == "Duststorm" and v.s.sky.shown, (name, here)
                seed = v.world.weather.seed
                v.leave()
                assert v.file["world"]["parts"]["weather"]["regions"][str(here.region)][0] == "Duststorm"
                v.join(T.START, 3.0)                     # the same server
                again = W.current(v.world, v.world.player.position)
                looks = [0]
                v.s.sky.look = lambda: looks.__setitem__(0, looks[0] + 1)
                v.play(T.START, 5.0)
                assert 3 <= looks[0] <= 6, f"one look in a second, not one for every join: {looks}"
                again = W.current(v.world, v.world.player.position)
                assert again.kind == "Duststorm" and 0 <= here.left - again.left < 60 and v.s.sky.shown, (name, here, again)
                v.leave()
                w = T.One("weather_" + name, clock, **on)        # the server started again
                w.s.start_world_early()
                w.join(T.START, 3.0)
                last = W.current(w.world, w.world.player.position)
                assert last.kind == "Duststorm" and 0 <= again.left - last.left < 60 and w.world.weather.seed == seed, (name, again, last)
                w.leave()
    finally:
        os.environ.clear()
        os.environ.update(was)
    print("saved, kept over a rejoin and over a restart: OK")


def test_off():
    with Started() as g:
        assert g.say("/weather rain") == NOT_YET["weather"]
        assert g.server.world.weather is None and W.current(g.server.world, RIVER_LAND) is None and g.server.sky is None
        assert not quiet(g)
    with Started(ALTA_WEATHER_SEND="1") as g:
        assert g.server.sky is None, "the sky alone is nothing"
    print("off without the switch: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
