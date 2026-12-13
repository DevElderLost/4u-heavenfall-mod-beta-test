"""The PC port as an install target: the folder the player chooses gets the port's program
(downloaded from the latest release of the app's repository when the folder is new or empty; a port already there is
kept, it updates itself), the player's game and its 1.1 update, European (v1.1.0) or American (v1.3.0), both of one
region (hard links where the disk allows, or copies: the player chooses), the Heavenfall options, the mod (made by
the port's own program, `MH4UHeavenfallPC.exe --mount`), the player's HD texture pack and, when asked, the save of an
emulator the player picks.

Nothing here builds the mod: the program does, from the release's sets, with the same code as its update at start.
It is run without a window and says how far it is with lines `@@stage <word>`, `@@progress <0-100>` and
`@@error <one line>`, and ends with 0, 1 (the last `@@error` says why) or 2 (bad arguments).

The player's own files are only read: hard links share their bytes but the installer never writes through one (it
replaces a name, never opens it for writing), the pack of the emulator is never written, the emulator's save is read
by the program (`--import-save` copies the port's own first).
"""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import sys
import threading
import zipfile
import zlib
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from core.app.edition import edition, load_android_app
from core.game.data.paths import CURATED_DIR
from core.game.executable import titles
from core.game.executable.containers import ExtractError, open_container
from core.game.executable.extract import NO_CRYPTO, read_ncch
from core.install import self_update

EXE = "MH4UHeavenfallPC.exe"
PROGRAM_NAME = "MH4UHeavenfallPC"
PROGRAM_ZIP = "MH4UHeavenfallPC-windows.zip"     # the port in each release of the app's repository (android_app.json)
UNPACKING = ".heavenfall_unpacking"     # in the port's folder while its program is downloaded and unpacked
GAME_FOLDER = "MH4U"                   # the game folder the installer makes, inside the port's
GAME_FOLDER_FILE = "game_folder.txt"    # the port's own file naming it: one UTF-8 line
HEAVENFALL_FOLDER = "heavenfall"        # the port's Heavenfall files
OPTIONS_FILE = "heavenfall_options.json"
INSTALLED_FILE = "installed.json"
MOD_ROMFS = ("user", "load", "mods", "Heavenfall", "romfs")     # the mod the program makes (its launcher mod's folder)
TEXTURES = "textures"                   # the port reads the packs under <game folder>/textures/<pack>
GENERATED_FOLDER = "heavenfall_hd"      # our own pictures inside a pack (hd_textures.GENERATED_FOLDER)
LINKABLE = (".3ds", ".cci", ".cxi", ".cia")     # the formats the port reads; Azahar's compressed ones it does not
OPTIONS_FORMAT = 1                      # format of heavenfall_options.json (app_native/heavenfall_options.h)
# The ExeFS hash of the NCCH header (offset 0x1C0) of each region's 1.1 update (American v1.3.0, European v1.1.0): the
# update is known by its code, not by the version its CIA says (a PC decryptor writes its own number there;
#  B191). Measured on real updates.
UPDATE_EXEFS_SHA256 = "12441523058b231b6dcd7d79945966f8f11df068319bf8b836ce31163d32cb06"
UPDATE_EXEFS_SHA256_EUR = "d979af9d39ccdb69ca064e6cd833620a8d1dcd1883e00dc6bbd27248ecbe2712"
# The regions the port plays (titles.USA, titles.EUR): each one's game, its update and the update's code
GAME_TITLES = {titles.USA: titles.MH4U_USA, titles.EUR: titles.MH4U_EUR}
UPDATE_TITLES = {titles.USA: titles.MH4U_USA_UPDATE, titles.EUR: titles.MH4U_EUR_UPDATE}
UPDATE_EXEFS = {titles.USA: UPDATE_EXEFS_SHA256, titles.EUR: UPDATE_EXEFS_SHA256_EUR}
REGION_NAMES = {titles.USA: "American", titles.EUR: "European"}
EXEFS_HASH = 0x1C0
PROGRAM_ID = 0x108
# In the port's Heavenfall folder: the files this installer made (the only ones a later install removes)
RECORD_FILE = "installer_files.json"
LANGUAGE_VARIABLE = "MH4UHF_LANG"       # the installer's language (es or en) for the program's `@@error` lines
# The program's exit code for "it is running, close it first" (--mount, --import-save)
RUNNING_EXIT = 3
RUNNING = "the PC program is running: close it first"
SAVE_FOLDER_FILE = "save_folder.txt"    # the port's home file naming a save folder other than %APPDATA%'s
SAVE_APP_FOLDER = "MH4UHeavenfallPC"    # the folder of the port's own saves in %APPDATA%
ZEROS = "0" * 32                        # the console's SD card ids the program's sdmc/ uses
SAVE_TITLES = (titles.MH4U_USA[8:], titles.MH4U_EUR[8:])        # the save titles of its sdmc/, the American first
INSTALLED_CONTENT = ".app"             # the update an emulator installed: a bare NCCH, linked as `<name>.cxi`
# How the game and its update reach the port's game folder (the player's choice): LINK hard links them where the disk
# allows (a copy where it does not), COPY always copies them
LINK, COPY = "link", "copy"
HEAD_BYTES = 0x10000                   # the first bytes compared to tell a copy of a file from another of its size

