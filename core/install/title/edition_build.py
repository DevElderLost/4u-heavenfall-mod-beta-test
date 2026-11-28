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


def android_settings() -> dict:
    """The installer options' values the edition's mod for Heavenfall for Android has instead of the edition's own
    defaults (`curated/android_settings.json`, `settings`)."""
    values = json.loads((ROOT / CURATED / "android_settings.json").read_text(encoding="utf-8"))["settings"]
    if not isinstance(values, dict):
        raise ValueError("android_settings.json: `settings` is not an object")
    return values


def android_fields() -> dict:
    """The Settings fields the edition's mod for Heavenfall for Android sets beyond the installer options, which no
    installer option writes (`curated/android_settings.json`, `fields`)."""
    values = json.loads((ROOT / CURATED / "android_settings.json").read_text(encoding="utf-8"))["fields"]
    if not isinstance(values, dict):
        raise ValueError("android_settings.json: `fields` is not an object")
    return values


def _run_for(name: str, overrides: dict | None = None):
    """(run, install_settings, undo): the edition's run and the settings its presets give, with `overrides` (installer
    options' values) over the defaults. For an overlay, its presets are read while the settings are made and put back
    after."""
    from core.app import presets
    overlay = overlay_folder(name)
    if overlay is None:
        from core.app.pipeline import run
        return run, presets.install_settings({**presets.personal_defaults(), **(overrides or {})}), lambda: None
    saved = presets.PRESETS_PATH, presets.DEFAULTS_PATH
    curated = overlay / CURATED
    presets.PRESETS_PATH, presets.DEFAULTS_PATH = curated / "gui_presets.json", curated / "gui_defaults.json"
    presets.load_presets.cache_clear()
    try:
        settings = presets.install_settings({**presets.personal_defaults(), **(overrides or {})})
    finally:
        presets.PRESETS_PATH, presets.DEFAULTS_PATH = saved
        presets.load_presets.cache_clear()
    module_name = f"core._edition_run_{name}"
    spec = importlib.util.spec_from_file_location(module_name, overlay / "core" / "app" / "pipeline.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module.run, settings, lambda: sys.modules.pop(module_name, None)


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


def make_android_mod(rom: Path, mod: Path, name: str, update: Path, xx_rom: Path | None = None) -> Edition:
    """Run edition `name`'s own run for the recompiled game over the decrypted American base game `rom` into the folder
    `mod`: the edition's emulator form (single screen as its defaults have it), built from the update's executable
    `update` (a decrypted .cia or its NCCH, USA v1.3.0) with `recomp.json` and `mod.json` for the recompiler, the
    installer options of `android_settings()` over the edition's defaults.
    Not a title build: no sidecars, no gate, the settings are the emulator's own. `xx_rom`: MH XX's decrypted .3ds, for
    the mod with its Layered Gear (the run then writes the provenance file, `mhxx_sources.txt`). Returns the edition."""
    current = edition_for(name)
    run, settings, undo = _run_for(name, android_settings())
    settings = replace(settings, **android_fields())
    try:
        run(Path(rom), Path(mod), settings, code_path=Path(update), xx_rom=xx_rom, port=True)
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
