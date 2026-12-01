"""Remove Traps (option trap_remove, a row of the START menu's Mod Settings): a hunter
beside his own set trap, weapon sheathed, removes it with A, as in MH XX: the balloon over him shows the trap crossed
out, A crouches him with the game's own trap setting and the trap ends at its frame 190. The trap is lost: no item
comes back.

This function changes, in the update's executable (canonical), four calls of the game, each going to the block
`trap_remove` (gameplay/trap_remove/trap_remove.c):

- FUN_00b1471c, the hunter's update: its call of FUN_00b0d784 (the walk of the current action's transition list;
  EVALUATOR_CALL, a `bleq` taken when FUN_00b18618 started nothing) goes to `trap_remove_update`, which makes the
  game's call and, when it started nothing, on a new press of A by the hunter's armed trap within reach starts the
  game's trap setting (action 0x4F, FUN_00b23c98) facing it, the removal kept in `trap_remove_state`.
- FUN_00b5732c, action 0x4F: its `b FUN_00b23c98(hunter, 0, 0x50, 0xC)` at its frame 190 (SET_FRAME_JUMP, on the
  hunter's own console) goes to `trap_remove_frame`: for the removal the trap's own end, FUN_006638d8(manager, trap,
  4) (offline at once, online by the game's own message to every console of the quest), and the action's last step;
  otherwise the game's call. Not gated.
- FUN_00b6c56c: its call of FUN_00b32f18 (the balloon's choice for the local hunter; DECIDER_CALL) goes to
  `trap_remove_cue`, which after the game's choice offers the trap's balloon (CUE_KIND) when A would remove it, and
  forgets a removal cut short (the gate's call while the row is off, `trap_remove_cue_off`, does only that).
- FUN_00b826bc, the HUD: its call of FUN_00b897f0 (the balloon's request; FILL_CALL) goes to `trap_remove_fill`, which
  gives the trap's balloon MH XX's look: the traps' icon, the cross and the A button, no count.

Through the START menu's gate (`gated`) the first, third and fourth calls are the game's own while the option is off
(the third with the forgetting).
The reach is curated (trap_remove.json), written into the block `trap_remove_data`. Update's executable only; the
sites are checked first and the version maps carry them to the base games.
"""

import json
import math
import struct
from pathlib import Path

from core.game.data.paths import CURATED_DIR
from core.game.executable.blocks import GAME_SYMBOLS, TRAP_REMOVE_DATA_SIZE
from core.game.executable.code_space import BASE_ADDRESS, COND_EQ, CodeSpaceError, Layout, branch_word, load_layout

BLOCK, DATA, STATE = "trap_remove", "trap_remove_data", "trap_remove_state"
ENTRY, FRAME, CUE, FILL = "trap_remove_update", "trap_remove_frame", "trap_remove_cue", "trap_remove_fill"
CUE_OFF = "trap_remove_cue_off"     # the cue's gate while the row is off
STUB = "mod_options_stub"       # the START menu's gates (interface/mod_settings/mod_options_stub.s)
GATE, CUE_GATE, FILL_GATE = "gate_trap_remove", "gate_trap_remove_cue", "gate_trap_remove_fill"
SETTINGS_FILE = CURATED_DIR / "trap_remove.json"