# The bar's stages (gui/progress.py), in order; "download" only when the folder has no program yet
STAGES = ("start", "download", "rom", "quests", "write", "install", "done")


class PcPortError(Exception):
    """A step that cannot go on; the message is English (translated by gui/strings.py INSTALL_ERRORS)."""


def _curated() -> dict:
    raw = json.loads((CURATED_DIR / "pc_port.json").read_text(encoding="utf-8"))
    return {name: value["value"] for name, value in raw.items() if isinstance(value, dict)}


def option_fields() -> tuple[str, ...]:
    """The installer options the port has (curated/pc_port.json): the Options page shows only them for this target."""
    return tuple(_curated()["options"])


def space_margin_bytes() -> int:
    return int(_curated()["space_margin_mb"]) * 1024 * 1024


# ---- the folder of the port ------------------------------------------------------------------------------------------

def port_problems(folder: str | Path) -> list[str]:
    """What is wrong with the folder the player chose for the port, one message each. None: it holds the program, or
    the installer can put it there (a new folder, an empty one, or one whose unpacking was cut short)."""
    path = Path(folder)
    if not str(folder) or (path.exists() and not path.is_dir()) or (not path.exists() and not path.parent.is_dir()):
        return [f"{folder} is not a folder: choose a folder for the PC port"]
    if has_program(path) or not path.exists() or (path / UNPACKING).exists():
        return []
    try:
        empty = not any(path.iterdir())
    except OSError:
        empty = False
    if not empty:
        return [f"{path} holds other files and no {EXE}: choose an empty folder for the PC port, or the folder of the "
                f"one you have"]
    return []


def has_program(folder: str | Path) -> bool:
    """The port's program is in `folder`, whole (not one whose unpacking was cut short): nothing is downloaded."""
    path = Path(folder)
    return bool(str(folder)) and (path / EXE).is_file() and not (path / UNPACKING).exists()


def installed_json(folder: str | Path) -> Path:
    return Path(folder) / HEAVENFALL_FOLDER / INSTALLED_FILE


def is_installed(folder: str | Path) -> bool:
    """The port's program made its mod there already (its installed.json): the page says Update, not Install."""
    return bool(str(folder)) and installed_json(folder).is_file()


# ---- the program, downloaded -----------------------------------------------------------------------------------------

@dataclass(frozen=True)
class ProgramRelease:
    """Where the port's program is published: what self_update's requests need of a product."""
    name: str
    repository: str


def program_release() -> ProgramRelease:
    return ProgramRelease(PROGRAM_NAME, load_android_app().repository)


def install_program(port: Path, language: str = "", *, api_base: str = self_update.API,
                    asset_check: Callable[[str, str], None] | None = self_update.require_github_asset) -> str:
    """The port's program of the latest release (PROGRAM_ZIP), downloaded into `port` and unpacked there, its top
    folder left out; returns the release's tag. The zip's size and SHA-256 are the release's, it is taken only from the
    repository's own releases (`asset_check`; None only in the tests) and no path of it may leave the folder. Until
    the program is whole, UNPACKING marks the folder (port_problems accepts it again, has_program does not), so a cut
    install is done again from the start. Raises PcPortError, the download's reason in `language`."""
    product = program_release()
    try:
        release = self_update.latest_release(product, api_base)
        if release is None:
            raise self_update.UpdateError("no_release")
        asset = release.asset(PROGRAM_ZIP)
        if asset_check is not None:
            asset_check(asset.url, product.repository)
        probe = port
        while not probe.exists() and probe != probe.parent:
            probe = probe.parent
        need = asset.size * self_update.SPACE_FACTOR + space_margin_bytes()
        if shutil.disk_usage(probe).free < need:
            raise self_update.UpdateError("no_space", megabytes=need >> 20)
        archive = port / (UNPACKING + ".zip")
        try:
            port.mkdir(parents=True, exist_ok=True)
            (port / UNPACKING).write_bytes(b"")
        except OSError as error:
            raise PcPortError(f"the PC port could not be written to {port} ({error.strerror or error})") from error
        self_update.download(asset, product, archive)
        unpack_program(archive, port)
    except self_update.UpdateError as error:
        reason = self_update.message(error.key, language or "en", **{"name": PROGRAM_NAME, **error.params})
        raise PcPortError(f"the PC port could not be downloaded: {reason}") from error
    archive.unlink(missing_ok=True)
    (port / UNPACKING).unlink(missing_ok=True)
    return release.tag


