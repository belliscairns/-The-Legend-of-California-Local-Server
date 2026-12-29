"""Builds project-status/CHECKLIST.md from the twelve area tables in project-status/14-feature-checklist/ and
refreshes the count table in that folder's README.md. Run it after every change of a table:
    python tools/build_checklist.py            (from alta-local-server)
    python tools/build_checklist.py --check    only looks for faults in the tables, writes nothing
It reads and writes documents only: no game, no server."""
import re, sys, os, collections, datetime

_paths = [a for a in sys.argv[1:] if not a.startswith("--")]
ROOT = _paths[0] if _paths else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "project-status")
CHECK = "--check" in sys.argv
FOLDER = os.path.join(ROOT, "14-feature-checklist")
STATUS = ["PLAYED", "SEEN", "BUILT-ON", "BUILT-OFF", "PARTIAL", "STAND-IN", "MISSING", "GAME-SIDE", "OUT-OF-SCOPE", "UNKNOWN"]
PROBLEM = ["BUG", "RISK", "GAP", "UNSURE"]
THOUGHT = ["NEXT", "IDEA", "DECISION"]
MEANING = {
    "PLAYED": "the owner played it in the real game through the Local tab and it worked",
    "SEEN": "seen working in the real game in a hidden direct test run (a picture or the game's own log), not yet played by the owner",
    "BUILT-ON": "in the server and switched on in the owner's start file; proven by offline tests only, nobody has looked at it in the game",
    "BUILT-OFF": "in the server behind a switch that is off; proven by offline tests only",
    "PARTIAL": "a part of the feature works, a named part does not",
    "STAND-IN": "our own substitute does the job; it is not the game's own way",
    "MISSING": "the game has it and our server does nothing for it",
    "GAME-SIDE": "the player's own game does it by itself; the server has nothing to do",
    "OUT-OF-SCOPE": "left out on purpose (needs live services, many players, or is against a rule of the project)",
    "UNKNOWN": "nobody could establish what the game does or whether ours works",
}


def cells(line):
    parts = re.split(r"(?<!\\)\|", line.strip())
    return [p.strip() for p in parts[1:-1]]


def links(text):
    """A link that is right from the area file's folder, made right from the folder above it."""
    text = re.sub(r"\]\((?!https?:|#|\.\./)([^)]+)\)", r"](14-feature-checklist/\1)", text)
    return re.sub(r"\]\(\.\./", "](", text)


def tagged(text, tags):
    """[(tag, sentence)] for each tag of `tags` in a cell."""
    out = []
    for m in re.finditer(r"\[(%s)\]\s*(.*?)(?=\s*\[(?:%s)\]|$)" % ("|".join(tags), "|".join(PROBLEM + THOUGHT)), text):
        out.append((m.group(1), m.group(2).strip()))
    return out


areas, faults = [], []
for name in sorted(f for f in os.listdir(FOLDER) if re.match(r"\d\d-.*\.md$", f)):
    text = open(os.path.join(FOLDER, name), encoding="utf-8").read()
    title = re.match(r"#\s*(.*)", text).group(1).strip()
    rows, seen_header = [], False
    for n, line in enumerate(text.split("\n"), 1):
        if not line.startswith("|"):
            continue
        c = cells(line)
        if c and c[0] == "Feature":
            seen_header = True
            continue
        if not seen_header or (c and set(c[0]) <= set("-: ")):
            continue
        if len(c) != 7:
            faults.append(f"{name}:{n}: {len(c)} cells"); continue
        st = re.findall(r"\[([A-Z-]+)\]", c[2])
        if len(st) != 1 or st[0] not in STATUS:
            faults.append(f"{name}:{n}: status cell {c[2]!r}"); continue
        if "\n" in line or not c[0]:
            faults.append(f"{name}:{n}: empty feature")
        rows.append({"feature": c[0], "status": st[0], "server": c[3], "issues": links(c[5]), "notes": links(c[6]), "bugs": tagged(links(c[5]), PROBLEM), "thoughts": tagged(links(c[6]), THOUGHT),
                     "swarm12": "SWARM12" in c[6]})
    areas.append((name, title, rows))

names = collections.Counter(r["feature"].lower() for _, _, rows in areas for r in rows)
for k, v in names.items():
    if v > 1:
        faults.append(f"feature named {v} times: {k}")
if faults:
    print("FAULTS:", len(faults))
    for f in faults[:40]:
        print("  ", f)
total = sum(len(r) for _, _, r in areas)
count = lambda rows: collections.Counter(r["status"] for r in rows)
print("rows", total, dict(count([r for _, _, rows in areas for r in rows])))
if CHECK:
    sys.exit(1 if faults else 0)

_day = datetime.date.today()
today = f"{_day.day} {_day:%B %Y}"
L = []
A = L.append
A("# Feature checklist: every known feature of the game and where our server stands")
A("")
A(f"State: {today}. {total} features in twelve areas. One line for each feature: its status, every known bug and possible issue, and the thoughts about it, all tagged. "
  "What the real game does, what our server does (module and switch) and the evidence are in the feature's full row, in the area file linked at each heading, "
  "in the folder [14-feature-checklist/](14-feature-checklist/README.md). The big picture is in [OVERVIEW.md](OVERVIEW.md); the shortest way in is [README.md](README.md).")
A("")
A("This page is built by a script from the tables in the area files. To change a feature's line, change its row in the area file; never edit this page by hand.")
A("")
A("## How to read a line")
A("")
A("Each feature has exactly one **status**:")
A("")
A("| Status | Meaning |")
A("|---|---|")
for s in STATUS:
    A(f"| `[{s}]` | {MEANING[s][0].upper() + MEANING[s][1:]}. |")
