"""The START menu's third page, Mod Settings (blocks `mod_settings_stub`,
`mod_settings_code`, `mod_settings_data`, `aspect_list_data`, variables `mod_settings_state`, `aspect_list_state`).

The game's START menu has two pages of eight lines each. These functions change, in the update's executable (canonical):

- FUN_0060cd50, which sets the menu up when it opens: the page count (+0x10) becomes 3, so Left and Right reach the new
  page and the pager prints "x/3" (`mov r2,#2` at PAGE_COUNT);
- FUN_005e8050, which fills the page's lines each frame: on a page past the second it calls mod_menu_page (`strhne` at
  PAGE_FILL becomes a `blne`), which sets the row count, the line table and the enable bytes, and its last test lets the
  third page reach the redraw (PAGE_TEST, three instructions);
- FUN_00600658, the action of the line under the cursor: where it would return 0xFF (`mov r0,#0xFF` at LINE_ACTION) it
  asks mod_line_action, which gives ACTION for the page's first row;
- FUN_005f6c8c, the list's frame: the jump past its table of actions (at PICK) goes through the stub, which on ACTION
  calls mod_menu_pick and goes on to the same decide sound;
- FUN_0060fc2c, a line's description: its first instruction (DESCRIPTION) goes through the stub, which keeps ACTION and
  over from the game's table and writes the line's help;
- FUN_005f6ae4, the sub-screen's frame: its call of FUN_00607910 (at SUBSCREEN) goes through the stub, which runs
  mod_menu_frame for the menu's kind KIND and the game's function for any other;
- FUN_0060d058, which every close of the menu runs: its call of FUN_005e86b0 (at CLOSE) goes through the stub, which
  first ends the bind of the big list's pager if a screen of ours held it;
- under Mod Settings, the rows of the touch screen's buttons (touch_rows.py: their actions follow ACTION, and their
  hooks of the panels' hit tests and of the touch bar are among SITES).

From there it is the game's own widgets, driven as its sub-screens drive them, with ui020's panes for every list size
(ten_rows.py): the small list, up to ten rows a page, refilled for each list of the table and for each page of a list of
up to 20 rows (the menu's title bar then says "1/2" or "2/2"), and from a list's row the big list of up to ten rows a
page with its title (aspect_list.c, the aspect ratios; option_list.c, an option's values). A page of n rows shows its n
rows in a frame of n, no empty row. Up and Down go round the page's rows, Left and Right turn its pages. The small
lists come from the curated mod_settings.json, in the data block (`settings_data`), so a new row or a new level costs
only data. Message indices come from `mod_texts`.
"""

import json
import struct
from collections.abc import Collection, Mapping
from functools import reduce
from operator import or_
from pathlib import Path

from core.cheats.aspect_table import menu_ratios, ratio_text
from core.game.data.paths import CURATED_DIR
from core.game.executable import save_base, session
from core.game.executable.blocks import ASPECT_LIST_DATA_SIZE, MOD_SETTINGS_DATA_SIZE, MOD_SETTINGS_PANE_HASHES
from core.game.executable.code_space import (
    BASE_ADDRESS, COND_HI, COND_NE, CodeSpaceError, Layout, encode_branch, load_layout,
)
from core.interface.mod_settings.mod_texts import message_index, message_indices
from core.interface.mod_settings.touch_rows import SITES as TOUCH_SITES
from core.interface.mod_settings.touch_rows import patch_touch_rows

SETTINGS_FILE = CURATED_DIR / "mod_settings.json"
STUB, CODE, DATA, LIST_DATA = "mod_settings_stub", "mod_settings_code", "mod_settings_data", "aspect_list_data"
VARIABLES = ("mod_settings_state", "aspect_list_state")