def unpack_program(archive: Path, port: Path) -> None:
    """The files of the zip's one top folder into `port`, the program last. A path leaving the folder, a link, an
    encrypted member, no program or a broken zip raise self_update.UpdateError before anything is written; a disk
    that refuses raises PcPortError."""
    try:
        with zipfile.ZipFile(archive) as zipped:
            members, tops = [], set()
            for info in zipped.infolist():
                try:
                    parts = self_update.zip_parts(info.filename)
                except ValueError:
                    raise self_update.UpdateError("unsafe_zip", path=info.filename[:120]) from None
                if (info.external_attr >> 16) & 0o170000 == 0o120000:       # a symbolic link
                    raise self_update.UpdateError("unsafe_zip", path=info.filename[:120])
                if info.flag_bits & 1:                                      # encrypted: it could not be read
                    raise self_update.UpdateError("bad_zip")
                tops.add(parts[0])
                if len(parts) == 1 and not info.is_dir():
                    raise self_update.UpdateError("wrong_zip", missing="folder")
                if len(parts) > 1:
                    members.append((info, parts[1:]))
            if len(tops) != 1 or (EXE,) not in {rel for info, rel in members if not info.is_dir()}:
                raise self_update.UpdateError("wrong_zip", missing=EXE)
            for info, rel in sorted(members, key=lambda member: member[1] == (EXE,)):
                dest = port.joinpath(*rel)
                part = dest.with_name(dest.name + ".part")
                try:
                    if info.is_dir():
                        dest.mkdir(parents=True, exist_ok=True)
                        continue
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with zipped.open(info) as source, open(part, "wb") as out:
                        shutil.copyfileobj(source, out, 1 << 20)
                    os.replace(part, dest)
                except OSError as error:
                    raise PcPortError(f"the PC port could not be written to {port} ({error.strerror or error})") \
                        from error
    except (zipfile.BadZipFile, zlib.error, EOFError):
        raise self_update.UpdateError("bad_zip") from None


# ---- the game files --------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Header:
    title: str          # the program id, 16 lowercase hex digits
    decrypted: bool
    exefs_hash: str     # the NCCH header's ExeFS hash, hex


def read_header(path: str | Path) -> Header:
    """The NCCH header's facts of a game file in any accepted format (CIA, .3ds, .cci, .cxi, compressed). An encrypted
    CIA is told apart by its TMD. Raises ExtractError for a file that is none of them, OSError when unreadable."""
    try:
        f = open_container(Path(path))
    except ExtractError as error:
        if error.title_id:
            return Header(error.title_id, False, "")
        raise
    with f:
        _, ncch = read_ncch(f, decrypted=False)
    return Header(ncch[PROGRAM_ID:PROGRAM_ID + 8][::-1].hex(), bool(ncch[0x18F] & NO_CRYPTO),
                  ncch[EXEFS_HASH:EXEFS_HASH + 32].hex())


def _file_problems(path: str | Path, expected: dict[str, str], what: str, allowed: tuple[str, ...] = LINKABLE,
                   codes: dict[str, str] | None = None) -> list[str]:
    """`expected`: the title the file may have for each region of the port. `codes`: for an update, the ExeFS hash of
    each region's."""
    name = Path(path).name
    if Path(path).suffix.lower() not in allowed:
        return [f"{name} is in a format the port cannot read: use the {', '.join(LINKABLE)} file, decrypted"]
    try:
        header = read_header(path)
    except ExtractError as error:
        return [f"{name} is not a game file the port can read ({error})"]
    except OSError as error:
        return [f"{name} cannot be read ({error.strerror or error})"]
    region = next((region for region, title in expected.items() if title == header.title), None)
    if region is None:
        return [f"{name} is not {what}"]
    if not header.decrypted:
        return [f"{name} is encrypted: the port needs the decrypted file"]
    return [] if codes is None or header.exefs_hash == codes[region] else \
        [f"{name} is not {what} (its code is another version)"]


GAME_WHAT = "the European or American Monster Hunter 4 Ultimate"
UPDATE_WHAT = "the European or American 1.1 update"      # (the player's name: some programs show 1.3.0 or 1.1.0)


def game_problems(path: str | Path) -> list[str]:
    """What is wrong with the file chosen as the game (European or American), one message each."""
    return _file_problems(path, GAME_TITLES, GAME_WHAT)


def update_problems(path: str | Path) -> list[str]:
    """What is wrong with the file chosen as the 1.1 update: its title must be the update of one of the two regions and
    its code that region's (ExeFS hash), whatever the version its CIA says."""
    return _file_problems(path, UPDATE_TITLES, UPDATE_WHAT, (*LINKABLE, INSTALLED_CONTENT), UPDATE_EXEFS)


def file_region(path: str | Path) -> str | None:
    """The region (titles.USA or titles.EUR) of a game or an update file, by its title; None for any other file or one
    that cannot be read."""
    try:
        title = read_header(path).title
    except (ExtractError, OSError):
        return None
    return next((region for table in (GAME_TITLES, UPDATE_TITLES) for region, known in table.items() if known == title),
                None)


def mixed_problem(game: str, game_region: str, update: str, update_region: str) -> str:
    """The message for a game and an update of different regions (`game`, `update`: the files' names)."""
    return (f"{game} is the {REGION_NAMES[game_region]} game but {update} is the {REGION_NAMES[update_region]} "
            f"update: choose a game and an update of the same region")


def pair_problems(game: str | Path, update: str | Path) -> list[str]:
    """The game and the update must be of one region: the program mounts one set for the folder (the region comes from
    its game). A pair of different regions says so, naming both files; a file that is none of them is for
    `game_problems`/`update_problems`."""
    first, second = file_region(game), file_region(update)
    if first is None or second is None or first == second:
        return []
    return [mixed_problem(Path(game).name, first, Path(update).name, second)]


# ---- what the emulators have -----------------------------------------------------------------------------------------

# The packs the port can take, the best first: the chosen region's game's, else the other region's. A pack's pictures
# are found by the hash of the texture they replace, whatever the game, so those of the textures both games share are
# drawn; the port reads every pack folder under its textures/ (hd_textures.h in the app).
def pack_titles(region: str = titles.USA) -> tuple[str, str]:
    """The game titles whose HD packs the port takes, in order, for the chosen `region` (an unknown one: American)."""
    first = GAME_TITLES.get(region, titles.MH4U_USA)
    return first, next(title for title in GAME_TITLES.values() if title != first)


