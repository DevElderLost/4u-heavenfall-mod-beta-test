"""An edition's installed title on a real 3DS, built on the PC:
the edition's own run for a console (`title_build`: the settings a console can use, the START menu's rows a console
allows), then `build_title.build_cia` under the edition's title id and names.

In a checkout that makes editions (`editions/<name>/overlay/`) the edition is the overlay's: its edition file, its
run and its presets, loaded beside this checkout's own, which stay untouched. Anywhere else (an exported edition) the
edition is the code's own.
"""

import importlib.util
import json
import shutil
import sys
import tempfile
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from core.app.edition import Edition, load_edition
from core.install.title.build_title import build_cia

ROOT = Path(__file__).resolve().parents[3]
CURATED = Path("core") / "game" / "data" / "curated"


def overlay_folder(name: str) -> Path | None:
    """`editions/<name>/overlay` of this checkout, None when there is no such edition here."""
    folder = ROOT / "editions" / name / "overlay"
    return folder if folder.is_dir() else None


def edition_for(name: str) -> Edition:
    """The edition `name`'s file: its overlay's, or this code's own edition where there is no overlay (an exported
    edition has only itself)."""
    overlay = overlay_folder(name)
    if overlay is not None:
        return load_edition(overlay / CURATED / "edition.json")
    from core.app.edition import edition
    return edition()


def android_variants() -> dict[str, dict]:
    """The variants of the mod for Heavenfall for Android (`curated/android_settings.json`, `variants`): each one's
    name -> its installer options' values over the default variant's, as {"settings": {...}, "reason": "..."}."""
    values = json.loads((ROOT / CURATED / "android_settings.json").read_text(encoding="utf-8")).get("variants", {})
    if not isinstance(values, dict) or not all(
            isinstance(v, dict) and isinstance(v.get("settings"), dict) and v["settings"]
            and isinstance(v.get("reason"), str) for v in values.values()):
        raise ValueError("android_settings.json: `variants` is not an object of {settings, reason}")
    return values


def android_settings(variant: str | None = None) -> dict:
    """The installer options' values the edition's mod for Heavenfall for Android has instead of the edition's own
    defaults (`curated/android_settings.json`, `settings`); with `variant` (a name of `android_variants`) that
    variant's values over them."""
    values = json.loads((ROOT / CURATED / "android_settings.json").read_text(encoding="utf-8"))["settings"]
    if not isinstance(values, dict):
        raise ValueError("android_settings.json: `settings` is not an object")
    if variant is None:
        return values
    chosen = android_variants().get(variant)
    if chosen is None:
        raise KeyError(f"android_settings.json has no variant {variant!r}")
    return {**values, **chosen["settings"]}


def android_left_out() -> list[str]:
    """The keys of the START menu's page the edition's mod for Heavenfall for Android leaves out whole (no row, no
    hook: the app has its own frame rate, bloom and 3D settings; `curated/android_settings.json`, `left_out`)."""
    from core.interface.mod_settings.mod_options import OPTION_IDS
    keys = json.loads((ROOT / CURATED / "android_settings.json").read_text(encoding="utf-8"))["left_out"]
    if not isinstance(keys, list) or not all(key in OPTION_IDS for key in keys):
        raise ValueError("android_settings.json: `left_out` is not a list of the page's options")
    return keys


def android_fields() -> dict:
    """The Settings fields the edition's mod for Heavenfall for Android sets beyond the installer options, which no
    installer option writes (`curated/android_settings.json`, `fields`)."""
    values = json.loads((ROOT / CURATED / "android_settings.json").read_text(encoding="utf-8"))["fields"]
    if not isinstance(values, dict):
        raise ValueError("android_settings.json: `fields` is not an object")
    return values


