"""Klark231's English Patch installed in an emulator. The patch installs as Monster Hunter 4G's update (title
0004000E0011D700); the mod brings his translation by itself, and its executable, made from the base game, never reads an
update's files. An install or an update of the mod on MH4G moves the patch out of the emulator into the program's
folder, where it is kept to be put back, and says so. Capcom's own update, in the same place, stays: the mod works with
it installed. The patch is told apart by its texts, English where the game's (and Capcom's update's) are Japanese; an
update whose texts cannot be read stays."""

import time
from pathlib import Path

from core.app.i18n import T
from core.game.executable import titles

UPDATE = titles.MH4G_JPN_UPDATE
PROBE = "data/core_common.arc"          # an archive the patch translates (its text tables)
KEPT = "removed_updates"                # under the program's home: what was moved out of an emulator, by date

MOVED = T("Se ha quitado del emulador el parche en inglés de Klark231: el mod ya trae su traducción. Hay una copia en "
          "{folders}.",
          "Klark231's English Patch was taken out of the emulator: the mod brings his translation by itself. A copy is "
          "in {folders}.")
NOT_MOVED = T("No se pudo quitar del emulador el parche en inglés de Klark231 ({reason}); desinstálalo tú: el mod ya "
              "trae su traducción.",
              "Klark231's English Patch could not be taken out of the emulator ({reason}); uninstall it yourself: the "
              "mod brings his translation by itself.")


def _japanese(char: str) -> bool:
    code = ord(char)
    return 0x3040 <= code <= 0x30FF or 0x4E00 <= code <= 0x9FFF or 0xFF00 <= code <= 0xFFEF


def english_texts(game: Path) -> bool:
    """Whether the text tables of `game`'s PROBE (any game file the RomFS reader opens: an installed update's .app, a
    CIA, a .3ds) are mostly English: more of its lines have Latin letters and no Japanese than have Japanese. False
    when it cannot be read."""
    from core.game.executable.romfs import RomFS
    from core.game.files.arc import parse_arc
    from core.game.files.text.lmd import LMD_TYPE_HASH, parse_lmd
    try:
        entries = parse_arc(RomFS(game).read(PROBE)).entries
        lines = [line for entry in entries if entry.type_hash == LMD_TYPE_HASH
                 for line in parse_lmd(entry.data).strings]
    except Exception:       # noqa: BLE001 - an update the reader cannot open (encrypted, damaged) is not the patch
        return False
    japanese = sum(any(_japanese(char) for char in line) for line in lines)
    latin = sum(any(char.isascii() and char.isalpha() for char in line) and not any(_japanese(char) for char in line)
                for line in lines)
    return latin > japanese


def update_folders(user_folder: Path) -> list[Path]:
    """MH4G's installed update in an emulator's user folder: `sdmc/Nintendo 3DS/<id0>/<id1>/title/0004000e/0011d700`."""
    from core.install.targets import sd_folder
    found = (sd_folder(user_folder) / "Nintendo 3DS").glob(f"*/*/title/{UPDATE[:8]}/{UPDATE[8:]}")
    return sorted(folder for folder in found if folder.is_dir())


def is_english_patch(update: Path) -> bool:
    """An installed update (`update_folders`) whose content is the English Patch: one of its .app files reads as
    English."""
    return any(english_texts(app) for app in sorted((update / "content").glob("*.app")))


def _user_folder(mod_folder: Path) -> Path | None:
    folder = Path(mod_folder)
    if (folder.name.lower() != titles.MH4G_JPN or folder.parent.name.lower() != "mods"
            or folder.parent.parent.name.lower() != "load"):
        return None
    return folder.parent.parent.parent


def default_kept() -> Path:
    from core.app.edition import edition
    return edition().home / KEPT


def move_english_patch(mod_folder: Path, kept: Path | None = None, stamp: str | None = None) -> list[tuple[Path, Path]]:
    """Move the English Patch out of the emulator whose MH4G mod folder is `mod_folder`
    (`<user folder>/load/mods/000400000011D700`) into `kept`/`stamp` (default: the program's KEPT folder, the time),
    under its path in the emulator's folder; [(where it was, its copy)]. Nothing for another game's or a plain folder.
    The folder is only renamed, never copied then deleted (with the game running, a delete could leave half of it).
    Raises OSError when a move fails (the game running with it, a read-only folder, another drive)."""
    user = _user_folder(mod_folder)
    if user is None:
        return []
    kept = Path(kept) if kept is not None else default_kept()
    stamp = stamp or time.strftime("%Y%m%d-%H%M%S")
    moved = []
    for update in update_folders(user):
        if not is_english_patch(update):
            continue
        copy = kept / stamp / update.relative_to(user)
        copy.parent.mkdir(parents=True, exist_ok=True)
        update.rename(copy)
        moved.append((update, copy))
    return moved


def notice(moved: list[tuple[Path, Path]], lang: str) -> str:
    """What the install says of the patch it moved (`move_english_patch`'s list), in `lang`."""
    return MOVED.format(lang, folders=", ".join(str(copy) for _, copy in moved))


def install_notices(mod_folder: Path) -> tuple[T, ...]:
    """The install's step: the patch moved out of the emulator, and what to say of it (a T per line); a failure is
    said, never stops the install."""
    try:
        moved = move_english_patch(mod_folder)
    except OSError as error:
        return (T(*(NOT_MOVED.format(lang, reason=error) for lang in ("es", "en"))),)
    if not moved:
        return ()
    return (T(*(notice(moved, lang) for lang in ("es", "en"))),)
