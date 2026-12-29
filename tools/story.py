"""A run as a story: what the player did, what the server made of it, what it sent, and whether the game got it.

    12.3 s  I pressed (Inventory) -> panel: inventory opened -> message 50: DR_PlayerBody_HUD (VisiblePanels, 3 states on),
            DR_InventoryPanel (VisiblePanels, 1 state on) -> the game worked on it after 33 ms

"reached the game" = its packets said so; "worked on it" = its input names the frame of that message or a later one.

Usage:  python tools/story.py [run folder]        the newest run under logs/ when no folder is given
            --all             every step on a line of its own, with the values
            --from 12 --to 30 only these seconds
            --only WORD       only stories with this word in them (a key, a script, a window)
            --game            also errors and warnings from the game's own log in the folder (client*.log);
            --game=WORDS      or its lines with these words (a pattern, for example "LogDeclareRecipe|LogSpawn")

Reads actions.jsonl and sent.jsonl of the decode log (ds/decode_log.py). A run from before that log has only events.txt:
then the story has the keys, the clicks and the server's own lines, and not what arrived. Nothing is written."""
import argparse
import calendar
import datetime
import json
import re
import sys
import time
from pathlib import Path

NEXT = 2.0                       # what comes so many seconds after a key belongs to it, unless another key came in between
DULL = re.compile(r"^\[(M\d|INPUT|BODY|CLICK|HEIGHT)|repeats are counted")


def lines_of(folder: Path, name: str):
    """All parts of one file, oldest first. -> (the first line's head, the records)"""
    def number(path):
        middle = path.name.split(".")[1]
        return int(middle) if middle.isdigit() else 10 ** 9
    head, out = {}, []
    for path in sorted(folder.glob(f"{name}*.jsonl"), key=number):
        if path.name.split(".")[0] != name:
            continue
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                record = json.loads(line)
            except ValueError:
                continue                         # the last line of a server that was killed
            if "started" in record:
                head = head or record
            else:
                out.append(record)
    return head, out


def words(server_line: str) -> str:
    m = re.match(r"\[(\w+)\] (.*)", server_line)
    return f"{m[1].lower()}: {m[2]}" if m else server_line


def from_decode_log(folder: Path):
    """-> (when it began, [(seconds, kind, short text, long text, number of the message sent or None)], {number: answer})"""
    head, actions = lines_of(folder, "actions")
    _, sent = lines_of(folder, "sent")
    events, answers = [], {}
    # What came of one message of the game has the same number; the key in it stands in front of what the server did.
    handled = {}
    for r in actions:
        if "received" in r:
            handled[r["received"]] = min(r["t"], handled.get(r["received"], 1e9))
    for r in sorted(actions, key=lambda r: (handled.get(r.get("received"), r["t"]), "server" in r)):
        t = handled.get(r.get("received"), r["t"])
        if "press" in r:
            keys = " + ".join(k or n for k, n in zip(r["keys"], r["press"]))
            events.append((t, "do", f"{keys} pressed ({', '.join(r['press'])})", "", None))
        elif "release" in r:
            events.append((t, "more", f"{', '.join(r['release'])} let go", "", None))
        elif "walk" in r:
            events.append((t, "do" if r["walk"] != "stands" else "more", f"walks {r['walk']}" if r["walk"] != "stands" else "stands", "", None))
        elif "click" in r:
            extra = f", exit {r['exit']}" if "exit" in r else ""
            values = "".join(f", {k} {json.dumps(r[k], ensure_ascii=False)}" for k in ("texts", "value") if k in r)
            events.append((t, "do", f"click {r['what']} on {r['on']}", extra + values, None))
        elif "server" in r:
            events.append((t, "dull" if DULL.search(r["server"]) and not r.get("level") else "server",
                           words(r["server"]) + (f" ({r['level']})" if r.get("level") else ""), "", None))
        elif "game" in r:
            events.append((t, "do", r["game"], "", None))
    for r in sent:
        t = r["t"]
        if "answer_to" in r:
            answers.setdefault(r["answer_to"], {}).update(arrived=r["arrived"], after_ms=r.get("after_ms"))
        elif "taken_in" in r:
            answers.setdefault(r["taken_in"], {})["taken"] = r["after_ms"]
        elif r["kind"] != "world":
            events.append((t, "sent", f"{r['kind']} sent", f" {json.dumps(r.get('args', {}), ensure_ascii=False)}, {r['bits']} bits", r["n"]))
        else:
            short, long = [], []
            if r.get("new"):
                short.append(f"{len(r['new'])} new entities")
                long.append(f"new entities {r['new']}")
            if r.get("gone"):
                short.append(f"entity {', '.join(map(str, r['gone']))} gone")
            for s in r.get("scripts", ()):
                who = "" if s["entity"] == 3 else f" of entity {s['entity']}"
                for c in s["changed"]:
                    what = list(c.get("values", {}))[:4] + (["..."] if len(c.get("values", {})) > 4 else [])
                    what += [f"{len(c[w])} state{'s' * (len(c[w]) != 1)} {w}" for w in ("on", "off") if w in c]
                    short.append(f"{c['script']}{who}{' starts' if c.get('new') else ' again' if c.get('again after a loss') else ''} ({', '.join(what) or 'nothing set'})")
                    long.append(f"{c['script']}{who}: " + json.dumps({k: v for k, v in c.items() if k not in ("script", "instance")}, ensure_ascii=False))
                if s.get("stopped"):
                    short.append(f"{', '.join(s['stopped'])}{who} stopped")
            if short:
                if len(short) > 6:
                    short = short[:6] + [f"and {len(short) - 6} more"]
                events.append((t, "sent", f"message {r['n']}: " + ", ".join(short), "\n             " + "\n             ".join(long), r["n"]))
    return head.get("started"), sorted(events, key=lambda e: e[0]), answers


