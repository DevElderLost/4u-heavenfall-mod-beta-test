"""Read single files from the RomFS of a decrypted game file (.3ds, .cci, .cxi, .app, .cia, .zcci, .zcxi, .zcia;
containers.py), without extracting it.

RomFS = IVFC hash tree whose level 3 holds a directory/file metadata table
and the file data. Only level 3 is used (hashes are not checked).
"""

import os
import struct
import threading
from collections import OrderedDict
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from typing import Protocol

from core.game.executable.containers import INVALID_ROMFS, MEDIA_UNIT, NO_ROMFS, ExtractError, open_container
from core.game.executable.extract import read_exactly, read_ncch

NONE = 0xFFFFFFFF
TABLES_KEPT = 4     # the game files whose tables (and file index) a new RomFS of the same file takes instead of reading

# The parsed header and tables of the RomFS of each game file already opened (the build opens the same game several
# times). Of an encrypted file every open decrypts them again, and the tables are megabytes: without this each
# `RomFS(game)` of a build costs as much as the first one. Kept by path, size and modification time.
_TABLES: OrderedDict = OrderedDict()
_TABLES_LOCK = threading.Lock()
TABLES_KEPT = 4


def clear_caches() -> None:
    """Forget the tables kept between `RomFS(...)` of the same file."""
    with _TABLES_LOCK:
        _TABLES.clear()


def _tables_key(path: Path):
    try:
        status = os.stat(path)
    except OSError:
        return None
    return os.path.abspath(path), status.st_size, status.st_mtime_ns


def _align(value: int, alignment: int) -> int:
    return (value + alignment - 1) // alignment * alignment


_kept: OrderedDict[tuple, dict] = OrderedDict()     # identity -> a RomFS's tables
_kept_lock = threading.Lock()


def clear_kept() -> None:
    with _kept_lock:
        _kept.clear()


class Overlay(Protocol):
    """Files a run reads in another form than the game file holds them (the MH4G translation, mh4g_english/
    translation.py): `paths` (normalised: "data/core_common.arc") and `read(path, read_base)`, which gives the file's
    bytes, asking `read_base()` for the game file's own bytes only when it needs them."""

    paths: frozenset[str]

    def read(self, path: str, read_base: Callable[[], bytes]) -> bytes: ...


_overlays: dict[tuple, Overlay] = {}        # identity of a game file -> its overlay
_overlay_lock = threading.Lock()


def file_identity(path: Path) -> tuple:
    """What tells a game file: its absolute path, size and time (a RomFS's `identity`)."""
    status = os.stat(path)
    return os.path.abspath(path), status.st_size, status.st_mtime_ns


def register_overlay(game: Path, overlay: Overlay) -> None:
    """From now on every RomFS of the game file `game` (made before or after) reads the overlay's paths through it:
    `read` and `head` give its bytes and size; `entries` still lists the game file's own entries (it serves the
    builders that copy the game's RomFS whole). Not seen by another process."""
    with _overlay_lock:
        _overlays[file_identity(game)] = overlay


def unregister_overlay(game: Path) -> None:
    with _overlay_lock:
        _overlays.pop(file_identity(game), None)


def overlay_of(game: Path) -> Overlay | None:
    """The overlay registered over the game file `game`, if any."""
    return _overlays.get(file_identity(game))


@contextmanager
def overlaid(game: Path, overlay: Overlay | None):
    """`register_overlay` for the length of a `with` (nothing when `overlay` is None)."""
    if overlay is None:
        yield
        return
    register_overlay(game, overlay)
    try:
        yield
    finally:
        unregister_overlay(game)


def _normal(path: str) -> str:
    return "/".join(p for p in path.replace("\\", "/").split("/") if p)


