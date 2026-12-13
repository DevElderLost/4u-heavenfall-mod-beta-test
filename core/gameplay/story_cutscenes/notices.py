"""What players are told while a village story cutscene is played together online (docs/gameplay/
quest_cutscenes_online.md, "Notices"): the executable's side. The game files' side is
notices_layout.py.

Two blocks read the story block's view (story_cutscenes.h, the start of story_cutscenes_state) and change nothing of the
feature's state:

- `story_notices` (story_notices.c), a frame of the quest's shared hooks (interface/quest_layouts/), at INDEX: the
  black picture and the banner over it while this console holds the cutscene for every member (and the black alone
  while the quest's end cuts a cutscene short), the skip vote's count and the lines of the cutscene's start (without a
  member, or watched alone) over the cutscene, and the one-off lines it queues in the game's message box;
- `story_notices_fill` (story_notices_fill.c), resident: FUN_00b80684 (the message box's frame) fills a line of kind 0
  through `bl FUN_00b9e3cc` at FILL_SITES; each now goes there, which writes our lines (message MESSAGE) and leaves the
  others to the game.

Canonical (update) addresses; the version maps carry the sites to the base games and MH4G. Run it after
patch_story_cutscenes. No saved data and no id: a fixed game needs nothing of it.
"""

from __future__ import annotations

import json
import struct
from pathlib import Path

from core.game.executable.blocks import STORY_NOTICES_DATA_SIZE
from core.game.executable.code_space import CodeSpaceError, Layout, bl_target, load_layout
from core.game.files import game_layout
from core.game.files.gui.lyt import name_hash
from core.gameplay.story_cutscenes.notices_layout import BLACK, CENTRE_WIDTH, GROUP, LAYOUT_PATH, LINES_NULL, \
    TUNING_FILE
from core.interface.quest_layouts.quest_layouts import QuestLayout, add_quest_layout, supports_quest_layouts

CODE, FILL, DATA, STATE = "story_notices", "story_notices_fill", "story_notices_data", "story_notices_state"
VIEW = "story_cutscenes_state"      # the story block's variable: its start is the view
INDEX = 0x5D5           # the group's slot in the GUI manager (quest_layouts.FREE_INDICES), after the rocket sign's
LANGUAGES = ("jpn", "eng", "fre", "spa", "ger", "ita")     # by game control + 0x11 (story_notices.h NOTICE_LANGUAGES)
TEXTS = ("member", "member_travelling", "member_cart", "member_loading", "wait_one", "wait_many", "vote", "found_1",
         "found_own_1", "found_2", "left", "monster_1", "monster_2", "hunter", "without", "late_1", "late_2", "alone",
         "apart_1", "apart_2")      # story_notices.h's enum
POOL = 2560             # story_notices.h NOTICE_POOL: characters
LINE_ROOM = 63          # story_notices.h LINE_CHARS less its NUL
NAME_ROOM = 10          # a hunter name's characters (the game's limit; story_notices.h NAME_LETTERS)
MESSAGE = 0xF5A0        # story_notices.h NOTICE_MESSAGE: no message of the Dialog file (it holds 34)
MARKS = {"{name}": 1, "{member}": 2, "{count}": 3, "{area}": 4}     # story_notices.h MARK_*
COUNT_ROOM, AREA_ROOM = 3, 2    # what {count} ("4/4") and {area} take at most
# A banner line's, the message box entry's and the vote line's time: in 16ths of a 60th of a second (story_notices.h
# LINE_TIME_UNIT), the unit of the game's frame time they count down, so each lasts its seconds at 30 or 60 frames a
# second
TIME_PER_SECOND = 60 * 16
DIALOG_FILL = 0xB9E3CC  # FUN_00b9e3cc(pane ref, message, argument): a box line of kind 0
FILL_SITES = (0xB80AC4, 0xB80BB8, 0xB80CB4)     # FUN_00b80684: `bl FUN_00b9e3cc` (one line; the two-line box's two)
HEADER = struct.Struct("<6If4H")


class NoticesError(ValueError):
    pass


def load_tuning(path: Path = TUNING_FILE) -> dict:
    """story_notices.json, checked: every text in the five languages of MH4U and Japanese, with only its own marks, and
    the group, the banner and the line's time; each key as its value."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    tuning = {}
    for key in ("texts", "group", "banner", "black", "line_seconds", "box_seconds", "vote_seconds"):
        entry = raw.get(key)
        if not isinstance(entry, dict) or "value" not in entry or not isinstance(entry.get("description"), str):
            raise NoticesError(f"{path.name}: {key} must be {{\"value\": ..., \"description\": ...}}")
        tuning[key] = entry["value"]
    texts = tuning["texts"]
    if tuple(texts) != TEXTS:
        raise NoticesError(f"{path.name}: the texts are {', '.join(TEXTS)}, in that order")
    for key, by_language in texts.items():
        if set(by_language) != set(LANGUAGES):
            raise NoticesError(f"{path.name}: {key} needs {', '.join(LANGUAGES)}")
        for lang, text in by_language.items():
            if not text or any(ord(c) < 0x20 or c == "—" for c in text):
                raise NoticesError(f"{path.name}: {key} {lang} is empty or holds a control character or an em dash")
            rest = text
            for mark in MARKS:
                rest = rest.replace(mark, "")
            if "{" in rest or "}" in rest:
                raise NoticesError(f"{path.name}: {key} {lang} has a mark that is not one of {', '.join(MARKS)}")
    group = tuning["group"]
    if not (group.get("layer") in (1, 2) and 0 <= group.get("priority", -1) <= 0xFF):
        raise NoticesError(f"{path.name}: the group's layer is 1 or 2 and its priority a byte")
    for key in ("line_seconds", "box_seconds", "vote_seconds"):
        if not 0 < tuning[key] <= 60:
            raise NoticesError(f"{path.name}: {key} is above 0 and at most 60")
    return tuning


def text_for(by_language: dict, lang: str) -> str:
    """A text of story_notices.json for the language slot `lang` of the running game: MH4U's own language (Japanese,
    which MH4U's files lack, shows the English one); in MH4G every slot is the player's chosen language."""
    layout = game_layout.current()
    if not layout.western:
        return layout.text(by_language, game_layout.JPN)
    return by_language[lang] if lang in layout.languages else by_language["eng"]


def encode(text: str) -> list[int]:
    """`text` as the pool's characters: each mark one control character, the others UTF-16, NUL-ended."""
    out, at = [], 0
    while at < len(text):
        mark = next((m for m in MARKS if text.startswith(m, at)), None)
        if mark is not None:
            out.append(MARKS[mark])
            at += len(mark)
        else:
            out.extend(struct.unpack(f"<{len(text[at].encode('utf-16-le')) // 2}H", text[at].encode("utf-16-le")))
            at += 1
    return out + [0]