def _run_for(name: str, overrides: dict | None = None):
    """(run, install_settings, undo): the edition's run and the settings its presets give, with `overrides` (installer
    options' values) over the defaults. For an overlay, core.app.presets reads the overlay's presets from here until
    `undo()`: the settings are made from them and the run reads them too (its modules, the intro skip's stop, the START
    menu's page), as the exported edition's run reads its own."""
    from core.app import presets
    overlay = overlay_folder(name)
    if overlay is None:
        from core.app.pipeline import run
        return run, presets.install_settings({**presets.personal_defaults(), **(overrides or {})}), lambda: None
    saved = presets.PRESETS_PATH, presets.DEFAULTS_PATH
    module_name = f"core._edition_run_{name}"

    def undo() -> None:
        presets.PRESETS_PATH, presets.DEFAULTS_PATH = saved
        presets.load_presets.cache_clear()
        sys.modules.pop(module_name, None)

    curated = overlay / CURATED
    presets.PRESETS_PATH, presets.DEFAULTS_PATH = curated / "gui_presets.json", curated / "gui_defaults.json"
    presets.load_presets.cache_clear()
    try:
        settings = presets.install_settings({**presets.personal_defaults(), **(overrides or {})})
        spec = importlib.util.spec_from_file_location(module_name, overlay / "core" / "app" / "pipeline.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
    except BaseException:
        undo()
        raise
    return module.run, settings, undo


def make_edition_mod(rom: Path, mod: Path, name: str, xx_rom: Path | None = None) -> Edition:
    """Run edition `name`'s own run for a console over the decrypted base game `rom` into the folder `mod`; return the
    edition (its title's names and ids). `xx_rom`: MH XX's decrypted .3ds, for the mod with its Layered Gear (the run
    then writes the provenance file, `mhxx_sources.txt`). The run's `title_build` gives the title the Cheats group
    behind its gate, whatever the settings' switch: always there, hidden and off until the app's More > Cheats writes
    the `hfcheat` file."""
    current = edition_for(name)
    run, settings, undo = _run_for(name)
    try:
        run(Path(rom), Path(mod), settings, title_build=True, xx_rom=xx_rom)
    finally:
        undo()
    return current


def android_keep() -> list[str]:
    """The names of the edition's modules the mod for Heavenfall for Android keeps although the module's switch is off
    (`curated/android_settings.json`, `keep`: the lock-on, which the two-screen variant has though Beta's installer
    ties it to the single-screen module)."""
    from dataclasses import fields
    from core.app.settings import Settings
    kept = json.loads((ROOT / CURATED / "android_settings.json").read_text(encoding="utf-8"))["keep"]
    if not isinstance(kept, dict) or not all(key in {f.name for f in fields(Settings)} and isinstance(why, str) and why
                                             for key, why in kept.items()):
        raise ValueError("android_settings.json: `keep` is not an object of installer option -> reason")
    return list(kept)


def android_run(name: str, variant: str | None = None):
    """(run, settings, undo) of edition `name`'s mod for Heavenfall for Android, variant `variant` (None: the default):
    the installer options of `android_settings(variant)` over the edition's defaults and `android_fields()` over them,
    in every variant. `undo()` once done, as `_run_for`'s."""
    run, settings, undo = _run_for(name, android_settings(variant))
    return run, replace(settings, **android_fields()), undo


def make_android_mod(rom: Path, mod: Path, name: str, update: Path, xx_rom: Path | None = None,
                     variant: str | None = None) -> Edition:
    """Run edition `name`'s own run for the recompiled game over the decrypted base game `rom` (American or European)
    into the folder `mod`: the edition's emulator form (single screen as its defaults have it), built from the
    update's executable `update` (a decrypted .cia or its NCCH, the game's own: USA v1.3.0 or EUR v1.1.0) with
    `recomp.json` and `mod.json` for the recompiler, the installer options of
    `android_settings()` over the edition's defaults. Not a title build: the settings are the emulator's own,
    but the run has the sidecars and, like a title, the Cheats
    group behind the `hfcheat` flag file (hidden and inert until the app writes it), leaves out the rows of
    `android_left_out()`, keeps `android_keep()` (the lock-on in the two-screen
    mod) and sets `android_fields()` in every variant (none today). `xx_rom`: MH XX's decrypted .3ds, for the
    mod with its Layered Gear (the run then writes the provenance file, `mhxx_sources.txt`). `variant`: one of
    `android_variants` (its options over the default's). Returns the edition. The run's `android`: the game reads the
    app's options file, which turns the Jukebox or Layered Gear off without another build."""
    current = edition_for(name)
    run, settings, undo = android_run(name, variant)
    try:
        run(Path(rom), Path(mod), settings, code_path=Path(update), xx_rom=xx_rom, port=True,
            rows_left_out=android_left_out(), android=True, keep=android_keep())
    finally:
        undo()
    return current


def build_edition_cia(rom: Path, out: Path, name: str, progress: Callable[[int, int], None] | None = None,
                      stage: Callable[[str], None] | None = None, work: Path | None = None) -> str:
    """Write edition `name`'s title for the decrypted base game `rom` to `out`; return the title id. The edition's
    mod is made in a folder beside `out` (`work`) that is removed after; no MH XX, no single-screen mode; its Cheats
    group behind the gate, as make_edition_mod's."""
    current = edition_for(name)
    run, settings, undo = _run_for(name)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    mod = Path(work) if work else Path(tempfile.mkdtemp(prefix=f".{name}_mod_", dir=out.parent))
    try:
        if stage:
            stage("mod")
        run(Path(rom), mod, settings, title_build=True)
        return build_cia(rom, mod, out, progress, stage, current)
    finally:
        undo()
        shutil.rmtree(mod, ignore_errors=True)
