"""The feature Solo HP (beta): while
the row is on and the hunter is not in a multiplayer room, every quest but the Caravan's and the Expeditions gives the
one-hunter rules: monster health (each rank's k, or the floor's factor), the parts' stagger and sever health and the
anger points that follow it, and damage (High and G rank's factors). The engine is the difficulty overhaul's module
(gameplay/difficulty/), built here in its solo mode, which reads the row's option (interface/mod_settings/
mod_options.c `mod_option_value`) at each departure; with the option off, or in a room, the game's own values stand.

The row is a bit option of Mod Settings (mod_options.py `is_bit_option`): its choice is bit 7 of the save zone's byte 7.
It is a feature of the Mod Settings page, not a cheat: no Enable cheats at install, no launcher flag, off at first.
Heavenfall has the whole overhaul built in with no row (gui_presets.json `built_in`), so its pipeline never asks for
this feature; only an edition that has the row does (Heavenfall Beta, in Mod Settings > Gameplay).
"""

from collections.abc import Mapping

from core.cheats.gates import option_numbers
from core.game.executable.code_space import Layout

# The feature's option (its key in mod_options.py OPTION_IDS)
SOLO_HP_OPTION = "solo_hp"
OPTIONS = (SOLO_HP_OPTION,)


def supports_solo_hp(code: bytes) -> bool:
    """`code` (the update's executable, canonical, not patched yet) has what the difficulty module hooks."""
    from core.gameplay.difficulty.difficulty import supports_difficulty
    return supports_difficulty(code)


def patch_solo_hp(code: bytes, option_ids: Mapping[str, int], layout: Layout | None = None) -> bytes:
    """`code` with the difficulty module in its solo mode when `option_ids` names the feature's option (SOLO_HP_OPTION:
    its row's number in Mod Settings, e.g. mod_options.py OPTION_IDS); `code` itself when it does not."""
    options = option_numbers(option_ids, OPTIONS)
    if not options:
        return code
    from core.gameplay.difficulty.data import MODE_SOLO_CHEAT
    from core.gameplay.difficulty.difficulty import patch_difficulty
    return patch_difficulty(code, MODE_SOLO_CHEAT, option=options[SOLO_HP_OPTION], layout=layout)
