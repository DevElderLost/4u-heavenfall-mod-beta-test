"""Which product this checkout builds: the full mod, or an edition made from it
(editions/<name>/, tools/release/export_edition.py), whose overlay replaces game/data/curated/edition.json. The GUI, the
installer, the developer tools and the Windows build take their names and choices from here, and so do the old names
that players' disks may still hold."""

import json
import os
import re
import shutil
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from core.game.data.paths import CURATED_DIR

EDITION_FILE = CURATED_DIR / "edition.json"
ANDROID_APP_FILE = CURATED_DIR / "android_app.json"     # the Android app's own data, apart from every edition
PAGES = ("install", "options", "randomizer", "saves", "debug")   # the GUI's pages an edition may have (gui/qt/app.py)
PLATFORMS = ("emulator", "console", "pc_port")  # "console": a real 3DS (luma.py); "pc_port": install/pc_port.py
TOOLS_LANGUAGES = ("es", "en")


REGIONS = ("eur", "usa")                        # the base games a console title is made from (titles.py)
APPLICATION = "00040000"                        # a title id's high word for a 3DS application


@dataclass(frozen=True)
class ConsoleTitle:
    """The mod as an installed title on a real 3DS: its own title id for each region's game, and
    its names on the HOME Menu."""
    title_ids: tuple[tuple[str, str], ...]      # (region, 16 lowercase hex digits), one per REGIONS
    short_name: str
    long_name: str
    publisher: str

    def title_id(self, region: str) -> str:
        return dict(self.title_ids)[region]


def _application_id(title: str) -> bool:
    """`title` (lowercase) is an application's id of variation 0 (only demos and Download Play children use one)."""
    return len(title) == 16 and all(c in "0123456789abcdef" for c in title) and title.startswith(APPLICATION) and \
        title.endswith("00")


def _mh4g_own_title(value: str | None, console: ConsoleTitle | None, path: Path) -> str | None:
    """`value` (edition.json's mh4g_own_title) checked: an application's id, none of the console title's (MH4U's and
    MH4G's hunters would share one extdata)."""
    if value is None:
        return None
    title = str(value).lower()
    if not _application_id(title) or console is not None and title in dict(console.title_ids).values():
        raise ValueError(f"{path}: bad mh4g_own_title {value}")
    return title


def _console_title(values: dict | None, path: Path) -> ConsoleTitle | None:
    """`values` (edition.json's console_title) checked: an application's id for each region, unique id per region,
    variation 0 (only demos and Download Play children use one). That none is a game's own is checked where the
    title is built (install/title/build_title.py): the updater loads this module and must stay light."""
    if values is None:
        return None
    ids = {region: str(title).lower() for region, title in values["title_ids"].items()}
    bad = [title for title in ids.values() if not _application_id(title)]
    if sorted(ids) != sorted(REGIONS) or bad or len(set(ids.values())) != len(ids):
        raise ValueError(f"{path}: bad console_title title_ids ({', '.join(bad) or 'one a region'})")
    return ConsoleTitle(tuple((region, ids[region]) for region in REGIONS), values["short_name"],
                        values["long_name"], values["publisher"])


@dataclass(frozen=True)
class ConsoleRelease:
    """The files of the edition's GitHub release that the 3DS app reads:
    the app as a CIA and as a .3dsx, and the patch set of each region, without MH XX and with it (the app takes the XX
    set when the player's MH XX dump is on the card; "MH XX on the console"). The titles' ids are console_title's."""
    app_cia: str
    app_3dsx: str
    patch_eur: str
    patch_usa: str
    patch_eur_xx: str
    patch_usa_xx: str

    def patch(self, region: str, xx: bool = False) -> str:
        key = f"patch_{region}{'_xx' if xx else ''}"
        if region not in ("eur", "usa"):
            raise KeyError(region)
        return getattr(self, key)

    @property
    def release_file(self) -> str:
        """The release's own copy of its releases/latest answer, which the app reads when the GitHub API gives none
        (tools/release/console_release_file.py writes it; the app's hf_edition_release_file names it the same)."""
        return self.app_cia.removesuffix(".cia") + "-release.json"

    @property
    def shared_file(self) -> str:
        """The release's shared file, the files every patch set copies the same bytes from (the release workflow makes
        it: tools/release/console_sets.py; the app's table names it asset_shared). Spelled here as
        core/install/title/shared_file.py's shared_name spells it (the updater, which reads this file, carries no
        module of the title's)."""
        return self.app_cia.removesuffix(".cia") + "-shared.hfpack"

    def patches(self) -> tuple[str, ...]:
        """Every patch set's name: plain and with MH XX, each region."""
        return tuple(self.patch(region, xx) for xx in (False, True) for region in ("eur", "usa"))