ACTION = 0x14                   # the line's action: the game's table of actions (FUN_005f6c8c) ends at 0x13
KIND = 0x2F                     # the menu's sub-screen kind (+0xA) while the list is open: no reader of +0xA knows it
SUBLIST_ROWS = 5                # the game's own rows of its small list (FUN_0060caec, FUN_005e87b4, FUN_0060fbc0)
LIST_PAGE_ROWS = 10             # a page of a small list: the game's rows and ui020's five more (ten_rows.py)
MAX_ROWS = 2 * LIST_PAGE_ROWS   # a list's rows: two pages, with the page numbers in the menu's title bar
MAX_LISTS = 24                  # the small lists the data block has room for (mod_settings.c)
MAX_TABLE = 112                 # their rows, together: the top list and five full lists below it, with room left
ENTRY_HIDDEN = 0x40             # an entry's launcher byte: the row leaves the page while hide_by's option is On
NO_LIST = 0xFF                  # in a list: it has no parent; in an entry: it opens a screen
# The screens an entry can open, by their number in mod_settings.c: the aspect ratios (aspect_list.c), an option's
# values (option_list.c), the item wheel's (radial_editor.c), HUD Layout's editor of one element (hud_editor.c) and none
# (a row that only shows its description: a credit, credits.py)
SCREENS = ("aspect_list", "option_list", "radial_menu", "hud_element", "info")
LIST_TEXTS = ("aspect_help", "aspect_row", "aspect_marked")      # struct aspect_list_data's, before the ratios' names
LIST_ROWS = 10                  # a page of the big list: the game's 8 rows and ui020's two more (ten_rows.py)
LINES_PER_PAGE = 8              # the lines of a page's table (FUN_005e8050)
MENU_FILE = 3                   # core_common's file 3, Menu_<lang> (the game's own lines are there)
PLACEHOLDER_MESSAGE = 0x199     # Menu's "- - - - -", the empty lines of the game's second page in a quest
# How much later the START menu's list binder (start_list_ui) holds its fields in the versions whose binder differs
# (mod_settings.c list_ui_shift, zero in the update and MH4U's base games): its pane refs from the texts' on, and its
# sprites' and animations'. MH4G's (FUN_0056e0e4) binds 21 groups and 12 nulls where the update's (FUN_0058e3ac)
# binds 20 and 11
LIST_UI_SHIFT = ({"jpn_base": 4}, {"jpn_base": 0xC})

# Where each patch goes, with the word the update's executable has there
PAGE_COUNT = 0x60CD64           # FUN_0060cd50: mov r2,#2
PAGE_FILL = 0x5E80EC            # FUN_005e8050: strhne r9,[r5,#0xC], only reached on a page past the second
PAGE_TEST = 0x5E810C            # FUN_005e8050: cmp r0,#0; cmpne r0,#1; bne PAGE_EXIT
PAGE_EXIT = 0x5E8470
LINE_ACTION = 0x6006C0          # FUN_00600658: mov r0,#0xFF
PICK = 0x5F6E80                 # FUN_005f6c8c: b 0x5F746C, the decide sound of an action past the table
DESCRIPTION = 0x60FC2C          # FUN_0060fc2c: str lr,[sp,#-4]!
SUBSCREEN = 0x5F6AF0            # FUN_005f6ae4: bl FUN_00607910
CLOSE = 0x60D06C                # FUN_0060d058: bl FUN_005e86b0
SITES = {
    PAGE_COUNT: 0xE3A02002,
    PAGE_FILL: 0x11C590BC,
    PAGE_TEST: 0xE3500000,
    PAGE_TEST + 4: 0x13500001,
    PAGE_TEST + 8: 0x1A0000D5,
    LINE_ACTION: 0xE3A000FF,
    PICK: 0xEA000179,
    DESCRIPTION: 0xE52DE004,
    SUBSCREEN: 0xEB004386,
    CLOSE: 0xEBFF6D8F,
    **TOUCH_SITES,
}
MOV_R2_3, CMP_R0_2, NOP = 0xE3A02003, 0xE3500002, 0xE320F000