def from_events_txt(folder: Path):
    """The story of an older run, from the server's own lines."""
    events, held, began, first, last = [], set(), None, None, 0.0
    day = re.search(r"(\d{8})-(\d{6})", folder.name)
    for line in (folder / "events.txt").read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"(\d\d):(\d\d):(\d\d\.\d+) (?:ds\.[\w.]+: )?(.*)", line)
        if not m or m[4].startswith(("RX #", "TX #")):
            continue
        t = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
        first = t if first is None else first
        t = round(t - first + (86400 if t < first - 1 else 0), 3)
        text = m[4]
        if text.startswith("[INPUT] decoded"):
            named = re.search(r"buttons [\d,]+ \(([^)]*)\)", text)
            now = set(named[1].split(", ")) if named else set()
            new = sorted(now - held)
            held = now
            if new:
                events.append((t, "do", f"{', '.join(new)} pressed", "", None))
            continue
        if text.startswith("[CLICK]"):
            events.append((t, "do", "click " + text[8:], "", None))
            continue
        events.append((t, "dull" if DULL.search(text) or not text.startswith("[") else "server", words(text), "", None))
    if day and first is not None:
        began = time.mktime(time.strptime(day[1], "%Y%m%d")) + first
    return began, events, {}


def from_the_game(folder: Path, began: float, pattern: str):
    """Lines of the game's own log. Its clock is UTC, on the same PC."""
    want, out, seen = re.compile(pattern, re.I), [], {}
    for path in folder.glob("client*.log"):
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                m = re.match(r"\[(\d{4})\.(\d\d)\.(\d\d)-(\d\d)\.(\d\d)\.(\d\d):(\d{3})\]\[ *\d+\](.*)", line)
                if not m or not want.search(m[8]):
                    continue
                kind = re.sub(r"[0-9a-f]{4,}|\d+", "#", m[8])[:90]
                seen[kind] = seen.get(kind, 0) + 1
                if seen[kind] > 5:
                    continue
                t = calendar.timegm(datetime.datetime(*map(int, m.groups()[:6])).timetuple()) + int(m[7]) / 1000 - began
                out.append((round(t, 3), "game", f"the game says: {m[8].strip()[:220]}", "", None))
    return out


def answered(number, answers, world=True) -> str:
    a = answers.get(number) or {}
    if a.get("arrived") is False:
        return "LOST on the way"
    if not a or not world:                       # that a call arrived is the ordinary case
        return ""
    return f"the game worked on it after {a['taken']} ms" if "taken" in a else f"it reached the game after {a.get('after_ms', '?')} ms"


def stories(events, answers):
    """[(seconds, [steps])]: a key or click with what followed from it, and everything else on its own."""
    out, open_until, steps = [], -1.0, None
    for t, kind, short, _, number in events:
        if kind == "do":
            steps, open_until = [short], t + NEXT
            out.append((t, steps))
            continue
        if kind in ("dull", "more"):
            continue
        came = answered(number, answers, short.startswith("message"))
        said = [short] + ([came] if came else [])
        if kind != "game" and steps is not None and t <= open_until and len(steps) < 14:
            steps += said
        else:
            out.append((t, said))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", nargs="?")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--from", dest="start", type=float, default=-1e9)
    ap.add_argument("--to", type=float, default=1e9)
    ap.add_argument("--only", default="")
    ap.add_argument("--game", nargs="?", const=r"Error:|Warning:", default="")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    folder = Path(args.folder) if args.folder else max((Path(__file__).resolve().parents[1] / "logs").glob("respond-*"), key=lambda p: p.name)
    new = (folder / "actions.jsonl").exists() or (folder / "actions.1.jsonl").exists()
    began, events, answers = (from_decode_log if new else from_events_txt)(folder)
    if args.game and began:
        events = sorted(events + from_the_game(folder, began, args.game), key=lambda e: e[0])
    print(f"{folder}{'' if new else '  (no decode log: from events.txt)'}")
    if args.all:
        rows = [(t, [f"{short}{long}" + (f" -> {answered(n, answers)}" if answered(n, answers) else "")]) for t, _, short, long, n in events]
    else:
        rows = stories(events, answers)
    for t, steps in rows:
        text = " -> ".join(steps)
        if args.start <= t <= args.to and args.only.lower() in text.lower():
            print(f"{t:8.1f} s  {text}")


if __name__ == "__main__":
    main()