_RELEASE_KEYS = ("app_cia", "app_3dsx", "patch_eur", "patch_usa", "patch_eur_xx", "patch_usa_xx")


def _console_release(values: dict | None, path: Path) -> ConsoleRelease | None:
    if values is None:
        return None
    names = [values.get(key) for key in _RELEASE_KEYS]
    if set(values) != set(_RELEASE_KEYS) or len(set(names)) != len(_RELEASE_KEYS) or not all(
            isinstance(n, str) and n and "/" not in n for n in names):
        raise ValueError(f"{path}: bad console_release (exactly {', '.join(_RELEASE_KEYS)}: "
                         f"{len(_RELEASE_KEYS)} different file names)")
    return ConsoleRelease(*names)


@dataclass(frozen=True)
class AndroidRelease:
    """The files of the edition's GitHub release that Heavenfall for Android and the PC port read (docs/install/
    android_app.md, "The sets for Android"): the patch set of each region's game (American and European, each with its
    1.1 update) without MH XX and with it, the release's own copy of its releases/latest answer, and the titles of each
    region's game and of its update (the set's executable and exheader come from the update). `game_title` and
    `update_title` are the American game's, as the first apps read them; the European game's are `eur_game_title` and
    `eur_update_title`. The release's shared file is the console release's. `public`: the edition's repository can be
    read by the app, so the app's editions table lists it. `variants`: the names of the variants of the mod the app lets
    the player choose (HUD size, Single Screen off: `curated/android_settings.json`, `variants`); the release holds,
    besides the sets above (the default variant), a set for each variant, region and MH XX or not, each only the
    difference from the default set of the same kind (format 5: core/install/title/patchset.py), named `patch` + the
    variant."""
    patch_eur: str
    patch_usa: str
    patch_eur_xx: str
    patch_usa_xx: str
    release_file: str
    game_title: str
    update_title: str
    eur_game_title: str
    eur_update_title: str
    public: bool
    variants: tuple[str, ...] = ()

    def patch(self, xx: bool = False, variant: str | None = None, region: str = "usa") -> str:
        """The set's name for `region`'s game: the default variant's (None) keeps the names the first apps read (the
        American ones), a variant's is the same with `-<variant>` before the extension."""
        if region not in ANDROID_REGIONS:
            raise KeyError(region)
        name = getattr(self, f"patch_{region}{'_xx' if xx else ''}")
        if variant is None:
            return name
        if variant not in self.variants:
            raise KeyError(variant)
        return name.removesuffix(".hfpatch") + "-" + variant + ".hfpatch"

    def titles(self, region: str) -> tuple[str, str]:
        """(the game's title id, its update's) of `region`'s game."""
        if region == "usa":
            return self.game_title, self.update_title
        if region == "eur":
            return self.eur_game_title, self.eur_update_title
        raise KeyError(region)

    def base_patches(self) -> tuple[str, ...]:
        """The default variant's sets' names: plain, then with MH XX, of each region (European first, as the console
        release's)."""
        return tuple(self.patch(xx, None, region) for xx in (False, True) for region in ANDROID_REGIONS)

    def patches(self) -> tuple[str, ...]:
        """Every patch set's name: the default variant's, then each variant's, each plain then with MH XX, of each
        region."""
        return (*self.base_patches(), *(self.patch(xx, v, region) for v in self.variants for xx in (False, True)
                                        for region in ANDROID_REGIONS))


ANDROID_REGIONS = ("eur", "usa")
_ANDROID_KEYS = ("patch_eur", "patch_usa", "patch_eur_xx", "patch_usa_xx", "release_file", "game_title",
                 "update_title", "eur_game_title", "eur_update_title", "public", "variants")
VARIANT_NAME = re.compile(r"[A-Za-z][A-Za-z0-9]{0,23}")      # a variant's name is part of a file name
UPDATE_APPLICATION = "0004000E"                 # a title id's high word for an application's update


