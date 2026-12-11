"""The Quest Board in the villages: the stage lists of the village
kinds (curated/difficulty.json caravan_hall village_kinds: the quest girl's towns) name the board's layout ui413.

The Hall towns' stage lists load ui413 from their room archives (the game's FUN_00c10ce8 reads each kind's list of
layout paths and screen bytes from the table at STAGE_LISTS); a village's lists do not, and a path whose file no loaded
archive holds is read as a null file and faults (interface/mod_settings/box_appearance.py). layout.py puts ui413 in
every language's core_lobby.arc, which loads with the town; here every village kind's list is copied into the block
`caravan_hall_lists` with ui413 after the others (the earlier layouts keep their places; a kind without a list gets one
of ui413 alone), its screen byte the Hall's (the touch screen, 1), and the table's entry points to the copy. The copy
is made of the entry as the earlier patches left it (the item box's, which gives the same kinds ui415, and the
single-screen mode's bytes), so this one runs after them.

The paths are the block's own strings (curated/caravan_hall.json village_lists, which holds each village list's game
paths and screen bytes): the game's path strings sit at other places, and at other byte alignments, in MH4G, where no
word-wise pair can reach them. The executable's entries are checked against that curated list: the screen bytes always,
the path strings where the executable's strings can be read (the update's and the base games' canonical image; the
pointers of MH4G's lists read as holes). A pointer an earlier patch added after the game's paths (the item box's
ui415) is copied as it is and noted for the versions.
"""

from __future__ import annotations

import json
import struct

from core.game.data.paths import CURATED_DIR
from core.game.executable.blocks import CARAVAN_HALL_LISTS_SIZE
from core.game.executable.code_space import BASE_ADDRESS, CodeSpaceError, Layout, load_layout, note_game_pointers
from core.gameplay.difficulty.data import load_tuning

BLOCK = "caravan_hall_lists"
STAGE_LISTS = 0xFB8088                      # FUN_00c10ce8's table: per stage kind (layout paths, screen bytes)
STAGE_ENTRY = 8
STAGE_KINDS = 17
LIST_END = 0xFF                             # the byte after a list's screen bytes
TOP_SCREEN = 0                              # a screen byte: 0 the top screen, 1 the touch screen
MAX_PATHS = 16
SETTINGS_FILE = CURATED_DIR / "caravan_hall.json"


def settings(curated: dict | None = None) -> dict:
    """curated/caravan_hall.json village_lists, checked: the board's path and screen byte and, per village kind that
    has a list, its paths and screen bytes (one byte per path)."""
    value = (curated if curated is not None else
             json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))["village_lists"]["value"]
    board, lists = value["board"], value["lists"]
    if not isinstance(board["path"], str) or board["screen"] not in range(LIST_END):
        raise CodeSpaceError("caravan_hall.json village_lists.board: a path and a screen byte")
    for kind, entry in lists.items():
        if not kind.isdigit() or not 0 <= int(kind) < STAGE_KINDS or not entry["paths"] \
                or len(entry["paths"]) != len(entry["screens"]) or len(entry["paths"]) >= MAX_PATHS:
            raise CodeSpaceError(f"caravan_hall.json village_lists.lists.{kind}: a kind below {STAGE_KINDS}, "
                                 f"as many screen bytes as paths")
    return value


def _word(code: bytes, address: int) -> int:
    return struct.unpack_from("<I", code, address - BASE_ADDRESS)[0]


def _entry(code: bytes, kind: int) -> tuple[int, int]:
    return struct.unpack_from("<2I", code, STAGE_LISTS + STAGE_ENTRY * kind - BASE_ADDRESS)


def _paths(code: bytes, address: int) -> list[int]:
    out = []
    while address and (pointer := _word(code, address + 4 * len(out))) and len(out) < MAX_PATHS:
        out.append(pointer)
    return out


def _string(code: bytes, address: int) -> str | None:
    start = address - BASE_ADDRESS
    if not 0 <= start < len(code):
        return None
    end = code.find(b"\0", start, start + 0x40)
    return code[start:end].decode("latin1") if end > start else None


def village_kinds() -> list[int]:
    return list(load_tuning()["caravan_hall"]["village_kinds"])


def _game_list(kind: int, curated: dict) -> tuple[list[str], list[int]]:
    entry = curated["lists"].get(str(kind), {"paths": [], "screens": []})
    return entry["paths"], entry["screens"]


def _screens_fit(found: bytes, screens: list[int]) -> bool:
    """A list's screen bytes are the curated ones, a layout single-screen mode moved to the top screen excepted
    (interface/single_screen: Cathar's talisman choice ui474, 1 -> 0)."""
    return len(found) == len(screens) and all(byte in (screen, TOP_SCREEN) for byte, screen in zip(found, screens))


