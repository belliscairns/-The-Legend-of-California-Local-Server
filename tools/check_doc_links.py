"""Check the documents under project-status/: every relative markdown link must point at a file or folder that
exists, and every repository path written in backticks (project-status/..., emulator_out/..., alta-local-server/...)
should exist too. Read-only.
Usage (from the repository root):  python alta-local-server/tools/check_doc_links.py [folder ...]
Exit code 1 when a markdown link is broken; path mentions that do not exist are listed as warnings only."""
import os, posixpath, re, sys
from urllib.parse import unquote

LINK = re.compile(r'\]\((<[^>\n]+>|[^)\s]+)(?:\s+"[^"\n]*")?\)')
TICK = re.compile(r'`((?:project-status|emulator_out|alta-local-server)/[^`\s*<>|]+)`')
MAP_FILE = "project-status/01-status-and-next-steps/document_map.json"


def known_old_paths():
    """Old document paths (and their folders) from the 21 December 2026 move: naming one is not an error."""
    import json
    if not os.path.exists(MAP_FILE):
        return set()
    old = set(json.load(open(MAP_FILE, encoding="utf-8")))
    return {o.lower() for o in old} | {posixpath.dirname(o).lower() for o in old}


def check(folder):
    broken, warn, n = [], [], 0
    old = known_old_paths()
    for root, dirs, files in os.walk(folder):
        for f in files:
            if not f.lower().endswith(".md"):
                continue
            p = (root + "/" + f).replace("\\", "/")
            text = open(p, encoding="utf-8", errors="replace").read()
            in_code = False
            for ln, line in enumerate(text.split("\n"), 1):
                if line.lstrip().startswith("```"):
                    in_code = not in_code
                if in_code:
                    continue
                for m in LINK.finditer(line):
                    t = m.group(1)
                    t = t[1:-1] if t.startswith("<") else t
                    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:", t) or t.startswith("#"):
                        continue
                    path = unquote(t.split("#")[0])
                    if not path or ("/" not in path and "." not in path):
                        continue                      # not a path (code such as f](x))
                    n += 1
                    if not os.path.exists(posixpath.normpath(posixpath.join(posixpath.dirname(p), path))):
                        broken.append((p, ln, t))
                for m in TICK.finditer(line):
                    t = m.group(1).rstrip(".,;:)")
                    t = re.sub(r":\d+(-\d+)?$", "", t)
                    if any(c in t for c in "*{}$%") or "..." in t or "…" in t:
                        continue
                    if not os.path.exists(t) and t.rstrip("/").lower() not in old:
                        warn.append((p, ln, t))
    return n, broken, warn


if __name__ == "__main__":
    folders = sys.argv[1:] or ["project-status"]
    total, bad = 0, 0
    for folder in folders:
        n, broken, warn = check(folder)
        total += n
        bad += len(broken)
        for p, ln, t in broken:
            print(f"BROKEN LINK  {p}:{ln}  ->  {t}")
        for p, ln, t in warn:
            print(f"path not found (warning)  {p}:{ln}  `{t}`")
    print(f"{total} relative links checked, {bad} broken")
    sys.exit(1 if bad else 0)