def _hex_title(value: object) -> bool:
    return isinstance(value, str) and len(value) == 16 and all(c in "0123456789abcdefABCDEF" for c in value)


def _android_release(values: dict | None, path: Path) -> AndroidRelease | None:
    if values is None:
        return None
    names = [values.get(key) for key in _ANDROID_KEYS[:5]]
    variants = values.get("variants")
    if not isinstance(variants, list) or len(set(variants)) != len(variants) or not all(
            isinstance(v, str) and VARIANT_NAME.fullmatch(v) for v in variants):
        raise ValueError(f"{path}: bad android_release variants (a list of different names of letters and digits)")
    if set(values) != set(_ANDROID_KEYS) or len(set(names)) != len(names) or not all(
            isinstance(n, str) and n and "/" not in n for n in names) or not isinstance(values["public"], bool):
        raise ValueError(f"{path}: bad android_release (exactly {', '.join(_ANDROID_KEYS)}: five different file "
                         "names and a true or false public)")
    pairs = [(values["game_title"], values["update_title"]), (values["eur_game_title"], values["eur_update_title"])]
    if not all(_hex_title(game) and _hex_title(update) and game.startswith(APPLICATION)
               and update.upper() == UPDATE_APPLICATION + game[8:].upper() for game, update in pairs) or len(
                {game.upper() for game, _ in pairs}) != 2:
        raise ValueError(f"{path}: bad android_release titles (each region's game, 00040000..., and its update's, "
                         "0004000E... with the same low word; two different games)")
    return AndroidRelease(*names, *(title for pair in pairs for title in pair), values["public"], tuple(variants))


@dataclass(frozen=True)
class AndroidApp:
    """The app itself: its repository and the files of its GitHub release that it
    updates itself from."""
    repository: str
    apk: str
    release_file: str


def load_android_app(path: Path = ANDROID_APP_FILE) -> AndroidApp:
    values = json.loads(Path(path).read_text(encoding="utf-8"))
    values.pop("description", None)
    if set(values) != {"repository", "apk", "release_file"} or not all(
            isinstance(v, str) and v for v in values.values()) or values["repository"].count("/") != 1 or any(
            "/" in values[key] for key in ("apk", "release_file")) or values["apk"] == values["release_file"]:
        raise ValueError(f"{path}: bad android app (exactly repository 'owner/name', apk and release_file: two "
                         "different file names)")
    return AndroidApp(**values)


@dataclass(frozen=True)
class Edition:
    name: str                   # the product in the GUI's sentences ("<name> installed.")
    window_title: str
    app_name: str               # the Windows program, <app_name>.exe (tools/release/build_exe.py)
    cli_name: str               # its command line, <cli_name>.exe
    zip_name: str               # what a GitHub release carries
    app_user_model_id: str      # Windows groups the taskbar button by it
    pages: tuple[str, ...]      # of PAGES, in the sidebar's order
    platforms: tuple[str, ...]  # of PLATFORMS; with one the sidebar shows no switch
    tools_language: str         # the developer tools' texts (the recorder, tools/ui/ui.py), of TOOLS_LANGUAGES
    user_folder: str            # under the home folder: the GUI's preferences, its log and the builds
    marker: str                 # the file that marks our mod in a mod folder (install/deploy.py)
    repository: str             # "<owner>/<name>" on GitHub: where its releases are published (install/self_update.py)
    updater_name: str           # the updater beside the program, <updater_name>.exe (tools/release/exe/)
    # The names this product used before, which players' disks may still hold (empty for an edition that never had any)
    legacy_user_folders: tuple[str, ...] = ()       # copied into user_folder once (migrate_legacy_user_folder)
    legacy_markers: tuple[str, ...] = ()            # a mod folder marked with one is still ours (install/deploy.py)
    legacy_build_markers: tuple[str, ...] = ()      # so do build folders (install/build.py)
    xx_optional: bool = False   # MH XX is never required; the Install page offers its file (state.offers_xx)
    new_maps: bool = False      # the product builds the maps ported from XX whenever XX's file is given
    own_save: bool = False      # the game plays on Heavenfall's own save; the program brings hunters in
    # the hunters of the main edition's earlier save system (`hfuserN` in MH4U's extdata) move into this edition's own
    # save (core/save/bring.py migrate_legacy): the main edition's only
    legacy_hunters: bool = False
    # an update from an earlier version, which played on MH4U's own save, brings every hunter of MH4U's save into
    # this edition's own save and leaves MH4U's save as their clean export (core/save/move_in.py); no edition sets it
    # (Heavenfall Beta plays on MH4U's own save)
    moves_hunters: bool = False
    mod_credits: bool = False   # Mod Settings > Other has the mod's Credits (mod_settings/credits.py)
    ultimate_moves: bool = False    # the Ultimate Move: its Mod Settings row, L + R, its ring (gameplay/ultimate/)
    console_title: ConsoleTitle | None = None       # required with the "console" platform
    # the application id whose unique id (bits 8-27) names the edition's own extdata on MH4G (core/save/files.py
    # own_titles; emulator only, no title is installed with it)
    mh4g_own_title: str | None = None
    console_release: ConsoleRelease | None = None   # the release files the 3DS app downloads (launcher)
    android_release: AndroidRelease | None = None   # the ones Heavenfall for Android downloads (with console_release)

    @property
    def xx_offered(self) -> bool:
        """The edition's run uses MH XX's file whenever one is given, whatever the player's options."""
        return self.xx_optional or self.new_maps

    @property
    def home(self) -> Path:
        return Path.home() / self.user_folder

    @property
    def marker_names(self) -> tuple[str, ...]:
        """The marker, then the old ones: the first that exists in a mod folder describes it."""
        return (self.marker, *self.legacy_markers)


