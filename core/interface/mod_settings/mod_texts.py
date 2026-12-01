"""The START menu's texts of Mod Settings, in the five languages.

The texts are curated (`menu_texts` in game/data/curated/mod_settings.json): the page's line, the list's rows and
descriptions, and a one-line description for each. A row's `{slot}` is a number node, which the code fills with the
game's string slot (game/files/text/lmd.py SLOT_MARK). They are appended to the common message file `Menu_<lang>` of
each `<lang>/data/core_common.arc` (game/files/text/common_texts.py). The game finds a message by its index: the index
of a text is the game's message count (MENU_MESSAGES) plus its position in the curated list. `message_index` /
`message_indices` give those indices to the code that shows the texts.

The game's own texts the menu shows are copied, not curated (`game_texts`: an archive, a message file and a message):
each language's copy is appended after the curated texts, in their order, when the mod is built (`copied_texts`, over
a reader of the mod's files). `replaced_texts` rewrites game messages of core_common's files in place, as many lines as
the game's own.
"""

import functools
import json
from collections.abc import Callable
from pathlib import Path

from core.game.files import game_layout
from core.game.data.paths import CURATED_DIR
from core.game.files.arc import parse_arc
from core.game.files.text.common_texts import LANGUAGES, CommonTexts
from core.game.files.text.japanese import JPN, one_line
from core.game.files.text.lmd import LMD_TYPE_HASH, SLOT_MARK, parse_lmd

SETTINGS_FILE = CURATED_DIR / "mod_settings.json"
TEXT_KEYS = (*LANGUAGES, JPN)   # a text's languages: the five and Japanese (MH4G's)
HELP_LINES = 2           # what the description panel shows
MENU_STEM = "Menu"          # the message file (core_common's file 3) the START menu's lines are in
MENU_MESSAGES = 929         # the messages `Menu_<lang>` has in the game, in every language


class ModTextError(ValueError):
    """The curated menu_texts are not what the menu can show."""


def load_texts(path: Path = SETTINGS_FILE) -> list[tuple[str, dict[str, str]]]:
    """The curated texts in message order: (key, {language: text}). Refuses an entry without a key or with a repeated
    one, one of the five languages missing or a language unknown (Japanese, `jpn`, may be there), a text that is empty,
    has a line break (a row holds one line, a description `HELP_LINES`) or more than one string slot (the code fills
    only the first). Read and checked once for each state of the file (its size and time), a copy for each caller."""
    path = Path(path)
    stat = path.stat()
    return [(key, dict(texts)) for key, texts in _checked(path, stat.st_size, stat.st_mtime_ns)]


@functools.lru_cache(maxsize=8)
def _checked(path: Path, size: int, mtime_ns: int) -> tuple:
    raw = json.loads(path.read_text(encoding="utf-8")).get("menu_texts")
    entries = raw.get("value") if isinstance(raw, dict) else None
    if not isinstance(entries, list) or not entries:
        raise ModTextError("mod_settings.json: menu_texts must be {\"value\": [entries], \"description\": ...}")
    texts, seen = [], set()
    for entry in entries:
        key = entry.get("key") if isinstance(entry, dict) else None
        if not isinstance(key, str) or not key or key in seen:
            raise ModTextError(f"mod_settings.json: menu_texts needs a key on every entry, each once ({key!r})")
        seen.add(key)
        given = [lang for lang in TEXT_KEYS if lang in entry]
        if set(entry) - {"key"} - {JPN} != set(LANGUAGES):
            raise ModTextError(f"mod_settings.json: menu_texts {key} must have the texts {LANGUAGES} (and may have "
                               f"{JPN})")
        for lang in given:
            text = entry[lang]
            lines = HELP_LINES if key.endswith("_help") else 1
            if not isinstance(text, str) or not text.strip() or text.count("\n") >= lines or "\r" in text:
                raise ModTextError(f"mod_settings.json: menu_texts {key} {lang} must be text of up to {lines} line(s)")
            if text.count(SLOT_MARK) > 1:
                raise ModTextError(f"mod_settings.json: menu_texts {key} {lang} has more than one {SLOT_MARK}")
        texts.append((key, {lang: entry[lang] for lang in given}))
    return tuple(texts)


@functools.lru_cache(maxsize=8)
def _raw(path: Path, size: int, mtime_ns: int) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _record(path: Path, name: str) -> list:
    path = Path(path)
    stat = path.stat()
    raw = _raw(path, stat.st_size, stat.st_mtime_ns).get(name)
    entries = raw.get("value") if isinstance(raw, dict) else None
    if not isinstance(entries, list) or not isinstance(raw.get("description"), str):
        raise ModTextError(f"mod_settings.json: {name} must be {{\"value\": [entries], \"description\": ...}}")
    return entries


