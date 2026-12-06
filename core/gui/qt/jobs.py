"""The work behind the Install and Randomizer buttons, shared by every page: build the mod with the pipeline, then
put it where the player plays (the emulator's mods folder or the 3DS SD card), or remove it.

A page reads the AppState on the main thread into a plain `InstallRequest` (`request_from_state`), asks the player
before replacing content that is not ours (`target_state`), and runs `run_install(request, report)` in a worker
(gui/qt/worker.py). Nothing here touches Qt widgets; heavy imports are inside the functions.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

KINDS = ("install", "randomizer")


class NoTarget(Exception):
    """No emulator was found and no folder chosen (or no SD card chosen on the 3DS platform)."""


@dataclass(frozen=True)
class InstallRequest:
    rom: Path
    settings: object          # randomizer.Settings, complete (presets.install_settings / randomizer_settings)
    kind: str                 # "install" | "randomizer"
    console: bool             # the 3DS form (Luma3DS) on the SD card at `target`
    target: Path              # emulator: the mods folder .../load/mods/<title>; 3DS: the SD card's root
    title: str                # the folder's name: the title of the player's game (European, American or MH4G)
    replace_unknown: bool = False
    xx_rom: Path | None = None   # MH XX's ROM, when the settings need it (Settings.needs_xx)


@dataclass(frozen=True)
class InstallOutcome:
    target: Path              # the folder the mod went into
    seed: str
    code: str                 # the checksum code "XXXX-XXXX" ("" when nothing was randomized)
    result: object            # pipeline.RunResult (notices, settings_path...)
    notices: tuple = ()       # what the install itself has to tell (the saves' backup failed...): a str, or a
    #                           T (core/app/i18n.py) said in the page's language


def mods_dir(target: str, title: str, emulators: Callable[[], list] | None = None) -> Path | None:
    """The emulator's mods folder of `title`: the chosen `target` (an emulator's folder, its load/mods or a mod
    folder, of either region), or for "auto" the most recently used emulator's (None: none)."""
    from core.install.targets import emulator_targets, mods_folder_for
    if target and target != "auto":
        return mods_folder_for(target, title)
    found = (emulators or emulator_targets)()
    return found[0].mods_dir(title) if found else None


def mod_title_for(rom: str | Path, installed: Callable[[str], bool]) -> str:
    """The title the mod folder is named after: the region of the player's MH4U file. When it cannot be read (moved,
    not chosen yet) the region whose folder holds our mod (`installed(title)`), else the European one: an install
    can still be looked at and removed."""
    from core.game.executable import titles
    from core.install.luma import mod_titles
    found = titles.mod_title_of_file(rom) if str(rom) else None
    return found or next((title for title in mod_titles() if installed(title)), mod_titles()[0])


def request_from_state(state, settings, kind: str, replace_unknown: bool = False,
                       emulators: Callable[[], list] | None = None) -> InstallRequest:
    """Snapshot what the run needs from the AppState (main thread). Raises NoTarget. `emulators`: where the
    emulators are found (default `install.targets.emulator_targets`)."""
    from core.install.deploy import read_marker
    from core.install.luma import luma_dir, mod_titles
    assert kind in KINDS
    if state.console:
        if not state.sd_root:
            raise NoTarget("no SD card chosen")
        root = Path(state.sd_root)

        def target_of(title: str) -> Path:
            return root

        def folder_of(title: str) -> Path:
            return root / luma_dir(title)
    else:
        if mods_dir(state.target, mod_titles()[0], emulators) is None:
            raise NoTarget("no emulator found")

        def target_of(title: str) -> Path:
            return mods_dir(state.target, title, emulators)

        folder_of = target_of
    title = mod_title_for(state.rom_path, lambda candidate: read_marker(folder_of(candidate)) is not None)
    xx_rom = Path(state.xx_rom_for(settings)) if state.xx_rom_for(settings) else None
    return InstallRequest(Path(state.rom_path), settings, kind, state.console, target_of(title), title,
                          replace_unknown, xx_rom)


