"""A grey row's item icon in the Wyporium's lists, Trade Materials and the Rare Materials Exchange, drawn lighter: no
option, every mod made from an executable.

One hook in FUN_009e2b20 (the trade list's drawing), case 10: the call that greys a row, FUN_00a7cb7c, goes to
trade_icons.c, which greys it as the game does and then gives its icon the curated brightness
(curated/wyporium.json `grey_icon`) instead of the game's 0.65. The brightness is a data block this patcher writes.
Canonical (update) addresses; the version maps do the other games. MH4G holds FUN_009e2b20 changed (a hole of its
map) with the same call at its own address (curated/version_hooks.json): there the hook is a version's own, to the same
resident stub.
"""

from __future__ import annotations

import struct

from core.game.executable import version_hooks
from core.game.executable.code_space import BASE_ADDRESS, CodeSpaceError, Layout, bl_target, load_layout
from core.gameplay.wyporium.wyporium_data import load_curated

FEATURE = "trade_icons"
BLOCK = "trade_icons"
DATA = "trade_icons_data"
HOOK_SYMBOL = "trade_row_grey"
SITE = 0x9E3124                  # FUN_009e2b20 case 10: `bl FUN_00a7cb7c` (r0 the lobby object, r1 the row)
ROW_DIM = 0xA7CB7C               # FUN_00a7cb7c(obj, row): the game's grey row
ROW_DIM_BRIGHTNESS = 0xA7CC98    # its literal: the grey icon's brightness, 0.65
GAME_BRIGHTNESS = 0x3F266666


def _word(code: bytes, address: int) -> int:
    return struct.unpack_from("<I", code, address - BASE_ADDRESS)[0]


def supports_trade_icons(code: bytes) -> bool:
    """Whether `code` has the grey's brightness as the update's executable and the trade list's grey call, the
    update's or a version's own (the site in a hole of its map)."""
    return (len(code) > ROW_DIM_BRIGHTNESS - BASE_ADDRESS + 4 and _word(code, ROW_DIM_BRIGHTNESS) == GAME_BRIGHTNESS
            and (bl_target(code, SITE) == ROW_DIM or version_hooks.in_hole(code, SITE)))


def grey_icon() -> float:
    """The curated brightness of a grey row's icon (the game's is 0.65; 1.0 is a drawn icon's)."""
    value = float(load_curated()["grey_icon"])
    if not 0.0 < value <= 1.0:
        raise CodeSpaceError(f"curated/wyporium.json grey_icon {value}: a brightness above 0, up to 1")
    return value


def patch_trade_icons(code: bytes, layout: Layout | None = None) -> bytes:
    """`code` with the icons of the Wyporium lists' grey rows drawn at the curated brightness."""
    if not supports_trade_icons(code):
        raise CodeSpaceError("unexpected code at the Wyporium's trade list: the grey rows' icons need the update's "
                             "executable")
    layout = layout or load_layout()
    out = bytearray(code)
    layout.place(out, BLOCK)
    layout.place(out, DATA, struct.pack("<f", grey_icon()))
    target = layout.symbol(BLOCK, HOOK_SYMBOL)
    if version_hooks.in_hole(out, SITE):    # MH4G: the version's own call, to the town hook's resident stub
        version_hooks.hook(out, SITE, layout.hook_stub(out, SITE, target, calls=ROW_DIM))
    else:
        layout.hook(out, SITE, target, calls=ROW_DIM)
    return bytes(out)
