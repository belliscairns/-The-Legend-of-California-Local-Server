"""Makes data/sounds.json from what the script reader and lists.py wrote down (READ, the game's own files):
  names      every sound event of the game: short name -> path
  creatures  recipe -> the sounds of its DR_CritterAudioControl (Death, Pain, AggroStart, ...), with what it inherits
  weapons    recipe -> its STU_WeaponSounds (Equip, DryFire, ...), with what it inherits
Usage: python tools/make_sounds.py <reader/out/all_DCR.txt> <audio_assets.txt> <wwise_events.txt>"""
import json
import re
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "sounds.json"
CREATURE = ("AggroStart", "AlertStart", "CombatStart", "Death", "FleeScream", "Pain")
WEAPON = ("Equip", "DryFire", "ADSIntro", "ADSOutro", "FiringPlayer", "FiringWeapon")


def make(recipes: str, lists: list) -> dict:
    names = {}
    for text in lists:
        for line in text.splitlines():
            _number, _, path = line.partition("\t")
            if path:
                # The number of a sound is made of its letters, capitals and all. The list of files says VO/Npc, the running game
                # and the scripts say VO/NPC (MEASURED: only that number is in its memory).
                names[path.rsplit("/", 1)[1]] = path.replace("/VO/Npc/", "/VO/NPC/")
    base, own_c, own_w = {}, {}, {}
    for block in re.split(r"^#### ", recipes, flags=re.M)[1:]:
        me = block.split(None, 1)[0]
        got = re.search(r"^built on: (\w+)", block, re.M)
        base[me] = got[1] if got else ""
        at = re.search(r"^( *)ITF_ICritterAudioControl\n((?:\1 +.*\n)*)", block, re.M)
        if at:
            own_c[me] = {k: v for k, v in re.findall(r"^ *(\w+): (Play_\w+|AAE_\w+)$", at[2], re.M) if k in CREATURE}
        at = re.search(r"Sounds: STU_WeaponSounds\{(.*)\}", block)
        if at:
            own_w[me] = {k: re.search(r"(AAE_\w+)", v)[1] for k, v in re.findall(r"(\w+)=([^,}]+)", at[1])
                         if k in WEAPON and "AAE_" in v}

    def whole(own: dict) -> dict:
        out = {}
        for me in base:
            chain, at = [], me
            while at and at not in chain:
                chain.append(at)
                at = base.get(at, "")
            row = {}
            for one in reversed(chain):
                row.update(own.get(one, {}))
            row = {k: v for k, v in row.items() if v in names}
            if row:
                out[me] = row
        return out
    return {"names": dict(sorted(names.items())), "creatures": whole(own_c), "weapons": whole(own_w)}


if __name__ == "__main__":
    texts = [Path(p).read_text(encoding="utf-8", errors="replace") for p in sys.argv[1:4]]
    made = make(texts[0], texts[1:])
    OUT.write_text(json.dumps(made, indent=0), encoding="ascii", newline="\n")
    print({k: len(v) for k, v in made.items()})
