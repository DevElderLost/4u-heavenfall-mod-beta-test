"""Klark231's MH4G English Patch v7 as a difference against Monster Hunter 4G 1.2 (Rev 1) (built by
tools/build/build_mh4g_english.py).

The mod carries none of Capcom's files: for every archive the translation changes it carries what each changed entry
becomes, against the base entry of the player's own game. Two files sit beside this module:

* `mh4g_english.json`, the index: {"format": 1, "source": {...}, "archives": {RomFS path: archive}}, each archive
  {"blob": [offset, size], "size": n, "entries": [row, ...]}. A row is
  [name, type_hash, occurrence, kind, base_sha256, sha256, offset, length, at]: the entry's name and ARC type hash,
  which of the same name and type it is in the archive (0 for nearly all), the kind below, the sha256 of the base
  entry's data (empty for a new entry) and of the result, and where the payload is in the archive's blob (offset,
  length). `at` is a new entry's place in the archive's entry list (-1 for the others).
* `mh4g_english.bin`, the payloads: per archive one LZMA stream (the index's "blob": its offset and size in the file),
  holding the payloads of the archive's rows one after another (the row's "size" is the stream's size when read).

Kinds of a row (what the payload is):

* `lmd`: a text table (type 0x62440501), whole. Its labels are in the base game's order and count: the executable
  asks for a message by its label's index, so the translation's table is laid out as the base one.
* `diff`: a copy-and-literal difference against the base entry's data (layouts, textures, the font, the keyboard's
  messages). A sequence of operations, each a LEB128 number h: h & 1 = 0 copies h >> 1 bytes from the base entry at the
  LEB128 offset that follows; h & 1 = 1 adds the h >> 1 literal bytes that follow.
* `quest`: a quest file (MIB, type 0x1BBFD18E), only its text: the payload is the seven texts (title, main objective,
  failure, description, monsters, client, sub-objective) as UTF-8 joined by NULs, English for the five languages.
  The base entry keeps every byte; the new texts are appended after it (strings, the language table, the table of
  the five languages) and the text pointer of its dynamic header points to them. The old Japanese text stays in the
  file unused.
* `new`: an entry the base archive lacks (a texture), whole, inserted at `at`.

An entry of the result keeps the base entry's flags. Applying checks the sha256 of every base entry it changes and of
every result: a base game that is not Rev 1 (Rev 0, or a modified file) is refused with BaseMismatch.
"""

import hashlib
import json
import lzma
import struct
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from core.game.files.arc import ArcEntry, parse_arc, write_arc

FORMAT = 1
FOLDER = Path(__file__).parent
INDEX_PATH = FOLDER / "mh4g_english.json"
DATA_PATH = FOLDER / "mh4g_english.bin"
LMD, DIFF, QUEST, NEW = "lmd", "diff", "quest", "new"
QUEST_TEXTS = 7
QUEST_LANGUAGES = 5
QUEST_HEADER_POINTER = 0x00      # the dynamic header's address, in the static header
QUEST_TEXT_POINTER = 0x1C        # the text table's address, in the dynamic header
QUEST_ALIGNMENT = 16
CACHE_BUDGET = 96 << 20          # bytes of translated archives a translation keeps
GAME = "Monster Hunter 4G 1.2 (Rev 1)"


class BaseMismatch(ValueError):
    """The player's archive is not the one the translation was made against."""


@dataclass(frozen=True)
class Row:
    name: str
    type_hash: int
    occurrence: int
    kind: str
    base_sha: str
    sha: str
    offset: int
    length: int
    at: int

    @classmethod
    def of(cls, row: list) -> "Row":
        return cls(row[0], int(row[1], 16), *row[2:])

    def key(self) -> tuple[str, int, int]:
        return self.name, self.type_hash, self.occurrence


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_varint(data: bytes, at: int) -> tuple[int, int]:
    """The LEB128 number at `at`, and the offset after it."""
    value = shift = 0
    while True:
        byte = data[at]
        at += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, at
        shift += 7