def install_folder(request: InstallRequest) -> Path:
    """Where the files go: the mods folder, or the SD card's luma/titles/<title>."""
    if not request.console:
        return request.target
    from core.install.luma import luma_dir
    return request.target / luma_dir(request.title)


def target_state(request: InstallRequest):
    """install.deploy.State of the install folder: EMPTY, OURS or UNKNOWN (ask before replace_unknown=True)."""
    from core.install.deploy import inspect_target
    return inspect_target(install_folder(request))


def installed_marker(request: InstallRequest) -> dict | None:
    """The marker of the mod installed there (kind, seed, code, settings...), None when it is not ours."""
    from core.install.deploy import read_marker
    return read_marker(install_folder(request))


def copy_mod(request: InstallRequest, build_dir: Path, seed: str, checksum: str, settings: dict, progress=None,
             title: str | None = None) -> None:
    """Copy a build into the request's destination (the emulator's mods folder or the SD card). `title` is the
    build's own (RunResult.mod_title; None: unknown, as when a saved build comes back): it must be the destination's,
    so a USA build never lands in the European folder or the other way round (raises UnsafeTarget)."""
    from core.game.executable.romfs import RomFS
    from core.install.console import build_title, install_sd
    from core.install.deploy import UnsafeTarget, install
    from core.install.hd_textures import adapt_pack, clear_generated
    if request.console:
        built = build_title(build_dir)
        if built != request.title.upper():
            raise UnsafeTarget(f"the mod in {build_dir} is for {built}, the install is for {request.title}")
        install_sd(build_dir, request.target, request.kind, seed=seed, checksum=checksum, settings=settings,
                   replace_unknown=request.replace_unknown, progress=progress)
    else:
        install(build_dir, request.target, request.kind, seed=seed, checksum=checksum, settings=settings,
                replace_unknown=request.replace_unknown, progress=progress, title=title or request.title)
        if request.settings.hd_pack:
            adapt_pack(request.target, Path(build_dir) / "romfs", lambda: RomFS(request.rom), progress)
        else:
            clear_generated(request.target)


def discard_build(request: InstallRequest, build_dir: Path) -> None:
    """After a successful install or export: free the disk of an "install" build, whose mod files are copied and never
    read again (a "randomizer" build stays whole: the fix mode reads it and backs it up)."""
    if request.kind == "install":
        from core.install.build import discard_mod_files
        discard_mod_files(build_dir)


def save_snapshot(request: InstallRequest, snapshot: Callable[..., object] | None = None) -> tuple[str, ...]:
    """Before anything is built or copied: a backup of the saves of the emulator the mod goes into (not the 3DS: its
    saves are encrypted and the launcher's); an install over an older version of the mod is an update and takes the
    update backup (core/save/backup.py, `update_backup`). A failure never stops the install; it comes back as a
    notice."""
    if request.console:
        return ()
    try:
        if snapshot is None:
            from core.save.backup import snapshot_before_install as snapshot
        snapshot(request.target)
    except Exception as error:      # noqa: BLE001 - a backup of the saves never stops an install
        return (f"Your saves could not be backed up first ({error}); the install went on.",)
    return ()


def migrate_saves(request: InstallRequest, migrate: Callable[..., object] | None = None) -> tuple[str, ...]:
    """The main edition's install, after the saves' backup: hunters the earlier system kept in MH4U's extdata
    (`hfuserN`) move into Heavenfall's own extdata (core/save/bring.py, `migrate_legacy`). Not on the 3DS, not in an
    edition that never had them (`legacy_hunters`: the main edition's only). Not while an emulator runs (the
    running game keeps saving into the old files): a notice says it happens at the next install, update or visit of
    the Saves page. A failure never stops the install; it comes back as a notice."""
    from core.app.edition import edition
    if request.console or not edition().legacy_hunters:
        return ()
    try:
        from core.save.backup import BackupStore, default_root
        from core.save.store import installed_store, running_emulators
        found = installed_store(request.target)
        if found is not None:
            running = running_emulators()
            if running:
                return (f"Your earlier Heavenfall hunters were not moved to the new save because {', '.join(running)} "
                        "is running; they move at the next install, update or visit of the Saves page with it closed.",)
            if migrate is None:
                from core.save.bring import migrate_legacy as migrate
            migrate(found, BackupStore(default_root()))
    except Exception as error:      # noqa: BLE001 - moving the old hunters never stops an install
        return (f"Your earlier Heavenfall hunters could not be moved to the new save ({error}); the install went on.",)
    return ()