PACK_TITLES = pack_titles(titles.USA)


def emulator_pack(base: str | Path, title: str = titles.MH4U_USA) -> Path | None:
    """The player's HD pack for the game `title` (the American one by default) in the emulator whose user folder is
    `base` (`load/textures/<title>` with any picture in it), else None."""
    folder = Path(base) / "load" / TEXTURES / title.upper()
    folders = [folder]
    try:                        # (os.scandir, stopping at the first picture: this runs on the window's thread, B605)
        while folders:
            with os.scandir(folders.pop()) as entries:
                for entry in entries:
                    if entry.is_dir():
                        if entry.name != GENERATED_FOLDER:
                            folders.append(Path(entry.path))
                    elif entry.name.lower().endswith((".png", ".ktx2", ".json")) and entry.is_file():
                        return folder
    except OSError:
        pass
    return None


def pack_pictures(folder: Path, stop: threading.Event | None = None) -> int:
    """How many pictures the pack in `folder` has (our own `heavenfall_hd` ones left out): of two emulators' packs of
    one game, the fuller is taken (an emulator can hold a few pictures, of the interface alone, beside a whole pack in
    another). `stop`: an event that ends the count early, with what was counted (the window is closing: B605)."""
    count, folders = 0, [Path(folder)]
    try:                        # (os.scandir: a whole pack has tens of thousands of pictures; B516)
        while folders and not (stop is not None and stop.is_set()):
            with os.scandir(folders.pop()) as entries:
                for entry in entries:
                    if stop is not None and stop.is_set():          # (a folder can hold tens of thousands of files)
                        return count
                    if entry.is_dir():
                        if entry.name != GENERATED_FOLDER:
                            folders.append(Path(entry.path))
                    elif entry.name.lower().endswith((".png", ".ktx2")) and entry.is_file():
                        count += 1
    except OSError:
        return 0
    return count


def save_time(folder: Path) -> float:
    """When the save in `folder` was last written: its newest file's time (the folder's own time does not change on
    Windows when a file inside is rewritten); 0 when it cannot be read."""
    try:
        return max((p.stat().st_mtime for p in folder.rglob("*") if p.is_file()), default=0.0)
    except OSError:
        return 0.0


def has_hunters(folder: Path) -> bool:
    """The save in `folder` holds a hunter: a `user1`, `user2` or `user3` with bytes in it (a save the game only
    started has its `system` file alone)."""
    try:
        return any((folder / f"user{n}").is_file() and (folder / f"user{n}").stat().st_size > 0 for n in (1, 2, 3))
    except OSError:
        return False


def save_title(folder: Path) -> str:
    """The game a save of `emulator_saves` is from: its title (titles.MH4U_USA or titles.MH4U_EUR)."""
    return titles.MH4U_USA[:8] + folder.parent.parent.name


def default_region(saves: Iterable[Path]) -> str | None:
    """The region (titles.USA or titles.EUR) of the save in `saves` (folders of `emulator_saves`, of any emulators) that
    was played last (`save_time`): the game the player plays now. None when there is none."""
    last = max(saves, key=save_time, default=None)
    return None if last is None else titles.MH4U_REGIONS.get(save_title(last))


def emulator_saves(base: str | Path) -> list[Path]:
    """Every save with a hunter of Monster Hunter 4 Ultimate, American or European, in the emulator whose user folder
    is `base` (`sdmc/Nintendo 3DS/<id0>/<id1>/title/00040000/<00126300 or 00126100>/data/00000001`; one per SD folder
    the emulator has made), the last played first. The program takes either one into the game it plays, whatever the
    region: the two regions' saves are the same game's files."""
    from core.install.targets import sd_folder
    found = []
    try:
        for first in sorted(p for p in (sd_folder(base) / "Nintendo 3DS").iterdir() if p.is_dir()):
            for second in sorted(p for p in first.iterdir() if p.is_dir()):
                for title in SAVE_TITLES:
                    folder = second / "title" / titles.MH4U_USA[:8] / title / "data" / "00000001"
                    if folder.is_dir() and has_hunters(folder):
                        found.append(folder)
    except OSError:
        return []
    return sorted(found, key=save_time, reverse=True)


def emulator_save(base: str | Path) -> Path | None:
    """The last played of `emulator_saves(base)`, else None."""
    return next(iter(emulator_saves(base)), None)


def save_root(port: str | Path, appdata: str | Path | None = None) -> Path:
    """The folder that holds the port's `sdmc/`: the one its `save_folder.txt` names, else the program's own,
    `%APPDATA%/MH4UHeavenfallPC` (`appdata`: the tests')."""
    try:
        chosen = (Path(port) / SAVE_FOLDER_FILE).read_text(encoding="utf-8-sig").splitlines()[0].strip()
    except (OSError, IndexError, ValueError):
        chosen = ""
    if chosen:
        return Path(chosen)
    base = appdata if appdata is not None else os.environ.get("APPDATA") or Path.home()
    return Path(base) / SAVE_APP_FOLDER


