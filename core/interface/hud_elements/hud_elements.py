"""HUD Layout: Mod Settings > Interface > HUD Layout lists some of the quest HUD's
elements, and A on one opens an editor where the D-pad moves it, L and R change its size, A keeps it, B and Y put back
what it had and its installed size and place (hud_editor.c). Every frame the element is drawn at the choice, so a
change shows at once. The choices are the hunter's, kept in the card file's tail after the jukebox's block.

Elements: the minimap (on an emulator only, since it needs every map layout in the mod), the Hunting Horn's songs
(interface/horn_songs/, wherever the songs are) and the full mod's Ultimate Move ring (gameplay/ultimate/ring.py).

* The minimap: the map layouts (every `MAP_ARC`, each language) and the map's icons (ui250 of core_quest.arc) get a
  null around each root group's children (wrapper_name; wrap_minimap_files: after the HUD size scaled them, so a choice
  scales the installed files); hud_minimap_frame gives the nulls the choice on the top screen.
* The songs: horn_songs.c places its list's null from the choice.

The executable (the update's, canonical) changes in:

* FUN_002adedc (the card file's writer): its call of FUN_00c1ac78 at STORE_AT, the game's last copy into the plain
  file, becomes `bl hud_store_stub` (the call, then the choices into the file's tail: before the jukebox's block
  at 0x2ADFDC and Heavenfall Beta's sidecar's split at 0x2ADFE0, which takes the whole tail out of MH4U's file);
* FUN_002adc98 (the card file's reader): its `mov r0, #1` at LOAD_AT, after its last copy, becomes `bl hud_load_stub`
  (the choices from the file, then the move);
* FUN_00af52a0 (sMhMain::frame), through the quest's shared hooks: a frame-only entry for the minimap
  (interface/quest_layouts/);
* FUN_00b84170 (the quest HUD's update) and FUN_00b826bc (its frame), with the minimap: with a menu open they hide the
  minimap every frame (their calls of FUN_00b98ddc at HUD_HIDE_AT / MENU_HIDE_AT and of FUN_005a7f90 at
  HUD_VARIANTS_AT / MENU_VARIANTS_AT); the calls go to hud_map_hide and hud_map_variants, which run the minimap's own
  frame (FUN_00b866dc) instead while the editor has it open in a quest and no other reason of the game hides it.

The code is units of mod_settings_code (hud_elements.c, hud_editor.c, hud_elements_stub.s); this module places its
data block and makes the hooks. Update's executable only; the version maps carry it to the base games.
"""

from __future__ import annotations

import json
import struct
from collections.abc import Collection, Iterator, Mapping
from pathlib import Path

from core.game.files import game_layout
from core.game.data.paths import CURATED_DIR
from core.game.executable.blocks import GAME_SYMBOLS, HUD_ELEMENTS_DATA_SIZE
from core.game.executable.code_space import BASE_ADDRESS, CodeSpaceError, Layout, bl_target, load_layout
from core.game.files.arc import parse_arc, write_arc
from core.game.files.gui.lyt import LYT_TYPE_HASH, LytFormatError, Pane, name_hash, parse_lyt

TUNING_FILE = CURATED_DIR / "hud_elements.json"
CODE, DATA = "mod_settings_code", "hud_elements_data"
STATE = "hud_elements_state"
ELEMENTS = 8                    # hud_elements.h HUD_ELEMENTS
ELEMENT_IDS = {"minimap": 0, "horn": 1, "ultimate": 2}     # hud_elements.h HUD_*; never move or reuse a number
MAX_SIZES = 16                  # hud_elements.h HUD_SIZES
CHOICE = 6                      # struct hud_choice
MAP_WRAPPERS = 8                # hud_elements.h HUD_MAP_WRAPPERS: a map layout's root groups wrapped, at most (up to 7)
ICON_WRAPPERS = 24              # HUD_ICON_WRAPPERS: ui250's (22), named after the maps' (B200: the map's own groups
                                # are told apart, their place the one every group is scaled about)
