"""The Difficulty overhaul's engine (docs/monsters/
health_by_hunters.md, "Where the overhaul acts"): a large monster's health, its attack, its parts' stagger and special
health and the anger its damage gives by the quest's rank and the hunters who departed (difficulty.c, difficulty_stub.s,
difficulty_health.s, difficulty_health_g.s; the numbers in the data block of data.py pack_data). Every hook, its
registers and what to edit:

These functions change, in the update's executable (canonical):

- FUN_0069b384(qm), the quest scene's setup: its call of FUN_006a92d0 (QUEST_SETUP_CALL), after the quest's player
  count gm+0x2D is set, also takes the quest's snapshot (difficulty_quest_start), which asks the town the hunter
  departs from (FUN_002b5ad8, gm+0x2F8A: a Caravan quest played from a Gathering Hall, rule 9);
- FUN_00947bf0(monster, mode): its tail call of FUN_00934060 (HEALTH_TAIL, mode 1, a large monster's setup) also
  scales the maximum health it sets (difficulty_health); FUN_0091b7f8 sets the current health from it. The small
  monsters' calls of FUN_00934060 stay the game's;
- FUN_0093705c (spawn), FUN_00920104 (refills) and FUN_0093e74c (one region's refill): their `vmul.f32 s0, s0, s16`
  (PART_SITES), a region's stagger or special health, go through difficulty_part_health (x the monster's one-hunter
  factor f, kept in a mark when difficulty_health scaled it); so do the `vmul.f32 s0, s1, s0` of FUN_00920104's
  scripted part damage and FUN_0093cfd4's all-parts health (PRODUCT_SITES);
- FUN_00920104's `sxth r6, r9` (ANGER_SITE), the damage the monster took, goes through difficulty_anger (divided by
  f x M(n)) before it reaches FUN_00933b30 (the anger) and FUN_0093674c (the second rage's points);
- FUN_00922d1c's exit, shared with the monster phases (gameplay/monster_phases/rage_exit.py, slot DIFFICULTY): the
  attack multiplier em+0x3FC x the damage factor (difficulty_attack).

Modes (data.py): MODE_HUNTERS (Heavenfall, always on), MODE_SOLO_CHEAT (Heavenfall Beta's Solo HP (beta) row,
its Mod Settings number handed in), MODE_NONE (nothing is patched). Update's executable; the version maps carry it to
the base games, EUR and USA, and to MH4G 1.2 (Rev 1): MH4G has no
FUN_00934060 (its FUN_00947bf0 works the maximum out itself), so HEALTH_TAIL is a hole of its map whose own word,
the function's return, takes its own stub (curated/version_hooks.json, difficulty_health_g.s); its quest manager keeps
the quest's id and the Guild Quest's level elsewhere (QM_FIELDS, words of the C block the rebase writes).
"""

import struct

from core.game.executable import session, version_hooks
from core.game.executable.blocks import GAME_SYMBOLS
from core.game.executable.code_space import BASE_ADDRESS, CodeSpaceError, Layout, bl_target, branch_word, load_layout
from core.gameplay.difficulty.data import MODE_HUNTERS, MODE_NONE, MODE_SOLO_CHEAT, pack_data
from core.gameplay.monster_phases import rage_exit

STUB, CODE, DATA, STATE = "difficulty_stub", "difficulty", "difficulty_data", "difficulty_state"
# The update's health hook, MH4G's (not "difficulty_health": a block's name would shadow difficulty.c's function)
HEALTH_STUB, HEALTH_STUB_G = "difficulty_health_stub", "difficulty_health_stub_g"
OPTIONS_STATE = "mod_options_state"     # the rows' values the solo cheat reads (mod_options.c)

QUEST_SCENE_COPY = 0x6A92D0             # FUN_006a92d0(qm)
QUEST_SETUP_CALL = 0x69B468             # in FUN_0069b384: bl FUN_006a92d0, after FUN_002b4e50 set gm+0x2D
ENEMY_MAX_HEALTH = 0x934060             # FUN_00934060(monster, base): em+0x3EC
HEALTH_TAIL = 0x947C40                  # in FUN_00947bf0: b FUN_00934060 (mode 1), after its pop
# vmul.f32 s0, s0, s16: FUN_0093705c's stagger and special health at spawn, FUN_00920104's refills (the stagger
# health, the stagger health after a scripted part damage, the special health on request), FUN_0093e74c's
PART_SITES = (0x9370D4, 0x937120, 0x9207D8, 0x921190, 0x9216AC, 0x93E79C)
VMUL = struct.pack("<I", 0xEE200A08)
# The register that holds the monster at each of them (the stub that hands it over): FUN_0093705c keeps it in r6,
# FUN_00920104 in r4, FUN_0093e74c in r5
PART_SITE_STUBS = {0x9370D4: "parts_hook_r6", 0x937120: "parts_hook_r6", 0x9207D8: "parts_hook_r4",
                   0x921190: "parts_hook_r4", 0x9216AC: "parts_hook_r4", 0x93E79C: "parts_hook_r5"}