def port_save(port: str | Path, appdata: str | Path | None = None) -> Path | None:
    """The save of the game the port already has (a title's `data/00000001` with files in it), else None: what
    `--import-save` would replace."""
    root = save_root(port, appdata) / "sdmc" / "Nintendo 3DS" / ZEROS / ZEROS / "title" / titles.MH4U_USA[:8]
    for title in SAVE_TITLES:
        folder = root / title / "data" / "00000001"
        try:
            if folder.is_dir() and any(folder.iterdir()):
                return folder
        except OSError:
            continue
    return None


def _process_images() -> list[str]:
    """The image path of every process Windows lets this one see (EnumProcesses, QueryFullProcessImageNameW)."""
    if sys.platform != "win32":
        return []
    from ctypes import wintypes
    kernel, psapi = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("psapi", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                  ctypes.POINTER(wintypes.DWORD))
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    size = 4096
    while True:
        ids = (wintypes.DWORD * size)()
        used = wintypes.DWORD()
        if not psapi.EnumProcesses(ids, ctypes.sizeof(ids), ctypes.byref(used)):
            return []
        if used.value < ctypes.sizeof(ids):
            break
        size *= 4
    images = []
    for pid in ids[:used.value // ctypes.sizeof(wintypes.DWORD)]:
        handle = kernel.OpenProcess(0x1000, False, pid)             # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            continue
        try:
            buffer, length = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
            if kernel.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(length)):
                images.append(buffer.value)
        finally:
            kernel.CloseHandle(handle)
    return images


def program_running(exe: Path, listing: Callable[[], Iterable[str]] | None = None) -> bool:
    """A process runs the image `exe` (compared by its whole path, not its name: another folder's copy of the program
    is another port). `listing`: the tests' process list. A list that cannot be read answers False: the program
    itself refuses to be changed under a running copy (exit 3)."""
    def key(path) -> str:
        return os.path.normcase(os.path.realpath(path))

    try:
        wanted = key(exe)
        return any(key(image) == wanted for image in (listing() if listing is not None else _process_images()))
    except (OSError, ValueError):
        return False


# ---- the options file ------------------------------------------------------------------------------------------------

def hud_sizes() -> tuple[int, ...]:
    """The HUD sizes (percent) the port's mod comes in: the full size and the variants the edition's release holds
    (`android_release.variants`: HUD90 ... HUD50), largest first."""
    sizes = {100}
    release = edition().android_release
    for name in release.variants if release else ():
        if name.startswith("HUD") and name[3:].isdigit():
            sizes.add(int(name[3:]))
    return tuple(sorted(sizes, reverse=True))


def snap_hud(percent: int) -> int:
    """The size the port has that is nearest to `percent` (every size the installer offers, 50 to 100, has a set)."""
    return min(hud_sizes(), key=lambda size: (abs(size - percent), -size))


def options_from(settings) -> dict:
    """The port's options file as a dict, from the installer's settings (a `Settings`): only the options the port
    has (`option_fields`); the rest of the settings are not written."""
    return {
        "format": OPTIONS_FORMAT,
        "single_screen": bool(settings.single_screen),
        "hud_size": snap_hud(int(settings.hud_scale.value)),
        "layered_gear": bool(settings.layered_equipment),
        "jukebox": bool(settings.jukebox),
        "cheats": bool(settings.cheats_enabled),
        "layered_by_rank": bool(settings.layered_by_rank),
        "rare_exchange": bool(settings.rare_exchange),
        "jukebox_xx": bool(settings.jukebox_xx),
        "skip_intro": bool(settings.skip_intro),
        "quality_of_life": bool(settings.quality_of_life),
        "scene_skip": bool(settings.scene_skip),
    }


def options_text(options: dict) -> str:
    """The file's text exactly as the program writes it (`hfopt::to_json`: compact, its key order)."""
    def flag(key: str) -> str:
        return "true" if options[key] else "false"
    return ('{"format":%d,"single_screen":%s,"hud_size":%d,"layered_gear":%s,"jukebox":%s,"cheats":%s,'
            '"layered_by_rank":%s,"rare_exchange":%s,"jukebox_xx":%s,"skip_intro":%s,"quality_of_life":%s,'
            '"scene_skip":%s}') % (
        options["format"], flag("single_screen"), options["hud_size"], flag("layered_gear"), flag("jukebox"),
        flag("cheats"), flag("layered_by_rank"), flag("rare_exchange"), flag("jukebox_xx"), flag("skip_intro"),
        flag("quality_of_life"), flag("scene_skip"))


def variant_of(options: dict) -> str:
    """The variant of the mod these options need ("", "HUD90".."HUD50" or "TwoScreens"), as the program names it."""
    if not options["single_screen"]:
        return "TwoScreens"
    return "" if options["hud_size"] == 100 else f"HUD{options['hud_size']}"


