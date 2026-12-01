"""Hooks in a hole of a version's map (docs/plans/
mh4g_support.md, "The executable").

A function that the version has, changed, is a hole of its map: the canonical image holds the trap word there, no byte
match pairs it, and a patcher's `Layout.hook` refuses the site. Where a feature can do its work from the version's own
instruction (MH4G's quest loader asks the resource manager for a layout by its path, where the update's goes through a
file loader), the version has its own blocks and its own site: `curated/version_hooks.json` gives, for each canonical
site, the version's address and original word there. `hook` leaves the trap word in the image and notes the branch to
the block for the rebase (`session.note_version_word`), which checks the original word and writes the branch at the
version's address. A site whose word is the game's own is the update's (and the base games'): the patcher hooks it as
always, with the update's blocks.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache

from core.game.data.paths import CURATED_DIR
from core.game.executable import session
from core.game.executable.canonical import TRAP
from core.game.executable.code_space import (
    BASE_ADDRESS, REGIONS, VERSION_PLACES, CodeSpaceError, branch_word, version_delta,
)

DATA = CURATED_DIR / "version_hooks.json"


@dataclass(frozen=True)
class VersionHook:
    """The canonical `site`, what it is, the coverage names of its constants and, per version key, its address there
    and its original word."""
    site: int
    what: str
    names: tuple[str, ...]
    versions: dict[str, tuple[int, int]]


@cache
def _load() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


@cache
def hooks() -> dict[int, VersionHook]:
    """Every site of curated/version_hooks.json, by canonical address."""
    found = {}
    for entry in _load()["sites"]:
        versions = {key: (int(address, 16), int(word, 16)) for key, (address, word) in entry["versions"].items()}
        found[int(entry["site"], 16)] = VersionHook(int(entry["site"], 16), entry["what"], tuple(entry["names"]),
                                                    versions)
    return found


def variant_names(version: str) -> tuple[str, ...]:
    """The coverage names (module constants and GAME_SYMBOLS) that version `version` replaces with its own hooks and
    blocks: its map says "variant" for them, not "hole"."""
    names = [f"GAME_SYMBOLS.{symbol}" for symbol in _load()["symbols"].get(version, [])]
    names += [name for hook in hooks().values() if version in hook.versions for name in hook.names]
    return tuple(names)


def _word(code: bytes | bytearray, at: int) -> int | None:
    offset = at - BASE_ADDRESS
    return int.from_bytes(code[offset:offset + 4], "little") if 0 <= offset <= len(code) - 4 else None


def in_hole(code: bytes | bytearray, site: int) -> bool:
    """`site` is one this module hooks and `code` (the canonical image) holds the trap word there: a version that has
    it elsewhere (curated/version_hooks.json) can take the hook."""
    return site in hooks() and _word(code, site) == TRAP


def hook(code: bytes | bytearray, site: int, target: int, *, link: bool = True) -> None:
    """Notes, for each version that has `site` elsewhere, a branch (`bl` unless `link` is False) from its own address
    to `target`, an address of a block in a free region (moved there with the region where a version has it elsewhere).
    `code` keeps the trap word. CodeSpaceError where the site is not in a hole of the image."""
    if not in_hole(code, site):
        raise CodeSpaceError(f"{site:#x} is no site of a version's own hook, or its word is the game's own")
    region = next((name for name, r in REGIONS.items() if r.start <= target < r.end), None)
    words = {}
    for key, (at, original) in hooks()[site].versions.items():
        moved = target + (version_delta(key, region) if region in VERSION_PLACES.get(key, {}) else 0)
        words[key] = (at, original, int.from_bytes(branch_word(at, moved, link), "little"))
    session.note_version_word(site, words)
