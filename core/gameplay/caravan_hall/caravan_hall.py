"""The Caravan's quests in the Gathering Hall: at the Hall's Low and High Rank
counters, R at the rank cards presents the Caravan's counter of that rank (its cards, quests and look; with the
Caravan's High Rank, X switches its two ranks as at the Caravan's counter) or the Hall's own again, and its quests can
then be posted and played together; a Caravan quest taken or posted in a Hall town shows the lower half of its ticket
and of its Quest Board sheet's tab in orange. caravan_hall.c does it from hooks in the
town's pack; this patcher places its blocks: the code, the row, the launcher's byte and the quest holder's field
(caravan_hall_data, resident), the combined load list (caravan_hall_list: the Hall's list as the run has it, moved by
gameplay/quests/new_quests.py or not, then the Caravan's quests it lacks) and the panel's and marks' data
(caravan_hall_marks: the panes' name hashes, the colour, the rule's quests and towns, the panel's place and lines). Run
it after new_quests. The panes come from layout.py (a run with the game's files: `marks`).
Canonical (update) addresses; the version maps do the base games and MH4G.
"""

from __future__ import annotations

import struct

from core.game.executable import session
from core.game.files import game_layout
from core.game.executable.canonical import TRAP
from core.game.executable.code_space import (
    BASE_ADDRESS, COND_ALWAYS, COND_EQ, REGIONS, CodeSpaceError, Layout, bl_target, load_layout,
)
from core.game.files.gui.lyt import name_hash
from core.interface.game_gui import geometry
from core.gameplay.caravan_hall import layout as panes
from core.gameplay.caravan_hall.village_lists import patch_village_lists, supports_village_lists
from core.gameplay.difficulty.data import load_tuning
from core.gameplay.expedition_post.expedition_post import QUEST_IDS
from core.gameplay.quests.quest_lists import (
    CARAVAN_LIST, CARAVAN_LIST_LENGTH, HALL_LIST, HALL_LIST_LENGTH, HALL_LIST_WORDS,
)

BLOCK = "caravan_hall"
DATA = "caravan_hall_data"
LIST = "caravan_hall_list"
EXPEDITION_LIST = "caravan_hall_expeditions"   # the Hall's list and the posted expeditions' quests (no Caravan's)
VILLAGE_LIST = "caravan_hall_village_list"     # a village's: the Caravan's own count, its table, the Hall's it lacks
MARKS = "caravan_hall_marks"
CARD = "caravan_hall_card"
VILLAGE = "caravan_hall_village"
VILLAGE_KINDS = 7                      # caravan_hall.c VILLAGE_KINDS
STATE = "caravan_hall_state"
JOIN = "caravan_hall_join"              # the join card's variable (caravan_hall.c struct caravan_hall_join)
NO_OPTION = 0xFF                        # caravan_hall.c NO_OPTION: no row
ABSENT = 0xFE                           # caravan_hall.c ABSENT: the build has no Caravan in the Hall (only expeditions)
CARAVAN_LAST = 9999                     # the Caravan's quests: ids up to 9999 (the game's test, 0x6A22FC)
NEW_QUEST_LIST = "hall_quest_list"      # new_quests.py's block, the Hall's list when the run has new quests
# The quest holder's field of the id table its list was loaded from (the list of files the next word), in the update's
# layout (both MH4U base games' too) and in MH4G's, whose quest manager's fields from + 0xDxxx on sit 0x808 lower
# (its FUN_0069af48 stores the table at + 0xDDFC): the data block's word, which the rebase writes
# (session.note_version_data)
HOLDER_TABLE = 0xE604
HOLDER_TABLE_BY_VERSION = {"jpn_base": 0xDDFC}

