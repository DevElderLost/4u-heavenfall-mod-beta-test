"""Remove Heavenfall for now (Heavenfall Beta's program).

Heavenfall Beta's game plays on MH4U's own save and keeps what only it has in the sidecar files beside it, in MH4U's
extdata (core/save/beta_sidecar.py), and its Layered Sets in their files there too (files.set_names). Before the mod is
taken away, `keep` copies those files of the mod's emulator and region into a kept set (a backup set of its own folder,
`default_root`). At the next install, `put_back` writes back the files the extdata has lost meanwhile (plain MH4U never
writes them; its "delete all" deletes the whole extdata), a slot as a whole and never over a file on disk: a file there
is at least as new as the copy (B47, B73). The set then becomes a pinned set of the program's backups."""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path

from core.save import files
from core.save.backup import BackupSet, BackupStore

REASON_KEEP = "Remove Heavenfall for now: Heavenfall's data kept"
REASON_PUT_BACK = "Remove Heavenfall for now: Heavenfall's data put back"


def default_root() -> Path:
    """The kept sets' folder (`~/.heavenfall_beta/kept` in Heavenfall Beta)."""
    from core.app.edition import edition
    return edition().home / "kept"


def slot_of(name: str) -> int:
    """The slot (1-3) of a sidecar's (or a Layered Sets file's) name."""
    return int(name[-2]) if name[-1] in "ab" else int(name[-1])


def images(slot: int) -> tuple[str, ...]:
    """A slot's user and card images: the files the game joins a hunter from."""
    return tuple(name(slot, generation) for name in (files.user_extras, files.card_extras) for generation in (0, 1))


def _same_save(found: BackupSet, store) -> bool:
    return found.source == str(store.console) and found.region == store.region


def kept_set(store, root: Path | None = None) -> BackupSet | None:
    """The newest kept set of `store`'s console folder and region, None when there is none."""
    return next((s for s in BackupStore(root or default_root()).sets() if _same_save(s, store)), None)


def keep(store, root: Path | None = None) -> BackupSet | None:
    """Copy the sidecars and the Layered Sets files of `store` (MH4U's extdata of its region) into a new kept set; the
    earlier kept sets of the same console folder and region are removed once it is whole. None, and nothing changed,
    when the extdata holds none (no hunter was ever saved by Heavenfall Beta there). Raises NoSaveFolder without a
    console folder."""
    store.require()
    present = [(files.MH4U_EXTDATA, name, store.path(files.MH4U_EXTDATA, name))
               for name in files.sidecar_names() + files.set_names() if store.exists(files.MH4U_EXTDATA, name)]
    if not present:
        return None
    kept = BackupStore(root or default_root())
    made = kept.snapshot(present, REASON_KEEP, source=str(store.console), region=store.region)
    for earlier in kept.sets():
        if earlier.path != made.path and _same_save(earlier, store):
            shutil.rmtree(earlier.path)
    return made


@dataclass
class PutBack:
    """What `put_back` did: the files written back and the slots left as they were (a hunter's images on disk)."""
    written: list[str] = field(default_factory=list)
    skipped_slots: list[int] = field(default_factory=list)


def _missing(store, found: BackupSet) -> tuple[list[str], list[int]]:
    """The kept files to write back (slots none of whose images is on disk; there, only the files not on disk) and
    the slots left alone."""
    on_disk = set(store.list(files.MH4U_EXTDATA))
    slots = sorted({slot_of(e.name) for e in found.files})
    skipped = [slot for slot in slots if on_disk & set(images(slot))]
    names = [e.name for e in found.files if slot_of(e.name) not in skipped and e.name not in on_disk]
    return names, skipped


def put_back(store, backups: BackupStore, root: Path | None = None) -> PutBack | None:
    """Write back the kept set of `store` where the extdata lost it (`_missing`), through `store.write_all` (its
    snapshot and journal in `backups`), then make the kept set a pinned set of `backups` and remove it. None when
    there is no kept set. Raises ContainerMissing (MH4U's extdata is gone: the game was never started since) with the
    set left waiting."""
    found = kept_set(store, root)
    if found is None:
        return None
    names, skipped = _missing(store, found)
    if names:
        store.write_all({(files.MH4U_EXTDATA, name): found.read(files.MH4U_EXTDATA, name) for name in names},
                        REASON_PUT_BACK, backups)
    copies = [(e.container, e.name, found.file_path(e.container, e.name)) for e in found.files]
    backups.pin(backups.snapshot(copies, found.reason, source=found.source, region=found.region))
    shutil.rmtree(found.path)
    return PutBack(names, skipped)
