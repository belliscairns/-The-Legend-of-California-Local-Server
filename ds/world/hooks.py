"""Hook lists: how one part steps into a call of another, with the order written down (swarm 11, 24 December 2026).

Until now a part joined another by REPLACING its function while the server ran (`old = combat.strike`, `combat.strike =
wrapper`), and the order of a few lines in gameplay.py and server.py decided who was called first. A hook list stands in
the place of that function instead. Everybody adds himself with a number and a name, and the number decides:

    from . import hooks
    hits = hooks.on(combat, "strike")                    # the list that stands in combat.strike (made around it once)
    hits.add(meal_strike, order=10, name="meal", kind="around")     # 10: the meal comes first: ... (say why)
    combat.strike(number, damage)                        # callers do not change: the list is called like the function

SMALL NUMBERS ARE OUTSIDE: the hook with the smallest number hears of the call first and of its result last. Behind the
last hook stands `base`, the function that was there before the list (the thing itself; None: nothing).

Three kinds:
    "before"   fn(*args, **named) is called, then the rest. What it gives back is not looked at.
    "after"    the rest first, then fn(*args, **named). The rest's result is the result.
    "around"   fn(go, *args, **named). `go(...)` is the rest: call it with the same or with other arguments, change what it
               gives back, or do not call it at all (the call ends here). `go.more` is False when nothing stands behind
               this hook, neither a hook nor a base.

Two hooks can never have the same number in one list, and a name is there once: HookClash says who is in the way.
`replace=True` is for a part that joins the SAME object again (a second join): the newest takes the place of its
older self. Who must be hung up once and stay (the wraps of a kept world) asks `has(name)` first.

What a hook raises is raised to the caller, as it was with the replaced functions: a part that must never stop a shot
catches its own faults. A list is read once at the start of a call: a hook added or taken out meanwhile counts from
the next call on.

OURS. Nothing of this is sent to the game, and nothing of the rest of ds is imported here."""
from __future__ import annotations

KINDS = ("before", "after", "around")


class HookClash(ValueError):
    """Two hooks want the same place or the same name in one list."""


class Hook:
    __slots__ = ("fn", "order", "name", "kind")

    def __init__(self, fn, order: int, name: str, kind: str) -> None:
        self.fn, self.order, self.name, self.kind = fn, order, name, kind

    def __repr__(self) -> str:
        return f"{self.order} {self.name} ({self.kind})"


class _Rest:
    """What stands behind one hook in one call: the hooks with larger numbers, then the base."""
    __slots__ = ("_row", "_at", "_base")

    def __init__(self, row: tuple, at: int, base) -> None:
        self._row, self._at, self._base = row, at, base

    @property
    def more(self) -> bool:
        return self._at < len(self._row) or self._base is not None

    def __call__(self, *args, **named):
        if self._at >= len(self._row):
            return self._base(*args, **named) if self._base is not None else None
        hook = self._row[self._at]
        rest = _Rest(self._row, self._at + 1, self._base)
        if hook.kind == "around":
            return hook.fn(rest, *args, **named)
        if hook.kind == "before":
            hook.fn(*args, **named)
            return rest(*args, **named)
        result = rest(*args, **named)                    # "after"
        hook.fn(*args, **named)
        return result


class Hooks:
    """One ordered list, called like the function it stands for. `what` is its name in faults and logs."""

    def __init__(self, what: str, base=None) -> None:
        self.what, self.base = what, base
        self._row: tuple = ()                            # sorted by order; a new tuple at every change

    def add(self, fn, *, order: int, name: str, kind: str = "before", replace: bool = False):
        """Puts `fn` in at `order`. -> fn. HookClash when the name is there (without `replace`) or another hook has the
        number; ValueError for a kind or a number that is none."""
        if kind not in KINDS:
            raise ValueError(f"{self.what}: a hook is one of {', '.join(KINDS)}, not {kind!r} ({name})")
        if not callable(fn):
            raise ValueError(f"{self.what}: the hook {name!r} is nothing that can be called: {fn!r}")
        if isinstance(order, bool) or not isinstance(order, int):
            raise ValueError(f"{self.what}: the order of {name!r} must be a whole number, not {order!r}")
        if not name or not isinstance(name, str):
            raise ValueError(f"{self.what}: a hook needs a name")
        for hook in self._row:
            if hook.name == name and not replace:
                raise HookClash(f"{self.what}: a hook named {name!r} is there already (order {hook.order}); "
                                f"a second one at order {order} was not added")
            if hook.order == order and hook.name != name:
                raise HookClash(f"{self.what}: order {order} is taken by {hook.name!r}; {name!r} needs a number of its own")
        row = [hook for hook in self._row if hook.name != name] + [Hook(fn, order, name, kind)]
        self._row = tuple(sorted(row, key=lambda hook: hook.order))
        return fn

    def remove(self, name: str) -> bool:
        """Takes the hook of this name out. -> whether it was there."""
        row = tuple(hook for hook in self._row if hook.name != name)
        was, self._row = len(row) != len(self._row), row
        return was

    def has(self, name: str) -> bool:
        return any(hook.name == name for hook in self._row)

    def names(self) -> list:
        """The names from the outside in: the order in which they hear of a call."""
        return [hook.name for hook in self._row]

    def listed(self) -> list:
        """(order, name, kind) from the outside in, for a test or a log."""
        return [(hook.order, hook.name, hook.kind) for hook in self._row]

    def __call__(self, *args, **named):
        return _Rest(self._row, 0, self.base)(*args, **named)

    def __repr__(self) -> str:
        inside = ", ".join(repr(hook) for hook in self._row) or "no hooks"
        return f"<hooks of {self.what}: {inside}; behind them {self.base!r}>"


def on(owner, attribute: str, what: str | None = None) -> Hooks:
    """The hook list that stands in `owner.attribute`. When a plain function (or nothing) stands there, a list is made
    around it, once: the function becomes the list's base and the list takes its place, so every caller of
    `owner.attribute(...)` passes the hooks from then on."""
    now = getattr(owner, attribute, None)
    if isinstance(now, Hooks):
        return now
    made = Hooks(what or f"{type(owner).__name__}.{attribute}", now)
    setattr(owner, attribute, made)
    return made


def under(owner, attribute: str, fn) -> None:
    """`fn` is the thing itself in `owner.attribute`, whoever hung himself on it before: the base of the list that stands
    there, or, with no list, simply the attribute (as `owner.attribute = fn` always was)."""
    now = getattr(owner, attribute, None)
    if isinstance(now, Hooks):
        now.base = fn
    else:
        setattr(owner, attribute, fn)