class ModSettingsError(ValueError):
    """The curated mod_settings.json is not what the menu can show."""


def _value(raw: dict, key: str):
    entry = raw.get(key)
    if not isinstance(entry, dict) or "value" not in entry or not isinstance(entry.get("description"), str):
        raise ModSettingsError(f"mod_settings.json: {key} must be {{\"value\": ..., \"description\": ...}}")
    return entry["value"]


def load_zone(path: Path = SETTINGS_FILE) -> dict:
    """The curated place of a character's choices: {"offset", "magic" (4 bytes), "version"}."""
    zone = _value(json.loads(Path(path).read_text(encoding="utf-8")), "save_zone")
    magic = zone.get("magic") if isinstance(zone, dict) else None
    if not isinstance(magic, str) or len(magic) != 4 or not magic.isascii():
        raise ModSettingsError("mod_settings.json: save_zone's magic must be 4 ASCII characters")
    return {"offset": zone["offset"], "magic": magic.encode("ascii"), "version": zone["version"]}


def load_card_zone(path: Path = SETTINGS_FILE) -> dict:
    """The curated place of a character's choices of options 53 on, in its own Guild Card: {"offset" (in the card),
    "size", "magic" (4 bytes), "version"}."""
    zone = _value(json.loads(Path(path).read_text(encoding="utf-8")), "card_zone")
    magic = zone.get("magic") if isinstance(zone, dict) else None
    if not isinstance(magic, str) or len(magic) != 4 or not magic.isascii():
        raise ModSettingsError("mod_settings.json: card_zone's magic must be 4 ASCII characters")
    if not all(isinstance(zone.get(key), int) and zone[key] > 0 for key in ("offset", "size", "version")):
        raise ModSettingsError("mod_settings.json: card_zone needs a positive offset, size and version")
    return {"offset": zone["offset"], "size": zone["size"], "magic": magic.encode("ascii"), "version": zone["version"]}


