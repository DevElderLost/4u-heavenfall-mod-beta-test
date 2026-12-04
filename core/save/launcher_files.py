"""The launcher's files read by the game: the 3DS app's cheats flag (`hfcheat`) and Heavenfall for Android's options
(`hfoption`), in the extdata the game mounts for the session (core/save/files.py CHEATS_FLAG, LAUNCHER_OPTIONS).

The block `launcher_files_code` (save/launcher_files.c) answers mod_options.c's two questions (the Cheats group's gate
on a 3DS title, an Android build's launcher options) with one read made at once through the game's file manager, only
while its file thread is idle; its state (the request and the last reads' results) is the variable
`launcher_files_state`. Either edition: a build with the cheats' gate or the launcher's options places it
(`patch_launcher_files`); nothing else calls it.
"""

from collections.abc import Callable
from dataclasses import dataclass

from core.game.executable.blocks import LAUNCHER_FILES_STATE_SIZE
from core.game.executable.code_space import Layout, load_layout

CODE = "launcher_files_code"
STATE = "launcher_files_state"
STATE_SIZE = 0x11C              # launcher_files.c struct launcher_files_state
assert STATE_SIZE == LAUNCHER_FILES_STATE_SIZE
RESULTS_AT = 0x10C              # cheats_io, options_io, cheats_reads, options_reads


@dataclass(frozen=True)
class State:
    cheats_io: int              # the last read's result of the cheats flag (0 read; else the request's error)
    options_io: int
    cheats_reads: int
    options_reads: int


def read_state(u32: Callable[[int], int], base: int) -> State:
    """The state at `base` (the variable STATE), read through `u32` (address -> word)."""
    signed = lambda v: v - (1 << 32) if v & 0x80000000 else v      # noqa: E731
    words = [u32(base + RESULTS_AT + 4 * k) for k in range(4)]
    return State(signed(words[0]), signed(words[1]), words[2], words[3])


def patch_launcher_files(code: bytes, layout: Layout | None = None) -> bytes:
    """`code` with the launcher's files' reader placed and its state reserved (in the extension's variables)."""
    layout = layout or load_layout()
    out = bytearray(code)
    layout.reserve(out, STATE)
    layout.place(out, CODE)
    return bytes(out)