class RomFS:
    def __init__(self, path: Path):
        """The RomFS of the game file `path`. Its tables (and the index of its files, once made) are kept for the next
        RomFS of the same file, the same size and time (`identity`): a run makes one per step, and reading them (and
        indexing thousands of files) again each time was a second or more of every run."""
        self.path = Path(path)
        status = os.stat(self.path)
        self.identity = (os.path.abspath(self.path), status.st_size, status.st_mtime_ns)
        with _kept_lock:
            kept = _kept.get(self.identity)
            if kept is not None:
                _kept.move_to_end(self.identity)
        if kept is None:
            kept = self._read_tables()
            with _kept_lock:
                _kept[self.identity] = kept
                while len(_kept) > TABLES_KEPT:
                    _kept.popitem(last=False)
        self._tables = kept
        self.title_id, self.level3, self.data_offset = kept["title_id"], kept["level3"], kept["data_offset"]
        self.dirs, self.files = kept["dirs"], kept["files"]

    @property
    def _index(self) -> dict[str, int] | None:
        return self._tables.get("index")

    def _read_tables(self) -> dict:
        with open_container(self.path) as f:
            ncch_offset, ncch = read_ncch(f)
            title_id = ncch[0x108:0x110][::-1].hex()
            romfs_offset, romfs_size = struct.unpack_from("<II", ncch, 0x1B0)
            if not romfs_size:
                raise ExtractError.of(NO_ROMFS)
            start = ncch_offset + romfs_offset * MEDIA_UNIT
            f.seek(start)
            ivfc = read_exactly(f, 0x60, "the RomFS header")
            if ivfc[:4] != b"IVFC":
                raise ExtractError.of(INVALID_ROMFS)
            master_hash_size = struct.unpack_from("<I", ivfc, 0x08)[0]
            level3_block = 1 << struct.unpack_from("<I", ivfc, 0x4C)[0]
            level3 = start + _align(0x60 + master_hash_size, level3_block)
            f.seek(level3)
            header = read_exactly(f, 0x28, "the RomFS")
            (_, _, _, dir_meta_offset, dir_meta_size, _, _, file_meta_offset, file_meta_size,
             data_offset) = struct.unpack("<10I", header)
            f.seek(level3 + dir_meta_offset)
            dirs = read_exactly(f, dir_meta_size, "the RomFS")
            f.seek(level3 + file_meta_offset)
            files = read_exactly(f, file_meta_size, "the RomFS")
        return {"title_id": title_id, "level3": level3, "data_offset": data_offset, "dirs": dirs, "files": files}

    @staticmethod
    def _name(table: bytes, at: int, length: int) -> str:
        return table[at:at + length].decode("utf-16-le")

    def _children(self, dir_offset: int):
        """(name, is_dir, offset) of the entries of a directory."""
        _, _, child, file_offset, _, _ = struct.unpack_from("<6I", self.dirs, dir_offset)
        while child != NONE:
            name_length = struct.unpack_from("<I", self.dirs, child + 0x14)[0]
            yield self._name(self.dirs, child + 0x18, name_length), True, child
            child = struct.unpack_from("<I", self.dirs, child + 0x04)[0]
        while file_offset != NONE:
            name_length = struct.unpack_from("<I", self.files, file_offset + 0x1C)[0]
            yield self._name(self.files, file_offset + 0x20, name_length), False, file_offset
            file_offset = struct.unpack_from("<I", self.files, file_offset + 0x04)[0]

    def _find(self, path: str) -> int | None:
        """The metadata offset of a file. The index of every file is built on the first lookup: scanning a folder
        per lookup made reading the thousands of files of a big folder take a quarter of a minute."""
        index = self._tables.get("index")
        if index is None:
            index = {}
            for name, offset in self._walk_entries(0, ""):
                index.setdefault(name, offset)
            self._tables["index"] = index
        return index.get(_normal(path))

    def _walk_entries(self, dir_offset: int, prefix: str):
        for name, is_dir, offset in self._children(dir_offset):
            if is_dir:
                yield from self._walk_entries(offset, f"{prefix}{name}/")
            else:
                yield prefix + name, offset

    def exists(self, path: str) -> bool:
        return self._find(path) is not None

    def _overlay(self, path: str) -> Overlay | None:
        """The overlay of this game file that holds `path`, if one is registered."""
        if not _overlays:
            return None
        overlay = _overlays.get(self.identity)
        return overlay if overlay is not None and _normal(path) in overlay.paths else None

    def read_base(self, path: str) -> bytes:
        """The game file's own bytes of `path`, whatever overlay is registered."""
        entry = self._find(path)
        if entry is None:
            raise FileNotFoundError(f"{path} is not in the RomFS of {self.path.name}")
        data_offset, data_size = struct.unpack_from("<QQ", self.files, entry + 0x08)
        with open_container(self.path) as f:
            f.seek(self.level3 + self.data_offset + data_offset)
            return read_exactly(f, data_size, f"{path} in the RomFS")

    def read(self, path: str) -> bytes:
        overlay = self._overlay(path)
        if overlay is None:
            return self.read_base(path)
        if not self.exists(path):
            raise FileNotFoundError(f"{path} is not in the RomFS of {self.path.name}")
        return overlay.read(_normal(path), lambda: self.read_base(path))

    def head(self, path: str, length: int) -> tuple[int, bytes]:
        """(the file's size, its first `length` bytes), without reading the rest of the file (an overlay's file is made
        whole first)."""
        if self._overlay(path) is not None:
            data = self.read(path)
            return len(data), data[:length]
        entry = self._find(path)
        if entry is None:
            raise FileNotFoundError(f"{path} is not in the RomFS of {self.path.name}")
        data_offset, data_size = struct.unpack_from("<QQ", self.files, entry + 0x08)
        with open_container(self.path) as f:
            f.seek(self.level3 + self.data_offset + data_offset)
            return data_size, read_exactly(f, min(length, data_size), f"{path} in the RomFS")

    def entries(self):
        """(path, absolute offset in the file open_container returns, size) of every file: the game file's own, an
        overlay's not applied."""
        for name, entry in self._walk_entries(0, ""):
            data_offset, data_size = struct.unpack_from("<QQ", self.files, entry + 0x08)
            yield name, self.level3 + self.data_offset + data_offset, data_size

    def walk(self, dir_offset: int = 0, prefix: str = ""):
        """Every file path of the RomFS."""
        for name, _ in self._walk_entries(dir_offset, prefix):
            yield name