def load_edition(path: Path = EDITION_FILE) -> Edition:
    values = json.loads(Path(path).read_text(encoding="utf-8"))
    values.pop("description", None)
    lists = {key: tuple(values[key]) for key in ("pages", "platforms", "legacy_user_folders", "legacy_markers",
                                                  "legacy_build_markers") if key in values}
    console = _console_title(values.pop("console_title", None), path)
    release = _console_release(values.pop("console_release", None), path)
    android = _android_release(values.pop("android_release", None), path)
    mh4g = _mh4g_own_title(values.pop("mh4g_own_title", None), console, path)
    edition = Edition(**{**values, **lists}, console_title=console, console_release=release, android_release=android,
                      mh4g_own_title=mh4g)
    unknown = [key for key in edition.pages if key not in PAGES] + \
        [key for key in edition.platforms if key not in PLATFORMS]
    if unknown or not edition.pages or not edition.platforms or edition.tools_language not in TOOLS_LANGUAGES:
        raise ValueError(f"{path}: bad pages, platforms or tools_language ({', '.join(unknown) or 'empty'})")
    if "console" in edition.platforms and console is None:
        raise ValueError(f"{path}: the console platform needs console_title")
    if release is not None and console is None:
        raise ValueError(f"{path}: console_release needs console_title (the titles the launcher installs)")
    if android is not None:
        if release is None:
            raise ValueError(f"{path}: android_release needs console_release (its shared file is the release's)")
        taken = {*release.patches(), release.release_file, release.shared_file, release.app_cia, release.app_3dsx}
        if taken & {*android.patches(), android.release_file}:
            raise ValueError(f"{path}: android_release names a file console_release names (one release holds both)")
    return edition


@cache
def edition() -> Edition:
    """This checkout's edition (game/data/curated/edition.json)."""
    return load_edition()


def migrate_legacy_user_folder(home: Path | None = None, current: Edition | None = None) -> Path | None:
    """Copy the first old preferences folder (`legacy_user_folders`) that exists into the edition's own
    `user_folder`, once: only while the new folder does not exist, and the old one stays. Returns the folder copied,
    None when nothing was done. The copy is made beside the new folder and renamed into place, so a copy that stops
    (a full disk) leaves no new folder to hide the next try; it never raises."""
    current = current or edition()
    home = Path.home() if home is None else Path(home)
    new = home / current.user_folder
    if new.exists():
        return None
    for name in current.legacy_user_folders:
        old = home / name
        if not old.is_dir():
            continue
        partial = home / (current.user_folder + ".copying")
        try:
            shutil.rmtree(partial, ignore_errors=True)
            shutil.copytree(old, partial)
            os.replace(partial, new)
        except OSError:
            shutil.rmtree(partial, ignore_errors=True)
            return None
        return old
    return None
