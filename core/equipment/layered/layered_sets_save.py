"""Layered Sets and Combined Sets' save (the C layered_sets_save.c, the stubs layered_sets_save.s, the format
core/save/c/layered_sets_file.h).

Two sites of the card's save and load, each one instruction replaced by `bl` to a stub of `layered_sets_stubs`:

* STORE_AT, FUN_002ae94c (the card's save step, state 0xC): its `bl FUN_002adedc` (the card's builder). The stub
  calls the builder, then layered_sets_store(task), which writes the loaded hunter's image into the file of his pair
  (hfsetNa / hfsetNb, core/save/files.py) it did not come from, before the step posts the card's write;
* LOAD_AT, FUN_002ae018 (the card's read step): its `cmp r0, #0` on the reader's answer (FUN_002adc98). When the
  reader took the card, layered_sets_load(task) reads the pair into the image.

Applied with Layered Gear (patch_layered_equipment), in both editions. The code and the variables are placed in every
such build (the town's screens call layered_sets_now); the hooks only where both sites hold the update's
instructions (every version's map pairs them; MH4G's by hand).
Elsewhere the data word stays 0, and layered_sets_now answers 0: no set is made that no file would keep.
"""

import struct
from collections.abc import Callable
from dataclasses import dataclass

from core.game.executable import save_base
from core.game.executable.blocks import GAME_SYMBOLS, LAYERED_SETS_STATE_SIZE
from core.game.executable.code_space import BASE_ADDRESS, Layout, bl_target, load_layout

STUBS = "layered_sets_stubs"
CODE = "layered_sets_code"
DATA = "layered_sets_data"
IMAGE = "layered_sets_image"
STATE = "layered_sets_state"

STORE_AT = 0x2AE9FC             # FUN_002ae94c, state 0xC: bl FUN_002adedc (the card's builder)
LOAD_AT = 0x2AE060              # FUN_002ae018: cmp r0, #0 (the reader FUN_002adc98's answer)
CMP_R0_0 = 0xE3500000
CARD_BUILD = GAME_SYMBOLS["card_build"]

# The state (layered_sets_save.c struct state)
STATE_SIZE = LAYERED_SETS_STATE_SIZE
STATE_MAGIC = 0x53534C48        # "HLSS"
STATUSES = {0: "none", 1: "ready", 2: "unread"}
KEPT = {0: "a", 1: "b", 2: "none"}
LOADS = {0: "", 1: "read", 2: "empty", 3: "unread", 4: "skipped"}
STORES = {0: "", 1: "written", 2: "retried", 3: "failed", 4: "unread", 5: "skipped"}


@dataclass(frozen=True)
class State:
    status: str                 # STATUSES
    slot: int                   # the owner's, 0-2
    kept: str                   # the file the image came from or was last written into (KEPT)
    known: bool                 # the files' generations are known
    owner: bytes                # the owner's identity (8 bytes)
    newest: int                 # the newest generation among the owner's files, 0 none
    loads: int                  # loads that read
    stores: int                 # stores asked
    writes: int                 # files written
    io: int                     # the last request's error, 0 none
    load: str                   # what the last load did (LOADS)
    store: str                  # what the last store did (STORES)


def read_state(u32: Callable[[int], int], base: int) -> State | None:
    """The state at `base` (the variable STATE), read through `u32` (address -> word); None before the first call."""
    if u32(base) != STATE_MAGIC:
        return None
    words = [u32(base + 4 * k) for k in range(STATE_SIZE // 4)]
    raw = b"".join(struct.pack("<I", word) for word in words)
    status, slot, kept, known = raw[4:8]
    newest, loads, stores, writes, io = struct.unpack_from("<IIIIi", raw, 0x10)
    return State(STATUSES.get(status, str(status)), slot, KEPT.get(kept, str(kept)), bool(known), raw[8:16], newest,
                 loads, stores, writes, io, LOADS.get(raw[0x24], str(raw[0x24])), STORES.get(raw[0x25], str(raw[0x25])))


def supports_layered_sets_save(code: bytes) -> bool:
    """True if both sites hold the update's instructions (none patched yet): False on a version whose map has one in
    a hole (MH4G's are paired by hand)."""
    try:
        return (bl_target(code, STORE_AT) == CARD_BUILD
                and struct.unpack_from("<I", code, LOAD_AT - BASE_ADDRESS)[0] == CMP_R0_0)
    except (IndexError, struct.error):
        return False


def place_layered_sets_save(code: bytearray, layout: Layout) -> bool:
    """Into `code` (in place): the code, its data word and the variables, and the two hooks where the sites hold the
    update's instructions. True when the hooks are placed (the data word 1)."""
    hooked = supports_layered_sets_save(code)
    layout.reserve(code, IMAGE, STATE)                 # in the extension's variables
    save_base.place(code, layout)
    layout.place(code, CODE)
    layout.place(code, STUBS)
    layout.place(code, DATA, struct.pack("<I", 1 if hooked else 0))
    if hooked:
        layout.hook(code, STORE_AT, layout.symbol(STUBS, "layered_sets_store_stub"), calls=CARD_BUILD)
        layout.hook(code, LOAD_AT, layout.symbol(STUBS, "layered_sets_load_stub"),
                    original=struct.pack("<I", CMP_R0_0))
    return hooked


def patch_layered_sets_save(code: bytes, layout: Layout | None = None) -> bytes:
    """`code` (the update's executable) with the Layered Sets' save placed (place_layered_sets_save)."""
    out = bytearray(code)
    place_layered_sets_save(out, layout or load_layout())
    return bytes(out)
