"""Urgent quests count for every hunter of the room (option urgent_coop, Urgent Co-op Clear, a row of the START menu's
Mod Settings only, in its Gameplay group).

FUN_00accd24(scene), the quest's result scene, sets the quest's cleared bit (FUN_00c1f170) once the quest is won. For
an urgent quest (the header's flags[0] & 0x10) it first asks the scene's byte + 0x1980, which is set on the console
whose hunter is the room's first, the one who posted the quest (offline: always): on any other console the clear is
skipped (`beq` past it), so a hunter who joined someone's urgent quest keeps it uncleared. 11024 is the game's one
exception (its list at 0xE06EB0); event quests (number above 0xF230) pass the same test just after, and stay as they
are.

The `beq` becomes a `beq` to gate_urgent_coop (interface/mod_settings/mod_options_stub.s): with the option on the
handler goes on as on the host's console (the event quests' test, then the clear), else it takes the game's branch.
Only the console's own save changes: nothing is sent to the room, and the host's game is untouched.

Update's executable; the words of the test are checked first. The version maps carry the site and both of the gate's
ways to the base games and MH4G.
"""

import struct

from core.game.executable.code_space import BASE_ADDRESS, COND_EQ, CodeSpaceError, Layout, load_layout

STUB = "mod_options_stub"
GATE = "gate_urgent_coop"           # the stub's label: on, `urgent_clear_continue`; off, `urgent_clear_skip`
CONTINUE, SKIP = "urgent_clear_continue", "urgent_clear_skip"     # game symbols (game/executable/blocks.py)

RESULT_SCENE = 0xACCD24             # FUN_00accd24(scene): the quest's result scene, once a frame
SITE = 0xACCF6C                     # its `beq` past the clear while the room's first hunter is not this console
# (address, the game's word): the test of an urgent quest on a console that did not post it
WORDS = ((0xACCF60, 0xE3A00D66),    # mov r0, #0x1980
         (0xACCF64, 0xE7D00004),    # ldrb r0, [r0, r4]       (r4 the scene: its byte + 0x1980)
         (0xACCF68, 0xE3500000),    # cmp r0, #0
         (SITE, 0x0A000069))        # beq 0xACD118            (past the clear)


def supports_urgent_coop(code: bytes) -> bool:
    """True if the result handler's test is where the update's executable has it (not yet patched)."""
    try:
        return all(struct.unpack_from("<I", code, at - BASE_ADDRESS)[0] == word for at, word in WORDS)
    except struct.error:
        return False


def patch_urgent_coop(code: bytes, layout: Layout | None = None) -> bytes:
    """`code` (the update's executable, with the START menu's options stub placed: patch_mod_options places it first)
    where FUN_00accd24's branch past the clear goes, on the same condition, to gate_urgent_coop."""
    if not supports_urgent_coop(code):
        raise CodeSpaceError("urgent co-op: the result handler's test of the room's first hunter is not the update's "
                             "(another executable, or already patched)")
    layout = layout or load_layout()
    out = bytearray(code)
    layout.hook(out, SITE, layout.symbol(STUB, GATE), original=dict(WORDS)[SITE].to_bytes(4, "little"), link=False,
                cond=COND_EQ)
    return bytes(out)
