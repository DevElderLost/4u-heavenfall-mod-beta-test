"""The START menu's rows for the touch screen's buttons (touch_rows.c, a unit of the
block `mod_settings_code`; block `touch_rows_data`, variable `touch_rows_state`).

Under Mod Settings, on the third page, the rows of what only the touch screen reached: Hunters for Hire, Players and
Hunter Search, each shown while the game would take a tap on its button, packed with no empty row between. A row closes
the menu and opens its screen through the game's own path. Hunters for Hire opens as a menu: the hunter stands still,
Up and Down move a cursor over the shown hunters and Move to Hall, A chooses (a hunter's Guild Card, Move to Hall) and B
closes the panel. On the open members' panel the row opens a small list of what it reached only by touch (a member's
Player Info, Close). The patches, besides the page's own (mod_settings.py), in the update's executable (canonical):

- FUN_00a1115c, Hunters for Hire's panel: its rows' hit test (`bl FUN_00d90538` at HIRE_HIT) goes through
  touch_hire_hit, which runs the hire menu: its pad, its cursor (the panel's own touch feedback) and its choices;
- FUN_009bba14, the hub's machine, in Players' state (0x14): the members' cards' hit test (`bl FUN_00d90b3c` at
  MEMBERS_HIT) goes through touch_members_hit, which gives back the tap on the member's card the list picked;
- FUN_002951fc, the touch bar's update: before its buttons' switch (`mov r7,#0` at BAR_SWITCH) the stub calls
  touch_bar_inject, which records a tap on Hunter Search's button for its row, and on the screen's switch for the
  curated button.

The rows' texts are the game's own names (mod_texts `game_texts`, copied from each language's archives), their
descriptions curated; `rows_data` gives their message indices, the wait and the switch's button from the curated
mod_settings.json `touch_rows`.
"""

import json
import struct
from pathlib import Path

from core.game.data.paths import CURATED_DIR
from core.game.executable.blocks import TOUCH_ROWS_DATA_SIZE
from core.game.executable.code_space import Layout
from core.interface.mod_settings.mod_texts import message_index

SETTINGS_FILE = CURATED_DIR / "mod_settings.json"
DATA = "touch_rows_data"
CODE = "mod_settings_code"
STUB = "mod_settings_stub"

FIRST_ACTION = 0x15             # the rows' actions (touch_rows.h TOUCH_ACTION): after Mod Settings' 0x14
KINDS = 3                       # Hunters for Hire, Players, Hunter Search (touch_rows.h TOUCH_KINDS)
HIRE_HIT = 0xA11938             # FUN_00a1115c: bl FUN_00d90538, the hired hunters' rows' hit test
HIT_ROWS = 0xD90538
MEMBERS_HIT = 0x9BC1C8          # FUN_009bba14, state 0x14: bl FUN_00d90b3c, the members' cards' hit test
HIT_CARDS = 0xD90B3C
BAR_SWITCH = 0x295844           # FUN_002951fc: mov r7,#0, the first instruction of its buttons' switch
MOV_R7_0 = 0xE3A07000
SITES = {                       # the words the hooks replace (mod_settings.py SITES has them: supports_mod_settings)
    HIRE_HIT: 0xEB0DFAFE,
    MEMBERS_HIT: 0xEB0F525B,
    BAR_SWITCH: MOV_R7_0,
}
RAW_BUTTONS = {"X": 0x1000}    # the pad's raw buttons (pad + 0x8C) Hunter Search's screen leaves free (Y searches)
MAX_WAIT = 0xFFFF
TEXT_LISTS = {"names": KINDS, "helps": KINDS}
TEXT_KEYS = ("list_help", "name_row", "close")


class TouchRowsError(ValueError):
    """The curated touch_rows record is not what the rows can show."""


def load_touch_rows(path: Path = SETTINGS_FILE) -> dict:
    """The curated `touch_rows` record's value, checked: each text a menu text's key (curated or copied from the game),
    the lists of their lengths, wait_frames 1 to 65535 and switch_button a button Hunter Search's screen leaves free."""
    raw = json.loads(Path(path).read_text(encoding="utf-8")).get("touch_rows")
    value = raw.get("value") if isinstance(raw, dict) else None
    if not isinstance(value, dict) or not isinstance(raw.get("description"), str):
        raise TouchRowsError("mod_settings.json: touch_rows must be {\"value\": {...}, \"description\": ...}")
    expected = {*TEXT_LISTS, *TEXT_KEYS, "wait_frames", "switch_button"}
    if set(value) != expected:
        raise TouchRowsError(f"mod_settings.json: touch_rows needs exactly {sorted(expected)}")
    for name, count in TEXT_LISTS.items():
        keys = value[name]
        if not isinstance(keys, list) or len(keys) != count or not all(isinstance(key, str) for key in keys):
            raise TouchRowsError(f"mod_settings.json: touch_rows {name} must be {count} menu texts' keys")
    if not all(isinstance(value[name], str) for name in TEXT_KEYS):
        raise TouchRowsError(f"mod_settings.json: touch_rows {', '.join(TEXT_KEYS)} must be menu texts' keys")
    wait = value["wait_frames"]
    if not isinstance(wait, int) or isinstance(wait, bool) or not 1 <= wait <= MAX_WAIT:
        raise TouchRowsError(f"mod_settings.json: touch_rows wait_frames must be 1 to {MAX_WAIT}, not {wait!r}")
    if value["switch_button"] not in RAW_BUTTONS:
        raise TouchRowsError(f"mod_settings.json: touch_rows switch_button must be one of {sorted(RAW_BUTTONS)}")
    return value


def rows_data(rows: dict | None = None) -> bytes:
    """The block `touch_rows_data` (touch_rows.c struct touch_rows_data): the texts' message indices (u16), the wait
    (u16) and the switch's raw button (u32)."""
    rows = load_touch_rows() if rows is None else rows
    texts = [*rows["names"], *rows["helps"], *(rows[name] for name in TEXT_KEYS)]
    data = struct.pack(f"<{len(texts) + 1}HI", *(message_index(key) for key in texts), rows["wait_frames"],
                       RAW_BUTTONS[rows["switch_button"]])
    if len(data) != TOUCH_ROWS_DATA_SIZE:
        raise TouchRowsError(f"touch_rows_data is {TOUCH_ROWS_DATA_SIZE} bytes, the record makes {len(data)}")
    return data


def patch_touch_rows(out: bytearray, layout: Layout) -> None:
    """Places the rows' data and hooks the panels' hit tests and the touch bar (the module's docstring); the rows'
    code is placed with Mod Settings' (block `mod_settings_code`) and the stub with its stub. Each hook checks its
    site's word first."""
    layout.place(out, DATA, rows_data())
    layout.hook(out, HIRE_HIT, layout.symbol(CODE, "touch_hire_hit"), calls=HIT_ROWS)
    layout.hook(out, MEMBERS_HIT, layout.symbol(CODE, "touch_members_hit"), calls=HIT_CARDS)
    layout.hook(out, BAR_SWITCH, layout.symbol(STUB, "stub_bar"), original=struct.pack("<I", MOV_R7_0))


__all__ = ["FIRST_ACTION", "SITES", "TouchRowsError", "load_touch_rows", "patch_touch_rows", "rows_data"]
