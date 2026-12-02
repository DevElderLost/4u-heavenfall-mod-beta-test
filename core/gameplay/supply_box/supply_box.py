"""No wait after each item taken from the camp's Supply Box (option supply_no_delay, a row of the START menu's Mod
Settings only).

The Supply Box's panel takes one item per A. After each take the game holds the panel's input for 30.0 of the main
object's frame time (60ths of a second: half a second), counted down in the quest manager's float + 0xE014, while the
taken icon flies to the pouch and fades. The two places that start that wait load it with `vldr s0, [pc, ...]` (30.0):
FUN_0069f2f8, the panel's input, for a take the console makes by itself (offline, or a quest kind that takes locally),
and the quest manager's packet handler (0x6AD47C, no function in Ghidra) when the quest's host answers a take asked for
over the network. Each load becomes `bl mod_supply_wait` (interface/mod_settings/mod_options_stub.s): 0.0 with the
option on, so the next A takes the next item at once, and the game's 30.0 with it off. Nothing of the network exchange
changes: the request, the host's grant or refusal, the bits of taken cells in the answer and the console's wait for that
answer (+0xE00C, 1800.0 at most) stay the game's.

Update's executable; each site's word is checked first. MH4G's second site (0x689E2C) is the same load with the
literal at another distance (`vldr s0, [pc, #0xe4]`): a word of a hole of its map, which the patch notes
(`session.note_version_word`) with its own place and its call written for that place; the rebase checks and writes it.
"""

import struct

from core.game.executable import session
from core.game.executable.canonical import TRAP
from core.game.executable.code_space import BASE_ADDRESS, CodeSpaceError, Layout, encode_bl, load_layout

STUB = "mod_options_stub"
ENTRY = "mod_supply_wait"           # the stub's label: s0 = the wait after a take

PANEL_INPUT = 0x69F2F8              # FUN_0069f2f8(quest): the Supply Box panel's input, once per frame
ANSWER_HANDLER = 0x6AD47C           # the quest manager's Supply Box packet (request on the host, answer elsewhere)
# (site, the game's word): the two loads of the wait after a take, each `vldr s0, [pc, #imm]` of the literal 30.0
SITES = ((0x69F4A8, 0xED9F0A58),    # FUN_0069f2f8: a take made by this console alone (literal at 0x69F610)
         (0x6AD54C, 0xED9F0A2E))    # 0x6AD47C's answer for this console's take, granted (literal at 0x6AD60C)
# A site that a version has as the same load with its literal elsewhere (a hole of its map, the trap word in the
# canonical image): site -> {version key: (its address there, its word there)}
VERSION_SITES = {0x6AD54C: {"jpn_base": (0x689E2C, 0xED9F0A39)}}    # MH4G: 0x689D5C's answer, literal at 0x689F18

# Constants of the game's format, shared with the tests
WAIT = 0xE014                       # float: the quest manager's time left of the take's wait (and of the icon's flight)
NET_WAIT = 0xE00C                   # float: the time left to wait for the host's answer (1800.0 when asked)
GAME_WAIT = 30.0                    # the game's wait after a take, in the main object's frame time (60ths of a second)


def supports_supply_no_delay(code: bytes) -> bool:
    """True if both loads are where the update's executable has them (not yet patched), or, for the sites of
    VERSION_SITES, the trap word of a version's hole."""
    try:
        return all(struct.unpack_from("<I", code, at - BASE_ADDRESS)[0] in (word, *([TRAP] if at in VERSION_SITES
                                                                                      else ()))
                   for at, word in SITES)
    except struct.error:
        return False


def _stub_in(layout: Layout, version: str) -> int:
    """The address of `mod_supply_wait` in `version`'s executable (the stub's block may be linked again for it)."""
    block = layout.block(STUB)
    copy = block.versions.get(version)
    return (copy.address if copy else block.address) + block.symbols[ENTRY]


def patch_supply_no_delay(code: bytes, layout: Layout | None = None) -> bytes:
    """`code` (the update's executable, with the START menu's options stub placed: patch_mod_options places it first)
    where both loads of the wait after a take call `mod_supply_wait`, which reads the option each time."""
    if not supports_supply_no_delay(code):
        raise CodeSpaceError("supply box: the loads of the wait after a take are not the update's (another "
                             "executable, or already patched)")
    layout = layout or load_layout()
    out = bytearray(code)
    for at, word in SITES:
        if struct.unpack_from("<I", code, at - BASE_ADDRESS)[0] == TRAP:
            session.note_version_word(at, {key: (here, old, int.from_bytes(encode_bl(here, _stub_in(layout, key)),
                                                                           "little"))
                                           for key, (here, old) in VERSION_SITES[at].items()})
        else:
            layout.hook(out, at, layout.symbol(STUB, ENTRY), original=word.to_bytes(4, "little"))
    return bytes(out)
