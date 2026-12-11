"""Expeditions posted as quests (option seamless_coop, Multijugador total, a row of Mod Settings' Gameplay group): the
Everwood's expedition (quests 45000-45002) posted to the Quest Board as a quest
the group can join. expedition_post.c and expedition_post_quest.c do it from the sites below; this patcher places the
blocks (the code, the row's number, the variable that holds the poster's record on a joiner's console) and points
the sites at them. The button on the map's expedition window comes from layout.py (the lobby's ui430).

The poster's record of the rank and its rare bit ride in the board post; every console that departs plays them. The
save is never written: the game reads the poster's record in the save's place.

Update's executable; every site's call is checked first. The version maps carry the sites to the base games and MH4G.
"""

from __future__ import annotations

import struct

from core.game.executable.code_space import CodeSpaceError, Layout, bl_target, load_layout
from core.game.files import game_layout
from core.game.files.gui.lyt import name_hash
from core.gameplay.expedition_post import layout as panes

BLOCK = "expedition_post"
QUEST_BLOCK = "expedition_post_quest"
DATA = "expedition_post_data"
MARKS = "expedition_post_marks"
STATE = "expedition_post_state"
NO_OPTION = 0xFF                    # expedition_post.c NO_OPTION: the build has no row
FIRST_QUEST = 45000                 # the Everwood's expeditions: 45000 + rank (expedition_post.h EXPEDITION_FIRST)
RANKS = 3
QUEST_IDS = tuple(FIRST_QUEST + rank for rank in range(RANKS))
DATA_SIZE = 4                       # expedition_post.c struct expedition_post_data
MARKS_SIZE = 956                    # expedition_post.c struct expedition_post_marks
LANGUAGES = ("jpn", "eng", "fre", "spa", "ger", "ita")   # by game control + 0x11, the game's text language
LABEL_CHARS = 24
ASK_CHARS = 48

# The calls the blocks take over: site -> (the game function called there, the block's function)
CALLS = {
    0x243344: (0x23A3CC, "expedition_post_send"),     # FUN_00242f48: the board post of a quest with no record
    0x69B518: (0x6AA194, "expedition_start"),         # FUN_0069b504: a quest starts
    0x69B9FC: (0xC1E46C, "expedition_record"),        # FUN_0069b504: Low Rank's record read
    0xA36E04: (0x9AC3A4, "expedition_join_gate"),     # FUN_00a36d34: A on a Quest Board sheet
    0x69BA28: (0xC1E46C, "expedition_record"),        # FUN_0069b504: High Rank's record read
    0x69BA54: (0xC1E46C, "expedition_record"),        # FUN_0069b504: G Rank's record read
    0xA61D38: (0xA6C234, "expedition_info_frame"),    # FUN_00a61a0c: the map's expedition window, a frame
}
# The quest's rare-bit reads (the quest scene's, the executable's)
QUEST_CALLS = {
    0x25A77C: (0xC22B5C, "expedition_rare"),          # FUN_0025a698: the first mark of the forest's quest
    0x25A7D4: (0xC22B5C, "expedition_rare"),          # FUN_0025a698: the second
    0x25A834: (0xC22B5C, "expedition_rare"),          # FUN_0025a698: the third
    0x6AB62C: (0xC22B5C, "expedition_rare"),          # FUN_006ab4bc: the result's
}


def supports_expedition_post(code: bytes) -> bool:
    """True if every site holds the update's call (not yet patched)."""
    try:
        return all(bl_target(code, at) == callee for at, (callee, _) in {**CALLS, **QUEST_CALLS}.items())
    except struct.error:
        return False


def post_data(option: int | None = None) -> bytes:
    """The block expedition_post_data (expedition_post.c struct expedition_post_data): the row's number (None: none)."""
    return struct.pack("<B3x", NO_OPTION if option is None else option)


def _texts(settings: dict, pick, chars: int) -> bytes:
    """The texts of each language the game can run in (the game's language byte's order), as the current game's files
    take them (MH4G: its chosen language in every slot), each 0-ended unless full."""
    out = b""
    files = game_layout.languages()
    for lang in LANGUAGES:      # a language the game has no files of (MH4U's Japanese): English; MH4G: its own
        text = pick(settings, lang if lang in files else "eng" if "eng" in files else files[0])
        out += text.encode("utf-16-le").ljust(2 * chars, b"\x00")
    return out


def marks_data(layouts: panes.Places | None | bool = None, curated: dict | None = None) -> bytes:
    """The block expedition_post_marks (expedition_post.c struct expedition_post_marks): the name hashes of the window's
    group, the new button's null and text, the game's cursor and the new button's, how far the new button's touch region
    lies from Depart's, whether the run's layouts have the button (`layouts`: the places of Depart's panes, which the
    code writes; None or False: they do not), the hubs, the button's label and the question before the post in each
    language the game can run in, and last Depart's null and frame hashes with the game's values of the panes the code
    squeezes and the squeezed ones (layout.py `Places`)."""
    settings = panes.load_settings(curated)
    places = layouts if isinstance(layouts, panes.Places) else None
    if layouts is True:
        raise CodeSpaceError("expedition post: the layouts' places are needed, not a flag")
    out = bytearray(struct.pack("<5If4B", name_hash(panes.WINDOW_GROUP), name_hash(panes.POST),
                                name_hash(panes.POST_TEXT), name_hash(panes.CURSOR), name_hash(panes.POST_CURSOR),
                                panes.post_offset(settings), int(places is not None), *settings["hubs"]))
    out += _texts(settings, panes.label, LABEL_CHARS)
    out += _texts(settings, panes.ask, ASK_CHARS)
    out += struct.pack("<2I", name_hash(panes.BUTTON), name_hash(panes.FRAME))
    zero = (0.0,) * len(panes.PLACE_FIELDS)
    out += struct.pack(f"<{2 * len(zero)}f", *(places.own if places else zero), *(places.squeezed if places else zero))
    if len(out) != MARKS_SIZE:
        raise CodeSpaceError(f"{MARKS}: {len(out)} bytes, expedition_post.c's struct has {MARKS_SIZE}")
    return bytes(out)


def patch_expedition_post(code: bytes, layout: Layout | None = None, option: int | None = None,
                          layouts: panes.Places | None | bool = None) -> bytes:
    """`code` (the update's executable, extended) with posted expeditions. `option`: the number of Mod Settings' row
    (mod_options.py OPTION_IDS seamless_coop) when the build has it; without it the feature is always on. `layouts`:
    the places of Depart's panes in the run's lobby layouts, which have the buttons (layout.expedition_files,
    layout.expedition_places); the code shows them only then (False or None: no button). Run inside
    session.recording() (the town's blocks are the town's pack's)."""
    if not supports_expedition_post(code):
        raise CodeSpaceError("expedition post: a quest start, board post or record read is not the update's "
                             "(another executable, or already patched)")
    layout = layout or load_layout()
    out = bytearray(code)
    layout.place(out, BLOCK)
    layout.place(out, QUEST_BLOCK)
    layout.place(out, DATA, post_data(option))
    layout.place(out, MARKS, marks_data(layouts))
    layout.reserve(out, STATE)
    for at, (callee, function) in CALLS.items():
        layout.hook(out, at, layout.symbol(BLOCK, function), calls=callee)
    for at, (callee, function) in QUEST_CALLS.items():
        layout.hook(out, at, layout.symbol(QUEST_BLOCK, function), calls=callee)
    return bytes(out)