def load_settings(path: Path = SETTINGS_FILE, available: Collection[str] | None = None, aspect: bool = True,
                  wheel: bool = False, gated: Collection[str] = (), hud: Collection[str] = (),
                  credits: bool | None = None, launcher_rows: Mapping[str, int] | None = None) -> dict:
    """The curated table with each text as its message index: {"line": {"name", "help"}, "pager": (x, y) (the big
    list's), "entries": [row], "cheats_rows"}, where a row is {"name", "help", "title", "screen"} (and "option", the
    option's number, on the screen of its values) when it opens a screen and {"name", "help", "entries": [row]} when it
    opens another small list. `available`: the options the player's game can have (none: all); `aspect`: the aspect
    ratio's switch is on; `wheel`: the mod has the item wheel (interface/radial_menu); `hud`: the elements HUD Layout
    has (interface/hud_elements: a row {"element": key} opens its editor, the element's number as its "option");
    `credits`: a list's row with "credits" has the mod's Credits as its list's last row (credits.py; None: as the
    edition has them), and its "credits_help" replaces its "help" then. A row of an option that is not available, the
    aspect ratio's row without its switch, the wheel's row without the wheel, an element's row without it, the
    Credits' without them, and a list left with no row, are left out. A row that opens the screen "info" opens nothing
    (it has no title). `gated`: the options a 3DS title shows only once the launcher's flag allows the cheats
    (mod_options.py patch_mod_options); "cheats_rows" is the number of the top list's last rows that hold nothing else
    (the Cheats group), which the page leaves out until then (0 without `gated`). `launcher_rows` (an Android build:
    mod_options.py LAUNCHER_ROWS): option -> the launcher's options (files.py LAUNCHER_OFF_*) that take its row off the
    page while they are all off, as "launcher" in the row, and in a row that opens a list whose rows all have one (the
    union: the list goes when every row in it does); a row that opens a screen is named by its name (the Radial Menu's,
    mod_options.py WHEEL_ROW), and a list's help that speaks of the wheel ("wheel_help") keeps its plain help for while
    the wheel's row is off ("help_off", "help_bits"). Refuses a list with more rows than two pages of the small list, a
    screen the code does not have, a place that is not two whole numbers, a text that is not one of its menu_texts,
    more lists or rows than the data block holds, a gated option whose top row holds other options or comes before one
    that does, and a top list whose every row the launcher's options can take off."""
    from core.interface.hud_elements.hud_elements import ELEMENT_IDS
    from core.interface.mod_settings.mod_options import OPTION_IDS, WHEEL_ROW, load_options

    if credits is None:
        from core.app.edition import edition

        credits = edition().mod_credits
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    known = message_indices()
    options = {option["key"]: option for option in load_options(path)}
    wheel_bits = (launcher_rows or {}).get(WHEEL_ROW, 0) if wheel else 0
    if not 0 <= wheel_bits < 0x100:
        raise ModSettingsError(f"the launcher's options of {WHEEL_ROW!r} do not fit a byte")

    def message(key: object) -> int:
        if key not in known:
            raise ModSettingsError(f"mod_settings.json: no menu text {key!r}")
        return known[key]

    def small_list(entries: object) -> list[dict]:
        if not isinstance(entries, list) or not 1 <= len(entries) <= MAX_ROWS:
            raise ModSettingsError(f"mod_settings.json: entries must list 1 to {MAX_ROWS} rows")
        return [made for made in (row(entry) for entry in entries) if made is not None]

    def row(entry: dict) -> dict | None:
        if "option" in entry:
            option = options.get(entry["option"])
            if option is None:
                raise ModSettingsError(f"mod_settings.json: no option {entry['option']!r}")
            if available is not None and option["key"] not in available:
                return None
            made = {"name": message(option["name"]), "help": message(option["help"]), "title": message(option["title"]),
                    "screen": SCREENS.index("option_list"), "option": OPTION_IDS[option["key"]]}
            bits = (launcher_rows or {}).get(option["key"], 0)
            if not 0 <= bits < 0x100:
                raise ModSettingsError(f"the launcher's options of {option['key']!r} do not fit a byte")
            if option.get("hidden_by") and (available is None or option["hidden_by"] in available):
                bits |= ENTRY_HIDDEN       # the row leaves the page while the option `hidden_by` is On
            return {**made, "launcher": bits} if bits else made
        if (entry.get("aspect") and not aspect) or (entry.get("wheel") and not wheel):
            return None
        if "element" in entry:
            if entry["element"] not in ELEMENT_IDS:
                raise ModSettingsError(f"mod_settings.json: no HUD element {entry['element']!r}")
            if entry["element"] not in hud:
                return None
        opens = entry["opens"]
        help_key = entry["wheel_help"] if wheel and "wheel_help" in entry else entry["help"]
        help_key = entry["credits_help"] if credits and "credits_help" in entry else help_key
        texts = {"name": message(entry["name"]), "help": message(help_key)}
        if help_key != entry["help"] and wheel_bits:     # the wheel off from the launcher: the help without it
            texts = {**texts, "help_off": message(entry["help"]), "help_bits": wheel_bits}
        if "entries" in opens:
            inner = small_list(opens["entries"])
            if entry.get("credits") and credits:
                inner.append(credits_row())
                if len(inner) > MAX_ROWS:
                    raise ModSettingsError(f"mod_settings.json: {entry['name']} has no room for the Credits' row")
            if not inner:
                return None
            if all(made.get("launcher") for made in inner):
                return {**texts, "entries": inner, "launcher": reduce(or_, (made["launcher"] for made in inner))}
            return {**texts, "entries": inner}
        if opens.get("screen") not in SCREENS:
            raise ModSettingsError(f"mod_settings.json: {entry['name']} opens the screen {opens.get('screen')!r}, "
                                   f"one of {SCREENS} is needed")
        if opens["screen"] == "info":
            if "title" in opens or "element" in entry:
                raise ModSettingsError(f"mod_settings.json: {entry['name']} opens nothing, it has no title")
            return {**texts, "title": 0, "screen": SCREENS.index("info")}
        made = {**texts, "title": message(opens["title"]), "screen": SCREENS.index(opens["screen"])}
        if (opens["screen"] == "hud_element") != ("element" in entry):
            raise ModSettingsError(f"mod_settings.json: {entry['name']}: an element's row, and only one, opens "
                                   "hud_element")
        if "element" in entry:
            made = {**made, "option": ELEMENT_IDS[entry["element"]]}
        bits = (launcher_rows or {}).get(entry["name"], 0)
        if not 0 <= bits < 0x100:
            raise ModSettingsError(f"the launcher's options of {entry['name']!r} do not fit a byte")
        return {**made, "launcher": bits} if bits else made

    def credits_row() -> dict:
        from core.interface.mod_settings import credits as credit_list     # never imported without the Credits

        texts = {"name": message(credit_list.ROW), "help": message(credit_list.ROW_HELP)}
        return {**texts, "entries": small_list(credit_list.credit_rows())}

    def place(key: str) -> tuple[int, int]:
        at = _value(raw, key)
        if not isinstance(at, list) or len(at) != 2 or \
                not all(isinstance(n, int) and not isinstance(n, bool) and -0x8000 <= n < 0x8000 for n in at):
            raise ModSettingsError(f"mod_settings.json: {key} must be [x, y], two whole numbers")
        return tuple(at)

    line = _value(raw, "line")
    entries = small_list(_value(raw, "entries"))
    if entries and all(made.get("launcher") for made in entries):
        raise ModSettingsError("mod_settings.json: the launcher's options could take every row of the top list off")
    lift = _value(raw, "ten_row_raise")
    if not isinstance(lift, int) or isinstance(lift, bool) or not 0 <= lift < 0x100:
        raise ModSettingsError("mod_settings.json: ten_row_raise must be a whole number of pixels, 0 to 255")
    settings = {"line": {"name": message(line["name"]), "help": message(line["help"])}, "pager": place("pager_place"),
                "entries": entries, "raise": lift,
                "cheats_rows": _gated_rows(entries, {OPTION_IDS[key] for key in gated})}
    _flat_table(settings)
    return settings