def supports_village_lists(code: bytes, layout: Layout | None = None) -> bool:
    """`code` has the village kinds' lists as the game and the earlier patches leave them: each kind's curated paths'
    screen bytes at its entry, or the top screen's where single-screen mode moved a layout there (a kind with no
    curated list has no entry or only what an earlier patch added), the path
    strings the executable can show equal to the curated ones, no list naming ui413 yet and none already in this
    block."""
    curated = settings()
    block = (layout or load_layout()).block(BLOCK)
    for kind in village_kinds():
        if not 0 <= kind < STAGE_KINDS:
            return False
        names, screens = _game_list(kind, curated)
        paths, bytes_at = _entry(code, kind)
        if block.address <= paths < block.end or (bool(paths) != bool(bytes_at)):
            return False
        pointers = _paths(code, paths)
        if len(pointers) < len(names):
            return False
        if bytes_at and not _screens_fit(code[bytes_at - BASE_ADDRESS:bytes_at - BASE_ADDRESS + len(names)], screens):
            return False
        for k, pointer in enumerate(pointers):
            text = _string(code, pointer)
            if text is not None and text != (names[k] if k < len(names) else text) \
                    or text == curated["board"]["path"]:
                return False
    return True


def lists_data(code: bytes, base: int, curated: dict | None = None
               ) -> tuple[bytes, dict[tuple[int, int], tuple[int, int]], list[tuple[int, int]]]:
    """The block's bytes at address `base`: the paths' strings, then per distinct (paths, bytes) entry of the village
    kinds its paths (the curated ones as the block's strings, what an earlier patch added after them as it is, then
    ui413) and a 0, and its screen bytes with the board's byte and LIST_END (padded to a word with it); the game's entry
    -> the block's, and the (offset, size) of each copied game pointer (the words the versions move)."""
    curated = settings() if curated is None else curated
    board, screen = curated["board"]["path"], curated["board"]["screen"]
    texts = dict.fromkeys([path for entry in curated["lists"].values() for path in entry["paths"]] + [board])
    data, at_text = bytearray(), {}
    for text in texts:
        at_text[text] = base + len(data)
        data += text.encode("latin1") + b"\0"
        data += bytes(-len(data) % 4)
    moved, game_words = {}, []
    for entry in dict.fromkeys(_entry(code, kind) for kind in village_kinds()):
        kind = next(k for k in village_kinds() if _entry(code, k) == entry)
        names, own_screens = _game_list(kind, curated)
        pointers = _paths(code, entry[0])
        extra = pointers[len(names):]
        first = entry[1] - BASE_ADDRESS
        extra_bytes = code[first + len(names):first + len(pointers)] if entry[1] else b""
        if entry[1]:        # the game's layouts' bytes as the earlier patches left them (single-screen mode's top)
            own_screens = list(code[first:first + len(names)])
        at = len(data)
        out = [at_text[name] for name in names] + extra + [at_text[board]]
        for k in range(len(extra)):
            game_words.append((at + 4 * (len(names) + k), 4))
        data += struct.pack(f"<{len(out) + 1}I", *out, 0)
        screens = bytes(own_screens) + bytes(extra_bytes) + bytes((screen,))
        screens += bytes((LIST_END,)) * (4 - len(screens) % 4)
        moved[entry] = (base + at, base + len(data))
        data += screens
    if len(data) > CARAVAN_HALL_LISTS_SIZE:
        raise CodeSpaceError(f"{BLOCK}: the lists take {len(data)} bytes, the block {CARAVAN_HALL_LISTS_SIZE}")
    return bytes(data) + bytes(CARAVAN_HALL_LISTS_SIZE - len(data)), moved, game_words


def patch_village_lists(code: bytes, layout: Layout | None = None) -> bytes:
    """`code` with every village kind loading ui413 too: its list copied into the block with ui413 after the others,
    and its entry of STAGE_LISTS pointing at the copy. Refuses an executable whose lists are not as `supports_
    village_lists` wants (patched already, or another game)."""
    layout = layout or load_layout()
    if not supports_village_lists(code, layout):
        raise CodeSpaceError("the village kinds' stage lists are not the update's: already patched or another game")
    base = layout.address(BLOCK)
    data, moved, game_words = lists_data(code, base)
    out = bytearray(code)
    layout.place(out, BLOCK, data)
    for at, size in game_words:
        note_game_pointers(base + at, data[at:at + size])
    for kind in village_kinds():
        struct.pack_into("<2I", out, STAGE_LISTS + STAGE_ENTRY * kind - BASE_ADDRESS, *moved[_entry(code, kind)])
    return bytes(out)


def stage_layouts(kind: int) -> tuple[str, ...]:
    """The layouts this module adds to stage kind `kind`'s list (the game GUI's pool check counts them)."""
    return ("ui413",) if kind in village_kinds() else ()


__all__ = ["BLOCK", "lists_data", "patch_village_lists", "settings", "stage_layouts", "supports_village_lists",
           "village_kinds"]
