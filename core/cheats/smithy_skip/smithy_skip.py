"""Skip Smithy Forging Animation, by Zarios: Mod Settings >
Quality of Life's row Skip Forging Scene, no cheat, though its code stays with the cheat codes. The smith's scene that
plays after a purchase in the Smithy ends at once (the weapon tree's and Layered Gear's purchases start the scene
themselves and ask the row on their own: weapon_tree.c scene_start, layered_switch.c layered_scene_kind). From Zarios'
codes "Skip Smithy forging animation" (EUR 1.1: 009BD9C0, 009CB39C, 009CB3B4 and 009CB3CC; USA 1.1: 009BD988,
009CB364, 009CB37C and 009CB394), which write `E3A01000` (`mov r1, #0`) over the four `mov r1, #kind` before the
scene's four calls, gated during play by its own option of Mod Settings (interface/mod_settings/mod_options.c
`mod_option_value`): with the option off the game runs as without it.

This function changes, in the update's executable (canonical), four calls of FUN_009d61e4(scene, kind), the smith's
scene: the Smithy's own purchase of a four-material recipe (kind 0x10, in FUN_009bd16c, its state that asks Yes or
No, pays FUN_00aab06c for four materials and plays sound 10) and the three of the forge's Yes (FUN_009ca7e8: kind 3
for the smith 'H', else 2 or 1 by FUN_00a92af0). Each `bl` goes to `smithy_skip_hook`
(cheats/smithy_skip/smithy_skip_stub.s), which asks `smithy_skip_on` (smithy_skip.c) and, on, gives the scene kind 0
(it ends at once); off, it is the game's call. The `mov r1, #kind` words stay and are checked, and the version maps
carry the patch to the base games. The cheat's option is the number of its row in Mod Settings (mod_options.py
OPTION_IDS), handed in by the caller; without one it is not hooked.
"""

import struct
from collections.abc import Mapping

from core.cheats.gates import NO_OPTION, option_numbers
from core.game.executable.blocks import GAME_SYMBOLS
from core.game.executable.code_space import BASE_ADDRESS, CodeSpaceError, Layout, bl_target, load_layout

# The cheat's option (its key in mod_options.py OPTION_IDS)
SMITHY_SKIP_OPTION = "cheat_smithy_skip"
CHEATS = (SMITHY_SKIP_OPTION,)

STUB, CODE, DATA, ENTRY = "smithy_skip_stub", "smithy_skip", "smithy_skip_data", "smithy_skip_hook"

SCENE = 0x9D61E4                # FUN_009d61e4(scene, kind): the smith's scene (GAME_SYMBOLS hammer_scene)
# The four `mov r1, #kind` Zarios' codes replace (the word the "Restore" half of his codes holds), each followed by the
# scene's call
RECIPE_KIND = 0x9BD9C0         # kind 0x10
FORGE_KIND_FELYNE = 0x9CB39C    # kind 2
FORGE_KIND_SMITH_H = 0x9CB3B4   # kind 3
FORGE_KIND_OTHER = 0x9CB3CC     # kind 1
KIND_WORDS = {RECIPE_KIND: 0xE3A01010, FORGE_KIND_FELYNE: 0xE3A01002, FORGE_KIND_SMITH_H: 0xE3A01003,
              FORGE_KIND_OTHER: 0xE3A01001}
# The scene's calls the hook replaces
RECIPE_CALL = 0x9BD9C8
FORGE_CALL_FELYNE = 0x9CB3A0
FORGE_CALL_SMITH_H = 0x9CB3B8
FORGE_CALL_OTHER = 0x9CB3D0
CALL_SITES = (RECIPE_CALL, FORGE_CALL_FELYNE, FORGE_CALL_SMITH_H, FORGE_CALL_OTHER)


def supports_smithy_skip(code: bytes) -> bool:
    """True if the four kinds' words and the four calls of the scene are the update's (not patched yet)."""
    if len(code) < max(CALL_SITES) + 4 - BASE_ADDRESS or GAME_SYMBOLS["hammer_scene"] != SCENE:
        return False
    kinds = all(struct.unpack_from("<I", code, site - BASE_ADDRESS)[0] == word for site, word in KIND_WORDS.items())
    return kinds and all(bl_target(code, site) == SCENE for site in CALL_SITES)


def smithy_skip_data(options: Mapping[str, int]) -> bytes:
    """The block `smithy_skip_data` (smithy_skip.c struct smithy_skip_data): the cheat's option, NO_OPTION without
    one."""
    return struct.pack("<B3x", options.get(SMITHY_SKIP_OPTION, NO_OPTION))


def patch_smithy_skip(code: bytes, option_ids: Mapping[str, int], layout: Layout | None = None) -> bytes:
    """`code` (the update's executable, extended or not) with the cheat when `option_ids` names its option
    (SMITHY_SKIP_OPTION: its row's number in Mod Settings, e.g. mod_options.py OPTION_IDS); `code` itself when it
    does not."""
    options = option_numbers(option_ids, CHEATS)
    if not options:
        return code
    if not supports_smithy_skip(code):
        raise CodeSpaceError("unexpected code at the Smithy's scene calls: the cheat needs the update's executable")
    layout = layout or load_layout()
    out = bytearray(code)
    for name in (STUB, CODE):
        layout.place(out, name)
    layout.place(out, DATA, smithy_skip_data(options))
    for site in CALL_SITES:
        layout.hook(out, site, layout.symbol(STUB, ENTRY), calls=SCENE)
    return bytes(out)


__all__ = ["CALL_SITES", "CHEATS", "CODE", "DATA", "ENTRY", "KIND_WORDS", "SCENE", "SMITHY_SKIP_OPTION", "STUB",
           "patch_smithy_skip", "smithy_skip_data", "supports_smithy_skip"]