# vmul.f32 s0, s1, s0 (the monster in r4): FUN_00920104's scripted part damage (its amount x the stat record's parts)
# and FUN_0093cfd4's all-parts health (em+0x7A42 and +0x7A40, the species code's value x parts)
PRODUCT_SITES = (0x9210F4, 0x93D00C)
VMUL_S1 = struct.pack("<I", 0xEE200A80)
# FUN_00920104's `sxth r6, r9`: the damage it took this frame, which it hands to the anger (FUN_00933b30) and the second
# rage (FUN_0093674c); the monster in r4
ANGER_SITE = 0x921CE0
SXTH_R6_R9 = struct.pack("<I", 0xE6BF6079)
# The game's functions difficulty.c and its stub name (blocks.py GAME_SYMBOLS), checked against the addresses above
GAME_NAMES = {"quest_scene_copy": QUEST_SCENE_COPY, "enemy_max_health": ENEMY_MAX_HEALTH, "quest_header": 0x69DCC4,
              "quest_is_guild": 0x6A2664, "game_online": 0x2B5AC8, "online_mode": 0x2B1040,
              "game_control": 0xFB6B7C, "quest_manager_4u": 0xFBEFFC, "lobby_stage": 0x2B5AD8}
# The quest manager's fields difficulty.c reads (its words difficulty_qm_fields: the quest's id, a Guild Quest's
# level), where a version keeps them other than the update's +0xAD50 and +0xE1F2: MH4G's quest id is the word its
# FUN_00924b40 (the update's FUN_00948174) hands the Caravan test, and the level the byte its FUN_00677bf0
# (FUN_0069b504) copies from the Guild Quest's record, as the update's does
QM_FIELDS = {"jpn_base": (0xAD4C, 0xD9EA)}


def _word(code: bytes | bytearray, at: int) -> bytes:
    return bytes(code[at - BASE_ADDRESS:at - BASE_ADDRESS + 4])


def _own_health_hook(code: bytes | bytearray) -> bool:
    """The health's site is a hole of the player's map that a version hooks at its own word (MH4G)."""
    return version_hooks.in_hole(code, HEALTH_TAIL)


def supports_difficulty(code: bytes | bytearray, layout: Layout | None = None) -> bool:
    """True if every site holds the update's instruction (not patched yet; the health's site may be a version's own
    hook instead) and FUN_00922d1c's exit is the game's or the shared stub's with this feature's slot empty."""
    layout = layout or load_layout()
    try:
        return bl_target(code, QUEST_SETUP_CALL) == QUEST_SCENE_COPY \
            and (_word(code, HEALTH_TAIL) == branch_word(HEALTH_TAIL, ENEMY_MAX_HEALTH) or _own_health_hook(code)) \
            and all(_word(code, at) == VMUL for at in PART_SITES) \
            and all(_word(code, at) == VMUL_S1 for at in PRODUCT_SITES) and _word(code, ANGER_SITE) == SXTH_R6_R9 \
            and rage_exit.supports_rage_exit(code, layout) \
            and rage_exit.slot_function(code, rage_exit.DIFFICULTY, layout) == 0 \
            and all(GAME_SYMBOLS[name] == address for name, address in GAME_NAMES.items())
    except (struct.error, IndexError):
        return False


def patch_difficulty(code: bytes, mode: int, option: int | None = None, layout: Layout | None = None) -> bytes:
    """`code` (the update's executable or a version's canonical image, extended or not) with the overhaul in `mode`
    (data.py MODE_*), the solo cheat's row being Mod Settings' number `option`; `code` itself for MODE_NONE and for the
    solo cheat without a row."""
    if mode == MODE_NONE or mode == MODE_SOLO_CHEAT and option is None:
        return code
    if mode not in (MODE_HUNTERS, MODE_SOLO_CHEAT):
        raise ValueError(f"unknown difficulty mode {mode}")
    layout = layout or load_layout()
    if not supports_difficulty(code, layout):
        raise CodeSpaceError("unexpected code at the Difficulty overhaul's sites: it needs the update's executable "
                             "(or it is already patched)")
    out = bytearray(code)
    layout.place(out, STUB)
    layout.place(out, CODE)
    layout.place(out, DATA, pack_data(mode, option))
    layout.reserve(out, STATE, *((OPTIONS_STATE,) if mode == MODE_SOLO_CHEAT else ()))
    fields = layout.symbol(CODE, "difficulty_qm_fields")
    for index in range(2):
        session.note_version_data(fields + 4 * index, {key: words[index] for key, words in QM_FIELDS.items()})
    at = lambda label: layout.symbol(STUB, label)  # noqa: E731
    layout.hook(out, QUEST_SETUP_CALL, at("quest_hook"), calls=QUEST_SCENE_COPY)
    if _own_health_hook(code):
        layout.place(out, HEALTH_STUB_G)
        version_hooks.hook(out, HEALTH_TAIL, layout.symbol(HEALTH_STUB_G, "health_hook_g"), link=False)
    else:
        layout.place(out, HEALTH_STUB)
        layout.hook(out, HEALTH_TAIL, layout.symbol(HEALTH_STUB, "health_hook"),
                    original=branch_word(HEALTH_TAIL, ENEMY_MAX_HEALTH), link=False)
    for site in PART_SITES:
        layout.hook(out, site, at(PART_SITE_STUBS[site]), original=VMUL)
    for site in PRODUCT_SITES:
        layout.hook(out, site, at("parts_hook_s1_r4"), original=VMUL_S1)
    layout.hook(out, ANGER_SITE, at("anger_hook"), original=SXTH_R6_R9)
    rage_exit.add_rage_exit(out, rage_exit.DIFFICULTY, layout.symbol(CODE, "difficulty_attack"), layout)
    return bytes(out)


__all__ = ["ANGER_SITE", "ENEMY_MAX_HEALTH", "HEALTH_STUB", "HEALTH_STUB_G", "HEALTH_TAIL", "PART_SITES",
           "PART_SITE_STUBS", "PRODUCT_SITES", "QM_FIELDS", "QUEST_SCENE_COPY", "QUEST_SETUP_CALL", "patch_difficulty",
           "supports_difficulty"]
