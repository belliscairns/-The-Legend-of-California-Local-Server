"""Everything the game sends and everything the server sends, decoded, in files one can read afterwards.

Setting ALTA_DECODE: "all" (what the launcher ds.play uses) or "off". In the run's folder:

    received.jsonl      one line per message of the game: time, channel, kind, what is in it, what the server did
    sent.jsonl          one line per message of the server: calls, and the world messages with their scripts by name, the
                        states and variables that changed, the size; and one line for what arrived or was lost
    actions.jsonl       keys by name, clicks with the script and state they belong to, the server's own log lines
    entities.jsonl      what is in the world, every ten seconds: only what is new, moved or gone since the last time
    decode_summary.txt  counts, unknown things, errors, what never arrived; written again every ten seconds

tools/story.py prints them as a story. Times are seconds since the start of the log (first line of each file).

Texts that come from the player are never written: names, ids, tokens, chat, what is typed into a window. They become
"<text, 12 characters>". The raw bytes of a run are in captures/ as before.

The world loop only puts what it has in a queue (a few hundredths of a millisecond). A thread of its own does the reading,
the names, the comparing and the writing. When it cannot keep up lines are left out, and the summary says how many.
A file that is full (ALTA_DECODE_MB, 20) is closed as received.1.jsonl and so on; the first part and the last KEEP_PARTS
stay. The names come from data/decode_names.json (emulator_out/swarm2/decode-log/tools/make_names.py); without that
file there are only numbers."""
from __future__ import annotations

import collections
import json
import logging
import os
import re
import struct
import threading
import time
from pathlib import Path

from .unreal import actor, bunch, control, rpc_table
from .unreal.bitio import BitReader
from .world import input_actions, sim
from . import switches

NAMES_FILE = Path(__file__).resolve().parents[1] / "data" / "decode_names.json"
KEEP_PARTS = 4
MOST_WAITING = 20_000                   # lines in the queue; at 100 a second that is three minutes
PAUSE = 0.1                             # seconds between two rounds of the writing thread
SNAPSHOT_SECONDS = 10.0
ANGLE = 360.0 / 65536.0
MODES = ("Remote", "Viewed", "Simulated", "mode 3")
CONTROL_NAMES = {v: k[4:] for k, v in vars(control).items() if k.startswith("NMT_")}


def wanted(default: str = "off") -> bool:
    return switches.on("ALTA_DECODE", default, other=True)


def hidden(text: str) -> str:
    return f"<text, {len(text)} characters>" if text else ""


