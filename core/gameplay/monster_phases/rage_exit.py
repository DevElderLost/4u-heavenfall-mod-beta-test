"""FUN_00922d1c's exit, shared (gameplay/monster_phases/rage_exit.s).

FUN_00922d1c(monster) rebuilds a large monster's attack, defence and rage speed multipliers from scratch for its four
callers (the damage pass, setAction, the action change, the setup), so a factor applied at its only exit (EXIT,
`pop {r4, r5, r6, pc}`) never compounds. Two features act there: the monster phases' speed (Heavenfall only) and the
Difficulty overhaul's attack (Heavenfall and Heavenfall Beta). The site has one owner, this module: the first feature
patched places the stub (rage_exit.s) and its table of calls (rage_exit_calls) and turns EXIT into a branch to the
stub; every feature writes its function into its own slot. So either feature works alone, both work together, and the
two patch orders give the same bytes.

This function changes, in the update's executable (canonical): FUN_00922d1c's exit, which calls each slot's function
with the monster before it returns. Update's executable; the version maps carry it to the base games.
"""

import struct

from core.game.executable.blocks import RAGE_EXIT_SLOTS
from core.game.executable.code_space import BASE_ADDRESS, CodeSpaceError, Layout, branch_word

EXIT = 0x922F0C                                     # FUN_00922d1c's only exit
EXIT_ORIGINAL = bytes.fromhex("7080bde8")           # ldmia sp!, {r4, r5, r6, pc}
CODE, CALLS = "rage_exit", "rage_exit_calls"
PHASES, DIFFICULTY = 0, 1                           # each feature's slot, called in this order


def _word(code: bytes | bytearray, at: int) -> bytes:
    return bytes(code[at - BASE_ADDRESS:at - BASE_ADDRESS + 4])


def hooked(code: bytes | bytearray, layout: Layout) -> bool:
    """The exit already branches to the shared stub (an earlier feature's patch placed it)."""
    return len(code) >= EXIT + 4 - BASE_ADDRESS and _word(code, EXIT) == branch_word(EXIT, layout.address(CODE))


def supports_rage_exit(code: bytes | bytearray, layout: Layout) -> bool:
    """The exit is the game's instruction, or the shared stub's hook."""
    return len(code) >= EXIT + 4 - BASE_ADDRESS and (_word(code, EXIT) == EXIT_ORIGINAL or hooked(code, layout))


def slot_function(code: bytes | bytearray, slot: int, layout: Layout) -> int:
    """The function in `slot` of `code`'s table, 0 for none (or no table)."""
    if not hooked(code, layout):
        return 0
    return struct.unpack_from("<I", code, layout.address(CALLS) - BASE_ADDRESS + 4 * slot)[0]


def add_rage_exit(code: bytearray, slot: int, function: int, layout: Layout) -> None:
    """`function` (an address of a code block: f(monster)) in `slot` of the table of `code` (the update's executable,
    extended): the first feature places the stub and the table and hooks the exit. Refuses a slot out of range or
    already filled and an executable whose exit is neither the game's instruction nor the stub's hook."""
    if not 0 <= slot < RAGE_EXIT_SLOTS or not function:
        raise CodeSpaceError(f"rage exit: slot {slot} and function {function:#x} (slots 0-{RAGE_EXIT_SLOTS - 1})")
    if not hooked(code, layout):
        if _word(code, EXIT) != EXIT_ORIGINAL:
            raise CodeSpaceError(f"unexpected instruction at {EXIT:#x}, FUN_00922d1c's exit: it needs the update's "
                                 "executable")
        layout.place(code, CODE)
        layout.place(code, CALLS)
        layout.hook(code, EXIT, CODE, original=EXIT_ORIGINAL, link=False)
    at = layout.address(CALLS) - BASE_ADDRESS + 4 * slot
    if struct.unpack_from("<I", code, at)[0]:
        raise CodeSpaceError(f"rage exit: slot {slot} is filled already (the feature is patched)")
    struct.pack_into("<I", code, at, function)


__all__ = ["CALLS", "CODE", "DIFFICULTY", "EXIT", "EXIT_ORIGINAL", "PHASES", "add_rage_exit", "hooked",
           "slot_function", "supports_rage_exit"]
