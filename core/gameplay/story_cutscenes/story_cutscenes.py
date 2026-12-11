"""Village story cutscenes played together online: in a Caravan quest of a session whose every member's console has this
block (caravan_net's bit
STORY), a story cutscene's monster stays hidden until a member who has not seen the cutscene reaches its area; then
every member is moved there and the cutscene plays on every console at once, the members who had seen it watching
the finder's hunter. Alone or in a group, a story cutscene can be skipped while the START row skip_monster_intro is on
(the game's vote in a group).

The block `story_cutscenes` (story_cutscenes.c, the glue; story_machine.c, the state machine in plain C;
story_message.c, the message 0x4E; story_cutscenes_stub.s, the hooks' stubs) is reached from the sites below. No row
of its own: it comes with the Caravan's quests online (caravan_net, rows caravan_quests and seamless_coop). Run it
after patch_caravan_net(..., story=True), whose receive hook at 0x2497F0 it goes on to. Canonical (update) addresses;
the version maps carry the sites to the base games and MH4G, and the data block two of the game's offsets MH4G holds
elsewhere. No saved data and no id: a fixed game needs nothing of it.
"""

from __future__ import annotations

import json
import struct

from core.game.data.paths import CURATED_DIR
from core.game.executable import save_base, session
from core.game.executable.code_space import (
    BASE_ADDRESS, COND_NE, CodeSpaceError, Layout, bl_target, branch_word, load_layout,
)

BLOCK = "story_cutscenes"
DATA = "story_cutscenes_data"
STATE = "story_cutscenes_state"
DATA_SIZE = 16                      # story_cutscenes.c struct story_data
NO_OPTION = 0xFF                    # struct story_data's skip_option: the build has no START row
# The limits' unit: a 60th of a second, the unit of the game's frame time (game_main + 0x5C: 2.0 at 30 frames a
# second, 1.0 at 60) that story_cutscenes.c adds up, so a limit lasts its seconds at either frame rate
TIME_PER_SECOND = 60
LIMIT_MOST = 0x7FFF                 # the machine adds two limits (and doubles the safety one) in its u16 clock
CURATED = "story_cutscenes.json"
CARAVAN_NET_BLOCK = "caravan_net"
# The game's fields MH4G holds elsewhere (struct story_data's words; the rebase writes the version's own:
# session.note_version_data): gm's byte "an area change is being applied" (FUN_002b1a74: gm + 0x2C00 + 0x37C, MH4G's
# + 0x2D8) and S's type 0x13 flags (FUN_00242bb4: S + 0xAF00 + 0xA1, MH4G's 0xAA00 + 0x21)
APPLYING, VOTES = 0x2F7C, 0xAFA1
FIELDS_BY_VERSION = {"applying": {"jpn_base": 0x2ED8}, "votes": {"jpn_base": 0xAA21}}
APPLYING_AT, VOTES_AT = 8, 12        # their words in struct story_data

# The game's functions the sites call (FUN_ names), and the sites
INTRO_QUEUE = 0x1A0740              # FUN_001a0740(ev, quest): the Hall's intro cutscenes queued (0: none)
QUEUE = 0x19D208                    # FUN_0019d208(ev): the quest's cutscenes queued at the load
SEEN = 0xC1C278                     # FUN_00c1c278(save, event): the save's seen record
STAGE = 0x68AA90                    # FUN_0068aa90(sEnemy): the staging of sEnemy + 0x137C's slot
START_TEST = 0x1A2A5C               # FUN_001a2a5c(ev, slot entry): > 0, the slot's cutscene starts now
HUNTER = 0xAF9AB0                   # FUN_00af9ab0(sPlayer, n): sPlayer's hunter n
SOUND_READY = 0x30978C              # FUN_0030978c(sound): the event's sounds loaded
END = 0x1A0354                      # FUN_001a0354(ev): a cutscene's end
FRAME = 0x19DFB8                    # FUN_0019dfb8(ev): the event player's frame
PLAYING = 0x1A1FF8                  # FUN_001a1ff8(ev): an event plays (the monsters keep still)
ENTRY = 0x6C276C                    # FUN_006c276c(stage, area, 0, from, position, angle, door): the arrival's entry
WATCHED = 0xB08230                  # FUN_00b08230(hunter): his area is the watched one

QUEUE_BEGIN = 0x19D2E4              # FUN_0019d208: `bl FUN_001a0740`
SEEN_TAIL = 0x1A0274                # FUN_001a01b8: the Caravan's tail `b FUN_00c1c278`
QUEUE_END = 0x6AA304                # FUN_006aa2d0 (load state 2): `bl FUN_0019d208`
STAGE_LOAD = 0x68B2B8               # FUN_0068b29c (aQuest's load): `blne FUN_0068aa90`
STAGE_FRAME = 0x68F9E4              # sEnemy's frame: `blne FUN_0068aa90`
GATE = 0x1A0318                     # FUN_001a02f4: `bl FUN_001a2a5c`
ACTOR = 0x19E404                    # FUN_0019dfb8 state 2: `bl FUN_00af9ab0` (a hunter actor)
WEAPON = 0x1A1BB4                   # FUN_001a1b04: `bl FUN_00af9ab0` (hunter 0's weapon)
HOLD = 0x19E9D0                     # FUN_0019dfb8 state 3: `bl FUN_0030978c`
END_CALL = 0x19EB78                 # FUN_0019dfb8 state 5: `bl FUN_001a0354`
FRAME_CALLS = (0x65C1DC, 0x65CE9C)  # aQuest's two steps: `bl FUN_0019dfb8`
STILL = 0x94D2D0                    # FUN_0094d26c: `bl FUN_001a1ff8`
ARRIVAL = 0x2B33D4                  # FUN_002b3304: `bl FUN_006c276c`
DRAW = 0xB3C920                     # FUN_00b3c8e4: `bl FUN_00b08230`
RECEIVE = 0x2497F0                  # FUN_002497d4: the branch for the types 0x18 and up (caravan_net's hook)