def _number(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def load_game_texts(path: Path = SETTINGS_FILE) -> list[tuple[str, str, str, int]]:
    """The game's texts the menu copies, in message order: (key, archive stem, message file stem, message). Refuses an
    entry without a key, a key repeated or one menu_texts has, and an archive, file or message that is not a name and a
    message number."""
    known, out = {key for key, _ in load_texts(path)}, []
    for entry in _record(path, "game_texts"):
        key = entry.get("key") if isinstance(entry, dict) else None
        if not isinstance(key, str) or not key or key in known:
            raise ModTextError(f"mod_settings.json: game_texts needs a key on every entry, each once ({key!r})")
        known.add(key)
        arc, stem, message = entry.get("arc"), entry.get("file"), entry.get("message")
        if not (isinstance(arc, str) and arc.isidentifier() and isinstance(stem, str) and stem.isidentifier()
                and _number(message)):
            raise ModTextError(f"mod_settings.json: game_texts {key} needs an arc, a file and a message number")
        out.append((key, arc, stem, message))
    return out


def load_replaced_texts(path: Path = SETTINGS_FILE) -> list[tuple[str, int, dict[str, str]]]:
    """The game's messages the mod rewrites: (message file stem, message, {language: text}). Refuses an entry without
    the five languages (Japanese, `jpn`, may be there) or with an empty text."""
    out = []
    for entry in _record(path, "replaced_texts"):
        stem, message = entry.get("file"), entry.get("message")
        if not (isinstance(stem, str) and stem.isidentifier() and _number(message)):
            raise ModTextError("mod_settings.json: replaced_texts needs a file and a message number on every entry")
        texts = {lang: entry.get(lang) for lang in TEXT_KEYS if lang in entry}
        if set(entry) - {"file", "message", JPN} != set(LANGUAGES) or \
                not all(isinstance(text, str) and text.strip() and "\r" not in text for text in texts.values()):
            raise ModTextError(f"mod_settings.json: replaced_texts {stem} {message} must have the texts {LANGUAGES}")
        out.append((stem, message, texts))
    return out


def menu_texts() -> list[tuple[str, dict[str, str]]]:
    """The mod's texts in Menu_<lang>, in message order: the curated ones (load_texts), then the Credits' in an edition
    that has them (credits.py)."""
    from core.app.edition import edition

    texts = load_texts()
    if edition().mod_credits:
        from core.interface.mod_settings.credits import credit_texts     # never imported without the Credits

        known = {key for key, _ in texts}
        added = credit_texts(TEXT_KEYS)
        if known & {key for key, _ in added}:
            raise ModTextError(f"credits.json and mod_settings.json both have the texts {known & dict(added).keys()}")
        texts += added
    return texts


def message_indices(texts: list[tuple[str, dict[str, str]]] | None = None) -> dict[str, int]:
    """{key: message index in Menu_<lang>} of every text of the mod (`texts`: menu_texts), then of every copied game
    text, in message order."""
    texts = menu_texts() if texts is None else texts
    keys = [key for key, _ in texts] + [key for key, *_ in load_game_texts()]
    return {key: MENU_MESSAGES + position for position, key in enumerate(keys)}


def first_free_message() -> int:
    """The index in Menu_<lang> after the mod's texts: where another feature's own texts may go."""
    return MENU_MESSAGES + len(message_indices())


def message_index(key: str) -> int:
    """The index of the text `key` in Menu_<lang> (the same in every language)."""
    indices = message_indices()
    if key not in indices:
        raise ModTextError(f"no menu text {key!r}: the curated ones are {', '.join(indices)}")
    return indices[key]


def mod_settings_texts(texts: list[tuple[str, dict[str, str]]] | None = None) -> CommonTexts:
    """The edits that append the curated texts to Menu_<lang> and rewrite the replaced ones: apply them with
    `.files(read)` or `.apply(arc, lang)`."""
    texts = menu_texts() if texts is None else texts
    edits = CommonTexts()
    for index, (_, by_language) in enumerate(texts, MENU_MESSAGES):
        edits.put(MENU_STEM, index, by_language)
    for stem, index, by_language in load_replaced_texts():
        edits.put(stem, index, by_language)
    return edits


def copied_texts(read: Callable[[str], bytes]) -> CommonTexts:
    """The edits that append the game's texts (`game_texts`) to Menu_<lang>, after the curated ones: each language's
    message read from its archive as `read` gives it (the mod's copy so far, or the game's), on one line (a row's).
    Refuses an archive without the message file or a message past its end."""
    indices, edits, archives = message_indices(), CommonTexts(), {}
    for key, arc, stem, message in load_game_texts():
        by_language = {}
        for lang in game_layout.languages():
            path = game_layout.lang_arc(lang, f"{arc}.arc")
            if path not in archives:
                archives[path] = {entry.name.split("\\")[-1]: entry for entry in parse_arc(read(path)).entries
                                  if entry.type_hash == LMD_TYPE_HASH}
            entry = archives[path].get(f"{stem}_{lang}")
            lmd = parse_lmd(entry.data) if entry is not None else None
            if lmd is None or message >= lmd.message_count:
                raise ModTextError(f"{path}: no message {message} in {stem}_{lang} (game_texts {key})")
            by_language[lang] = one_line(lmd.message(message))     # a row holds one line (MH4G: "プレイヤー\n一覧")
        if "eng" not in by_language:    # one language (MH4G): the file's own text is the one whatever the choice
            by_language["eng"] = next(iter(by_language.values()))
        edits.put(MENU_STEM, indices[key], by_language)
    return edits
