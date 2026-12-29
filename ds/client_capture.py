"""Private capture of everything the game sends the server, for study.

The began-play hook (BEGUN_PLAY_CAPTURE.md) showed that saving one kind of
message whole, privately, teaches us its format. This does the same for every
message the game sends after it joins:

  * calls on the actor channels (player controller, game state), decoded to their
    call name and parameter bits where the server can, raw bits where it can't;
  * the channel-3 (AltaNetwork) stream the game sends about 60 times a second
    once the world runs;
  * bunches on any other channel the server does not handle.

Records go to ``client_calls.private.jsonl`` in the run's folder (logs/ is
git-ignored). Nothing from here is written to the normal log: parameters can hold
names and chat text, so they stay in the private file only.

Limits keep the file small. Identical payloads are stored once and counted after
that. Each kind (call name, or channel) keeps its first ``per_kind`` distinct
payloads, then one in every ``sample_every`` distinct payloads.

Each record also gets ``texts``: printable strings found inside the bits, at any
bit position, read as Unreal FStrings (int32 length, then the characters). This
works without knowing the call's parameter layout.
"""
from __future__ import annotations

import hashlib
import json
import re
import struct
import threading
import time
from pathlib import Path

FILE_NAME = "client_calls.private.jsonl"
SUMMARY_NAME = "client_calls.summary.json"   # counts only: no payloads, no text


# The first four bytes of an FString: a length of 1 to 4096, or -1 to -2048 (UTF-16), low byte first.
_LENGTH = re.compile(rb"(?=[\x00-\xff][\x00-\x0f]\x00\x00|\x00\x10\x00\x00|[\x00-\xff][\xf8-\xff]\xff\xff)")


def _bits_to_bytes_at(data: bytes, nbits: int, start: int, count: int) -> bytes | None:
    """count whole bytes read LSB-first starting at bit `start`, or None if short."""
    if start + count * 8 > nbits:
        return None
    whole = int.from_bytes(data[start >> 3:(start + count * 8 + 7) >> 3], "little") >> (start & 7)
    return (whole & ((1 << (count * 8)) - 1)).to_bytes(count, "little")


def find_texts(data: bytes, nbits: int, min_len: int = 3, limit: int = 32) -> list[dict]:
    """Unreal FStrings anywhere in a bit stream: int32 length then that many
    characters (length > 0: Latin-1 with a trailing NUL; length < 0: UTF-16 with a
    trailing NUL). Returns [{bit, text}] for printable ones, without overlaps.

    Runs on every new message from the game, so the bit positions worth trying are found first, by looking
    for a possible length in the data shifted by 0 to 7 bits. Trying every position one bit at a time took
    nearly half of the server's time (measured 22 December 2026) and helped it fall seconds behind."""
    found: list[dict] = []
    whole = int.from_bytes(data[:(nbits + 7) >> 3], "little")
    size_bytes = (nbits + 7) >> 3
    tries = []
    for shift in range(8):
        shifted = (whole >> shift).to_bytes(size_bytes, "little")
        tries += [((m.start() << 3) + shift, shifted[m.start():m.start() + 4]) for m in _LENGTH.finditer(shifted)]
    tries.sort()
    pos = 0
    for at, head in tries:
        if at < pos:
            continue                             # inside a text already found
        if at + 40 > nbits or len(found) >= limit:
            break
        pos = at
        n = struct.unpack("<i", head)[0]
        text = None
        if min_len < n <= 4096:
            raw = _bits_to_bytes_at(data, nbits, pos + 32, n)
            if raw and raw[-1] == 0:
                body = raw[:-1]
                if all(32 <= c < 127 or c in (9, 10, 13) or c >= 160 for c in body):
                    text, size = body.decode("latin-1"), 32 + n * 8
        elif -2048 <= n < -min_len:
            raw = _bits_to_bytes_at(data, nbits, pos + 32, -n * 2)
            if raw and raw[-2:] == b"\0\0":
                try:
                    body = raw[:-2].decode("utf-16-le")
                except UnicodeDecodeError:
                    body = None
                if body and body.isprintable():
                    text, size = body, 32 - n * 16
        if text is not None:
            found.append({"bit": pos, "text": text})
            pos += size
    return found


