"""Where a game's files and entries are, by version of the game.

MH4U (EUR, USA) keeps one archive per language (`eng/ fre/ ger/ ita/ spa/data/X.arc`) and the language-free ones in
`loc/data/X`; the entries' names start with the language or with `loc` (`eng\\lyt\\common\\ui002`, `loc\\quest\\m10101`)
and the message files end with the language (`itemName_eng`). MH4G (the Japanese release) has no language folders and
no `loc/`: everything is `data/X.arc`, the entries have no prefix (`lyt\\common\\ui002`, `quest\\m10101`) and the
message files end `_jpn`; its font is `font_jpn` (two pages), not `font_loc`.

A `GameLayout` says where each thing is. The run sets the current one (`using`, from the game file: pipeline), and
every feature that reads or writes a language's file, an entry or the font asks for the name here instead of spelling
it, so module-level code keeps working for MH4U unchanged (the default). A "language" is a name of the layout's
`languages` (a folder of MH4U; `jpn` for MH4G, which has only that one); `text_key` is which key of a curated text
(`{"eng": ..., "fre": ...}`) a language's files take.
"""

import functools
import inspect
import re
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from core.game.executable import titles

TEXT_LANGUAGES = ("eng", "fre", "ger", "ita", "spa")     # the keys of the curated texts (MH4U's folders)
# MH4U keeps a room's layouts apart from its stage (`eng/data/v00a01_map.arc`, `loc/data/v00a01.arc`); MH4G has them in
# the one stage archive (`data/v00a01.arc`: both sets of entries)
_ROOM_MAP_ARC = re.compile(r"(v\d\da\d\d)_map\.arc")
JPN = "jpn"
CHOICES = (JPN, "eng")      # the languages a player of MH4G can choose


@dataclass(frozen=True)
class GameLayout:
    """`languages`: the languages the game has files for; `western`: they are folders with prefixed entries (MH4U);
    `language`: MH4G's chosen text language (`jpn` or `eng`: Klark231's translation), unused by MH4U."""
    name: str
    languages: tuple[str, ...]
    western: bool
    language: str = "eng"

    # ---- archives (RomFS paths)

    def lang_arc(self, lang: str, name: str) -> str:
        """The RomFS path of the archive `name` ("core_common.arc") of `lang`: `eng/data/core_common.arc` or
        `data/core_common.arc`. A room's layouts (`v00a01_map.arc`) are in MH4G's stage archive, `data/v00a01.arc`."""
        if self.western:
            return f"{lang}/data/{name}"
        room = _ROOM_MAP_ARC.fullmatch(name)
        return f"data/{room[1]}.arc" if room else f"data/{name}"

    def lang_arcs(self, name: str) -> list[str]:
        """The archive `name` of every language."""
        return [self.lang_arc(lang, name) for lang in self.languages]

    def loc_arc(self, name: str) -> str:
        """The RomFS path of a language-free archive `name` (`loc/data/pl_base_0.arc` or `data/pl_base_0.arc`)."""
        return f"loc/data/{name}" if self.western else f"data/{name}"

    def loc_dir(self) -> str:
        """The folder of the language-free archives, relative to the RomFS root."""
        return "loc/data" if self.western else "data"

    def lang_dir(self, lang: str) -> str:
        """The folder of `lang`'s archives, relative to the RomFS root."""
        return f"{lang}/data" if self.western else "data"

    def split_lang_arc(self, path: str) -> tuple[str, str] | None:
        """(language, archive name) of a RomFS path of a per-language archive (`eng/data/core_common.arc`; MH4G:
        `data/core_common.arc`, which is `jpn`'s), None for any other path (a deeper one, `loc/data/...`)."""
        parts = path.split("/")
        if self.western:
            return (parts[0], parts[2]) if len(parts) == 3 and parts[0] in self.languages and parts[1] == "data" \
                else None
        return (self.languages[0], parts[1]) if len(parts) == 2 and parts[0] == "data" else None

    # ---- entries (names inside an archive, with backslashes)

    def entry(self, lang: str, name: str) -> str:
        """The name of the entry `name` ("lyt\\\\common\\\\ui002") of `lang`'s archive: `eng\\\\lyt\\\\common\\\\ui002`
        or `lyt\\\\common\\\\ui002`."""
        return f"{lang}\\{name}" if self.western else name

    def loc_entry(self, name: str) -> str:
        """The name of an entry of a language-free archive (`loc\\\\quest\\\\m10101` or `quest\\\\m10101`)."""
        return f"loc\\{name}" if self.western else name

    def entry_language(self, name: str) -> str:
        """The language of the archive an entry named `name` belongs to: its prefix in MH4U; MH4G has one language."""
        return name.split("\\")[0] if self.western else self.languages[0]

    def message(self, stem: str, lang: str) -> str:
        """The message file `stem` of `lang` (`itemName_eng`, `itemName_jpn`), without its folder."""
        return f"{stem}_{lang}"

    def message_entry(self, lang: str, folder: str, stem: str) -> str:
        """The entry of the message file `stem` in `msg\\\\<folder>` of `lang`'s archive."""
        return self.entry(lang, f"msg\\{folder}\\{stem}_{lang}")

    def plain(self, name: str) -> str:
        """`name` as an entry of this layout's archives with its language or `loc` prefix taken off."""
        head, sep, rest = name.partition("\\")
        if self.western and sep and (head in TEXT_LANGUAGES or head == "loc"):
            return rest
        return name

    # ---- the font

    @property
    def font_stem(self) -> str:
        return "font_loc" if self.western else "font_jpn"

    def font_entry(self) -> str:
        """The font's entry in `core_common.arc` of every language (`loc\\\\lyt\\\\font\\\\font_loc`)."""
        return self.loc_entry(f"lyt\\font\\{self.font_stem}")

    # ---- texts

    @property
    def untranslated(self) -> bool:
        """MH4G's Japanese text is the player's choice: its messages hold no English word a feature may look for."""
        return not self.western and self.language == JPN

    def text_key(self, lang: str) -> str:
        """The key of a curated text (`{"eng": ..., "fre": ...}`) that `lang`'s files take: the language itself for
        MH4U; for MH4G `jpn` when the player chose Japanese and `eng` for the English translation."""
        return lang if self.western else self.language

    def rules_language(self, lang: str) -> str:
        """The language whose rules (name limits, syllables, wording) fit the texts `lang`'s files take: the text
        key, or English while Japanese has none."""
        key = self.text_key(lang)
        return key if key in TEXT_LANGUAGES else "eng"

    def pick(self, by_language: Mapping, lang: str):
        """The entry of a curated table keyed by language (`{"eng": ..., "fre": ...}`) for `lang`'s files: MH4U's own
        language; MH4G's chosen one, or the English one while there is no `jpn` entry."""
        if self.western:
            return by_language[lang]
        key = self.text_key(lang)
        return by_language[key] if key in by_language else by_language["eng"]

    def text(self, texts: Mapping[str, str], lang: str) -> str:
        """The text of `texts` for `lang`'s files; a missing one (no `jpn` text yet) shows the English one."""
        return texts.get(self.text_key(lang)) or texts["eng"]