def _options_under(row: dict) -> set[int]:
    """The numbers of the options a row opens, at any depth."""
    if "entries" in row:
        return set().union(*(_options_under(inner) for inner in row["entries"]))
    return {row["option"]} if "option" in row else set()


def _gated_rows(entries: list[dict], gated: set[int]) -> int:
    """How many of the top list's last rows hold only `gated` options: the rows the page shows only while the cheats
    are allowed. Refuses a gated option elsewhere (its row would show while its option is 0), and a top list left
    with no row."""
    held = [_options_under(row) for row in entries]
    rows = 0
    while rows < len(held) and held[len(held) - 1 - rows] and held[len(held) - 1 - rows] <= gated:
        rows += 1
    if set().union(*held[:len(held) - rows]) & gated:
        raise ModSettingsError("mod_settings.json: a gated option's row must be in the top list's last rows, with no "
                               "other option beside it")
    if gated and rows == len(held):
        raise ModSettingsError("mod_settings.json: the top list would have no row without the gated ones")
    return rows


def _flat_table(settings: dict) -> tuple[list[tuple], list[tuple]]:
    """The lists, top one first, as (first row, rows, parent list, its row), and their rows as (name, help, title, list,
    screen, option, launcher): `list` is the list a row opens, NO_LIST for one that opens the screen `screen` (of the
    option `option`, on the screen of its values); `launcher` the launcher's options that take the row off the page
    (0: none). A row that opens a list has no title nor option: there its title is the help shown while the
    launcher's options of its option's place (0: none) are all off ("help_off", "help_bits": the Interface list's help
    without the Radial Menu). Refuses a table past MAX_LISTS or MAX_TABLE."""
    queue, lists, table = [(settings["entries"], NO_LIST, 0)], [], []
    for rows, parent, parent_row in queue:          # the queue grows from inside the loop
        index = len(lists)
        lists.append((len(table), len(rows), parent, parent_row))
        for at, row in enumerate(rows):
            if "entries" in row:
                queue.append((row["entries"], index, at))
                table.append((row["name"], row["help"], row.get("help_off", 0), len(queue) - 1, 0,
                              row.get("help_bits", 0), row.get("launcher", 0)))
            else:
                table.append((row["name"], row["help"], row["title"], NO_LIST, row["screen"], row.get("option", 0),
                              row.get("launcher", 0)))
    if len(lists) > MAX_LISTS:
        raise ModSettingsError(f"mod_settings.json: {len(lists)} lists, the data block has room for {MAX_LISTS}")
    if len(table) > MAX_TABLE:
        raise ModSettingsError(f"mod_settings.json: {len(table)} rows, the data block has room for {MAX_TABLE}")
    return lists, table