MAX_WRAPPERS = MAP_WRAPPERS + ICON_WRAPPERS
ELEMENT_DATA = struct.Struct("<7f4B")           # struct hud_element_data
HEADER = struct.Struct(f"<{MAX_WRAPPERS}I4f")   # struct hud_data: the wrappers' hashes, the visible pixels
TAIL = struct.Struct(f"<{MAX_SIZES}B6BH")       # the sizes, their count, the sample, the quest's mode, the moves, help
WRAPPER = "hf_minimap"          # the nulls around each minimap root group's children (hud_minimap_frame): this, "_"
                                # and the root group's place among those wrapped, since a layout's names are its own
QUEST_MODE = 1                  # sGameControl + 0x2B in a quest
MINIMAP_ANCHOR = (72.0, 120.0)  # the map frame's top right corner in its layouts (interface/hud/build.py)
MINIMAP_TOP = 16.0              # the frame's top on the screen, x 272-400 at 5:3
MINIMAP_SIDE = 128.0
MINIMAP_ICONS = "ui250"         # the map's icons in core_quest.arc
QUEST_ARC = "core_quest.arc"
HALF_WIDTH, HALF_HEIGHT = 200.0, 120.0          # the top screen's half sides at 5:3, pixels
SCREEN_WIDTH = 2 * HALF_WIDTH
# the card file: the jukebox's block from its tail's start (music/jukebox/block.py), then this
CARD_AT = 0x78BC8
CARD_BLOCK = 4 + ELEMENTS * CHOICE
CARD_SIZE = 0x78C00
# The hooks: (address, the word the game has there, the stub)
STORE_AT = 0x2ADFD8                             # FUN_002adedc: bl FUN_00c1ac78 (card_sets_out)
STORE_CALLS = GAME_SYMBOLS["card_sets_out"]
LOAD_AT = 0x2ADDEC                              # FUN_002adc98: mov r0, #1, after its last copy
LOAD_WORD = 0xE3A00001
# The quest HUD's calls that hide the minimap with a menu open (B199): FUN_00b826bc's (a menu of FUN_0019fbf0's)
MENU_HIDE_AT = 0xB82A2C                         # bl FUN_00b98ddc
MENU_VARIANTS_AT = 0xB82A40                     # bl FUN_005a7f90
# ... and FUN_00b84170's (the HUD updated; the START menu, FUN_005e7108, among its reasons to hide the minimap)
HUD_HIDE_AT = 0xB84610                          # bl FUN_00b98ddc
HUD_VARIANTS_AT = 0xB84624                      # bl FUN_005a7f90


class HudElementsError(ValueError):
    """The curated hud_elements.json is not what the editor can use."""