def write_atomic(path: Path, data: bytes) -> None:
    """`path` written whole or not at all, never with Windows' line ends."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_bytes(data)
    os.replace(temp, path)


# ---- links and copies ------------------------------------------------------------------------------------------------

def same_volume(a: Path, b: Path) -> bool:
    """`a` and `b` (the second may not exist yet: its nearest folder is looked at) are on the same disk."""
    probe = b
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    try:
        return os.stat(a).st_dev == os.stat(probe).st_dev
    except OSError:
        return False


def can_link(sources: Iterable[str | Path], port: str | Path) -> bool:
    """The player's files can be hard linked into the port: every one is on the port folder's disk."""
    return all(same_volume(Path(source), Path(port)) for source in sources)


def files_size(paths: Iterable[str | Path]) -> int:
    """The bytes of `paths` (one that cannot be read counts 0): what copying them takes."""
    total = 0
    for path in paths:
        try:
            total += Path(path).stat().st_size
        except OSError:
            continue
    return total


def link_or_copy(source: Path, dest: Path, link: Callable[[Path, Path], None] = os.link, copy: bool = False) -> bool:
    """`dest` made from `source`: a hard link (no space used), else a copy; True when it is a link. `copy`: a copy even
    where a link could be made (the player chose Copy). A name that is already what is asked (the same file for a link;
    a separate copy of the same size and time for a copy, or where no link can be made) is left as it is, and one of
    the other kind is replaced. `dest` is replaced as a whole (a temporary name, then renamed over it): a file hard
    linked to the player's own is never opened for writing."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    copied = False                  # dest is a separate copy of source already
    if dest.exists():
        try:
            if os.path.samefile(source, dest):
                if not copy:
                    return True
            else:
                a, b = source.stat(), dest.stat()
                copied = a.st_size == b.st_size and int(a.st_mtime) == int(b.st_mtime)
                if copied and copy:
                    return False
        except OSError:
            pass
    part = dest.with_name(dest.name + ".part")
    part.unlink(missing_ok=True)
    linked = False
    if not copy:
        try:
            link(source, part)
            linked = True
        except OSError:
            if copied:
                return False        # no link here (another disk): the copy already there stays
    try:
        if not linked:
            shutil.copy2(source, part)
        os.replace(part, dest)
    except OSError as error:
        part.unlink(missing_ok=True)
        raise PcPortError(f"{source.name} could not be copied to {dest.parent} ({error.strerror or error})") from error
    return linked


def tree_files(root: Path) -> list[Path]:
    """Every file under `root` (our own `heavenfall_hd` pictures left out), sorted."""
    return sorted(p for p in root.rglob("*") if p.is_file() and GENERATED_FOLDER not in p.relative_to(root).parts)


def copy_bytes(pairs: Iterable[tuple[Path, Path]], copy: bool = False) -> int:
    """The bytes the copies of `pairs` (source, destination) will take: what is not there already and, unless `copy`
    (copies whatever the disk), is not on the destination's disk."""
    total = 0
    for source, dest in pairs:
        try:
            if not copy and same_volume(source, dest):
                continue
            if dest.exists() and dest.stat().st_size == source.stat().st_size and not (
                    copy and os.path.samefile(source, dest)):           # (a link to be replaced by a copy takes room)
                continue
            total += source.stat().st_size
        except OSError:
            continue
    return total


def check_space(pairs: list[tuple[Path, Path]], folder: Path, copies: list[tuple[Path, Path]] = ()) -> None:
    """Refuse when the copies (and the margin) do not fit where `folder` is: `pairs` are linked where the disk allows,
    `copies` are copied wherever they are (the player chose Copy)."""
    need = copy_bytes(pairs) + copy_bytes(copies, copy=True)
    if not need:
        return
    probe = folder
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    free = shutil.disk_usage(probe).free
    if free < need + space_margin_bytes():
        linkable = copies and can_link((source for source, _ in copies), folder)
        advice = "choose Link" if linkable else "put the port on the disk of your game files"
        raise PcPortError(f"{folder} needs {need >> 20} MB free for copies of your game files and has "
                          f"{free >> 20} MB: {advice}, or free some space")


# ---- the program -----------------------------------------------------------------------------------------------------

def command(exe: Path, args: list[str]) -> list[str]:
    """How the program is started (a test starts a stand-in)."""
    return [str(exe), *args]


def run_program(port: Path, args: list[str], report,
                launcher: Callable[[Path, list[str]], list[str]] = command, language: str = "") -> None:
    """Run the port's program without a window and follow its lines: `@@progress <n>` moves the bar, `@@error <text>`
    is what the failure says (in `language`, es or en, when given: the program reads it from the environment, which an
    older program ignores). Raises PcPortError when it fails (exit 3: the program is running; 1, 2 or any other: its
    last `@@error`, else its code)."""
    environment = {**os.environ, LANGUAGE_VARIABLE: language} if language else None
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    try:
        process = subprocess.Popen(launcher(port / EXE, args), cwd=port, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                   creationflags=flags, env=environment)
    except OSError as error:
        raise PcPortError(f"the PC program stopped: {EXE} could not start ({error.strerror or error})") from error
    error_line, tail = "", deque(maxlen=5)
    with process:
        for line in process.stdout:
            line = line.rstrip("\r\n")
            word, _, rest = line.partition(" ")
            if word == "@@progress":
                try:
                    report.progress(max(0, min(100, int(rest))), 100)
                except ValueError:
                    pass
            elif word == "@@error":
                error_line = rest.strip()
            elif word != "@@stage" and line.strip():
                tail.append(line.strip())
    code = process.returncode
    if code == RUNNING_EXIT:
        raise PcPortError(RUNNING)
    if code != 0:
        why = error_line or (tail[-1] if tail else f"it ended with code {code}")
        raise PcPortError(f"the PC program stopped: {why}")