A("")
A("The column **Bugs and possible issues**: `[BUG]` a known fault; `[RISK]` something that may go wrong; "
  "`[GAP]` a part the real game has and ours has not; `[UNSURE]` a doubt about a fact. The column **Thoughts**: `[NEXT]` a concrete next step; `[IDEA]` a thought not yet decided; "
  "`[DECISION]` a choice, made or waiting for the owner. `SWARM12` marks a feature that swarm 12 (25 December 2026) built or changed.")
A("")
A("Strength of proof, from strongest to weakest: PLAYED, SEEN, BUILT-ON, BUILT-OFF. A hidden direct test is not a join through the game's Local tab, so SEEN never means the owner played it.")
A("")
A("## Totals")
A("")
A("| Area | Features | " + " | ".join(STATUS) + " |")
A("|---|---|" + "---|" * len(STATUS))
for name, title, rows in areas:
    c = count(rows)
    A(f"| [{title}](14-feature-checklist/{name}) | {len(rows)} | " + " | ".join(str(c.get(s, 0)) for s in STATUS) + " |")
c = count([r for _, _, rows in areas for r in rows])
A(f"| **All** | **{total}** | " + " | ".join(f"**{c.get(s, 0)}**" for s in STATUS) + " |")
A("")
works = c["PLAYED"] + c["SEEN"]
A(f"In words: {works} features are proven in the real game (PLAYED or SEEN), {c['BUILT-ON'] + c['BUILT-OFF']} are built and proven offline only, "
  f"{c['PARTIAL'] + c['STAND-IN']} work in part or by a stand-in, {c['MISSING']} are missing, and {c['GAME-SIDE'] + c['OUT-OF-SCOPE'] + c['UNKNOWN']} are the game's own business, left out on purpose, or not established.")
A("")

REPAIRED = re.compile(r"\b(repaired|fixed) (on )?\d|\b(is|was|were|now|since) (repaired|fixed)\b|^(repaired|fixed)\b", re.I)
bugs = [(name, r, t) for name, title, rows in areas for r in rows for tag, t in r["bugs"] if tag == "BUG"]
fixed = [b for b in bugs if REPAIRED.search(b[2]) and not re.search(r"\bnot (yet )?(repaired|fixed)\b", b[2], re.I)]
still = [b for b in bugs if b not in fixed]
for heading, words, chosen in (("Known bugs", "Every remark tagged `[BUG]` that is not marked as repaired", still),
                               ("Repaired, not yet looked at in the game", "Remarks tagged `[BUG]` that say a repair was made", fixed)):
    if not chosen:
        continue
    A(f"## {heading}")
    A("")
    A(f"{words}: {len(chosen)}. The feature's full row is in the area file.")
    A("")
    for name, title, rows in areas:
        mine = [(r, t) for n, r, t in chosen if n == name]
        if not mine:
            continue
        A(f"**{title}** ([file](14-feature-checklist/{name}))")
        A("")
        for r, t in mine:
            A(f"- **{r['feature']}** `[{r['status']}]`: {t}")
        A("")

A("## Decisions")
A("")
dec = [(name, title, r, t) for name, title, rows in areas for r in rows for tag, t in r["thoughts"] if tag == "DECISION"]
A(f"Every remark tagged `[DECISION]`, {len(dec)} in all: choices that were made (they say so) and choices that wait for the owner.")
A("")
for name, title, rows in areas:
    mine = [(r, t) for n, _, r, t in dec if n == name]
    if not mine:
        continue
    A(f"**{title}** ([file](14-feature-checklist/{name}))")
    A("")
    for r, t in mine:
        A(f"- **{r['feature']}** `[{r['status']}]`: {t}")
    A("")

A("## The list, area by area")
A("")
for name, title, rows in areas:
    c = count(rows)
    A(f"### {title}")
    A("")
    A(f"Full rows: [14-feature-checklist/{name}](14-feature-checklist/{name}). {len(rows)} features: " + ", ".join(f"{c[s]} {s}" for s in STATUS if c.get(s)) + ".")
    A("")
    A("| Feature | Status | Bugs and possible issues | Thoughts |")
    A("|---|---|---|---|")
    for r in rows:
        A(f"| {r['feature']} | `[{r['status']}]` | {r['issues']} | {r['notes']} |")
    A("")
open(os.path.join(ROOT, "CHECKLIST.md"), "w", encoding="utf-8", newline="\n").write("\n".join(L))

# the count table of the folder's own guide
p = os.path.join(FOLDER, "README.md")
t = open(p, encoding="utf-8").read()
table = ["| File | Rows | " + " | ".join(STATUS) + " |", "|---|---|" + "---|" * len(STATUS)]
for name, title, rows in areas:
    c = count(rows)
    table.append(f"| [{name}]({name}) | {len(rows)} | " + " | ".join(str(c.get(s, 0)) for s in STATUS) + " |")
c = count([r for _, _, rows in areas for r in rows])
table.append(f"| All twelve | {total} | " + " | ".join(str(c.get(s, 0)) for s in STATUS) + " |")
new, n = re.subn(r"\| File \| Rows \|.*?\n(?:\|.*\n)+", "\n".join(table) + "\n", t, count=1)
s12 = sum(r["swarm12"] for _, _, rows in areas for r in rows)
new = re.sub(r"\d[\d,]* rows in all\. \d+ of them carry the word SWARM12", f"{total} rows in all. {s12} of them carry the word SWARM12", new)
if n:
    open(p, "w", encoding="utf-8", newline="\n").write(new)
print("wrote CHECKLIST.md,", len(L), "lines; bugs", len(still), "repaired", len(fixed), "decisions", len(dec), "| README table", "refreshed" if n else "NOT FOUND")