def load_tuning(path: Path = TUNING_FILE) -> dict:
    """The curated sizes and moves. Refuses sizes that are not 1 to MAX_SIZES whole numbers from 10 to 250, smallest
    first and each once, and moves out of their bytes."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    tuning = {}
    for key in ("sizes", "move"):
        entry = raw.get(key)
        if not isinstance(entry, dict) or "value" not in entry or not isinstance(entry.get("description"), str):
            raise HudElementsError(f"hud_elements.json: {key} must be {{\"value\": ..., \"description\": ...}}")
        tuning[key] = entry["value"]
    sizes = tuning["sizes"]
    if not isinstance(sizes, list) or not 1 <= len(sizes) <= MAX_SIZES or sorted(set(sizes)) != sizes \
            or any(isinstance(s, bool) or not isinstance(s, int) or not 10 <= s <= 250 for s in sizes):
        raise HudElementsError(f"hud_elements.json: sizes are 1 to {MAX_SIZES} whole percents from 10 to 250, "
                               "smallest first, each once")
    move = tuning["move"]
    limits = {"hold_frames": 255, "ramp_frames": 255, "max_speed": 16}
    if not isinstance(move, dict) or set(move) != set(limits) or any(
            isinstance(move[k], bool) or not isinstance(move[k], int) or not 1 <= move[k] <= top
            for k, top in limits.items()):
        raise HudElementsError("hud_elements.json: move holds hold_frames and ramp_frames (1 to 255) and "
                               "max_speed (1 to 16)")
    return tuning


def wrapper_name(place: int) -> str:
    """The wrapper null of the `place`-th root group a layout has wrapped."""
    return f"{WRAPPER}_{place:02d}"


def wrapper_hashes() -> list[int]:
    return [name_hash(wrapper_name(place)) for place in range(MAX_WRAPPERS)]


def available_elements(minimap: bool, horn: bool, ultimate: bool = False) -> tuple[str, ...]:
    """The elements a mod's HUD Layout list has, in ELEMENT_IDS' order: the minimap with its files (`minimap`: an
    emulator's mod made from the game's files), the songs with the songs (`horn`), the ring with it (`ultimate`)."""
    return tuple(key for key, on in (("minimap", minimap), ("horn", horn), ("ultimate", ultimate)) if on)


def _read(code: bytes, address: int, size: int) -> bytes:
    at = address - BASE_ADDRESS
    return bytes(code[at:at + size]) if 0 <= at and at + size <= len(code) else b""


def sample_note_set(code: bytes | None) -> int:
    """The note set the songs show while edited with no horn held: the first of the game's 50 with the most songs (the
    list's tallest), by FUN_00277e68's rule (every note of the song one of the set's three); 0 without the tables."""
    from core.interface.horn_songs.layout import ROWS
    songs = _read(code, GAME_SYMBOLS["horn_song_notes"], 75 * 4) if code else b""
    sets = _read(code, GAME_SYMBOLS["horn_note_triplets"], 50 * 3) if code else b""
    if len(songs) != 75 * 4 or len(sets) != 50 * 3:
        return 0
    best, most = 0, -1
    for index in range(50):
        notes = set(sets[3 * index:3 * index + 3])
        count = sum(1 for song in range(75) if any(songs[4 * song:4 * song + 4])
                    and all(n == 0 or n in notes for n in songs[4 * song:4 * song + 4]))
        if min(count, ROWS) > most:
            best, most = index, min(count, ROWS)
    return best


def element_data(key: str, factor: float, edge: tuple[float, float]) -> bytes:
    """struct hud_element_data of the element `key` at the HUD size `factor` and the interface's `edge` (width, height
    against the game's): its installed scale, its top right corner in pixels where the install put it, its box at
    scale 1, the minimap's corner in its layouts' coordinates; shown."""
    from core.interface.horn_songs import layout as horn
    width, height = edge
    shift_x, shift_y = HALF_WIDTH * (width - 1), HALF_HEIGHT * (height - 1)     # the HUD keeps to the corner
    if key == "minimap":
        return ELEMENT_DATA.pack(factor, SCREEN_WIDTH + shift_x, MINIMAP_TOP - shift_y, MINIMAP_SIDE,
                                 MINIMAP_SIDE + horn.MINIMAP_OVERHANG, *MINIMAP_ANCHOR, 1, 0, 0, 0)
    tuning = horn.load_tuning()
    left, top, right, bottom = horn.list_box(tuning, factor)
    scale = horn.list_scale(factor, tuning)
    return ELEMENT_DATA.pack(scale, right + shift_x, top - shift_y, (right - left) / scale, (bottom - top) / scale,
                             0.0, 0.0, 1, 0, 0, 0)


def data_block(elements: Collection[str], factor: float = 1.0, edge: tuple[float, float] = (1.0, 1.0),
               code: bytes | None = None, tuning: dict | None = None, records: Mapping | None = None) -> bytes:
    """The block hud_elements_data (struct hud_data): the wrappers' hashes, the top screen's visible pixels at the
    installed ratio, the sizes, the sample note set (from `code`), the quest's mode, the moves, the description's
    message, then each element's data (`records`' for one whose feature makes it; zero for one the mod lacks)."""
    from core.interface.mod_settings.mod_texts import message_index
    tuning = tuning or load_tuning()
    unknown = set(elements) - (set(ELEMENT_IDS) & {"minimap", "horn", *(records or {})})
    if unknown:
        raise HudElementsError(f"no HUD element or record {sorted(unknown)}: the elements are {list(ELEMENT_IDS)}")
    width, height = edge
    sizes, move = tuning["sizes"], tuning["move"]
    data = HEADER.pack(*wrapper_hashes(), HALF_WIDTH - HALF_WIDTH * width, HALF_WIDTH + HALF_WIDTH * width,
                       HALF_HEIGHT - HALF_HEIGHT * height, HALF_HEIGHT + HALF_HEIGHT * height)
    data += TAIL.pack(*sizes, *[0] * (MAX_SIZES - len(sizes)), len(sizes), sample_note_set(code), QUEST_MODE,
                      move["hold_frames"], move["ramp_frames"], move["max_speed"], message_index("hud_edit_help"))
    by_id = {ELEMENT_IDS[key]: (records or {}).get(key) or element_data(key, factor, edge) for key in elements}
    data += b"".join(by_id.get(i, bytes(ELEMENT_DATA.size)) for i in range(ELEMENTS))
    if len(data) != HUD_ELEMENTS_DATA_SIZE:
        raise HudElementsError(f"hud_elements_data is {HUD_ELEMENTS_DATA_SIZE} bytes, the block makes {len(data)}")
    return data


def _word(code: bytes | bytearray, at: int) -> int:
    return struct.unpack_from("<I", code, at - BASE_ADDRESS)[0]


def supports_hud_elements(code: bytes) -> bool:
    """`code` (the update's executable, canonical) has the card file's instructions the hooks replace."""
    return len(code) >= STORE_AT + 4 - BASE_ADDRESS and bl_target(code, STORE_AT) == STORE_CALLS \
        and _word(code, LOAD_AT) == LOAD_WORD


def patch_hud_elements(code: bytes, elements: Collection[str], factor: float = 1.0,
                       edge: tuple[float, float] = (1.0, 1.0), layout: Layout | None = None,
                       records: Mapping | None = None) -> bytes:
    """`code`, which patch_mod_options has given the page (its block holds the C), with HUD Layout's data for
    `elements` at the HUD size `factor` and `edge` (`records`: data_block's), the card file's two hooks, and with the
    minimap the frame-only entry of the quest's shared hooks. Refuses an executable without the page's block or whose
    card sites are not the game's instructions."""
    from core.interface.quest_layouts.quest_layouts import add_quest_layout, frame_only
    if not elements:
        return code
    if not supports_hud_elements(code):
        raise CodeSpaceError("unexpected code at the card file's writer or reader: HUD Layout needs the update's "
                             "executable, patched once")
    layout = layout or load_layout()
    block = layout.block(CODE)
    if bytes(code[block.address - BASE_ADDRESS:block.end - BASE_ADDRESS]) != block.data:
        raise CodeSpaceError("Mod Settings' block is not in the executable: patch_mod_options comes first")
    out = bytearray(code)
    layout.place(out, DATA, data_block(elements, factor, edge, code, records=records))
    layout.reserve(out, STATE)
    menu_sites = tuple((site, GAME_SYMBOLS[callee], function) for hide, variants in
                       ((MENU_HIDE_AT, MENU_VARIANTS_AT), (HUD_HIDE_AT, HUD_VARIANTS_AT))
                       for site, callee, function in ((hide, "minimap_hide", "hud_map_hide"),
                                                      (variants, "minimap_variants", "hud_map_variants")))
    if "minimap" in elements and any(bl_target(code, site) != callee for site, callee, _ in menu_sites):
        raise CodeSpaceError("unexpected code at the quest HUD's hiding of the minimap (FUN_00b826bc): HUD Layout's "
                             "minimap needs the update's executable, patched once")
    layout.hook(out, STORE_AT, layout.symbol(CODE, "hud_store_stub"), calls=STORE_CALLS)
    layout.hook(out, LOAD_AT, layout.symbol(CODE, "hud_load_stub"), original=struct.pack("<I", LOAD_WORD))
    if "minimap" in elements:
        add_quest_layout(out, frame_only(layout.symbol(CODE, "hud_minimap_frame")), layout)
        for site, callee, function in menu_sites:     # B199: the minimap drawn while its editor is open
            layout.hook(out, site, layout.symbol(CODE, function), calls=callee)
    return bytes(out)


def wrap_layout(data: bytes, fallback: Pane | None = None, icons: bool = False) -> bytes:
    """A layout with a wrapper null around each root group's children (the k-th group with panes, wrapper_name(k), or
    for the map's icons, `icons`, wrapper_name(MAP_WRAPPERS + k)): nothing moves (each null is at (0, 0), scale 1, a
    copy of the layout's plain null, else of `fallback`, a plain null of another layout: a null's record names no
    texture). A layout already wrapped is returned as it is; one with more root groups than its names (MAP_WRAPPERS,
    ICON_WRAPPERS), or with no plain null and no fallback, is refused."""
    lyt = parse_lyt(data)
    roots = [root for root in lyt.roots if root.children]
    if any(root.children[0].name.startswith(WRAPPER + "_") for root in roots):
        return data
    first, most = (MAP_WRAPPERS, ICON_WRAPPERS) if icons else (0, MAP_WRAPPERS)
    if len(roots) > most:
        kind = "the minimap icons' layout" if icons else "a minimap layout"
        raise HudElementsError(f"{kind} with {len(roots)} root groups: HUD Layout wraps {most}")
    try:
        template = lyt.plain_null()
    except LytFormatError:
        if fallback is None:
            raise
        template = fallback
    for place, root in enumerate(roots):
        lyt.wrap_children(root, wrapper_name(first + place), template)
    return lyt.to_bytes()


def wrap_arc(raw: bytes, names: Collection[str] | None = None, fallback: Pane | None = None,
             icons: bool = False) -> bytes:
    """The ARC with every layout (or those of `names`) wrapped (wrap_layout, with `fallback` and `icons`)."""
    arc = parse_arc(raw)
    for entry in arc.entries:
        if entry.type_hash == LYT_TYPE_HASH and (names is None or entry.name.split("\\")[-1] in names):
            entry.data = wrap_layout(entry.data, fallback, icons)
    return write_arc(arc)


def _icons_layout(raw: bytes) -> bytes:
    return next(entry.data for entry in parse_arc(raw).entries
                if entry.type_hash == LYT_TYPE_HASH and entry.name.split("\\")[-1] == MINIMAP_ICONS)


def _fallbacks(rom, files: Mapping[str, bytes]) -> dict[str, Pane]:
    """Each language's plain null of the map icons' layout (ui250 of core_quest.arc, `files`' copy or the game's)."""
    return {lang: parse_lyt(_icons_layout(files.get(game_layout.lang_arc(lang, QUEST_ARC)) or
                                          rom.read(game_layout.lang_arc(lang, QUEST_ARC)))).plain_null()
            for lang in game_layout.languages()}


def wrap_minimap_files(rom, files: Mapping[str, bytes]) -> Iterator[tuple[str, bytes]]:
    """(RomFS path, new ARC) of each language's core_quest.arc with its map icons' layout wrapped and of every map ARC
    wrapped, each on `files`' copy when an earlier step made one (the HUD size's, scaled), else the game's. A map
    layout without a plain null of its own copies the icons' (ui250's) of its language."""
    from core.interface.hud.build import MAP_ARC
    fallbacks = _fallbacks(rom, files)
    for path in rom.walk():
        found = game_layout.split_lang_arc(path)
        if found and MAP_ARC.fullmatch(found[1]):
            yield path, wrap_arc(files.get(path) or rom.read(path), fallback=fallbacks[found[0]])
    for lang in game_layout.languages():
        path = game_layout.lang_arc(lang, QUEST_ARC)
        yield path, wrap_arc(files.get(path) or rom.read(path), {MINIMAP_ICONS}, icons=True)


def wrap_new_map_files(rom, files: Mapping[str, bytes]) -> dict[str, bytes]:
    """`files` (RomFS path -> data: a new map's files, core/maps/misty_peaks) with every map ARC among them wrapped as
    wrap_minimap_files wraps the game's (the fallback the game's icons'); the other files as they are."""
    from core.interface.hud.build import MAP_ARC
    fallbacks = _fallbacks(rom, {})
    out = dict(files)
    for path, raw in files.items():
        found = game_layout.split_lang_arc(path)
        if found and MAP_ARC.fullmatch(found[1]):
            out[path] = wrap_arc(raw, fallback=fallbacks[found[0]])
    return out


__all__ = ["CARD_AT", "CARD_BLOCK", "CODE", "DATA", "ELEMENTS", "ELEMENT_IDS", "HUD_HIDE_AT", "HUD_VARIANTS_AT",
           "HudElementsError", "ICON_WRAPPERS", "LOAD_AT", "MAP_WRAPPERS", "MAX_SIZES", "MAX_WRAPPERS", "MENU_HIDE_AT",
           "MENU_VARIANTS_AT", "STATE",
           "STORE_AT", "WRAPPER", "available_elements", "data_block", "element_data", "load_tuning",
           "patch_hud_elements", "sample_note_set", "supports_hud_elements", "wrap_arc", "wrap_layout",
           "wrap_minimap_files", "wrap_new_map_files", "wrapper_hashes", "wrapper_name"]