# FUN_0069af48: the literal of the Caravan's table (set 0), beside the Hall's (HALL_LIST_WORDS[0], set 1)
CARAVAN_WORD = 0x69B20C
# FUN_0069af48's store of the set's table into holder + 0xE604 (`str r0, [sb]`), reached from the set's choice
TABLE_SITE = 0x69B1BC
TABLE_WORD = 0xE5890000
TABLE_HOOK = "caravan_hall_table_hook"
# The calls the block takes over: site -> (the game function called there, the call's condition, the block's function)
CALLS = {
    0x69B26C: (0x69AF48, COND_EQ, "caravan_hall_load"),        # FUN_0069b250: `bleq FUN_0069af48`, the Hall's set
    0x69B360: (0x69CAA8, COND_ALWAYS, "caravan_hall_category"),  # FUN_0069b250: `bl FUN_0069caa8`, a quest's category
    0x9B3C00: (0x9DF900, COND_ALWAYS, "caravan_hall_cards"),   # FUN_009b3a2c, the counter's state 1: the rank cards
    0x9B4604: (0x9BAFBC, COND_ALWAYS, "caravan_hall_leave"),   # FUN_009b3a2c: the counter left (states 6 and 11)
    0x660B78: (0xB8D614, COND_EQ, "caravan_hall_ticket"),      # FUN_00660ad0: `bleq FUN_00b8d614`, a hunter's ticket
    0x9CA648: (0xA48DA0, COND_ALWAYS, "caravan_hall_sheet"),   # FUN_009ca5f0: a Quest Board sheet
    # the villages: the set 0's load, the girl's network test, the
    # counter's accept tests and the board's sheet and join tests
    0x69B27C: (0x69AF48, COND_EQ, "caravan_hall_village_load"), # FUN_0069b250: `bleq FUN_0069af48`, a village's set
    0x9EBBBC: (0x2B5AC8, COND_ALWAYS, "caravan_hall_net_shim"),    # the quest girl: `bl FUN_002b5ac8`, networked
    0x9EC534: (0x2B5AC8, COND_ALWAYS, "caravan_hall_net_shim"),    # her talk start (NPC 2): networked marks + 0x43
    0x9EC56C: (0x2B5AC8, COND_ALWAYS, "caravan_hall_net_shim"),    # ... (NPC 0x47, her copy in the other villages)
    0xA40BEC: (0x2B5AC8, COND_ALWAYS, "caravan_hall_idle_net_shim"),   # FUN_00a40b94: an NPC's idle line, networked
    0x9B3EF4: (0x2B5AD8, COND_ALWAYS, "caravan_hall_stage_shim"),  # FUN_009b3a2c, state 4: the Hall's kinds
    0x9B3F10: (0x2B5AD8, COND_ALWAYS, "caravan_hall_stage_shim"),  # ... 0xF
    0x9B3F24: (0x2B5AD8, COND_ALWAYS, "caravan_hall_stage_shim"),  # ... 0xE
    # ... a Hall's accept done (offline, after the online post): the Guildmarm's send-off, the girl's own in a village
    0x9B4008: (0x9BCB90, COND_ALWAYS, "caravan_hall_send_off"),
    0x9B4280: (0x9BCB90, COND_ALWAYS, "caravan_hall_send_off"),
    0x9B42F4: (0x9BCB90, COND_ALWAYS, "caravan_hall_send_off"),
    0xA48F54: (0x2B5AD8, COND_ALWAYS, "caravan_hall_sheet_kind_shim"),   # FUN_00a48da0: a sheet's kind test (hub in r5)
    0xA36FC0: (0x2B5AD8, COND_ALWAYS, "caravan_hall_join_kind_shim"),    # FUN_00a36d34: the join test (hub in fp)
    # the join card as one more card of the board: A, the pad's vertical and horizontal tests, the touch boxes
    0x9DF954: (0x9AC3A4, COND_ALWAYS, "caravan_hall_pad_a"),        # FUN_009df900: `bl FUN_009ac3a4`, A
    0x9DFEE4: (0x9B3830, COND_ALWAYS, "caravan_hall_dirs"),         # FUN_009df900: `bl FUN_009b3830`, `tst r0, #3`
    0x9DFFDC: (0x9B3830, COND_ALWAYS, "caravan_hall_dirs_gate"),    # FUN_009df900: `bl FUN_009b3830`, `tst r0, #0xC`
    0xA69DF4: (0xD8E494, COND_ALWAYS, "caravan_hall_touch"),        # FUN_00a69c10: `bl FUN_00d8e494`, the boxes
    # a quest's unlock test (FUN_00a15b60) picks its rules by the town's kind: a presented Caravan's quests by its own
    0xA15B80: (0x2B5AD8, COND_ALWAYS, "caravan_hall_unlock_kind_shim"),  # kinds 1 and 0xC: the Hall's numbers
    0xA15B98: (0x2B5AD8, COND_ALWAYS, "caravan_hall_unlock_kind_shim"),  # kind 0xF: its own numbers
    # the join card's board: chosen without the girl's goodbye, and B at its list back to her counter's cards
    0x9B3DD8: (0x9BCB90, COND_ALWAYS, "caravan_hall_leave_phrase"),   # FUN_009b3a2c: the cards left, the goodbye
    0x9B4318: (0x9AF568, COND_ALWAYS, "caravan_hall_leave_wait"),     # ... state 0xB's wait for it
    0xAA6DA0: (0x9BCDAC, COND_ALWAYS, "caravan_hall_board_done"),     # FUN_00aa6b4c: the session checks' close
    0xAA73A4: (0x9BCDAC, COND_ALWAYS, "caravan_hall_board_back"),     # ... sub-state 8's: B at its list
    0xAA7484: (0x9BCDAC, COND_ALWAYS, "caravan_hall_board_done"),     # ... a quest joined
    0x9B3990: (0x9BCB90, COND_ALWAYS, "caravan_hall_greeting"),       # FUN_009b3864: a counter's greeting
    0x9B3AA0: (0x9AF568, COND_ALWAYS, "caravan_hall_greeting_wait"),  # FUN_009b3a2c: state 0's wait for it
    0xA144B0: (0x9D6AA4, COND_ALWAYS, "caravan_hall_talk_mode_shim"),  # FUN_00a1445c: an NPC's lines, the talk mode
    # a village's Open-air Kitchen with Seamless Co-op: its networked tests, the game's offline way
    0x9ACDA4: (0x2B5AC8, COND_ALWAYS, "caravan_hall_kitchen_net_shim"),  # FUN_009acd44: the kitchen closed, networked
    0x9AD3CC: (0x2B5AC8, COND_ALWAYS, "caravan_hall_kitchen_net_shim"),  # the town's state 0xD: the cook's line
    0x2CFA28: (0x2B5AC8, COND_ALWAYS, "caravan_hall_kitchen_net_shim"),  # FUN_002cf934: the bench sat, networked
    # a member standing by at a village's Quest Gate: A at "(A) Exit Standby" ends it
    0x9DF8C8: (0xA67AA4, COND_ALWAYS, "caravan_hall_standby"),     # FUN_009df264, state 6: the prompt, a frame
}
# The two loads of the counter's hub that carry it on (`ldrb`): site -> (the instruction, the block's stub). The online
# post's (FUN_009b3a2c, state 6) and the accept's (FUN_009bcfa0, into game control + 0xD7D) read the real hub
HUB_LOADS = {
    0x9B419C: (0xE5D431B3, "caravan_hall_post_hub"),      # ldrb r3, [r4, #0x1B3]
    0x9BCFE4: (0xE5D801B3, "caravan_hall_accept_hub"),    # ldrb r0, [r8, #0x1B3]
}
# caravan_hall.c struct caravan_hall_marks
LANGUAGES = ("jpn", "eng", "fre", "spa", "ger", "ita")   # by game control + 0x11, the game's text language
LINE_CHARS = 16
KINDS = 4
MARKS_SIZE = 1268
NO_WAY = -1.0                           # caravan_hall.c panel_way below 0: the touch screen's panel keeps its place
ANGLE_PER_DEGREE = 182.04444885253906   # FUN_00a496b0's literal (0xA49B8C): u16 angle units per degree
CARD_SIZE = 488                         # caravan_hall.c struct caravan_hall_card
SIDE_WAY = 200                          # aspect_side_way: 200 (w - 1), how far a group moves to a side of the picture


