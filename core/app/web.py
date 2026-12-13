"""What the web page asks of Python: the options it shows, the check of the player's game (and of MH XX's, optional),
the mod as one zip, and the mod's letters for an HD texture pack made on the game's update.

The page's worker (web/worker.js) runs this module in the browser, in Pyodide, on the game files the player chose
(decrypted, or encrypted with the key file the player chose: `use_keys`); nothing is sent anywhere.
tools/release/build_web.py writes `options` into the site, so the page shows them before its
engine is loaded. Nothing here knows of a browser: the run is the program's own (core/app/pipeline.py), and the module's
heavy imports are inside the functions that need them.
"""

import dataclasses
import tempfile
import zipfile
import zlib
from collections.abc import Callable
from pathlib import Path

from core.app import presets

ZIP_STAGE = "zip"       # announced after pipeline.STAGES, while the mod goes into its zip
ZIP_NAME = "Heavenfall-Beta-{region}.zip"
LETTERS_ARC = "eng/data/core_common.arc"   # the font, the same in every language (the mod's: its blank glyphs moved)


def _texts(option, defaults: dict, language: str) -> dict:
    """One option as the page draws it. `requires` and `also_with` mean what they mean in core/gui/options.py."""
    drawn = {"field": option.field, "label": option.label(language), "help": option.tooltip(language),
             "default": defaults[option.field], "requires": option.requires, "also_with": option.also_with}
    if option.choices:
        return {**drawn, "kind": "choice", "compact": option.compact,
                "choices": [{"value": choice.value.value, "label": choice.label(language),
                             "help": choice.tooltip(language)} for choice in option.choices if not choice.legacy]}
    if option.maximum > option.minimum:
        return {**drawn, "kind": "number", "minimum": option.minimum, "maximum": option.maximum, "step": option.step}
    return {**drawn, "kind": "bool"}


def options(language: str) -> list[dict]:
    """The program's Options page (core/gui/options.py, INSTALL_SECTIONS) as plain data: sections, their groups and
    their options, in `language`, each with its starting value."""
    from core.gui.options import INSTALL_SECTIONS
    defaults = presets.personal_defaults()
    return [{"title": section.title(language),
             "groups": [{"title": group.title(language), "description": group.description(language),
                         "warning": group.warning(language),
                         "hint": group.hint and {"fields": list(group.hint.fields), "on": group.hint.on(language),
                                                 "off": group.hint.off(language)},
                         "options": [_texts(option, defaults, language) for option in group.options]}
                        for group in section.groups]}
            for section in INSTALL_SECTIONS]


def use_keys(location: str | Path | None) -> dict:
    """The player's key files, for the games that are still encrypted: `location` is a folder holding aes_keys.txt or
    3dskeys.txt (and maybe seeddb.bin), or None to go back to none. Returns `ok`, and `keys` (the names of the keys
    found, as the key file spells them) and `seeds` (how many) or, when the file holds no key, `reason`: "empty".
    The page tells the player, in its own language. Nothing is kept beyond this run of Python."""
    from core.game.executable import crypto
    if not location:
        crypto.use_keys(None)
        return {"ok": True, "keys": [], "seeds": 0}
    try:
        keys = crypto.KeySet.load(Path(location))
    except OSError:
        return {"ok": False, "reason": "unreadable"}
    if not keys:
        crypto.use_keys(None)
        return {"ok": False, "reason": "empty"}
    crypto.use_keys(keys)
    return {"ok": True, "keys": keys.names(), "seeds": len(keys.seeds), "aes": crypto.backend_name()}


def check_game(game: str | Path, language: str) -> dict:
    """The player's game file: `ok`, and either `problem` (why it cannot be used, in `language`) or `title` (the mod
    folder's name), `region` (its name in `language`) and `mh4g` (it is Monster Hunter 4G, whose text language the
    page asks: build's `game_language`)."""
    from core.game.executable import titles
    from core.gui.strings import REGIONS, describe_problem
    from core.install.build import check_inputs
    problems = check_inputs(Path(game))
    if problems:
        return {"ok": False, "problem": "; ".join(describe_problem(problem, language) for problem in problems)}
    region = titles.file_kind(game)[1]
    return {"ok": True, "title": titles.mod_title_of_file(game), "region": REGIONS[region](language),
            "mh4g": region == titles.JPN}


def check_xx(xx: str | Path, language: str) -> dict:
    """MH XX's file, optional (with it, Layered Gear also has XX's looks): `ok`, and `problem` (why it cannot be used,
    in `language`) when it is not the decrypted Japanese game."""
    from core.gui.strings import describe_problem
    from core.install.build import xx_problems
    problems = xx_problems(Path(xx))
    if problems:
        return {"ok": False, "problem": "; ".join(describe_problem(problem, language) for problem in problems)}
    return {"ok": True}