# Each call: (its site, the game function it calls, the block's entry, its condition)
CALLS = (
    (QUEUE_BEGIN, INTRO_QUEUE, "story_queue_begin", None),
    (QUEUE_END, QUEUE, "story_queue_end", None),
    (STAGE_LOAD, STAGE, "story_stage", COND_NE),
    (STAGE_FRAME, STAGE, "story_stage", COND_NE),
    (GATE, START_TEST, "story_gate", None),
    (ACTOR, HUNTER, "story_actor_hook", None),
    (WEAPON, HUNTER, "story_actor_hook", None),
    (HOLD, SOUND_READY, "story_hold_hook", None),
    (END_CALL, END, "story_end", None),
    (FRAME_CALLS[0], FRAME, "story_frame", None),
    (FRAME_CALLS[1], FRAME, "story_frame", None),
    (STILL, PLAYING, "story_still_hook", None),
    (ARRIVAL, ENTRY, "story_entry", None),
    (DRAW, WATCHED, "story_draw_hook", None),
)


def limits(curated: dict | None = None) -> tuple[int, int]:
    """(stage wait, safety wait) in 60ths of a second, from curated story_cutscenes.json's seconds."""
    data = curated if curated is not None else json.loads((CURATED_DIR / CURATED).read_text(encoding="utf-8"))
    times = [round(data[key]["value"] * TIME_PER_SECOND) for key in ("stage_wait_seconds", "safety_wait_seconds")]
    for key, value in zip(("stage_wait_seconds", "safety_wait_seconds"), times):
        if not 1 <= value <= LIMIT_MOST:
            raise CodeSpaceError(f"{CURATED}: {key} gives {value} 60ths of a second (1 to {LIMIT_MOST})")
    return times[0], times[1]


def story_data(skip: int | None, curated: dict | None = None) -> bytes:
    """The block story_cutscenes_data (story_cutscenes.c struct story_data)."""
    stage, safety = limits(curated)
    return struct.pack("<BBHHHII", NO_OPTION if skip is None else skip, 0, stage, safety, 0, APPLYING, VOTES)


def _receive_hook(layout: Layout) -> int:
    found = layout.blocks.get(CARAVAN_NET_BLOCK)
    if found is None or "caravan_net_receive_hook" not in found.symbols:
        raise CodeSpaceError("story cutscenes: the layout has no caravan_net_receive_hook")
    return found.address + found.symbols["caravan_net_receive_hook"]


def supports_story_cutscenes(code: bytes, layout: Layout | None = None) -> bool:
    """Every call is the update's, the seen test's tail branches to FUN_00c1c278 and 0x2497F0 to caravan_net's hook
    (patch_caravan_net ran)."""
    layout = layout or load_layout()
    try:
        return (all(bl_target(code, at, cond if cond is not None else 0xE) == calls
                    for at, calls, _, cond in CALLS)
                and code[SEEN_TAIL - BASE_ADDRESS:SEEN_TAIL - BASE_ADDRESS + 4] == branch_word(SEEN_TAIL, SEEN)
                and code[RECEIVE - BASE_ADDRESS:RECEIVE - BASE_ADDRESS + 4] ==
                branch_word(RECEIVE, _receive_hook(layout)))
    except (CodeSpaceError, struct.error, IndexError, ValueError):
        return False


def patch_story_cutscenes(code: bytes, layout: Layout | None = None, skip: int | None = None,
                          curated: dict | None = None) -> bytes:
    """`code` (the update's executable, extended, after patch_caravan_net(..., story=True)) with story cutscenes played
    together online. `skip`: the START row skip_monster_intro's number when the build has the row (a story cutscene
    may then be skipped), else None. `curated`: story_cutscenes.json's contents (None: the file)."""
    layout = layout or load_layout()
    if not supports_story_cutscenes(code, layout):
        raise CodeSpaceError("story cutscenes: a call, the seen test's tail or the receive branch is not the update's "
                             "with caravan_net's hook (another executable, already patched, or caravan_net missing)")
    out = bytearray(code)
    save_base.place(out, layout)        # the hunter id of the message: the save's own cards (save_layout.h)
    layout.place(out, BLOCK)
    layout.place(out, DATA, story_data(skip, curated))
    for name, at in (("applying", APPLYING_AT), ("votes", VOTES_AT)):
        session.note_version_data(layout.address(DATA) + at, FIELDS_BY_VERSION[name])
    layout.reserve(out, STATE)
    function = lambda name: layout.symbol(BLOCK, name)    # noqa: E731
    for at, calls, entry, cond in CALLS:
        if cond is None:
            layout.hook(out, at, function(entry), calls=calls)
        else:
            layout.hook(out, at, function(entry), calls=calls, cond=cond)
    layout.hook(out, SEEN_TAIL, function("story_seen_tail"), link=False,
                original=bytes(code[SEEN_TAIL - BASE_ADDRESS:SEEN_TAIL - BASE_ADDRESS + 4]))
    layout.hook(out, RECEIVE, function("story_receive_hook"), link=False,
                original=bytes(code[RECEIVE - BASE_ADDRESS:RECEIVE - BASE_ADDRESS + 4]))
    return bytes(out)
