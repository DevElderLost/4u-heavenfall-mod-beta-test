"""The translation in a run (core/app/pipeline.py): registered over the game file while the run reads it, so every
RomFS read of a translated archive gives the translated bytes (core/game/executable/romfs.py, `register_overlay`), and
the archives the run did not write itself written into the mod at its end."""

import functools
import inspect
from pathlib import Path

from core.game.executable import romfs, titles
from core.interface.mh4g_english import translation

ENGLISH = "eng"


def wanted(game: Path, settings) -> bool:
    """The game is Monster Hunter 4G and the settings ask for the English translation (`mh4g_language`, English while
    the setting does not exist)."""
    title = titles.file_title(game)
    return (title is not None and titles.mh4u_region(title) == titles.JPN
            and getattr(settings, "mh4g_language", ENGLISH) == ENGLISH)


def translated(function):
    """The decorated `function(game, output_dir, settings, ...)` runs with the translation registered over `game` when
    `wanted`. Its body ends with `write_missing`."""
    names = inspect.signature(function)

    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        given = names.bind(*args, **kwargs).arguments
        game, settings = given["game"], given["settings"]
        overlay = translation.Overlay(translation.load()) if wanted(game, settings) else None
        with romfs.overlaid(game, overlay):
            return function(*args, **kwargs)
    return wrapper


def write_missing(game: Path, output_dir: Path) -> list[Path]:
    """Write into the mod's RomFS (`output_dir`/romfs) every archive the translation changes that the run has not
    written (the run's own were read through the translation). Nothing without a registered translation."""
    overlay = romfs.overlay_of(game)
    if overlay is None:
        return []
    rom, written = romfs.RomFS(game), []
    for path in sorted(overlay.paths):
        target = Path(output_dir) / "romfs" / path
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(rom.read(path))
            written.append(target)
    return written