def without_texts(value):
    """A value the game sent, with every text in it hidden."""
    if isinstance(value, str):
        return hidden(value)
    if isinstance(value, dict):
        return {k: without_texts(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [without_texts(v) for v in value]
    return round(value, 4) if isinstance(value, float) else value


# The folder of the Windows user holds a name too, and paths are in the server's lines before the game has told any name.
# Written with one backslash, with two (in an error) or with slashes.
HOME = re.compile(r"[\\/]+".join(re.escape(part.strip("\\/")) for part in Path.home().parts), re.I)


class Names:
    """Numbers to names. What has no name keeps its number."""

    def __init__(self, path=NAMES_FILE) -> None:
        self.assets, self.scripts = {}, {}
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            self.assets = {int(k): v for k, v in data["assets"].items()}
            self.scripts = {int(k): v for k, v in data["scripts"].items()}
        except (OSError, ValueError, KeyError):
            pass

    def asset(self, netid: int) -> str:
        return self.assets.get(netid) or (self.script(netid) if netid in self.scripts else f"asset {netid}")

    def script(self, netid: int) -> str:
        return (self.scripts.get(netid) or {}).get("name") or f"script {netid}"

    def state(self, netid: int, number: int) -> str:
        states = (self.scripts.get(netid) or {}).get("states") or ()
        return f"{number} {states[number]}" if 0 <= number < len(states) else str(number)

    def variable(self, netid: int, mode: int, member: int) -> str:
        names = ((self.scripts.get(netid) or {}).get("vars") or ((), (), ()))[mode if mode < 3 else 0]
        return names[member] if 0 <= member < len(names) else f"variable {member}"

    def bits(self, netid: int, value: int) -> list[str]:
        """The states whose branch bits are set in `value`. A state with several bits: which of them."""
        out, table = [], (self.scripts.get(netid) or {}).get("bits") or ()
        for first, count, number in table:
            part = value >> first & (1 << count) - 1
            value &= ~(((1 << count) - 1) << first)
            if part:
                which = ",".join(str(i) for i in range(count) if part >> i & 1) if count > 1 else ""
                out.append(self.state(netid, number) + (f" [{which} of {count}]" if which else ""))
        return out + [f"bit {i}" for i in range(value.bit_length()) if value >> i & 1]


# --- the parameters of a call ------------------------------------------------------------------------------------
def _float(r):
    return round(struct.unpack("<f", struct.pack("<I", r.read_bits(32)))[0], 4)


def _double(r):
    return round(struct.unpack("<d", struct.pack("<2I", r.read_bits(32), r.read_bits(32)))[0], 2)


def _signed32(r):
    v = r.read_bits(32)
    return v - (1 << 32) if v >> 31 else v


def _u64(r):
    return r.read_bits(32) | r.read_bits(32) << 32


def _name(r):
    index, name = bunch.read_fname(r)
    return name or f"name {index}"


def _setting(r):
    """FAltaDeclareScriptSettingSavedValueCompressed (rpc_table.py: the layout is INFERRED, no recording has one)."""
    asset, kind = _u64(r), r.read_bits(rpc_table.SETTING_ENUM_BITS)
    number, flag, enum = _float(r), bool(r.read_bit()), _u64(r)
    return {"setting": f"{asset:016x}", rpc_table.SETTING_TYPES.get(kind, "value"): {0: number, 1: flag}.get(kind, f"{enum:016x}")}


def _world_params(r):
    out = {"Seed": r.read_uint32(), "PostGenerationSeed": _signed32(r), "FilterPOISpawnRadius": _float(r),
           "FilterPOIFromLocation": [_double(r) for _ in range(3)], "NetIdDictionaryHash": f"{r.read_uint32():08x}",
           "PvP area": _float(r)}
    out["PvP weights"] = [_float(r) for _ in range(r.read_bits(16))]
    out["bFullPvP"] = bool(r.read_bit())
    return out


READERS = {"Str": bunch._read_fstring, "Int": _signed32, "UInt32": lambda r: r.read_uint32(), "UInt64": _u64,
           "Byte": lambda r: r.read_bits(8), "Float": _float, "Name": _name,
           "FVector": lambda r: [_double(r) for _ in range(3)], "FVector3f": lambda r: [_float(r) for _ in range(3)],
           "FVector2f": lambda r: [_float(r) for _ in range(2)],
           "FRotator": lambda r: [round(r.read_bits(16) * ANGLE, 2) if r.read_bit() else 0.0 for _ in range(3)],
           "FAltaDeclareScriptSettingSavedValueCompressed": _setting, "FAltaWorldCreationParams": _world_params}


def read_call(call) -> tuple[str, dict, int, str]:
    """-> (name, parameters, bits left over, what is wrong). Texts in it are still in the clear.
    Every parameter but a Bool has a "was sent" bit in front; one that was not sent is left out."""
    if not 0 <= call.rep_index < len(rpc_table.TABLE):
        return f"call {call.rep_index}", {}, call.param_bits, "not in the table of calls"
    entry = rpc_table.TABLE[call.rep_index]
    if entry.kind != "function":
        return entry.name, {}, call.param_bits, "a property, not a call"
    r, out = BitReader(call.params, call.param_bits), {}
    try:
        for name, kind, _way in entry.params:
            if kind == "Bool":
                if r.bits_left:
                    out[name] = bool(r.read_bit())
                continue
            if not r.bits_left or not r.read_bit():
                continue
            many = re.fullmatch(r"Array<(\w+)>", kind)
            read = READERS.get(many[1] if many else kind)
            if read is None:
                return entry.name, out, r.bits_left, f"{name} is a {kind}, which is not read here"
            out[name] = [read(r) for _ in range(r.read_bits(16))] if many else read(r)
    except (EOFError, ValueError, struct.error) as ex:
        return entry.name, out, r.bits_left, f"{type(ex).__name__}: {ex}"
    return entry.name, out, r.bits_left, "bits left over" if r.bits_left else ""


# --- variable values ---------------------------------------------------------------------------------------------
class Values:
    def __init__(self, names: Names) -> None:
        self.names = names

    def node(self, entity, instance, node, running) -> str:
        netid = (running.get(entity) or {}).get(instance, (None,))[0]
        if netid is None:
            return f"entity {entity}, script instance {instance}, state {node}"
        return f"entity {entity}, {self.names.script(netid)} ({instance}), state {self.names.state(netid, node)}"

    def plain(self, v, running, deep: int = 0):
        """A variable value of the server (see the write_delta classes) as something JSON knows."""
        if v is None or isinstance(v, (bool, int, str)):
            return v
        if isinstance(v, float):
            return int(v) if v == int(v) and abs(v) < 1e15 else round(v, 4)
        if deep > 8:
            return "..."
        if isinstance(v, (list, tuple)):
            return [self.plain(x, running, deep + 1) for x in v[:40]] + ([f"and {len(v) - 40} more"] if len(v) > 40 else [])
        kind, have = type(v).__name__, dict(vars(v)) if hasattr(v, "__dict__") else {}
        if kind == "EntityRef":
            return f"entity {v.entity_id}"
        if kind == "AssetRef":
            return self.names.asset(v.netid)
        if kind == "NodeHandle":
            return self.node(v.entity, v.instance, v.node, running)
        if kind == "FunctionRef":
            return "function of " + self.node(*v.numbers[:3], running)
        if kind == "Text":
            text = sim.netid_for_index(v.number)         # one of the game's own words, not of the player
            return text if isinstance(text, str) else f"text {v.number}"
        if kind == "StructValue":
            return {f"struct {v.type_id}": {str(k): self.names.asset(n) for k, n in v.assets.items()}}
        if kind == "StructOf":
            return {f"struct {v.type_id}": {str(k): self.plain(x, running, deep + 1) for k, x in v.values.items()}}
        if kind == "AssetMap":
            return {self.names.asset(k): self.plain(x, running, deep + 1) for k, x in list(v.values.items())[:60]}
        if kind == "SlotMap":
            return {str(k): self.plain(x, running, deep + 1) for k, x in list(v.slots.items())[:60]}
        if len(have) == 1:                               # ListOf, Optional_, AnyValue, WholeNumber, BigNumber, _Box
            return self.plain(next(iter(have.values())), running, deep + 1)
        return {kind: {k: self.plain(x, running, deep + 1) for k, x in have.items()}} if have else kind


# --- the files ---------------------------------------------------------------------------------------------------
class Part:
    """One of the files: lines in it, a new part when it is full, the oldest parts but the first dropped."""

    def __init__(self, folder: Path, name: str, limit: int, head: dict) -> None:
        self.folder, self.name, self.limit, self.head = folder, name, limit, head
        self.parts = self.dropped = self.size = self.lines = 0
        self.waiting: list[str] = []
        self.file = None

    def add(self, record: dict) -> None:
        self.waiting.append(json.dumps(record, separators=(",", ":"), ensure_ascii=False, default=str))
        self.lines += 1

    def flush(self) -> None:
        if not self.waiting:
            return
        if self.file is None:
            self.file = open(self.folder / f"{self.name}.jsonl", "a", encoding="utf-8", errors="backslashreplace", newline="\n")
            self.size = self.file.tell()
            if not self.size:
                self.size += self.file.write(json.dumps(dict(self.head, part=self.parts + 1)) + "\n")
        text = "\n".join(self.waiting) + "\n"
        self.waiting = []
        self.size += self.file.write(text)               # letters, not bytes: near enough for a limit
        self.file.flush()
        if self.size >= self.limit:
            self.file.close()
            self.file, self.parts = None, self.parts + 1
            os.replace(self.folder / f"{self.name}.jsonl", self.folder / f"{self.name}.{self.parts}.jsonl")
            old = self.parts - KEEP_PARTS
            if old > 1:
                os.unlink(self.folder / f"{self.name}.{old}.jsonl")
                self.dropped += 1

    def close(self) -> None:
        self.flush()
        if self.file is not None:
            self.file.close()
            self.file = None


class DecodeLog(logging.Handler):
    """The queue, the thread and the files. The methods without a _ are called by the server and only take notes."""

    def __init__(self, folder, names: Names | None = None, limit: int | None = None) -> None:
        super().__init__(logging.INFO)
        self.folder, self.began = Path(folder), time.time()
        self.names = names or Names()
        self.values = Values(self.names)
        limit = limit or int(float(switches.text("ALTA_DECODE_MB", "20")) * 1_000_000)
        head = {"log of": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.began)), "started": round(self.began, 3)}
        self.files = {n: Part(self.folder, n, limit, dict(head, file=n)) for n in ("received", "sent", "actions", "entities")}
        # of the loop
        self.queue: collections.deque = collections.deque()
        self.dropped = 0
        self.received = self.out = 0                     # the numbers of the messages
        self.handling = 0                                # the message of the game that is being handled, or 0
        self.did: list[str] = []
        self.sent_now: list[int] = []
        self.later: list[tuple] = []                     # what the server says about that message (see note)
        self.loop_seconds = 0.0                          # what the server's own loop spent here
        self.thread_seconds = 0.0                        # and the thread that writes
        # of the thread
        self.kinds = {"from the game": collections.Counter(), "to the game": collections.Counter()}
        self.scripts_sent: collections.Counter = collections.Counter()
        self.clicked: collections.Counter = collections.Counter()
        self.pressed: collections.Counter = collections.Counter()
        self.trouble: dict[str, list] = {}               # kind -> [count, first example, its time]
        self.odd: dict[str, list] = {}                   # what this log could not name or read: the same
        self.answers: collections.Counter = collections.Counter()
        self.trips: list[float] = []
        self.biggest = (0, 0)
        self.secrets: set[str] = set()
        self.failed: dict[str, int] = {}                 # errors in here
        self._summary_at = 0.0
        self._new_game()
        self.wake = threading.Event()
        self.ending = False
        self.thread = threading.Thread(target=self._work, name="decode log", daemon=True)
        self.thread.start()
        logging.getLogger("ds").addHandler(self)

    def now(self) -> float:
        return round(time.time() - self.began, 3)

    def put(self, what: str, *data) -> None:
        if len(self.queue) >= MOST_WAITING:
            self.dropped += 1
            return
        self.queue.append((what, self.now(), *data))

    def note(self, what: str, *data) -> None:
        """Something in the server's own words. While it handles a message this waits until that message has been read:
        only then are the names and ids in it known, and can be hidden here."""
        if self.handling:
            self.later.append((what, self.now(), *data))
        else:
            self.put(what, *data)

    def emit(self, record: logging.LogRecord) -> None:
        """The server's own log lines: what it did. The input lines are left out, the log has them in its own way."""
        try:
            text = record.getMessage()
            if text.startswith("[INPUT] decoded"):
                return
            if self.handling:
                self.did.append(text)
            self.note("line", self.handling, record.levelname, text)
        except Exception:  # noqa: BLE001 - a log line must never stop the server
            pass

    def close(self) -> None:
        """Write what is waiting, and the summary."""
        logging.getLogger("ds").removeHandler(self)
        if not self.ending:
            self.ending = True
            self.wake.set()
            self.thread.join(20)
        super().close()

    # --- the thread ---------------------------------------------------------------------------------------------
    def _work(self) -> None:
        while True:
            last = self.ending
            while self.queue:
                item = self.queue.popleft()
                try:
                    getattr(self, "_" + item[0])(*item[1:])
                except Exception as ex:  # noqa: BLE001 - this line is lost, the log goes on
                    where = f"{item[0]}: {type(ex).__name__}: {self._clean(str(ex))[:200]}"
                    self.failed[where] = self.failed.get(where, 0) + 1
                time.sleep(0)                            # the world loop first
            for f in self.files.values():
                self._try(f.close if last else f.flush)
            if last or time.monotonic() - self._summary_at > SNAPSHOT_SECONDS:
                self._summary_at = time.monotonic()
                self._try(self._write_summary)
            self.thread_seconds = time.thread_time()
            if last:
                return
            self.wake.wait(PAUSE)

    def _try(self, write) -> None:
        """A file that cannot be written (open in another program) costs neither the other files nor this thread."""
        try:
            write()
        except Exception as ex:  # noqa: BLE001
            where = f"writing: {type(ex).__name__}: {self._clean(str(ex))}"
            self.failed[where] = self.failed.get(where, 0) + 1

    def _write_summary(self) -> None:
        (self.folder / "decode_summary.txt").write_text("\n".join(self.summary()) + "\n", encoding="utf-8",
                                                        errors="backslashreplace")

    def _clean(self, text: str) -> str:
        text = HOME.sub("~", text)
        for secret in self.secrets:
            if secret in text:
                text = text.replace(secret, "<private>")
        return text

    def _count(self, book: dict, kind: str, t: float, example: str) -> None:
        entry = book.get(kind)
        if entry:
            entry[0] += 1
        elif len(book) < 300:
            book[kind] = [1, self._clean(example)[:300], t]

    def _new_game(self, *_) -> None:
        self.running: dict[int, dict[int, tuple]] = {}   # entity -> {script instance: (NetId, mode, bits, values, notes)}
        self.there: dict[int, tuple] = {}                # entity -> what the last snapshot said of it
        self.held: tuple = ()
        self.moving = ""
        self.counts: list = []
        self.open: dict[int, tuple] = {}                 # world messages without an answer: number -> (time, scripts, what)
        self.owed: dict[int, int] = {}                   # entity -> the message with its script data that was lost
        self.untaken: dict[int, tuple] = {}              # world messages with something new that the game has not worked on

    def _game(self, t) -> None:
        self._note_open()
        self._new_game()
        self.files["actions"].add({"t": t, "game": "a new game connects"})

    def _later(self, _, notes) -> None:
        for what, *data in notes:
            getattr(self, "_" + what)(*data)

    def _line(self, t, during, level, text) -> None:
        self.files["actions"].add({"t": t, **({"received": during} if during else {}), "server": self._clean(text),
                                   **({"level": level} if level != "INFO" else {})})

    def _trouble(self, t, kind, text, during) -> None:
        self._count(self.trouble, self._clean(kind), t, f"message {during}: {text}" if during else text)

    # --- from the game
    def _received(self, t, n, b, role, newest, did, sent, took, error) -> None:
        line = {"n": n, "t": t, "ch": b["channel"]}
        try:
            line.update(self._read(t, n, b, role, newest))
        except Exception as ex:  # noqa: BLE001 - what the server did with it is still worth a line
            line.update(kind="not read", problem=f"{type(ex).__name__}: {ex}", left=b["bits"])
        self.kinds["from the game"][line["kind"]] += 1
        if line["kind"] == "goodbye":
            self._summary_at = float("-inf")             # now: the server's window may be closed without an end
        if line.get("problem") or line.get("left"):
            self._count(self.odd, f"{line['kind']}: {re.sub('[0-9]+', '#', line.get('problem') or 'bits left over')}", t,
                        f"message {n}, {line.get('left', 0)} bits not read: {line.get('problem', '')}")
        line.setdefault("bits", b["bits"])
        if did:
            line["did"] = [self._clean(d) for d in did]
        if sent:
            line["sent"] = sent
        if took >= 0.005:
            line["took_ms"] = round(took * 1000, 1)
        if error:
            line["error"] = self._clean(error)
        self.files["received"].add(line)

    def _read(self, t, n, b, role, newest) -> dict:
        channel, payload, bits = b["channel"], b["payload"], b["bits"]
        if channel == bunch.CONTROL_CHANNEL_INDEX:
            if b["close"]:
                return {"kind": "goodbye"}
            r = BitReader(payload, bits)
            number, msg = control.parse_control_message(r)
            for text in (getattr(msg, "encryption_token", ""), getattr(getattr(msg, "unique_net_id", None), "id", "")):
                self._secret(text)
            for option in (getattr(msg, "request_url", "") or "").split("?")[1:]:
                key, _, value = option.partition("=")
                if re.search("name|token|id|session|login", key, re.I):
                    self._secret(value)
            line = {"kind": CONTROL_NAMES.get(number, f"control message {number}")}
            if msg is not None and hasattr(msg, "__dict__"):
                line["args"] = {k: v if isinstance(v, (int, float)) else hidden(v) if isinstance(v, str) else "<an id>"
                                for k, v in vars(msg).items() if v}
            elif number not in CONTROL_NAMES:
                line["problem"] = "not a message known here"
            return line
        if role is not None:
            call = actor.read_client_call(payload, bits)
            if call is None:
                return {"kind": f"not a call, on {role}", "problem": "not a call that can be read", "left": bits}
            name, args, left, problem = read_call(call)
            if name == "ServerBegunPlay":
                self._secrets_of(args)
            return {"kind": name, **({"args": without_names(args)} if args else {}), **({"left": left} if left else {}),
                    **({"problem": problem} if problem else {})}
        if channel == 3 and (b["open"] or b["close"]):
            return {"kind": "world channel " + ("opens" if b["open"] else "closes")}
        if channel == 3 and newest is not None:
            return self._input(t, n, *newest)
        return {"kind": f"channel {channel}{' ' + b['name'] if b['name'] else ''}", "problem": "a channel the server does not use",
                "left": bits}

    def _secret(self, text) -> None:
        if isinstance(text, str) and len(text) >= 4:
            self.secrets.add(text)

    def _secrets_of(self, args: dict) -> None:
        """What may not be in any line: names and ids of the player, should the server's own lines ever hold one."""
        for key in ("InAltaUserNameOverride", "InAltaCharacterNameOverride", "ClientMessageAddress"):
            self._secret(args.get(key))

        def look(value, key=""):
            if isinstance(value, dict):
                for k, v in value.items():
                    look(v, k)
            elif isinstance(value, list):
                for v in value:
                    look(v, key)
            elif re.search("name|id$|token|account|user|email|address", key, re.I):
                self._secret(value)
        try:
            look(json.loads(args.get("InSessionStructJson") or "{}"))
        except ValueError:
            pass

    def _input(self, t, n, pkt, fresh) -> dict:
        """One of the game's input messages, 60 a second: only what is not zero."""
        if pkt.compressed:
            return {"kind": "input, compressed", "problem": "compressed (Oodle)", "left": pkt.num_bits}
        # The first number of the message is the frame of the newest world message the game has worked on (SEEN in two
        # recordings, 8,389 of 8,390 messages; emulator_out/swarm2/decode-log/tools/first_number.py).
        line = {"kind": "input", "has frame": pkt.header}
        for number, (frame, at) in list(self.untaken.items()):
            if frame <= pkt.header:
                del self.untaken[number]
                self.answers["taken in"] += 1
                self.files["sent"].add({"t": t, "taken_in": number, "after_ms": round((t - at) * 1000)})
        if pkt.commands:
            line["frames"] = [c["Frame"]["Value"] for c in pkt.commands[:: max(1, len(pkt.commands) - 1)]]
        line["new"] = len(fresh)
        for c in fresh:
            self._command(t, n, c)
        if pkt.commands:
            c = pkt.commands[-1]
            i = c["Input"]
            held = self._held(i["Buttons"])
            if held:
                line["keys"] = [input_actions.action_name(k) for k in held]
            for name, value in (("move", [i["ThrottleX"], i["ThrottleY"], i["ThrottleZ"]]),
                                ("look", [round(i["Rotation" + a] * ANGLE, 1) for a in ("Pitch", "Yaw", "Roll")]),
                                ("cursor", [round(i["CursorWSRotation" + a] * ANGLE, 1) for a in ("Pitch", "Yaw", "Roll")])):
                if any(value) and value != line.get("look"):
                    line[name] = value
            for name, value in (("rewind", round(c["RewindSeconds"], 3)), ("flags", c["Flags"]),
                                ("script hash", c["DSSyncHash"]["Value"]), ("imgui", c["ImguiInputEvents"])):
                if value:
                    line[name] = value
        if pkt.one_shots:
            line["clicks"] = [s["Id"] for s in pkt.one_shots]        # repeated until the server confirms them
        for shot in pkt.new_one_shots:
            self._shot(t, n, shot)
        if pkt.problem:
            line.update(kind="input, read in part", problem=pkt.problem, left=len(pkt.unread))
        return line

    @staticmethod
    def _held(words) -> tuple:
        return tuple(32 * w + b for w, word in enumerate(words) if word for b in range(32) if word >> b & 1)

    def _command(self, t, n, c) -> None:
        i = c["Input"]
        held = self._held(i["Buttons"]) if any(i["Buttons"]) else ()
        frame = c["Frame"]["Value"]
        if held != self.held:
            for word, which in (("press", [k for k in held if k not in self.held]),
                                ("release", [k for k in self.held if k not in held])):
                if which:
                    names = [input_actions.action_name(k) for k in which]
                    keys = [input_actions.KEYS.get("IA_" + name) for name in names]
                    self.files["actions"].add({"t": t, "received": n, word: names, "keys": keys, "frame": frame})
                    if word == "press":
                        self.pressed.update(names)
            for k in held:
                if k not in input_actions.ACTIONS:
                    self._count(self.odd, f"button bit {k} without a name", t, f"message {n}, frame {frame}")
            self.held = held
        moving = input_actions.throttle_words(i["ThrottleX"], i["ThrottleY"], i["ThrottleZ"])
        if moving != self.moving:
            self.moving = moving
            self.files["actions"].add({"t": t, "received": n, "walk": moving or "stands", "frame": frame})
        counts = c["ButtonPressCounts"]
        if counts != self.counts and "ButtonPressCounts" not in c.get("NotRead", ()):      # not read is not changed
            new = {input_actions.action_name(k): v for k, v in enumerate(counts) if v != (self.counts[k] if k < len(self.counts) else 0)}
            self.counts = counts
            if new:
                self.files["actions"].add({"t": t, "received": n, "pressed so often": new, "frame": frame})

    def _shot(self, t, n, shot) -> None:
        """A click in a window, or another thing the player does once."""
        about = {"t": t, "received": n, "click": shot["Id"], "frame": shot["Frame"]["Value"]}
        for w in shot["UserWidgetInputs"]:
            at = w["NodeId"]["Data"]
            where = self.values.node(at["EntityId"], at["InstanceId"], at["NodeIndex"], self.running)
            self.clicked[f"{w['PulseName'] or 'no name'} on {where}"] += 1
            self.files["actions"].add(dict(about, what=w["PulseName"], on=where, **(
                {"texts": without_texts(w["Parameters"])} if w["Parameters"] else {})))
        for a in shot["ClientOnlyExitInputs"]:
            at, data = a["SourceNodeId"]["Data"], a.get("Data") or {}
            where = self.values.node(at["EntityId"], at["InstanceId"], at["NodeIndex"], self.running)
            # The value of an exit is a wrapper around one value with a name of its own, STU_ItemContainer_RequestMove.
            inner = next(iter(data["Value"].values()), None) if isinstance(data.get("Value"), dict) and len(data["Value"]) == 1 else None
            if isinstance(inner, dict) and inner.get("Name"):
                data = inner
            what = (data.get("Name") or "").removeprefix("STU_") or (f"a value of type {data['Type']}" if data.get("Type") else "an exit")
            self.clicked[f"{what} on {where}"] += 1
            if data.get("Type") and "Value" not in data:
                self._count(self.odd, f"type {data['Type']} of a click is not known", t, f"message {n}, on {where}")
            self.files["actions"].add(dict(about, what=what, on=where, exit=a["LinkIndex"], **(
                {"value": without_texts(data["Value"])} if "Value" in data else {})))
        if shot.get("Unread"):
            self._count(self.odd, "a click that could not be read to its end", t, f"message {n}, {len(shot['Unread'])} bits not read")

    # --- to the game
    def _sent(self, t, n, channel, payload, bits, opens, because) -> None:
        line = {"n": n, "t": t, "ch": channel}
        if channel == bunch.CONTROL_CHANNEL_INDEX:
            line["kind"] = CONTROL_NAMES.get(payload[0], f"control message {payload[0]}") if payload else "nothing"
        elif opens:
            line["kind"] = "new actor"
        else:
            call = actor.read_client_call(payload, bits)
            if call is None:
                line["kind"] = "actor values"
            else:
                name, args, left, problem = read_call(call)
                line.update(kind=name, **({"args": without_names(args)} if args else {}), **({"left": left} if left else {}))
                if problem:
                    line["problem"] = problem
        self.kinds["to the game"][line["kind"]] += 1
        line["bits"] = bits
        if because:
            line["because"] = because
        self.open[n] = (t, [], line["kind"])
        self.files["sent"].add(line)

    def _world(self, t, n, frame, ids, scripts, leaving, moved, size, packets, ack, click_ack,
               because) -> None:
        line = {"n": n, "t": t, "ch": 3, "kind": "world", "frame": frame, "entities": len(ids)}
        self.kinds["to the game"]["world"] += 1
        new = [i for i in ids if i not in self.running]
        for i in new:
            self.running[i] = {}
        if new:
            line["new"] = new
        told = [self._script(entity, *data) for entity, data in scripts]
        if told:
            line["scripts"] = [s for s in told if s["changed"] or s.get("stopped")]
            again = [s["entity"] for s in told if not (s["changed"] or s.get("stopped"))]
            if again:
                line["as before"] = again                # sent again, with nothing new in it
        if leaving:
            line["gone"] = leaving
            for i in leaving:
                self.running.pop(i, None)
                self.there.pop(i, None)
        if moved:
            line["moved"] = {str(i): [round(v) for v in at] for i, at in moved}
        line.update(bytes=size, packets=packets, input_heard=ack)
        if click_ack:
            line["clicks_heard"] = click_ack
        if because:
            line["because"] = because
        if size > self.biggest[0]:
            self.biggest = (size, n)
        self.open[n] = (t, [e for e, _ in scripts], "world" if scripts or leaving or new else "")
        if self.open[n][2]:
            self.untaken[n] = (frame, t)
        self.files["sent"].add(line)

    def _script(self, entity, mode, offset, instances) -> dict:
        """An entity's script data: per script what is new in it against what was sent before."""
        before, now, out = self.running.get(entity) or {}, {}, []
        netids, acted = {}, {}
        for inst in instances:
            if isinstance(inst, dict):
                number, netid, state = inst["id"], inst["script"], inst.get("state")
                if inst.get("actions"):
                    acted[number] = list(inst["actions"][1])     # gunfire.py: places among the script's remote actions
            else:
                number, netid, state = (*inst, None)[:3]
            netids[number] = (netid, state or {})
            now[number] = (netid, mode, 0, {}, {})
        running = self.running[entity] = {**before, **{k: before[k] if k in before and before[k][0] == v[0] else v
                                                       for k, v in now.items()}}
        for number, (netid, state) in netids.items():
            old = before.get(number)
            lost = old and old[1] is None
            if old and (old[0], old[1]) != (netid, mode):
                old = None
            bits = state.get("branch_value") or 0
            values = {m: self.values.plain(v, self.running) for m, v in (state.get("var_values") or {}).items()}
            line = {"script": self.names.script(netid), "instance": number}
            if netid not in self.names.scripts:
                self._count(self.odd, f"script {netid} without a name", self.now(), f"entity {entity}")
            was, had, noted = old[2:] if old else (0, {}, {})
            if not old:
                line["again after a loss" if lost else "new"] = True
                if state.get("parent"):
                    line["started by"] = state["parent"]
            for word, value in (("on", bits & ~was), ("off", was & ~bits)):
                if value:
                    names = self.names.bits(netid, value)
                    line[word] = names[:60] + ([f"and {len(names) - 60} more"] if len(names) > 60 else [])
            changed = {self.names.variable(netid, mode, m): v for m, v in values.items() if m not in had or had[m] != v}
            changed.update({self.names.variable(netid, mode, m): None for m in had if m not in values})
            if changed:
                line["values"] = changed
            notes = {k: (v.num_bits, v.to_bytes()) if hasattr(v, "to_bytes") else (len(v), v)
                     for k, v in (state.get("custom_data") or {}).items()}
            if notes != noted:
                line["notes of states"] = {self.names.state(netid, k): f"{v[0]} bits" for k, v in notes.items() if noted.get(k) != v}
            running[number] = (netid, mode, bits, values, notes)
            if number in acted:
                line["one-off actions"] = acted[number]
            if len(line) > 2:
                out.append(line)
                self.scripts_sent[line["script"]] += 1
        gone = [self.names.script(before[k][0]) for k in before if k not in now]
        for k in list(before):
            if k not in now:
                running.pop(k, None)
        what = {"entity": entity, "mode": MODES[mode & 3], **({"frames ago": offset} if offset else {}), "changed": out}
        same = len(netids) - len(out)
        return {**what, **({"unchanged": same} if same else {}), **({"stopped": gone} if gone else {})}

    def _answer(self, t, n, arrived) -> None:
        at, entities, what = self.open.pop(n, (None, [], ""))
        self.answers["arrived" if arrived else "lost"] += 1
        if not arrived:
            self.untaken.pop(n, None)
        if at is not None and arrived and len(self.trips) < 100_000:
            self.trips.append(t - at)
        for i in entities:
            if arrived:
                self.owed.pop(i, None)
            else:
                self.owed[i] = n                         # the game has none of it: all of it counts as new next time
                self.running[i] = {k: (v[0], None, 0, {}, {}) for k, v in (self.running.get(i) or {}).items()}
        if not arrived and what and what != "world":
            self._count(self.trouble, f"{what} never arrived", t, f"message {n} was lost and is not sent again")
        if what or not arrived:
            line = {"t": t, "answer_to": n, "arrived": arrived}
            if at is not None:
                line["after_ms"] = round((t - at) * 1000)
            self.files["sent"].add(line)

    def _note_open(self) -> None:
        self.answers["no answer"] += len(self.open)
        self.answers["not taken in"] += len(self.untaken)

    def _entities(self, t, frame, rows) -> None:
        """A snapshot: what is new, moved or gone since the last one."""
        out, ids = [], set()
        for number, what, at, leaving, appears in rows:
            ids.add(number)
            scripts = tuple(sorted(self.names.script(v[0]) for v in (self.running.get(number) or {}).values()))
            now = (what, tuple(round(v) for v in at), leaving, scripts)
            if self.there.get(number) == now:
                continue
            old = self.there.get(number)
            self.there[number] = now
            row = {"id": number, "what": what, "at": now[1]}
            if scripts and not (old and old[3] == scripts):
                row["scripts"] = scripts
            if leaving:
                row["leaves"] = True
            if appears > frame:
                row["from frame"] = appears
            out.append(row)
        gone = [i for i in self.there if i not in ids]
        for i in gone:
            del self.there[i]
        if out or gone:
            self.files["entities"].add({"t": t, "frame": frame, "in the world": len(ids), "changed": out,
                                        **({"gone": gone} if gone else {})})

    # --- the end
    def summary(self) -> list[str]:
        """The run in words. Also asked for while it goes on."""
        def table(counter, most=25):
            rows = [f"  {c:>8}  {k}" for k, c in counter.most_common(most)]
            return rows + ([f"  and {len(counter) - most} more kinds"] if len(counter) > most else []) or ["  none"]

        def examples(book):
            return [f"  {c:>8}  {k}\n            first at {t:.1f} s: {text}" for k, (c, text, t) in
                    sorted(book.items(), key=lambda e: -e[1][0])] or ["  none"]
        lines = [f"Decoded log of {self.now():.0f} seconds, {self.received} messages from the game, {self.out} to the game", "",
                 "Messages from the game:", *table(self.kinds["from the game"]), "", "Messages to the game:",
                 *table(self.kinds["to the game"]), "", "Keys pressed:", *table(self.pressed), "", "Clicks and actions:",
                 *table(self.clicked), "", "Scripts sent or changed:", *table(self.scripts_sent), "",
                 "Unknown things and errors in the server:", *examples(self.trouble), "",
                 "Not decoded by this log:", *examples(self.odd), "", "Arrival:"]
        trips = sorted(self.trips)
        lines.append(f"  {self.answers['arrived']} arrived, {self.answers['lost']} lost, "
                     f"{self.answers['no answer'] + len(self.open)} without an answer")
        lines.append(f"  world messages with something new: {self.answers['taken in']} worked on by the game, "
                     f"{self.answers['not taken in'] + len(self.untaken)} that arrived or are on their way were not")
        if trips:
            lines.append(f"  time until the answer: {trips[len(trips) // 2] * 1000:.0f} ms in the middle, {trips[-1] * 1000:.0f} ms at most")
        for entity, n in sorted(self.owed.items()):
            lines.append(f"  script data of entity {entity} was lost in message {n} and never arrived since")
        unanswered = [f"{n} ({what})" for n, (_, _, what) in self.open.items() if what]
        if unanswered:
            lines.append(f"  no answer yet for: {', '.join(unanswered[:20])}")
        lines += ["", f"Biggest world message: {self.biggest[0]} bytes (number {self.biggest[1]})",
                  f"This log: {sum(f.lines for f in self.files.values())} lines, {self.dropped} left out because the queue was full, "
                  f"{sum(f.dropped for f in self.files.values())} old parts dropped, "
                  f"{self.loop_seconds * 1000:.0f} ms of the server loop's time, "
                  f"{self.thread_seconds * 1000:.0f} ms of its own thread (Windows counts that in steps of 16 ms)"]
        lines += [f"  error in the log itself, {c} times: {k}" for k, c in self.failed.items()]
        return lines