def letters(game: str | Path, picture: str | Path, target: str | Path) -> dict:
    """The mod's letters for an HD texture pack made on the game's update (core/install/hd_font.py): from `picture`,
    the pack's picture of the update's font page, the picture of the mod's page, written at `target`. The picture's
    name says the pack's naming; a pack's pictures are taken the right way up (no pack.json says otherwise in the packs
    seen). Returns `ok`, and `name` (the file's name, which the emulator looks for), or `reason`: `game` (Monster
    Hunter 4G, whose font has no update), `name` (another picture; `expected` gives the two names it may have) or
    `picture` (it cannot be read)."""
    from core.game.executable import titles
    from core.game.executable.romfs import RomFS
    from core.install import hd_font
    from core.interface.font.blank_glyphs import font_arc
    if titles.file_kind(game)[1] == titles.JPN:
        return {"ok": False, "reason": "game"}
    try:
        recut = hd_font.recut_of(font_arc(RomFS(Path(game)).read(LETTERS_ARC)))
    except (OSError, KeyError, ValueError):            # a game the check refused, or a file it does not hold
        recut = None
    if recut is None:
        return {"ok": False, "reason": "game"}
    name = Path(picture).name
    expected = [recut.source_name(False), recut.source_name(True)]
    naming = next((new for new, source in ((False, expected[0]), (True, expected[1]))
                   if name.lower().startswith(source[:-len(".png")].lower())), None)
    if naming is None:
        return {"ok": False, "reason": "name", "expected": expected}
    try:
        hd_font.recut_picture(Path(picture).read_bytes(), recut, Path(target))
    except (OSError, ValueError, IndexError, zlib.error):
        return {"ok": False, "reason": "picture"}
    return {"ok": True, "name": recut.target_name(naming)}


def write_zip(folder: Path, title: str, target: Path) -> int:
    """`folder` into the zip `target`, as one folder named `title`, uncompressed: the zip is made on the device that
    uses it and the game's files are compressed already. Each file is deleted once in, so the mod is never in memory
    twice. Returns how many files it holds."""
    files = sorted(path for path in folder.rglob("*") if path.is_file())
    with zipfile.ZipFile(target, "w", zipfile.ZIP_STORED) as archive:
        for path in files:
            archive.write(path, f"{title}/{path.relative_to(folder).as_posix()}")
            path.unlink()
    return len(files)


def build(game: str | Path, target: str | Path, personal: dict, language: str,
          stage: Callable[[str], None] | None = None, xx: str | Path | None = None,
          game_language: str | None = None) -> dict:
    """The mod of the player's game, with `personal` (installer options; a missing one keeps its default, and what is no
    installer option, as something an older page saved, is ignored), as the zip `target`; with `xx` (MH XX's file,
    checked by check_xx), Layered Gear also has XX's looks. `game_language` is Monster Hunter 4G's text language
    (Settings.mh4g_language: `eng`, Klark231's translation, or `jpn`; anything else keeps the default). `stage` is told
    pipeline.STAGES and then ZIP_STAGE. Returns `ok`, and either `problem` or the zip's `title`, `zip_name`, `files`,
    the `notices` of features left out and the game's `version`."""
    from core.app.pipeline import run
    from core.app.settings import MH4G_LANGUAGES
    from core.game.executable import titles
    from core.game.executable.rebase import RebaseError
    from core.game.executable.versions import UnsupportedVersion
    from core.gui.strings import describe_problem
    announce = stage or (lambda _name: None)
    defaults = presets.personal_defaults()
    chosen = {name: value for name, value in dict(personal).items() if name in defaults}
    with tempfile.TemporaryDirectory() as temporary:
        try:
            settings = presets.install_settings({**defaults, **chosen})
            if game_language in MH4G_LANGUAGES:
                settings = dataclasses.replace(settings, mh4g_language=game_language)
            result = run(Path(game), Path(temporary) / "mod", settings, stage=announce,
                         xx_rom=Path(xx) if xx else None)
        except (UnsupportedVersion, RebaseError, ValueError) as error:     # not a game the mod can be built for
            return {"ok": False, "problem": describe_problem(str(error), language)}
        announce(ZIP_STAGE)
        files = write_zip(result.output_dir, result.mod_title, Path(target))
    region = titles.file_kind(game)[1].upper()
    return {"ok": True, "title": result.mod_title, "zip_name": ZIP_NAME.format(region=region), "files": files,
            "notices": result.notices, "version": result.game_version}