class SavesNotMoved(RuntimeError):
    """An update that must move the hunters into the edition's own save first and cannot now (`move_saves`): the
    install stops before anything is built or copied."""


MOVE_WAITING = "this update moves your hunters into the own save first: close {emulators} and install again"
MOVE_FAILED = "your hunters could not be moved into the own save ({reason}); MH4U's save is as it was"


def move_saves(request: InstallRequest, move: Callable[..., object] | None = None) -> tuple:
    """An install over an earlier version (an update, `pending_update`) of an edition whose earlier versions played on
    MH4U's own save (`moves_hunters`), after the saves' backup: every hunter of MH4U's save brought into the own save
    and MH4U's save left as their clean export (core/save/move_in.py), when the own save does not exist yet. Not on the
    3DS (its app makes the move). With an emulator running, or when the move cannot be made, SavesNotMoved stops the
    install: the earlier version stays, with its saves as they were. What to tell after the install comes back."""
    from core.app.edition import edition
    if request.console or not edition().moves_hunters:
        return ()
    from core.save.backup import BackupStore, default_root, pending_update
    from core.save.move_in import MoveError, move_due, move_into_own
    from core.save.store import installed_store, running_emulators
    if pending_update(request.target) is None:
        return ()
    found = installed_store(request.target)
    if found is None or not move_due(found):
        return ()
    running = running_emulators()
    if running:
        raise SavesNotMoved(MOVE_WAITING.format(emulators=", ".join(running)))
    try:
        done = (move or move_into_own)(found, BackupStore(default_root()))
    except (MoveError, OSError) as error:
        raise SavesNotMoved(MOVE_FAILED.format(reason=error)) from error
    return moved_notices(done, found.region, edition().name)


def moved_notices(done, region: str, product: str) -> tuple:
    """What to say after a move (`move_in.Move`): the slots brought (one hunter or several) and each slot kept as it
    was, naming the game whose save it is (MH4G's for its region, B385)."""
    from core.gui.strings import HUNTER_KEPT, HUNTER_MOVED, HUNTERS_MOVED
    from core.save import files
    game = "MH4G" if region == files.JPN else "MH4U"
    notices: tuple = ()
    if done.brought:
        slots = ", ".join(str(slot) for slot in done.brought)
        text = HUNTER_MOVED if len(done.brought) == 1 else HUNTERS_MOVED
        notices += (lambda language: text.format(language, name=product, slots=slots, game=game),)
    for slot, reason in done.kept:
        notices += (lambda language, slot=slot, reason=reason:
                    HUNTER_KEPT.format(language, slot=slot, reason=reason, game=game),)
    return notices


def english_patch(request: InstallRequest) -> tuple:
    """After an emulator's install on Monster Hunter 4G: Klark231's English Patch, installed as its update, moved out
    of the emulator (core/interface/mh4g_english/installed_patch.py), and what to say of it. Not on the 3DS."""
    if request.console:
        return ()
    from core.interface.mh4g_english.installed_patch import install_notices
    return install_notices(Path(request.target))


def run_install(request: InstallRequest, report) -> InstallOutcome:
    """Build the mod and install it (worker thread). `report` is a worker Reporter: the pipeline's stages and
    progress, then the stage "install" with the copy's progress, then "done"."""
    from core.install.build import build
    notices = save_snapshot(request) + migrate_saves(request) + move_saves(request)
    result = build(request.rom, request.settings, console=request.console, kind=request.kind,
                   progress=report.progress, stage=report.stage, xx_rom=request.xx_rom)
    code = result.checksum.code if result.checksum else ""
    settings = request.settings.for_console() if request.console else request.settings
    report.stage("install")
    copy_mod(request, result.output_dir, result.seed, code, settings.to_dict(), report.progress, result.mod_title)
    discard_build(request, result.output_dir)
    notices += put_back_kept(request) + english_patch(request)
    report.stage("done")
    return InstallOutcome(install_folder(request), result.seed, code, result, notices)