# Texts in calls that are names of the game's own things, not of the player.
HARMLESS = {"NewState", "NewMode", "WorldPackageName", "Type", "ReasonCode", "PlayerFacingKey"}


def without_names(args: dict) -> dict:
    """The parameters of a call without the texts that come from a player. Numbers and the game's own names stay."""
    def clean(value):
        return hidden(value) if isinstance(value, str) else [clean(v) for v in value] if isinstance(value, list) else value
    return {k: v if k in HARMLESS else f"{v:08x}" if k.endswith("DictionaryHash") else clean(v) for k, v in args.items()}


# --- the server's side -------------------------------------------------------------------------------------------
class Reliable:
    """Stands for a message on another channel in the list of what the game still has to answer (packet.Delivery)."""

    def __init__(self, number: int) -> None:
        self.number = number


def _copy(inst):
    """A script instance as it is now: the server changes the variables of the same objects later."""
    if isinstance(inst, dict):
        state = inst.get("state")
        return dict(inst, state=dict(state, var_values=dict(state.get("var_values") or {}))) if state else dict(inst)
    if len(inst) > 2 and inst[2]:
        return (inst[0], inst[1], dict(inst[2], var_values=dict(inst[2].get("var_values") or {})))
    return tuple(inst)


class Decoded:
    """Put in front of DSProtocol (class RecordingDS(Decoded, DSProtocol)): the same server, which also notes down what
    it gets and sends. Without start_decode it does nothing."""

    decode: DecodeLog | None = None
    _joining = None                                      # (the server's list of split messages, ours)
    _snapshot_at = 0.0
    _world_bytes = 0

    def start_decode(self, folder) -> None:
        if wanted("all"):
            self.decode = DecodeLog(folder)

    def end_decode(self) -> list[str]:
        """Close the files. -> the summary, for the end of the run."""
        notes, self.decode = self.decode, None
        if notes is None:
            return []
        notes.close()
        return notes.summary()

    def new_connection(self) -> None:
        super().new_connection()
        if self.decode is not None:
            self.decode.put("game")

    def _drive_bunch(self, sess, addr, asm, piece) -> bool:
        notes = self.decode
        if notes is None:
            return super()._drive_bunch(sess, addr, asm, piece)
        start = time.perf_counter()
        if self._joining is None or self._joining[0] is not asm:
            self._joining = (asm, bunch.PartialAssembler())
        b = self._joining[1].add(piece)
        if b is None:
            return super()._drive_bunch(sess, addr, asm, piece)
        role = self.actor_channels.get(b["channel"])
        tracker = self.input_tracker
        if tracker is not None:
            tracker.newest = None
        notes.received += 1
        notes.handling, notes.did, notes.sent_now, notes.later = notes.received, [], [], []
        error, before = "", time.perf_counter()
        try:
            return super()._drive_bunch(sess, addr, asm, piece)
        except Exception as ex:
            error = f"{type(ex).__name__}: {ex}"
            raise
        finally:
            after = time.perf_counter()
            newest = getattr(self.input_tracker, "newest", None) if b["channel"] == self.ALTA_NETWORK_CHANNEL else None
            notes.put("received", notes.handling, b, role, newest, notes.did, notes.sent_now, after - before, error)
            if notes.later:
                notes.put("later", notes.later)
            notes.handling = 0
            notes.loop_seconds += before - start + time.perf_counter() - after

    def _send_bunch(self, addr, payload, bits, **how) -> int:
        seq = super()._send_bunch(addr, payload, bits, **how)
        self._note_sent(how["ch_index"], payload, bits, how.get("b_open", False))
        return seq

    def _send_control(self, addr, payload) -> None:
        super()._send_control(addr, payload)
        self._note_sent(bunch.CONTROL_CHANNEL_INDEX, payload, len(payload) * 8, False)

    def _note_sent(self, channel, payload, bits, opens) -> None:
        notes = self.decode
        if notes is None:
            return
        notes.out += 1
        if notes.handling:
            notes.sent_now.append(notes.out)
        notes.put("sent", notes.out, channel, bytes(payload), bits, opens, notes.handling)
        self.delivery.sent([self.codec.out_seq], Reliable(notes.out))

    def _sendto(self, data, addr, *, connected) -> None:
        self._world_bytes += len(data)
        super()._sendto(data, addr, connected=connected)

    def _send_world_message(self, addr, t0, prod, now) -> int:
        notes = self.decode
        if notes is None:
            return super()._send_world_message(addr, t0, prod, now)
        last, first_packet, self._world_bytes = prod.frame_index, self.codec.out_seq, 0
        done = super()._send_world_message(addr, t0, prod, now)
        if done:
            start = time.perf_counter()
            try:
                self._note_world(notes, prod, now, last, first_packet)
            except Exception as ex:  # noqa: BLE001 - the message is out: a fault in here must not count as a lost message
                notes.put("trouble", "the decode log, a world message", f"{type(ex).__name__}: {ex}", notes.handling)
            notes.loop_seconds += time.perf_counter() - start
        return done

    def _note_world(self, notes, prod, now, last, first_packet) -> None:
        sent, frame = prod.sent, prod.frame_index
        notes.out += 1
        sent.number = notes.out
        if notes.handling:
            notes.sent_now.append(notes.out)
        scripts = [(i, (mode, offset, [_copy(x) for x in instances])) for i, (mode, offset, instances)
                   in getattr(sent, "scripts", {}).items()]
        told = set(getattr(sent, "entities", ()))        # what is still to come has a place too
        moved = [(i, e.position) for i, e in prod.entities.items() if e.moved_frame > last > 0 and i in told]
        notes.put("world", notes.out, frame, getattr(sent, "entities", ()), scripts, [e.entity_id for e in sent.leaving], moved,
                  self._world_bytes, self.codec.out_seq - first_packet & 0x3FFF, prod.last_ack, prod.oneshot_ack, notes.handling)
        if now - self._snapshot_at >= SNAPSHOT_SECONDS or now < self._snapshot_at or last == 0:
            self._snapshot_at = now
            notes.put("entities", frame, [(e.entity_id, e.archetype, e.position, e.leaving, e.appear_frame)
                                          for e in prod.entities.values()])

    def _world_message_answer(self, message, arrived) -> None:
        if isinstance(message, Reliable):
            if self.decode is not None:
                self.decode.put("answer", message.number, arrived)
            return
        if self.decode is not None and getattr(message[1], "number", None):
            self.decode.put("answer", message[1].number, arrived)
        super()._world_message_answer(message, arrived)

    def _note_unknown(self, kind, text, *data, **decoded) -> bool:
        if self.decode is not None:
            self.decode.note("trouble", kind, text, self.decode.handling)
        return super()._note_unknown(kind, text, *data, **decoded)

    def note_error(self, where, ex, *data, **decoded) -> bool:
        if self.decode is not None:
            self.decode.note("trouble", f"error in {where}: {type(ex).__name__}", f"{type(ex).__name__}: {ex}", self.decode.handling)
        return super().note_error(where, ex, *data, **decoded)