EVALUATOR_CALL = 0xB1496C       # FUN_00b1471c, the hunter's update: bleq FUN_00b0d784(hunter)
EVALUATOR = 0xB0D784            # FUN_00b0d784(hunter): the transition list's walk; 1 when it started an action
SET_FRAME_JUMP = 0xB57474       # FUN_00b5732c (action 0x4F), frame 190 on the hunter's console: b FUN_00b23c98
ACT_START = 0xB23C98            # FUN_00b23c98(hunter, act_st, act_no, flags): starts an action
DECIDER_CALL = 0xB6C8C0         # FUN_00b6c56c: bl FUN_00b32f18(hunter), the local hunter's balloon
DECIDER = 0xB32F18              # FUN_00b32f18(hunter): the balloon offered (pw + 0x981) and shown (pw + 0x980)
FILL_CALL = 0xB82768            # FUN_00b826bc, the HUD: bl FUN_00b897f0(hunter, request)
FILLER = 0xB897F0               # FUN_00b897f0(hunter, request): the balloon's request from pw + 0x980
SET_TRAP = 0xB5732C             # FUN_00b5732c(hunter): action 0x4F, the trap setting
RAISE_STATE = 0x6638D8          # FUN_006638d8(manager, shell, state): a registered shell's state, sent online
SITES = (EVALUATOR_CALL, SET_FRAME_JUMP, DECIDER_CALL, FILL_CALL)
# The game's functions and variables the block names (blocks.py GAME_SYMBOLS), checked against the executable's
GAME_NAMES = {"hunter_update_check_more": EVALUATOR, "shell_raise_state_4u": RAISE_STATE,
              "hunter_is_local": 0xD04FBC, "list_has": 0xB2ADFC, "shell_manager_4u": 0xEF3CF0,
              "game_control": 0xFB6B7C, "pad_control": 0x10572E0, "hunter_act_start": ACT_START,
              "balloon_decide": DECIDER, "balloon_fill": FILLER, "item_color": 0x5E64B0,
              "item_control": 0xED2E40, "angle_of": 0x568C8C}

# Constants of the game's format, shared with trap_remove.c and its tests
H_PLAYER, H_WORK = 0xE30, 0xA29C            # the hunter's player record p and work pw
P_PHASE, P_AREA, P_POSITION, P_FACING = 0x05, 0x09, 0x10, 0x24
P_GROUP, P_ACTION, P_COMMANDS = 0x371, 0x372, 0x3D4
CMD_ACTION = 0x4                # p + 0x3D4: command 2, A pressed while the item bar is closed (FUN_00b169bc)
W_FACING, W_DRAWN, W_ITEM = 0xB0, 0xE8, 0x586   # pw: the facing, bit 0 the weapon drawn, the item in use
W_PICK, W_PICK_CAN = 0x980, 0x981           # pw: the balloon shown, the balloon offered this frame
GC_SCENE, SCENE_QUEST = 0x2B, 1             # sGameControl: 1 in a quest, 2 in town
PAD_PRESSED, PAD_A = 0x310, 0x20            # the pad's game layout pressed this frame (u16), A
LIST_GROUP, LIST_ACTION = 0x80, 0xFD        # the gathering record of the transition lists (FUN_00b2adfc)
ACT_SET_TRAP, ACT_PLACE_TRAP, ACT_FLAGS = 0x4F, 0x50, 0xC   # act_st 0: the trap setting, its placing; their flags
MGR_ENTRIES, ENTRY_SIZE, ENTRY_COUNT = 0x98, 12, 30     # the shell manager's registry (FUN_0066462c)
KIND_TRAP, REGISTERED, STATE_END = 2, 1, 4  # a registry entry's kind and states (4: the trap's time over)
T_STATE, T_ARMED = 0xF3, 3                  # the trap's step: 3 armed
T_TYPE, T_POSITION, T_AREA, T_OWNER, T_OWNER_IS = 0xFD, 0x100, 0x130, 0x134, 0x138
OWNER_HUNTER = 0                # T_OWNER_IS: a hunter's trap (2: a Felyne's)
T_CAUGHT, T_ENDING = 0x27B, 0x2C8           # a monster latched; the end's latch
ITEM_PITFALL, ITEM_SHOCK = 0x49, 0x4A       # the trap's item in use (T_TYPE 0, 1)
CUE_KIND = 0x20                 # the trap's balloon in pw + 0x980: the first after the game's 1-0x1F
REQ_COLOR, REQ_ICON, REQ_CROSS, REQ_BUTTON, REQ_COUNT = 0x10, 0x15, 0x16, 0x17, 0x19   # the balloon's request
CUE_ICON, CUE_COLOR = 0x18, 0   # MH XX's balloon of the trap (its kind 0x23): the traps' icon, the item colour 0
BUTTON_A = 1                    # + 0x17 bit 0: the A button (FUN_00b897f0, 0xB89B20)


