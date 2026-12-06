"""The cheat Send All to Box: Send to Item Box on the quest's rewards screen
sends every reward of that list at once, each slot through the game's own step; what does not fit stays in the
list. The four lists of the screen: the hunter's two and the Palico's two. From the Android app's "Send all to the box"
(Heavenfall for Android, `QolRewardsSendAll` in its hooks.cpp), gated during play by its own option of Mod Settings
(interface/mod_settings/mod_options.c `mod_option_value`): with the option off the game runs as without it.

The hook (cheats/send_all_box/send_all_box_stub.s, send_all_box.c) takes the two calls of the quest result scene
(FUN_00accd24) in FUN_0065c5b8: the call is made as before, and when it returns send_all_rewards looks at the scene. The
scene itself is not patched, which MH4G needs: its result scene is a function the version map keeps only the entry of,
and its two calls stand where the update's do. Hold A hooks the same two calls (gameplay/hold_a/hold_a.py) through the
gate of the START menu's options; this patch is made after it and chains to the gate it found at the calls.

The version maps carry the calls and the game's functions to the base games and to MH4G; the save object's offsets of
the item box go through save_layout.h, the quest manager's Palico lists through the block's `palico_shift`.
"""

import struct
from collections.abc import Mapping

from core.cheats.gates import NO_OPTION, option_numbers
from core.game.executable import save_base, session
from core.game.executable.code_space import BASE_ADDRESS, CodeSpaceError, Layout, bl_target, load_layout

SEND_ALL_OPTION = "cheat_send_all_box"
CHEATS = (SEND_ALL_OPTION,)

STUB, CODE, DATA, STATE = "send_all_box_stub", "send_all_box", "send_all_box_data", "send_all_state"

RESULT_SCENE = 0xACCD24                     # FUN_00accd24(scene, ?, ?): the quest result scene, once per frame
RESULT_SCENE_CALLS = (0x65CAA4, 0x65CABC)   # in FUN_0065c5b8, which runs the scene's pages
HOLD_A_GATE = ("mod_options_stub", "gate_hold_a_rewards")   # what Hold A leaves at those calls (patch_hold_a, gated)
# The stubs (send_all_box_stub.s) that make the call a site holds now, by what that call goes to
AFTER_GAME, AFTER_GATE = "send_all_after_game", "send_all_after_gate"

# How much lower a version has the quest manager's Palico lists than the update (the result scene's offsets 0xE2E6 and
# 0xE386 against MH4G's 0xDADE and 0xDB7E; the same shift as gameplay/hold_a/hold_a.py QUEST_SHIFT)
PALICO_SHIFT = {"jpn_base": 0x808}


def _stub_for(code: bytes, at: int, layout: Layout) -> str | None:
    """The label of the stub that stands in for the call at `at`, or None when the call is not the game's own nor Hold
    A's gate."""
    target = bl_target(code, at)
    if target == RESULT_SCENE:
        return AFTER_GAME
    if target == layout.symbol(*HOLD_A_GATE):
        return AFTER_GATE
    return None


def supports_send_all_box(code: bytes, layout: Layout | None = None) -> bool:
    """True if both calls of the result scene are where the update's executable has them: the game's own, or through
    Hold A's gate (not patched yet)."""
    layout = layout or load_layout()
    return len(code) > max(RESULT_SCENE_CALLS) - BASE_ADDRESS + 4 and all(
        _stub_for(code, at, layout) for at in RESULT_SCENE_CALLS)


def box_data(options: Mapping[str, int]) -> bytes:
    """The block `send_all_box_data` (struct send_all_data): the option's number and the Palico lists' shift (0 in the
    update)."""
    return struct.pack("<B3xI", options.get(SEND_ALL_OPTION, NO_OPTION), 0)


def patch_send_all_box(code: bytes, option_ids: Mapping[str, int], layout: Layout | None = None) -> bytes:
    """`code` (the update's executable, extended or not) with the cheat Send All to Box whose option `option_ids` names
    (SEND_ALL_OPTION: its row's number in Mod Settings, mod_options.py OPTION_IDS); `code` itself when it names none."""
    options = option_numbers(option_ids, CHEATS)
    if not options:
        return code
    layout = layout or load_layout()
    if not supports_send_all_box(code, layout):
        raise CodeSpaceError("unexpected calls of the quest result scene: Send All to Box needs the update's "
                             "executable, with Hold A's gate or the game's own call there")
    out = bytearray(code)
    save_base.place(out, layout)
    for name in (STUB, CODE):
        layout.place(out, name)
    layout.place(out, DATA, box_data(options))
    session.note_version_data(layout.address(DATA) + 4, PALICO_SHIFT)
    layout.reserve(out, STATE)
    for at in RESULT_SCENE_CALLS:
        stub = _stub_for(code, at, layout)
        layout.hook(out, at, layout.symbol(STUB, stub), calls=bl_target(code, at))
    return bytes(out)