def list_raises(lift: int) -> tuple[int, ...]:
    """How far up a small list goes in single-screen mode, by the rows of its first page (1 to LIST_PAGE_ROWS, in
    order): `lift` (the curated `ten_row_raise`) for a page of ten, and for a shorter one as far as keeps its last row
    as high as that one's, none once it is that high where the game puts it (beside the page's first row). Every page of
    a list goes as far as its first."""
    from core.interface.mod_settings.ten_rows import PITCH

    return tuple(max(0, lift - PITCH * (LIST_PAGE_ROWS - rows)) for rows in range(1, LIST_PAGE_ROWS + 1))


def settings_data(settings: dict | None = None, single_screen: bool = False) -> bytes:
    """The block `mod_settings_data` (struct mod_settings_data in mod_settings.c): the page's line table, 8 of (u16
    file, u16 message), the first the line's and the rest the placeholder; the line's help, the placeholder and the file
    (u16 each); the pager's place (s16 x, y); MAX_LISTS of (u8 first row, rows, parent list, its row); MAX_TABLE of (u16
    name, help, title, u8 list, screen, option, launcher); then, 4-aligned, the name hashes of ten_rows.hashes() (u32
    each: the named panes, then each size's frame of ours in the small and the big list, 0 for the game's) and how far
    up a small list goes by its first page's rows (u8 each: list_raises of the curated `ten_row_raise` in single-screen
    mode, else 0), the top list's last rows shown only while the cheats are allowed (u8, "cheats_rows": 0 but in a 3DS
    title) and a pad. What is unused stays zero."""
    from core.interface.mod_settings import ten_rows

    settings = settings or load_settings()
    lists, table = _flat_table(settings)
    data = struct.pack("<2H", MENU_FILE, settings["line"]["name"])
    data += struct.pack("<2H", MENU_FILE, PLACEHOLDER_MESSAGE) * (LINES_PER_PAGE - 1)
    data += struct.pack("<3H", settings["line"]["help"], PLACEHOLDER_MESSAGE, MENU_FILE)
    data += struct.pack("<2h", *settings["pager"])
    data += b"".join(struct.pack("<4B", *entry) for entry in lists).ljust(4 * MAX_LISTS, b"\0")
    data += b"".join(struct.pack("<3H4B", *entry) for entry in table).ljust(10 * MAX_TABLE, b"\0")
    data = data.ljust(-(-len(data) // 4) * 4, b"\0")
    hashes = struct.pack(f"<{len(ten_rows.hashes())}I", *ten_rows.hashes())
    if (len(data), len(data) + len(hashes)) != MOD_SETTINGS_PANE_HASHES:      # the leak detector's exemption
        raise ModSettingsError(f"the pane hashes go at {len(data)}, blocks.py MOD_SETTINGS_PANE_HASHES says "
                               f"{MOD_SETTINGS_PANE_HASHES}")
    data += hashes
    raises = list_raises(settings["raise"]) if single_screen else (0,) * LIST_PAGE_ROWS
    data += struct.pack(f"<{LIST_PAGE_ROWS}B2B", *raises, settings.get("cheats_rows", 0), 0)
    if len(data) > MOD_SETTINGS_DATA_SIZE:
        raise ModSettingsError(f"mod_settings_data holds {MOD_SETTINGS_DATA_SIZE} bytes, the table makes {len(data)}")
    return data.ljust(MOD_SETTINGS_DATA_SIZE, b"\0")


def aspect_list_data() -> bytes:
    """The block `aspect_list_data` (struct aspect_list_data in aspect_list.c): the list's texts and each ratio's name,
    as message indices (u16 each); the room of the ratios it does not have stays zero."""
    keys = (*LIST_TEXTS, *(ratio_text(ratio) for ratio in menu_ratios()))
    if len(keys) > len(LIST_TEXTS) + LIST_ROWS:
        raise ModSettingsError(f"the aspect ratios' list shows {LIST_ROWS} rows, the curated ratios make "
                               f"{len(keys) - len(LIST_TEXTS)}")
    data = struct.pack(f"<{len(keys)}H", *(message_index(key) for key in keys))
    return data.ljust(ASPECT_LIST_DATA_SIZE, b"\0")


def supports_mod_settings(code: bytes) -> bool:
    """`code` has the words every patch replaces (the update's executable, canonical, not patched yet)."""
    return all(struct.unpack_from("<I", code, at - BASE_ADDRESS)[0] == word for at, word in SITES.items())


def patch_mod_settings(code: bytes, layout: Layout | None = None, settings: dict | None = None,
                       single_screen: bool = False) -> bytes:
    """`code` with the third page (the module's docstring lists each change); `single_screen`: the mod's mode, where a
    small list of ten rows goes up, clear of the description's place. Refuses an executable where any site is not the
    game's word: another version, or already patched."""
    if not supports_mod_settings(code):
        raise CodeSpaceError("the START menu's sites are not the update's words: already patched or another game")
    layout = layout or load_layout()
    out = bytearray(code)
    save_base.place(out, layout)
    layout.place(out, STUB)
    layout.place(out, CODE)
    shift = layout.symbol(CODE, "list_ui_shift")
    for index, words in enumerate(LIST_UI_SHIFT):
        session.note_version_data(shift + 4 * index, words)
    layout.place(out, DATA, settings_data(settings, single_screen))
    layout.place(out, LIST_DATA, aspect_list_data())
    patch_touch_rows(out, layout)
    for at, word in ((PAGE_COUNT, MOV_R2_3), (PAGE_TEST, CMP_R0_2), (PAGE_TEST + 4, NOP)):
        struct.pack_into("<I", out, at - BASE_ADDRESS, word)
    at = PAGE_TEST + 8 - BASE_ADDRESS
    out[at:at + 4] = encode_branch(PAGE_TEST + 8, PAGE_EXIT, cond=COND_HI)
    at = PAGE_FILL - BASE_ADDRESS
    out[at:at + 4] = encode_branch(PAGE_FILL, layout.symbol(STUB, "stub_page"), link=True, cond=COND_NE)
    for at, label, link in ((LINE_ACTION, "stub_action", False), (PICK, "stub_pick", False),
                            (DESCRIPTION, "stub_desc", False), (SUBSCREEN, "stub_frame", True),
                            (CLOSE, "stub_close", True)):
        offset = at - BASE_ADDRESS
        out[offset:offset + 4] = encode_branch(at, layout.symbol(STUB, label), link=link)
    return bytes(out)