def longest(text: str, member: int, hunter: int) -> int:
    """The characters `text` takes at most once filled: a name of NAME_ROOM (or the word for a name not known), a member
    text of `member`, the numbers'."""
    name = max(NAME_ROOM, hunter)
    rest = text
    size = 0
    for mark, room in (("{name}", name), ("{member}", member), ("{count}", COUNT_ROOM), ("{area}", AREA_ROOM)):
        size += rest.count(mark) * room
        rest = rest.replace(mark, "")
    return size + len(rest.encode("utf-16-le")) // 2


def data_block(tuning: dict | None = None) -> bytes:
    """The block story_notices_data (story_notices.h struct notices_data) for the running game. Refuses a text that may
    not fit a line or texts that do not fit the pool."""
    tuning = tuning or load_tuning()
    group, texts = tuning["group"], tuning["texts"]
    pool: list[int] = []
    starts: dict[tuple[int, ...], int] = {}
    table = []
    for lang in LANGUAGES:
        chosen = {key: text_for(texts[key], lang) for key in TEXTS}
        hunter = len(chosen["hunter"])
        member = max(longest(chosen[key], 0, hunter) for key in TEXTS if key.startswith("member"))
        for key in TEXTS:
            if longest(chosen[key], member, hunter) > LINE_ROOM:
                raise NoticesError(f"story_notices.json: {key} ({lang}) may take more than {LINE_ROOM} characters")
            encoded = tuple(encode(chosen[key]))
            if encoded not in starts:
                starts[encoded] = len(pool)
                pool.extend(encoded)
            table.append(starts[encoded])
    if len(pool) > POOL:
        raise NoticesError(f"the texts take {len(pool)} characters, the pool holds {POOL}")
    line_time = round(tuning["line_seconds"] * TIME_PER_SECOND)
    times = [round(tuning[key] * TIME_PER_SECOND) for key in ("box_seconds", "vote_seconds")]
    data = HEADER.pack(name_hash(GROUP), name_hash(BLACK), name_hash(LINES_NULL), INDEX, group["layer"],
                       group["priority"], CENTRE_WIDTH, line_time, *times, 0)
    data += struct.pack(f"<{len(table)}H", *table) + struct.pack(f"<{POOL}H", *pool, *[0] * (POOL - len(pool)))
    if len(data) != STORY_NOTICES_DATA_SIZE:
        raise NoticesError(f"story_notices_data holds {STORY_NOTICES_DATA_SIZE} bytes, made {len(data)}")
    return data


def supports_story_notices(code: bytes) -> bool:
    """`code` (the update's executable, canonical) has the box's three calls to FUN_00b9e3cc and the instructions the
    quest's shared hooks replace."""
    try:
        return all(bl_target(code, at) == DIALOG_FILL for at in FILL_SITES) and supports_quest_layouts(code)
    except (CodeSpaceError, struct.error, IndexError, ValueError):
        return False


def patch_story_notices(code: bytes, layout: Layout | None = None, tuning: dict | None = None) -> bytes:
    """`code` (the update's executable, extended, after patch_story_cutscenes) with the notices: their code, data and
    state, the box's filler at its three sites and the banner's entry in the quest's layouts. Refuses an executable
    whose sites are not the game's calls."""
    layout = layout or load_layout()
    if any(bl_target(code, at) != DIALOG_FILL for at in FILL_SITES):
        raise CodeSpaceError("story notices: a call of the message box's filler is not the update's (another "
                             "executable, or patched already)")
    out = bytearray(code)
    layout.place(out, CODE)
    layout.place(out, FILL)
    layout.place(out, DATA, data_block(tuning))
    layout.reserve(out, STATE, VIEW)
    for at in FILL_SITES:
        layout.hook(out, at, layout.symbol(FILL, "story_notices_fill"), calls=DIALOG_FILL)
    add_quest_layout(out, QuestLayout(layout.symbol(CODE, "story_notices_frame"), INDEX, LAYOUT_PATH), layout)
    return bytes(out)


__all__ = ["CODE", "DATA", "DIALOG_FILL", "FILL", "FILL_SITES", "INDEX", "LANGUAGES", "MARKS", "MESSAGE",
           "NoticesError", "POOL", "STATE", "TEXTS", "data_block", "encode", "load_tuning", "longest",
           "patch_story_notices", "supports_story_notices", "text_for"]