MH4U = GameLayout("mh4u", TEXT_LANGUAGES, True)
MH4G = GameLayout("mh4g", (JPN,), False)


def for_title(title_id: str | None, language: str = "eng") -> GameLayout:
    """The layout of the game with `title_id` (MH4G is the Japanese region of MH4U); any other title: MH4U's.
    `language` is the player's text language for MH4G (`jpn` or `eng`)."""
    if title_id is not None and titles.mh4u_region(title_id) == titles.JPN:
        return GameLayout("mh4g", (JPN,), False, language if language in CHOICES else "eng")
    return MH4U


def for_file(game, language: str = "eng") -> GameLayout:
    """The layout of the game file `game` (any container; a loose file or an unknown one: MH4U's)."""
    return for_title(titles.file_title(game), language)


def for_run(game, settings) -> GameLayout:
    """The layout of a run's game file, with MH4G's text language from its settings (`mh4g_language`: Japanese or
    the English translation; English while the settings have none)."""
    return for_file(game, getattr(settings, "mh4g_language", "eng"))


def during_run(function):
    """`function(game, ..., settings, ...)` (a run of either pipeline) runs with its game file's layout as the current
    one (`using`), so every feature of the run names its files and entries the way the player's game has them."""
    signature = inspect.signature(function)

    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        arguments = signature.bind(*args, **kwargs).arguments
        with using(for_run(arguments["game"], arguments["settings"])):
            return function(*args, **kwargs)
    return wrapper


_current: ContextVar[GameLayout] = ContextVar("game_layout", default=MH4U)


def current() -> GameLayout:
    return _current.get()


@contextmanager
def using(layout: GameLayout) -> Iterator[GameLayout]:
    """The layout every feature reads until the block ends (a run sets it from its game file)."""
    token = _current.set(layout)
    try:
        yield layout
    finally:
        _current.reset(token)


# ---- the current layout's answers, for modules that do not hold the layout

def languages() -> tuple[str, ...]:
    return current().languages


def lang_arc(lang: str, name: str) -> str:
    return current().lang_arc(lang, name)


def lang_arcs(name: str) -> list[str]:
    return current().lang_arcs(name)


def loc_arc(name: str) -> str:
    return current().loc_arc(name)


def entry(lang: str, name: str) -> str:
    return current().entry(lang, name)


def split_lang_arc(path: str) -> tuple[str, str] | None:
    return current().split_lang_arc(path)


def loc_entry(name: str) -> str:
    return current().loc_entry(name)


def text(texts: Mapping[str, str], lang: str) -> str:
    return current().text(texts, lang)


def pick(by_language: Mapping, lang: str):
    return current().pick(by_language, lang)


def rules_language(lang: str) -> str:
    return current().rules_language(lang)