def write_varint(value: int) -> bytes:
    out = bytearray()
    while value >= 0x80:
        out.append(value & 0x7F | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def apply_diff(base: bytes, operations: bytes) -> bytes:
    """What `operations` (kind `diff`) make of `base`."""
    out = bytearray()
    at, end = 0, len(operations)
    while at < end:
        header, at = read_varint(operations, at)
        size = header >> 1
        if header & 1:
            out += operations[at:at + size]
            at += size
        else:
            start, at = read_varint(operations, at)
            if start + size > len(base):
                raise BaseMismatch("a difference copies from beyond the base entry")
            out += base[start:start + size]
    return bytes(out)


def utf16z(text: str) -> bytes:
    return text.encode("utf-16-le", errors="surrogatepass") + b"\0\0"


def apply_quest_text(base: bytes, payload: bytes) -> bytes:
    """The quest file `base` with the seven texts of `payload` for each of its five languages (kind `quest`)."""
    texts = payload.decode("utf-8", errors="surrogatepass").split("\0")
    if len(texts) != QUEST_TEXTS:
        raise BaseMismatch("a quest's text has the wrong number of strings")
    header = struct.unpack_from("<I", base, QUEST_HEADER_POINTER)[0]
    out = bytearray(base)
    out += bytes(-len(out) % 4)
    addresses = []
    for text in texts:
        addresses.append(len(out))
        out += utf16z(text)
        out += bytes(-len(out) % 4)
    language = len(out)
    out += struct.pack(f"<{QUEST_TEXTS}I", *addresses)
    top = len(out)
    out += struct.pack(f"<{QUEST_LANGUAGES + 1}I", *([language] * QUEST_LANGUAGES), 0)
    out += bytes(-len(out) % QUEST_ALIGNMENT)
    struct.pack_into("<I", out, header + QUEST_TEXT_POINTER, top)
    return bytes(out)


class Translation:
    """The difference, read from `index_path` and `data_path`."""

    def __init__(self, index_path: Path = INDEX_PATH, data_path: Path = DATA_PATH):
        index = json.loads(Path(index_path).read_text(encoding="utf-8"))
        if index.get("format") != FORMAT:
            raise ValueError(f"{index_path}: format {index.get('format')}, expected {FORMAT}")
        self.source: dict = index.get("source", {})
        self._archives: dict[str, dict] = index["archives"]
        self._data_path = Path(data_path)

    @property
    def paths(self) -> frozenset[str]:
        """The RomFS paths of the archives the translation changes."""
        return frozenset(self._archives)

    def rows(self, path: str) -> list[Row]:
        return [Row.of(row) for row in self._archives[path]["entries"]]

    def payloads(self, path: str) -> dict[tuple[str, int, int], bytes]:
        """The payload of every row of the archive `path`, by (name, type hash, occurrence)."""
        archive = self._archives[path]
        offset, size = archive["blob"]
        with open(self._data_path, "rb") as f:
            f.seek(offset)
            blob = lzma.decompress(f.read(size))
        return {row.key(): blob[row.offset:row.offset + row.length] for row in self.rows(path)}

    def entry_data(self, row: Row, payload: bytes, base: bytes | None) -> bytes:
        if row.kind == LMD or row.kind == NEW:
            return payload
        if row.kind == DIFF:
            return apply_diff(base, payload)
        if row.kind == QUEST:
            return apply_quest_text(base, payload)
        raise ValueError(f"unknown kind {row.kind!r}")

    def apply(self, path: str, base: bytes) -> bytes:
        """The archive `path` of the player's game (`base`, its bytes) with the translation. BaseMismatch when an entry
        the translation changes is not the one of Monster Hunter 4G 1.2 (Rev 1)."""
        rows, payloads = self.rows(path), self.payloads(path)
        arc = parse_arc(base)
        found: dict[tuple[str, int, int], ArcEntry] = {}
        seen: dict[tuple[str, int], int] = {}
        for entry in arc.entries:
            n = seen.get((entry.name, entry.type_hash), 0)
            seen[(entry.name, entry.type_hash)] = n + 1
            found[(entry.name, entry.type_hash, n)] = entry
        inserts: list[tuple[int, ArcEntry]] = []
        for row in rows:
            payload = payloads[row.key()]
            if row.kind == NEW:
                data = self.entry_data(row, payload, None)
                inserts.append((row.at, ArcEntry(row.name, row.type_hash, data)))
            else:
                entry = found.get(row.key())
                if entry is None or sha256(entry.data) != row.base_sha:
                    raise BaseMismatch(refusal(path, row.name))
                data = self.entry_data(row, payload, entry.data)
                entry.data = data
            if sha256(data) != row.sha:
                raise BaseMismatch(refusal(path, row.name))
        for at, entry in sorted(inserts, key=lambda pair: pair[0]):
            arc.entries.insert(min(at, len(arc.entries)), entry)
        return write_arc(arc)


def refusal(path: str, name: str) -> str:
    return (f"{path}: the entry {name} is not the one of {GAME}. The translation is made for that version of the "
            f"game, unmodified (Rev 0 and modified files are not supported).")


_loaded: Translation | None = None
_lock = threading.Lock()


def load() -> Translation:
    """The translation shipped with the mod (read once)."""
    global _loaded
    with _lock:
        if _loaded is None:
            _loaded = Translation()
        return _loaded


class Overlay:
    """A translation over one game file for RomFS's registry (core/game/executable/romfs.py, `register_overlay`): its
    `paths` and `read(path, read_base)` (the base archive's bytes, read only when
    needed), with the archives it translated kept (CACHE_BUDGET)."""

    def __init__(self, translation: Translation):
        self.translation = translation
        self.paths = translation.paths
        self._cache: OrderedDict[str, bytes] = OrderedDict()
        self._lock = threading.Lock()

    def read(self, path: str, read_base: Callable[[], bytes]) -> bytes:
        with self._lock:
            kept = self._cache.get(path)
            if kept is not None:
                self._cache.move_to_end(path)
                return kept
        data = self.translation.apply(path, read_base())
        with self._lock:
            self._cache[path] = data
            while len(self._cache) > 1 and sum(map(len, self._cache.values())) > CACHE_BUDGET:
                self._cache.popitem(last=False)
        return data
