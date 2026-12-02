"""Single-screen mode on the game versions whose code differs from the update's.

Every patcher of the mode works on the canonical executable (the EUR update's). What
the MH4G 1.2 (Rev 1) map cannot carry by itself is handled here, once for the whole mode:

* **Words in a hole of the version's map** (`hole_edit`, `edit_fits`, `apply_edit`). The twelve `ldrb r?, [r?, #0x246]`
  words of `SCREEN_PATCHES` and the title list's byte of ui415 sit in functions or tables MH4G changed (its GUI object's
  fields are four bytes later: `ldrb ..., #0x24A`), so the canonical image holds the trap word there. A patcher leaves
  the trap and notes, for each version that has the word elsewhere or otherwise, that version's address, its original
  word and the word to write (`session.note_version_word`); the rebase checks the original and writes the word.
  `supports_*` accept the trap only with the player's version and executable at hand, and only when that executable
  holds the original word at the version's address.
* **Offsets in our own blocks** are `core/game/executable/gui_fields.py`'s (the GUI object's fields, shared with every
  feature whose block reads them).
"""

import struct

from core.game.executable import session
from core.game.executable.canonical import TRAP
from core.game.executable.code_space import BASE_ADDRESS, CodeSpaceError

JPN = "jpn_base"                       # Monster Hunter 4G 1.2 (Rev 1)

# ----- words in a hole ------------------------------------------------------------------------------------------

# The `ldrb rX, [rY, #0x246]` words of the update that SCREEN_PATCHES turns into `#0x245`: canonical address -> {version
# key: the version's address of the same instruction}. The version has the same instruction with its GUI object's
# fields `FIELD_SHIFT` bytes later (`#0x24A`, written `#0x249`), registers alike (checked side by side).
LOAD_SITES: dict[int, dict[str, int]] = {
    0x36C320: {JPN: 0x35B488}, 0x36D29C: {JPN: 0x35C1B4}, 0x36D4DC: {JPN: 0x35C354},      # ui700 (Meownster Hunters)
    0x59BD2C: {JPN: 0x57BAE4}, 0x61E3A4: {JPN: 0x5FAD94},                                 # ui417
    0x616704: {JPN: 0x5F2DB8}, 0x6226FC: {JPN: 0x5FF394}, 0x622774: {JPN: 0x5FF40C},      # ui471
    0x9E3408: {JPN: 0x9BFAE0}, 0x9EE878: {JPN: 0x9CAF48}, 0x9FCFD0: {JPN: 0x9D9554},      # ui419, ui405, ui474
    0xA1E8F0: {JPN: 0x9FADBC},                                                            # ui481
}
FIELD_SHIFT = {JPN: 4}

# The title list's screen bytes (0xEFE150 in the update, one byte per layout): MH4G's list is at 0xECF4F4 with the same
# first ten bytes, so ui415's byte (the tenth) is the same byte of the word at 0xECF4FC. canonical word -> {version key:
# (the version's address of that word, its original word)}; the byte keeps its place in the word.
BYTE_WORDS: dict[int, dict[str, tuple[int, int]]] = {
    0xEFE158: {JPN: (0xECF4FC, 0x00000101)},
}

# The touch-panel owner's cursor word (the layout choice's A / B) is at +0xC8 of the owner's block in the update and
# at +0x204 in MH4G, whose owner's fields from there on moved (checked against its loads of the block's +0x58 / +0x5C,
# which are at +0x194 / +0x198).
CURSOR_OFFSETS = {JPN: 0x204}


def _word(code: bytes | bytearray, address: int) -> int | None:
    at = address - BASE_ADDRESS
    return struct.unpack_from("<I", code, at)[0] if 0 <= at <= len(code) - 4 else None


def hole_edit(address: int, old: bytes, new: bytes | None = None) -> dict[str, tuple[int, int, int]] | None:
    """For the edit of `old` (-> `new`) at canonical `address`: {version key: (the version's address of the word, its
    original word, the word to write)} for the versions that have it outside their map; None when no version does.
    `new` None gives the written words 0 (a check needs the originals only)."""
    aligned = address & ~3
    if aligned in BYTE_WORDS and len(old) == 1:
        shift = 8 * (address & 3)
        return {key: (at, word, word & ~(0xFF << shift) | (new[0] << shift if new is not None else 0))
                for key, (at, word) in BYTE_WORDS[aligned].items()}
    if aligned == address and aligned in LOAD_SITES and len(old) == 4:
        before = struct.unpack("<I", old)[0]
        after = struct.unpack("<I", new)[0] if new is not None else 0
        return {key: (at, before + FIELD_SHIFT[key], after + FIELD_SHIFT[key] if new is not None else 0)
                for key, at in LOAD_SITES[address].items()}
    return None


def in_hole(code: bytes | bytearray, address: int) -> bool:
    """True if the word holding `address` is the trap word, the canonical image's mark of a hole of the version."""
    return _word(code, address & ~3) == TRAP


def hole_fits(sites: dict[str, tuple[int, int, int]] | None, version: str | None, original: bytes | None) -> bool:
    """Whether a trap word with `sites` is one the player's version can take: `version` and `original` (its key and
    executable) are given, the sites name that version, and its executable holds the original word at the version's
    address. Without them (a check on the canonical image alone) never."""
    if not sites or version is None or original is None or version not in sites:
        return False
    at, before, _after = sites[version]
    return _word(original, at) == before


def edit_fits(code: bytes | bytearray, address: int, old: bytes, version: str | None = None,
              original: bytes | None = None) -> bool:
    """True if `code` holds `old` at `address`, or the word is the trap and the player's version has it elsewhere
    (`hole_fits`)."""
    at = address - BASE_ADDRESS
    if bytes(code[at:at + len(old)]) == old:
        return True
    return in_hole(code, address) and hole_fits(hole_edit(address, old), version, original)


def apply_edit(out: bytearray, address: int, old: bytes, new: bytes, what: str) -> None:
    """Write `new` over `old` at `address` of `out`; when the word is the trap, note the versions' own words instead
    (the trap stays in the image). CodeSpaceError when neither holds."""
    at = address - BASE_ADDRESS
    if bytes(out[at:at + len(old)]) == old:
        out[at:at + len(new)] = new
        return
    sites = hole_edit(address, old, new) if in_hole(out, address) else None
    if not sites:
        raise CodeSpaceError(f"{what} at {address:#x}: {bytes(out[at:at + len(old)]).hex()} is not the update's "
                             f"{old.hex()} (another executable, or already patched)")
    session.note_version_word(address & ~3, sites)