# ---- the install -----------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class PortRequest:
    port: Path                       # the port's folder: its program, or new or empty (the program is downloaded)
    game: Path                       # the game, European or American
    update: Path                     # its 1.1 update (of the same region)
    options: dict                    # options_from(settings)
    xx: Path | None = None           # MH XX (Japanese), optional
    pack: Path | None = None         # the player's HD pack folder (emulator_pack), to link or copy
    save: Path | None = None         # an emulator's save folder to import (one of emulator_saves)
    language: str = ""               # the installer's language (es or en): the program's `@@error` lines follow it
    files: str = LINK                # how the game and the update reach the game folder: LINK or COPY


@dataclass
class PortOutcome:
    linked: int = 0                  # files hard linked
    copied: int = 0                  # files copied
    pictures: int = 0                # our own HD pictures written
    program: str = ""                # the release of the program downloaded ("": the folder had it)
    notices: list = field(default_factory=list)


def game_files(request: PortRequest) -> list[tuple[Path, Path]]:
    """(player's file, file in the port's game folder) for the game and its update; the names keep the player's, with
    the extension a bare NCCH needs to be read (`.cxi`)."""
    folder = request.port / GAME_FOLDER
    pairs = []
    for source in (request.game, request.update):
        suffix = source.suffix.lower()
        name = source.name if suffix in LINKABLE else source.stem + ".cxi"      # an installed .app is a bare NCCH
        pairs.append((source, folder / name))
    return pairs


def pack_files(request: PortRequest) -> list[tuple[Path, Path]]:
    if request.pack is None:
        return []
    root = request.port / GAME_FOLDER / TEXTURES / request.pack.name
    return [(p, root / p.relative_to(request.pack)) for p in tree_files(request.pack)]


@dataclass
class Record:
    """The files this installer made in the port, as paths from the port's folder with `/`: the only ones a later
    install replaces or removes (the player's own files in the same folders are never touched)."""
    game: list = field(default_factory=list)        # the game's and the update's links or copies in the game folder
    pack: list = field(default_factory=list)        # the HD pack's links or copies

    def save(self, port: Path) -> None:
        write_atomic(port / HEAVENFALL_FOLDER / RECORD_FILE,
                     json.dumps({"format": 1, "game": sorted(self.game), "pack": sorted(self.pack)},
                                indent=1).encode("utf-8"))


def read_record(port: Path) -> Record:
    """The record of `port`; empty when there is none or it cannot be read."""
    try:
        raw = json.loads((port / HEAVENFALL_FOLDER / RECORD_FILE).read_text(encoding="utf-8"))
        return Record(*([x for x in raw.get(key, ()) if isinstance(x, str)] for key in ("game", "pack")))
    except (OSError, ValueError, AttributeError):
        return Record()


def relative(port: Path, path: Path) -> str:
    return path.relative_to(port).as_posix()


def already(source: Path, dest: Path) -> bool:
    """`dest` is `source` already: the same file (a hard link), or a separate copy of it (the same size and time, as
    link_or_copy leaves one, and the same first bytes: two dumps of the same size differ in their headers)."""
    try:
        if os.path.samefile(source, dest):
            return True
        a, b = source.stat(), dest.stat()
        if a.st_size != b.st_size or int(a.st_mtime) != int(b.st_mtime):
            return False
        with open(source, "rb") as one, open(dest, "rb") as other:
            return one.read(HEAD_BYTES) == other.read(HEAD_BYTES)
    except OSError:
        return False


def players_own(port: Path, pairs: Iterable[tuple[Path, Path]], made: Iterable[str]) -> list[Path]:
    """The destinations of `pairs` holding a file this installer did not make (not among `made`, the record's paths)
    that is not its source already: the player's own, which a link or a copy would replace (B590)."""
    made = set(made)
    return [dest for source, dest in pairs
            if dest.exists() and relative(port, dest) not in made and not already(source, dest)]


def remove_made(port: Path, paths: Iterable[str]) -> None:
    """The files of `paths` (from the record) taken out of the port's game folder, with the folders that empties. A path
    that leaves the game folder, or a file that is gone, is skipped: the record is data of the player's disk."""
    folder = (port / GAME_FOLDER).resolve()
    for text in paths:
        path = (port / text).resolve()
        if not path.is_relative_to(folder) or path == folder:
            continue
        try:
            if not path.is_file():
                continue
            path.unlink()
            parent = path.parent
            while parent != folder and not any(parent.iterdir()):
                parent.rmdir()
                parent = parent.parent
        except OSError:
            continue


def other_game_files(request: PortRequest, earlier: Iterable[str] = ()) -> list[str]:
    """The files of the game folder that are a game or an update and are not the ones this install puts there nor ones
    the installer made before (`earlier`, a record's paths): the program takes the first one it finds, so the player
    must choose."""
    folder = request.port / GAME_FOLDER
    known = {*GAME_TITLES.values(), *UPDATE_TITLES.values()}
    ours = {dest.name.lower() for _, dest in game_files(request)}
    ours |= {Path(text).name.lower() for text in earlier if Path(text).parent.as_posix() == GAME_FOLDER}
    others = []
    for path in sorted(folder.glob("*")) if folder.is_dir() else []:
        if path.is_file() and path.suffix.lower() in LINKABLE and path.name.lower() not in ours:
            try:
                kind = read_header(path).title
            except (ExtractError, OSError):
                continue
            if kind in known:
                others.append(path.name)
    return others