class StillRunning(RuntimeError):
    """Remove Heavenfall for now while an emulator runs (its game may be writing the save): nothing is done."""


KEEP_WAITING = "close {emulators} first: Heavenfall's data is copied from your save, which it may be writing"


class SaveNotFound(RuntimeError):
    """Remove Heavenfall for now when MH4U's save of the mod's emulator and region is not found: nothing is done."""


KEEP_NO_SAVE = ("nothing was removed: MH4U's save for {folder} was not found, so Heavenfall's data could not be kept; "
                "Uninstall removes the mod alone")


@dataclass(frozen=True)
class RemovedForNow:
    target: Path              # the folder the mod was removed from
    kept: Path | None         # the kept set's folder (None: the save held no Heavenfall data)


def run_remove_for_now(request: InstallRequest, report,
                       running: Callable[[], list[str]] | None = None) -> RemovedForNow:
    """Remove Heavenfall for now (worker thread; an edition on MH4U's own save, on an emulator: docs/save/
    heavenfall_save.md, "Remove Heavenfall for now"): the sidecars of the mod's emulator and region copied into a kept
    set (core/save/kept.py), then the mod uninstalled as `run_uninstall` does. With an emulator running nothing is done
    (StillRunning), nor without the save (SaveNotFound: its data, unseen, would be left to plain MH4U); a copy that
    fails stops it before the mod is touched. `running`: the tests' process list."""
    from core.install.deploy import uninstall
    from core.save import kept
    from core.save.store import installed_store, running_emulators
    names = (running or running_emulators)()
    if names:
        raise StillRunning(KEEP_WAITING.format(emulators=", ".join(names)))
    folder = install_folder(request)
    store = installed_store(folder)
    if store is None or not store.found:
        raise SaveNotFound(KEEP_NO_SAVE.format(folder=folder))
    made = kept.keep(store)
    report.stage("install")
    uninstall(folder)
    report.stage("done")
    return RemovedForNow(folder, made.path if made is not None else None)


def put_back_kept(request: InstallRequest, running: Callable[[], list[str]] | None = None) -> tuple:
    """An emulator's install of an edition on MH4U's own save (Heavenfall Beta), once the mod is copied: Heavenfall's
    data a Remove Heavenfall for now kept for that emulator and region, put back where the save lost it
    (core/save/kept.py `put_back`). Not with an emulator running, nor while MH4U's extdata is missing: the kept data
    waits for the next install. A failure never stops the install; what to tell comes back."""
    from core.app.edition import edition
    if request.console or edition().own_save:
        return ()
    from core.gui.strings import KEPT_BACK, KEPT_FAILED, KEPT_NO_EXTDATA, KEPT_RUNNING
    from core.save import files
    name = edition().name
    try:
        from core.save import kept
        from core.save.backup import BackupStore, default_root
        from core.save.store import ContainerMissing, installed_store, running_emulators
        store = installed_store(request.target)
        if store is None or not store.found or kept.kept_set(store) is None:
            return ()
        names = ", ".join((running or running_emulators)())
        if names:
            return (lambda language: KEPT_RUNNING.format(language, name=name, emulators=names),)
        try:
            kept.put_back(store, BackupStore(default_root()))
        except ContainerMissing:
            game = "MH4G" if store.region == files.JPN else "MH4U"
            return (lambda language: KEPT_NO_EXTDATA.format(language, name=name, game=game),)
    except Exception as error:      # noqa: BLE001 - putting the kept data back never stops an install
        reason = str(error)
        return (lambda language: KEPT_FAILED.format(language, name=name, reason=reason),)
    return (lambda language: KEPT_BACK.format(language, name=name),)


def run_uninstall(request: InstallRequest, report) -> Path:
    """Remove our mod from the install folder (worker thread); foreign files stay."""
    from core.install.deploy import uninstall
    folder = install_folder(request)
    report.stage("install")
    uninstall(folder)
    report.stage("done")
    return folder
