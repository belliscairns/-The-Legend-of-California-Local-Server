"""Does a state follow the layout that was recorded from the game? For tests of forms the game was never sent."""
from ds.world import producer, script_state, sim
from ds.world.weapons import recorded


def follows(number: int, state: dict, asset: int | None = None) -> None:
    """Bits, members and the kind of every value, against data/script_state.json; then it is written for real."""
    shape = script_state.state_for(asset, 2) if asset is not None else recorded(number)
    assert shape is not None, f"script {number} has no recorded layout"
    for what in ("branch_bits", "var_type", "var_members"):
        assert state[what] == shape[what], (number, what, state[what], shape[what])
    assert 0 <= state["branch_value"] < 1 << shape["branch_bits"], (number, hex(state["branch_value"]))
    values = state.get("var_values") or {}
    kept = script_state.fitting_values(dict(state, start_values=None), number) or {}
    assert set(values) == set(kept), f"script {number}: {sorted(set(values) - set(kept))} are of another kind"
    assert all(0 <= member < shape["var_members"] for member in values)
    assert producer.encode_ds_payload([(1, number, state)], 2).num_bits > 0


def bits(rows) -> int:
    return producer.encode_ds_payload(rows, 2).num_bits


class Watch:
    """The body's scripts as they go out last of all, in `rows`, newest last: a spy on the last hook of wire_instances."""

    def __init__(self, module, name: str = "with_parts") -> None:
        self.module, self.name, self.rows, self.real = module, name, [], getattr(module, name)

    def __enter__(self):
        def spy(*args, **more):
            out = self.real(*args, **more)
            self.rows.append(out)
            return out
        setattr(self.module, self.name, spy)
        return self

    def __exit__(self, *_):
        setattr(self.module, self.name, self.real)

    def last(self, number: int):
        """The newest state of this script; None when it is not on the body."""
        return next((state for _i, net, state in self.rows[-1] if net == number), None) if self.rows else None

    def every(self, number: int) -> list:
        return [next((state for _i, net, state in rows if net == number), None) for rows in self.rows]
