"""What the server does not understand, and what goes wrong inside it while it handles what the game sent: written down
as far as it can be read, and never the end of the server.

The log (events.txt) and the console get one line the first time a kind of thing happens, and a count at every
REMIND-th time. The first KEEP of each kind go in full to unknown_messages.private.jsonl in the run's folder: everything
that could be read of it, texts found in it, and the raw bits. Messages can hold names and chat text, so their contents
stay in that private file (logs/ is git-ignored) and out of the log line."""
from __future__ import annotations

import datetime as _dt
import json
import logging
import os
import traceback
from pathlib import Path

log = logging.getLogger("ds.unknown")

FILE_NAME = "unknown_messages.private.jsonl"
KEEP = 25                   # of each kind, in full, in one run of the server
REMIND = 1000               # a log line again at every so many of a kind
MOST_KINDS = 500            # a kind can hold a number from the game: not without end


class UnknownLog:
    def __init__(self, folder=None) -> None:
        self.folder = folder                    # the run's private folder; None: only the log lines
        self.counts: dict[str, int] = {}
        self.kept: dict[str, int] = {}          # how many of a kind are in the file; goes on over all games of the run

    def note(self, kind: str, text: str, data: bytes = b"", nbits: int | None = None, *, keep: int = KEEP,
             level: int = logging.WARNING, tag: str = "UNKNOWN", **decoded) -> bool:
        """One more of `kind`. `text` is the log line; `decoded` is what could be read. -> True for the first of a
        kind. Never raises: it is called where something is wrong already."""
        try:
            if kind not in self.counts and len(self.counts) >= MOST_KINDS and tag != "ERROR":     # those are few
                kind = "more kinds than are kept apart"
            count = self.counts[kind] = self.counts.get(kind, 0) + 1
            if count == 1:
                log.log(level, "[%s] %s", tag, text)
            elif count % REMIND == 0:
                log.log(level, "[%s] %d times now: %s", tag, count, text)
            if self.folder is not None and self.kept.get(kind, 0) < keep:
                self.kept[kind] = self.kept.get(kind, 0) + 1
                self._write(kind, count, text, data, len(data) * 8 if nbits is None else nbits, decoded)
            return count == 1
        except Exception as ex:  # noqa: BLE001
            log.warning("[UNKNOWN] could not be written down: %s: %s", type(ex).__name__, ex)
            return False

    def _write(self, kind: str, count: int, text: str, data: bytes, nbits: int, decoded: dict) -> None:
        record = {"time": _dt.datetime.now().isoformat(timespec="milliseconds"), "kind": kind, "count": count,
                  "text": text, **decoded}
        if data:
            from .client_capture import find_texts
            record.update(bits=nbits, hex=bytes(data[:(nbits + 7) >> 3]).hex())
            texts = find_texts(data, nbits) if nbits <= 65536 else []
            if texts:
                record["texts"] = texts
        with open(Path(self.folder) / FILE_NAME, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

    def new_game(self) -> None:
        """Another game connected: the first of each kind gets its log line again."""
        self.counts = {}

    def error(self, where: str, ex: BaseException, data: bytes = b"", nbits: int | None = None, **decoded) -> bool:
        """An error inside the server: the log line says where in the code, the file has the whole way there."""
        steps = traceback.extract_tb(ex.__traceback__)
        at = f"{os.path.basename(steps[-1].filename)}:{steps[-1].lineno}" if steps else "?"
        name = type(ex).__name__
        return self.note(f"error, {where}, {name}, {at}", f"error in {where}: {name}: {ex} ({at})", data, nbits, keep=5,
                         level=logging.ERROR, tag="ERROR", way=traceback.format_exception(type(ex), ex, ex.__traceback__),
                         **decoded)
