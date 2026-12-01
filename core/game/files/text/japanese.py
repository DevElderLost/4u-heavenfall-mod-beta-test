"""The mod's Japanese texts: the `jpn` key of the curated texts, which the files of
MH4G take when its player chose Japanese (game_layout.text_key), and what fitting them needs.

The game's font for Japanese (`font_jpn`) draws ASCII and the half-width katakana at half the advance of every other
character: a Japanese text is measured in half-width cells (`cells`), as the Western texts are in characters. The
monsters' Japanese names are the game's own (`monster_names`, MH4G's `emName_jpn`). Shared with Heavenfall Beta: no
heavy import at module level.
"""

import unicodedata
from collections.abc import Callable, Mapping

from core.game.files import game_layout

JPN = game_layout.JPN
MONSTER_NAMES = ("core_common.arc", "emName")      # MH4G's monster names, one message per monster id
COMMA = "、"                                       # what separates names in a Japanese list
# the marks a Japanese line never starts with
NO_LINE_START = "、。，．・：；？！ー）」』】ぁぃぅぇぉっゃゅょァィゥェォッャュョ"


def japanese(lang: str) -> bool:
    """Whether `lang`'s files take the Japanese texts (MH4G, the player chose Japanese)."""
    return game_layout.current().text_key(lang) == JPN


def half(char: str) -> bool:
    """A character `font_jpn` draws at half the advance: ASCII and the half-width katakana."""
    return ord(char) < 0x80 or 0xFF61 <= ord(char) <= 0xFF9F


def wide(char: str) -> bool:
    """A full-width (East Asian wide) character, which no Western text has."""
    return unicodedata.east_asian_width(char) in ("W", "F")


def cells(text: str) -> int:
    """`text`'s width in half-width cells: 1 for a half-width character, 2 for any other."""
    return sum(1 if half(char) else 2 for char in text)


def em(text: str) -> float:
    """`text`'s width in `font_jpn`'s full-width advances (an advance is the font size in pixels)."""
    return cells(text) / 2


def cut_cells(text: str, room: int) -> str:
    """As much of `text`'s start as `room` cells hold."""
    out, used = [], 0
    for char in text:
        used += 1 if half(char) else 2
        if used > room:
            break
        out.append(char)
    return "".join(out)


def one_line(text: str) -> str:
    """`text` on one line: its lines joined with a space, or with nothing between two full-width characters (Japanese
    writes no spaces: "プレイヤー\\n一覧" -> "プレイヤー一覧")."""
    lines = [line.strip() for line in text.split("\n")]
    out = lines[0]
    for line in lines[1:]:
        joined = out and line and wide(out[-1]) and wide(line[0])
        out += line if joined or not line else (" " + line if out else line)
    return out


def wrap(text: str, room: int) -> list[str]:
    """`text`'s lines in at most `room` cells each: a line that fits stays; a longer one breaks after the last
    character that fits, moved back so that no line starts with a mark of NO_LINE_START."""
    rows = []
    for line in text.split("\n"):
        while cells(line) > room:
            cut = len(cut_cells(line, room))
            while cut > 1 and line[cut] in NO_LINE_START:
                cut -= 1
            rows.append(line[:cut])
            line = line[cut:]
        rows.append(line)
    return rows


def is_japanese(text: str) -> bool:
    """Whether `text` is Japanese: it has a full-width character, which no Western text of the game has."""
    return any(wide(char) for char in text)


def measure(lang: str) -> Callable[[str], int]:
    """How a line's length counts for `lang`'s texts: cells for Japanese, characters for the others."""
    return cells if japanese(lang) else len


def monster_names(read: Callable[[str], bytes], lang: str = JPN) -> dict[int, str]:
    """{monster id: name} from the game's `emName` of `lang` (MH4G: `data/core_common.arc`); `read`: RomFS path ->
    bytes."""
    from core.game.files.arc import parse_arc
    from core.game.files.text.lmd import LMD_TYPE_HASH, parse_lmd
    arc, stem = MONSTER_NAMES
    wanted = game_layout.current().message(stem, lang)
    for entry in parse_arc(read(game_layout.lang_arc(lang, arc))).entries:
        if entry.type_hash == LMD_TYPE_HASH and entry.name.split("\\")[-1] == wanted:
            lmd = parse_lmd(entry.data)
            return {i: lmd.message(i) for i in range(lmd.message_count)}
    raise KeyError(f"no {wanted} in {game_layout.lang_arc(lang, arc)}")


def pick(texts: Mapping[str, str], lang: str) -> str | None:
    """The `jpn` text of `texts` when `lang`'s files take Japanese, else None."""
    return texts.get(JPN) if japanese(lang) else None


__all__ = ["COMMA", "JPN", "MONSTER_NAMES", "NO_LINE_START", "cells", "cut_cells", "em", "half", "is_japanese",
           "japanese", "measure", "monster_names", "one_line", "pick", "wide", "wrap"]