def install(request: PortRequest, report, *, launcher: Callable[[Path, list[str]], list[str]] = command,
            link: Callable[[Path, Path], None] = os.link, adapt: Callable | None = None,
            open_game: Callable | None = None, running: Callable[[Path], bool] = program_running,
            program: Callable[[Path, str], str] = install_program) -> PortOutcome:
    """Everything of the target, in order: check, the port's program when the folder has none (downloaded), game
    folder, options, the program makes the mod, the HD pack and our pictures, the save. `report`: stage(name) and
    progress(done, total), as gui/qt/worker.py's Reporter. `launcher`, `link`, `adapt`, `open_game`, `running` and
    `program` are the seams of the tests (the program, the file system's links, the HD pictures, the game's files, the
    process list and the download).

    The files this installer made earlier (the record) are replaced by the new ones when the names differ, and the
    pack's pictures that the emulator's pack no longer has are taken out of the port's copy; no other file is touched.
    Nothing is done while the port's program runs."""
    outcome = PortOutcome()
    report.stage("start")
    problems = port_problems(request.port) + game_problems(request.game) + update_problems(request.update)
    problems = problems or pair_problems(request.game, request.update)
    if problems:
        raise PcPortError(problems[0])
    if running(request.port / EXE):
        raise PcPortError(RUNNING)
    earlier = read_record(request.port)
    if others := other_game_files(request, earlier.game):
        raise PcPortError(f"{request.port / GAME_FOLDER} already holds another game file ({others[0]}): remove it, the "
                          f"port takes the first one it finds")
    game_pairs, pack_pairs = game_files(request), pack_files(request)
    if own := players_own(request.port, game_pairs, earlier.game):
        raise PcPortError(f"{request.port / GAME_FOLDER} already holds a file named {own[0].name} that this installer "
                          f"did not put there: move it elsewhere, or choose that file")
    own_pictures = set(players_own(request.port, pack_pairs, earlier.pack))
    copy = request.files == COPY
    check_space(pack_pairs + ([] if copy else game_pairs), request.port, game_pairs if copy else [])

    if not has_program(request.port):
        report.stage("download")
        outcome.program = program(request.port, request.language)

    report.stage("rom")
    folder = request.port / GAME_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    record = Record(pack=list(earlier.pack))
    for source, dest in game_pairs:
        ours = not dest.exists() or relative(request.port, dest) in earlier.game
        if link_or_copy(source, dest, link, copy=copy):
            outcome.linked += 1
        else:
            outcome.copied += 1
        if ours:
            record.game.append(relative(request.port, dest))
    remove_made(request.port, set(earlier.game) - {relative(request.port, dest) for _, dest in game_pairs})
    record.save(request.port)
    write_atomic(request.port / GAME_FOLDER_FILE, (str(folder) + "\n").encode("utf-8"))
    write_atomic(request.port / HEAVENFALL_FOLDER / OPTIONS_FILE, options_text(request.options).encode("utf-8"))

    report.stage("quests")
    args = ["--mount", "--game-folder", str(folder)]
    if variant := variant_of(request.options):
        args += ["--variant", variant]
    if request.xx is not None:
        args += ["--xx", str(request.xx)]
    run_program(request.port, args, report, launcher, request.language)

    report.stage("write")
    textures = folder / TEXTURES / request.pack.name if request.pack is not None else None
    if request.pack is not None:        # (no pack chosen: the earlier copy and its record stay as they are)
        record.pack = []
    for done, (source, dest) in enumerate(pack_pairs):
        if dest in own_pictures:        # the player's own picture under a name of the pack's: left as it is (B590)
            report.progress(done + 1, len(pack_pairs))
            continue
        ours = not dest.exists() or relative(request.port, dest) in earlier.pack
        if link_or_copy(source, dest, link):
            outcome.linked += 1
        else:
            outcome.copied += 1
        if ours:
            record.pack.append(relative(request.port, dest))
        report.progress(done + 1, len(pack_pairs))
    if request.pack is not None:
        remove_made(request.port, set(earlier.pack) - {relative(request.port, dest) for _, dest in pack_pairs})
        record.save(request.port)
    if textures is not None:
        outcome.pictures = adapt_pictures(request, textures, adapt, open_game, report)

    report.stage("install")
    if request.save is not None:
        run_program(request.port, ["--import-save", str(request.save)], report, launcher, request.language)
    report.stage("done")
    return outcome


def adapt_pictures(request: PortRequest, textures: Path, adapt: Callable | None, open_game: Callable | None,
                   report) -> int:
    """Our own HD pictures (what the mod changes or adds, curated/hd_textures.json) next to the pack, as
    hd_textures.adapt_pack writes them for an emulator, in the port's copy of the pack. Nothing here fails the install:
    without the mod's files or the game they are left out."""
    romfs = request.port.joinpath(*MOD_ROMFS)
    if not romfs.is_dir():
        return 0
    if adapt is None:
        from core.install.hd_textures import adapt_pack as adapt
    if open_game is None:
        def open_game():
            from core.game.executable.romfs import RomFS
            return RomFS(request.game)
    try:
        return len(adapt(romfs.parent, romfs, open_game, lambda done, total: report.progress(done, total),
                         pack_folder=textures))
    except Exception:       # noqa: BLE001 - a picture is an extra: the pack still works without it
        return 0