def _word(code: bytes, address: int) -> int:
    return struct.unpack_from("<I", code, address - BASE_ADDRESS)[0]


def _ids(data: bytes, offset: int, length: int) -> list[int]:
    """The u16 ids at `offset` of `data` up to their 0 (at most `length`)."""
    ids = []
    for k in range(length):
        quest = struct.unpack_from("<H", data, offset + 2 * k)[0]
        if quest == 0:
            break
        ids.append(quest)
    return ids


def supports_caravan_hall(code: bytes) -> bool:
    """Whether `code` has the quest lists' load, the categories and the counter's cards as the update's executable."""
    return (len(code) >= CARAVAN_LIST + 2 * CARAVAN_LIST_LENGTH - BASE_ADDRESS and
            _word(code, CARAVAN_WORD) == CARAVAN_LIST and _word(code, TABLE_SITE) == TABLE_WORD and
            all(bl_target(code, at, cond) == callee for at, (callee, cond, _) in CALLS.items()) and
            all(_word(code, at) == word for at, (word, _) in HUB_LOADS.items()))


def hall_ids(code: bytes, layout: Layout) -> list[int]:
    """The Hall's load list as `code` has it: the game's table, or new_quests' block (read from the run's image of the
    town's pack, inside session.recording()). A version whose word naming the table is a hole of its map (MH4G: TRAP
    in the canonical image, which new quests cannot move) loads the game's table, the same ids (a run of the map)."""
    table = _word(code, HALL_LIST_WORDS[0])
    if table in (HALL_LIST, TRAP):
        return _ids(code, HALL_LIST - BASE_ADDRESS, HALL_LIST_LENGTH)
    block = layout.block(NEW_QUEST_LIST)
    if table != block.address:
        raise CodeSpaceError(f"the Hall's quest list is at {table:#x}: neither the game's nor {NEW_QUEST_LIST}")
    region = REGIONS[block.region]
    notes = session.current()
    image = notes.packs.get(region.pack) if notes is not None else None
    if image is None:
        raise CodeSpaceError(f"{NEW_QUEST_LIST} is in pack {region.pack}: run the patcher inside session.recording()")
    return _ids(image, block.address - region.start, len(block.data) // 2)


def combined_ids(code: bytes, layout: Layout, expeditions: bool = False) -> list[int]:
    """The combined load list: the Hall's list, then the Caravan's quests (ids up to CARAVAN_LAST) it lacks, and with
    `expeditions` the posted expeditions' quests (expedition_post.QUEST_IDS) too."""
    hall = hall_ids(code, layout)
    caravan = _ids(code, CARAVAN_LIST - BASE_ADDRESS, CARAVAN_LIST_LENGTH)
    known = set(hall)
    ids = [*hall, *(quest for quest in caravan if quest <= CARAVAN_LAST and quest not in known)]
    return [*ids, *(quest for quest in QUEST_IDS if expeditions and quest not in ids)]


def village_ids(code: bytes, layout: Layout) -> tuple[int, list[int]]:
    """A village's load list: how many of the Caravan's own quests start it, and the list (the Caravan's table as the
    game has it, the posted expeditions' quests among them, then the Hall's quests it lacks): the categories of the
    quest girl's counter take the Caravan's own, the game's own counter's; the Hall's are there for the posts."""
    caravan = _ids(code, CARAVAN_LIST - BASE_ADDRESS, CARAVAN_LIST_LENGTH)
    known = set(caravan)
    return len(caravan), [*caravan, *(quest for quest in hall_ids(code, layout) if quest not in known)]


def expedition_ids(code: bytes, layout: Layout) -> list[int]:
    """The list a build that posts expeditions loads in the Hall while its Caravan is off: the Hall's list and the
    expeditions' quests."""
    hall = hall_ids(code, layout)
    return [*hall, *(quest for quest in QUEST_IDS if quest not in hall)]


def hall_data(option: int | None = None, seamless: int | None = None, expeditions: int | bool | None = False) -> bytes:
    """The block caravan_hall_data (caravan_hall.c struct caravan_hall_data): the row's number (None: the build has
    no row; ABSENT: no Caravan in the Hall), Seamless Co-op's row's (None: none; at On the Caravan's quests are on and
    its own row hidden), whether it posts expeditions (`expeditions`: False no; None or the number of the row that
    turns them on) and the quest holder's field (the update's)."""
    posts = expeditions is not False
    return struct.pack("<BBBBI", NO_OPTION if option is None else option, NO_OPTION if seamless is None else seamless,
                       int(posts), NO_OPTION if expeditions in (None, True, False) else expeditions, HOLDER_TABLE)


def village_data(lists: bool = True) -> bytes:
    """The block caravan_hall_village (caravan_hall.c struct caravan_hall_village): the villages' town kinds (the quest
    girl's counter; curated/difficulty.json caravan_hall village_kinds, the same rule 9 reads); none when the villages'
    stage lists could not take the board's layout (`lists` False), which leaves the quest girl's counter the game's."""
    kinds = load_tuning()["caravan_hall"]["village_kinds"] if lists else []
    if len(kinds) > VILLAGE_KINDS:
        raise CodeSpaceError(f"{VILLAGE}: {len(kinds)} village kinds for {VILLAGE_KINDS}")
    return struct.pack("<B7B", len(kinds), *kinds, *[0] * (VILLAGE_KINDS - len(kinds)))


def _utf16_line(line: str) -> bytes:
    data = line.encode("utf-16-le")
    if len(data) > 2 * LINE_CHARS:
        raise CodeSpaceError(f"{MARKS}: the line {line!r} is longer than {LINE_CHARS} characters")
    return data.ljust(2 * LINE_CHARS, b"\0")


def null_turn(degrees: float) -> float:
    """A null's turn as the game writes its cards' (FUN_00a496b0: the u16 angle of `degrees` clockwise, as a float)."""
    return float(int(0.5 + degrees * ANGLE_PER_DEGREE) & 0xFFFF)


def card_data(texts: dict[str, list[str]], curated: dict | None = None) -> bytes:
    """The block caravan_hall_card (caravan_hall.c struct caravan_hall_card): the join card's name hashes, its slots
    (curated/caravan_hall.json join_card: the bottom row's columns and the corner, each a layout point and turn), the
    corner's scale, the game's cursor (scale, brightness), the bottom row's shift with the heading, the touch box's
    size, the tab's column and its lines of each text language the game can run in (`texts`: layout.card_texts), as
    the current game's files take them (MH4G: its chosen language in every slot)."""
    card = panes.load_settings(curated)["join_card"]
    out = bytearray(struct.pack("<3I", name_hash(panes.CARD), *(name_hash(panes.card_line(k))
                                                               for k in range(panes.CARD_LINES))))
    for slot in [*card["slots"], card["corner"]]:
        out += struct.pack("<3f", *panes.slot_place(slot), null_turn(slot[2]))
    out += struct.pack("<5f", card["corner"][3], card["cursor"]["scale"], *card["cursor"]["bright"],
                       card["heading_shift"])
    out += struct.pack("<2fB3x", *card["hit"], card["tab_column"])
    files = game_layout.languages()
    for lang in LANGUAGES:
        lines = texts.get(lang if lang in files else "eng" if "eng" in files else files[0], [])
        for k in range(panes.CARD_LINES):
            out += _utf16_line(lines[k] if k < len(lines) else "")
    if len(out) != CARD_SIZE:
        raise CodeSpaceError(f"{CARD}: {len(out)} bytes, caravan_hall.c's struct has {CARD_SIZE}")
    return bytes(out)


def panel_way(single_screen: bool, edge_width: float = 1.0) -> float:
    """caravan_hall.c panel_way: in single-screen mode how far the board grew to the right on the installed ratio's
    picture (the interface `edge_width` times the game's width; aspect_side_way's units), NO_WAY on the touch screen."""
    return SIDE_WAY * (edge_width - 1.0) if single_screen else NO_WAY


def marks_data(layouts: bool = True, curated: dict | None = None, single_screen: bool = False,
               edge_width: float = 1.0) -> bytes:
    """The block caravan_hall_marks (caravan_hall.c struct caravan_hall_marks): the panes' name hashes (layout.py:
    the two panels' and R alone's beside the X hint), the orange, the Caravan's quests and the Hall's town kinds
    (curated/difficulty.json caravan_hall), whether the run's layouts have the panes (`layouts`), the panel's place
    (the touch screen's, or with `single_screen` the top screen's, its board grown to an interface `edge_width`
    times the game's width) and its lines of each text language the game can run in, as the current game's files
    take them (MH4G: its chosen language in every slot)."""
    settings = panes.load_settings(curated)
    rule = load_tuning()["caravan_hall"]
    kinds = rule["town_kinds"]
    if len(kinds) > KINDS:
        raise CodeSpaceError(f"{MARKS}: {len(kinds)} town kinds for {KINDS}")
    red, green, blue, alpha = settings["orange"]
    out = bytearray(struct.pack("<I3I6I8II4I", name_hash(panes.CARDS_GROUP),
                                *(name_hash(panes.panel_null(view)) for view in panes.VIEWS),
                                name_hash(panes.KEY_NULL),
                                *(name_hash(panes.panel_line(view, k)) for view in panes.VIEWS
                                  for k in range(panes.LINES)),
                                *(name_hash(panes.ticket_copy(i, k)) for i in range(panes.TICKETS) for k in (0, 1)),
                                name_hash(panes.BOARD_GROUP),
                                *(name_hash(panes.sheet_copy(n)) for n in range(1, panes.SHEETS + 1))))
    out += struct.pack("<IHBB4B", red | green << 8 | blue << 16 | alpha << 24, rule["max_quest"], len(kinds),
                       int(layouts), *kinds, *[0] * (KINDS - len(kinds)))
    screen = geometry.SCREEN_SIZES["top" if single_screen else "bottom"][0]
    out += struct.pack("<3f", *panes.panel_place(screen, settings), panel_way(single_screen, edge_width))
    files = game_layout.languages()
    for lang in LANGUAGES:      # a language the game has no files of (MH4U's Japanese): English; MH4G: its own
        for view in panes.VIEWS:
            lines = panes.view_lines(settings, view, lang if lang in files else "eng" if "eng" in files else files[0])
            for k in range(panes.LINES):
                out += _utf16_line(lines[k] if k < len(lines) else "")
    if len(out) != MARKS_SIZE:
        raise CodeSpaceError(f"{MARKS}: {len(out)} bytes, caravan_hall.c's struct has {MARKS_SIZE}")
    return bytes(out)


def patch_caravan_hall(code: bytes, layout: Layout | None = None, option: int | None = None,
                       seamless: int | None = None, marks: bool = False, single_screen: bool = False,
                       edge_width: float = 1.0, card: dict[str, list[str]] | None = None, caravan: bool = True,
                       expeditions: int | bool | None = False) -> bytes:
    """`code` (the update's executable, extended) with the Caravan's quests at the Hall's counters. `option`: the
    number of Mod Settings' row (mod_options.py OPTION_IDS caravan_quests) when the build has it; `seamless`: the
    number of Seamless Co-op's row (OPTION_IDS seamless_coop), at On which the Caravan's quests are on; `marks`: the
    run's layouts have the panel's and the marks' panes (layout.caravan_files), which the code shows only then;
    `single_screen`: the cards are on the top screen, whose board grows to an interface `edge_width` times the game's
    width (the installed aspect ratio's, with its backdrops grown; 1 without); `card`: the join card's lines of each
    language (layout.card_texts), none without the game's files. `caravan` False: no Caravan in the Hall, only the
    posted expeditions' quests in the Hall's list (`expeditions`: False the build posts none, None or the number of
    the row (mod_options.py OPTION_IDS seamless_coop) that turns them on). Run inside session.recording() (the
    blocks are the town's pack's)."""
    if not supports_caravan_hall(code):
        raise CodeSpaceError("unexpected code at the quest lists' load or the counter's cards: the Caravan's quests in "
                             "the Hall need the update's executable (or it is already patched)")
    layout = layout or load_layout()
    out = bytearray(code)
    ids = combined_ids(code, layout, expeditions is not False)
    size = len(layout.block(LIST).data)
    if 2 * (len(ids) + 1) > size:
        raise CodeSpaceError(f"{LIST}: {len(ids)} quests for a block of {size // 2 - 1}")
    exp_ids = expedition_ids(code, layout)
    exp_size = len(layout.block(EXPEDITION_LIST).data)
    if 2 * (len(exp_ids) + 1) > exp_size:
        raise CodeSpaceError(f"{EXPEDITION_LIST}: {len(exp_ids)} quests for a block of {exp_size // 2 - 1}")
    own, village = village_ids(code, layout)
    village_size = len(layout.block(VILLAGE_LIST).data)
    if 2 * (len(village) + 2) > village_size:
        raise CodeSpaceError(f"{VILLAGE_LIST}: {len(village)} quests for a block of {village_size // 2 - 2}")
    layout.place(out, BLOCK)
    layout.place(out, DATA, hall_data(option if caravan else ABSENT, seamless, expeditions))
    session.note_version_data(layout.block(DATA).address + 4, HOLDER_TABLE_BY_VERSION)
    layout.place(out, LIST, struct.pack(f"<{len(ids)}H", *ids).ljust(size, b"\0"))
    layout.place(out, EXPEDITION_LIST, struct.pack(f"<{len(exp_ids)}H", *exp_ids).ljust(exp_size, b"\0"))
    layout.place(out, VILLAGE_LIST, struct.pack(f"<{len(village) + 1}H", own, *village).ljust(village_size, b"\0"))
    layout.place(out, MARKS, marks_data(marks, single_screen=single_screen, edge_width=edge_width))
    villages = marks and supports_village_lists(bytes(out), layout)   # the board's layout is in the lobby's ARC (marks)
    layout.place(out, VILLAGE, village_data(villages))
    layout.place(out, CARD, card_data(card or {}))
    layout.reserve(out, STATE)
    layout.reserve(out, JOIN)
    layout.hook(out, TABLE_SITE, layout.symbol(BLOCK, TABLE_HOOK), original=struct.pack("<I", TABLE_WORD))
    for at, (callee, cond, function) in CALLS.items():
        layout.hook(out, at, layout.symbol(BLOCK, function), calls=callee, cond=cond)
    for at, (word, stub) in HUB_LOADS.items():
        layout.hook(out, at, layout.symbol(BLOCK, stub), original=struct.pack("<I", word))
    if villages:    # a run with the game's files has ui413 in the lobby's ARC (layout.py): the villages' lists name it
        return patch_village_lists(bytes(out), layout)
    return bytes(out)