def load_settings(path: Path = SETTINGS_FILE) -> tuple[float, float]:
    """The curated reach: (across, up or down), each a positive number; ValueError for anything else."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    values = []
    for key in ("reach", "height"):
        value = raw.get(key, {}).get("value") if isinstance(raw.get(key), dict) else None
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"trap_remove.json: {key}.value must be a positive number, not {value!r}")
        values.append(float(value))
    return values[0], values[1]


def trap_remove_data(reach: float, height: float) -> bytes:
    """The block `trap_remove_data` (trap_remove.c struct trap_remove_data)."""
    data = struct.pack("<2f", reach, height)
    assert len(data) == TRAP_REMOVE_DATA_SIZE
    return data


def call_word() -> bytes:
    """The game's `bleq FUN_00b0d784` at EVALUATOR_CALL."""
    return branch_word(EVALUATOR_CALL, EVALUATOR, link=True, cond=COND_EQ)


def frame_word() -> bytes:
    """The game's `b FUN_00b23c98` at SET_FRAME_JUMP (the trap setting's start of action 0x50)."""
    return branch_word(SET_FRAME_JUMP, ACT_START, link=False)


def site_words() -> dict[int, bytes]:
    """The game's word at each site."""
    return {EVALUATOR_CALL: call_word(), SET_FRAME_JUMP: frame_word(),
            DECIDER_CALL: branch_word(DECIDER_CALL, DECIDER, link=True),
            FILL_CALL: branch_word(FILL_CALL, FILLER, link=True)}


def supports_trap_remove(code: bytes) -> bool:
    """True if the four sites hold the update's words (not yet patched) and the block's game names are the update's."""
    return all(bytes(code[at - BASE_ADDRESS:at - BASE_ADDRESS + 4]) == word for at, word in site_words().items()) and \
        all(GAME_SYMBOLS.get(name) == address for name, address in GAME_NAMES.items())


def patch_trap_remove(code: bytes, layout: Layout | None = None, gated: bool = False,
                      settings: tuple[float, float] | None = None) -> bytes:
    """`code` (the update's executable) where A removes the hunter's own armed trap within reach, with the game's trap
    setting and MH XX's balloon. `gated`: the walk's, the balloon's and its request's calls go through the gates of the
    START menu's options (interface/mod_settings/mod_options_stub.s), which make the game's own calls while the option
    is off. `settings`: the reach (load_settings by default)."""
    if not supports_trap_remove(code):
        raise CodeSpaceError("trap removal: a site of " + ", ".join(f"{at:#x}" for at in SITES) + " is not the "
                             "update's (another executable, or already patched)")
    layout = layout or load_layout()
    reach, height = load_settings() if settings is None else settings
    out = bytearray(code)
    layout.place(out, BLOCK)
    layout.place(out, DATA, trap_remove_data(reach, height))
    layout.reserve(out, STATE)

    def target(gate: str, entry: str) -> int:
        return layout.symbol(STUB, gate) if gated else layout.symbol(BLOCK, entry)

    layout.hook(out, EVALUATOR_CALL, target(GATE, ENTRY), original=call_word(), cond=COND_EQ)
    layout.hook(out, DECIDER_CALL, target(CUE_GATE, CUE), calls=DECIDER)
    layout.hook(out, FILL_CALL, target(FILL_GATE, FILL), calls=FILLER)
    layout.hook(out, SET_FRAME_JUMP, layout.symbol(BLOCK, FRAME), original=frame_word(), link=False)
    return bytes(out)


__all__ = ["BLOCK", "CUE", "CUE_GATE", "CUE_OFF", "DATA", "ENTRY", "EVALUATOR", "EVALUATOR_CALL", "FILL", "FILL_GATE",
           "FRAME", "GATE", "SITES", "STATE", "load_settings", "patch_trap_remove", "site_words",
           "supports_trap_remove", "trap_remove_data"]