class ClientCapture:
    def __init__(self, folder: Path, *, per_kind: int = 40, sample_every: int = 50,
                 text_scan_bits: int = 65536) -> None:
        self.path = Path(folder) / FILE_NAME
        self.per_kind = per_kind
        self.sample_every = sample_every
        self.text_scan_bits = text_scan_bits
        self.clock = time.time                  # replaced when rebuilding from a wire log
        self.t0 = None
        self.seen: dict[str, int] = {}          # payload digest -> times seen
        self.kinds: dict[str, dict] = {}        # kind -> {"total", "distinct", "kept"}
        self._fh = None

    # -- public -----------------------------------------------------------------
    def call(self, channel: int, channel_kind: str, call, *, bunch: dict) -> None:
        """A decoded call on an actor channel (actor.ClientCall)."""
        self._add(kind=call.name, channel=channel, channel_kind=channel_kind,
                  data=call.params, nbits=call.param_bits, bunch=bunch,
                  extra={"call": call.name, "call_number": call.rep_index,
                         "number_bits": call.index_bits})

    def undecoded(self, channel: int, channel_kind: str, bunch: dict) -> None:
        """An actor-channel bunch the server could not read as a call."""
        self._add(kind=f"undecoded on {channel_kind}", channel=channel, channel_kind=channel_kind,
                  data=bunch["payload"], nbits=bunch["bits"], bunch=bunch)

    def stream(self, channel: int, bunch: dict) -> None:
        """The channel-3 (AltaNetwork) stream."""
        self._add(kind="channel 3 stream", channel=channel, channel_kind="AltaNetwork",
                  data=bunch["payload"], nbits=bunch["bits"], bunch=bunch)

    def other(self, channel: int, bunch: dict) -> None:
        """A bunch on a channel the server does not otherwise handle."""
        name = bunch.get("name") or "unnamed"
        self._add(kind=f"channel {channel} ({name})", channel=channel, channel_kind=name,
                  data=bunch["payload"], nbits=bunch["bits"], bunch=bunch)

    def summary(self) -> dict:
        return {k: dict(v) for k, v in self.kinds.items()}

    def write_summary(self) -> None:
        """Counts per kind (every message, repeats included) to SUMMARY_NAME. Rewritten
        every few seconds, so it survives the server window simply being closed."""
        self._summary_at = time.time()
        body = {"seconds": round(self.clock() - (self.t0 or self.clock()), 1), "kinds": self.summary()}
        tmp = self.path.with_name(SUMMARY_NAME + ".tmp")
        tmp.write_text(json.dumps(body, indent=2), encoding="utf-8")
        tmp.replace(self.path.with_name(SUMMARY_NAME))

    def _write_summary_aside(self) -> None:
        """write_summary on its own thread: swapping the file takes 70 ms and more on Windows, and packets
        waited for it every five seconds (measured 22 December 2026)."""
        last = getattr(self, "_summary_thread", None)
        if last is not None and last.is_alive():
            return
        self._summary_at = time.time()
        self._summary_thread = threading.Thread(target=self._write_summary_quietly, daemon=True)
        self._summary_thread.start()

    def _write_summary_quietly(self) -> None:
        try:
            self.write_summary()
        except (OSError, RuntimeError):          # a locked file, or a new kind of message at that moment
            pass                                 # the next one, five seconds later, has it

    def close(self) -> None:
        last = getattr(self, "_summary_thread", None)
        if last is not None:
            last.join(timeout=5)
        if self.kinds:
            self.write_summary()
        if self._fh:
            self._fh.close()
            self._fh = None

    # -- internals --------------------------------------------------------------
    def _add(self, *, kind, channel, channel_kind, data, nbits, bunch, extra=None) -> None:
        now = self.clock()
        if self.t0 is None:
            self.t0 = now
        k = self.kinds.setdefault(kind, {"total": 0, "distinct": 0, "kept": 0})
        k["total"] += 1
        if time.time() - getattr(self, "_summary_at", 0) > 5:
            self._write_summary_aside()
        digest = hashlib.sha1(kind.encode() + nbits.to_bytes(4, "little") + data).hexdigest()[:16]
        if digest in self.seen:
            self.seen[digest] += 1
            return
        self.seen[digest] = 1
        k["distinct"] += 1
        d = k["distinct"]
        if d > self.per_kind and (d - self.per_kind) % self.sample_every:
            return
        k["kept"] += 1
        rec = {"t": round(now - self.t0, 3), "kind": kind, "channel": channel,
               "channel_kind": channel_kind, "bits": nbits, "distinct_no": d, "id": digest,
               "reliable": bool(bunch.get("reliable")), "joined_from_pieces": bool(bunch.get("pieces")),
               "hex": data[: (nbits + 7) >> 3].hex()}
        if extra:
            rec.update(extra)
        if nbits <= self.text_scan_bits:
            texts = find_texts(data, nbits)
            if texts:
                rec["texts"] = texts
        self._write(rec)

    def _write(self, rec: dict) -> None:
        if self._fh is None:
            self._fh = open(self.path, "a", encoding="utf-8")
        self._fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self._fh.flush()
