"""The Caravan's quests in the Hall online, unseen by players without the option: caravan_net.c tells the members which
bits each console has (message 0x4D: the
Caravan's quests visible, Multijugador total on), sends the Quest Board's messages of a post of such a quest only to
the members with the bits (a state-0 kind 4 to the others in place of a kind 4 or a departure) and clears the ticket of
such a quest in the hall messages to the others; in a group, a player who chose no set of a quest's own gear (the
Caravan's training quests) wears its first (B597). This patcher places its blocks and points the sites at them.

It goes on top of Layered Gear's hooks at 0x2466D4 and 0x2497F0 and seamless co-op's at 0x2C6F34 and 0x2C7050 when the
build has them (the block calls theirs): run it after patch_layered_equipment, patch_mod_options and
patch_caravan_hall. Canonical (update) addresses; the version maps carry the sites to the base games and MH4G. No
saved data and no id: a fixed game needs nothing of it.
"""

from __future__ import annotations

import struct

from core.game.executable import save_base
from core.game.executable.code_space import (
    BASE_ADDRESS, COND_NE, CodeSpaceError, Layout, bl_target, branch_word, load_layout,
)
from core.gameplay.difficulty.data import load_tuning
from core.gameplay.expedition_post.expedition_post import QUEST_IDS

EXPEDITION_FIRST, EXPEDITION_LAST = min(QUEST_IDS), max(QUEST_IDS)

BLOCK = "caravan_net"
DATA = "caravan_net_data"
STATE = "caravan_net_state"
DATA_SIZE = 40                      # caravan_net.c struct caravan_net_data
FILTERS = 4

# caravan_net.h: the bits a member announces
VISIBLE = 0x01                      # the Caravan's quests in the Hall on, and the console's quest list holds them
SEAMLESS = 0x02                     # Multijugador total (the row seamless_coop) on
STORY = 0x04                        # story cutscenes together (gameplay/story_cutscenes/), Caravan quests online on
# The posts a member sees only with bits, beside the Caravan's own (1 to the curated caravan_hall max_quest, VISIBLE):
# (first quest id, last quest id, bits). The Everwood's three expeditions posted as quests
# (gameplay/expedition_post/expedition_post.py QUEST_IDS) need Multijugador total: the post goes through the board's
# own send like any other, with a longer message
QUEST_FILTERS: list[tuple[int, int, int]] = [(EXPEDITION_FIRST, EXPEDITION_LAST, SEAMLESS)]

# caravan_net.c PART_*: what else the build has (PART_STORY: story cutscenes together, patched after this block;
# PART_EXPEDITIONS: the Hall's list takes the posted expeditions' quests, so SEAMLESS waits for a list holding them)
PART_CARAVAN, PART_SEAMLESS, PART_LAYERED, PART_STORY, PART_EXPEDITIONS = 0x01, 0x02, 0x04, 0x08, 0x10

NET_SEND = 0xBB4A44                 # FUN_00bb4a44(net, buffer, size, dest, flags, channel)
# The Quest Board's sends that can carry the sender's own record: kind 4 (the hello's answer), 6 (post), 7 (cancel), 8
# (departure), 9 (a member gone too), 0x11 (a
# member left the post), 0x1D (back), and the owner's answers and notices of a join, a ready, a leave and a cancel
BOARD_SENDS = (0x236FC4, 0x23A664, 0x23AB34, 0x23A1D0, 0x238258, 0x236AA8, 0x23A984, 0x237904, 0x2379F0, 0x238680,
               0x238758, 0x238B80, 0x238C58, 0x238FC0, 0x239098, 0x239580, 0x23973C)
# The session's frame: `blne FUN_00236398` (the board's frame, while the session has a board)
TICK = 0x24A754
BOARD_UPDATE = 0x236398
# The sends of a hunter message with the ticket's word: site -> (the game's callee, the block's function, seamless
# co-op's function there when the build has it)
TICKETS = {
    0x2C6F34: (0x2466F8, "caravan_net_ticket_motion", "seamless_motion_send"),     # FUN_002c6df4, kind 1
    0x2C72C0: (0x2466F8, "caravan_net_ticket_resync", None),                      # FUN_002c719c, kind 0xE
    0x2C7050: (0x244B10, "caravan_net_ticket_position", "seamless_position_send"),  # FUN_002c6f48, kind 2
}
SEAMLESS_BLOCK = "seamless_coop"
# The session's join request or answer to one member (FUN_002463d8: `bl FUN_0024a2a8`), and the dispatcher's way out
# for the types 0x18 and up (FUN_002497d4: `b 0x2498A0`); Layered Gear's hooks there when the build has it
ANSWER, ANSWER_CALLEE = 0x2466D4, 0x24A2A8
RECEIVE, RECEIVE_DONE = 0x2497F0, 0x2498A0
LAYERED_BLOCK = "layered_selector"
CARAVAN_LIST = "caravan_hall_list"
# FUN_002b3664 (a quest player's info)'s `bl FUN_00248a20` (the player's chosen set of the quest's own gear): a player
# who chose none wears the first set (the Caravan's training quests played together)
MEMBER_SET, CHOSEN_SET = 0x2B382C, 0x248A20


def _symbol(layout: Layout, block: str, name: str) -> int | None:
    found = layout.blocks.get(block)
    return found.address + found.symbols[name] if found is not None and name in found.symbols else None


def _layered(code: bytes, layout: Layout) -> bool:
    """Layered Gear's hooks hold 0x2466D4 and 0x2497F0 (both, or neither: else CodeSpaceError)."""
    answer = bl_target(code, ANSWER) == _symbol(layout, LAYERED_BLOCK, "layered_net_answer")
    hook = _symbol(layout, LAYERED_BLOCK, "layered_net_receive_hook")
    receive = hook is not None and code[RECEIVE - BASE_ADDRESS:RECEIVE - BASE_ADDRESS + 4] == branch_word(RECEIVE, hook)
    if answer != receive:
        raise CodeSpaceError("Layered Gear holds only one of 0x2466D4 and 0x2497F0")
    return answer


def _seamless(code: bytes, layout: Layout) -> bool:
    """Seamless co-op's hooks hold the ticket sites it shares (all of them, or none: else CodeSpaceError)."""
    held = [bl_target(code, at) == _symbol(layout, SEAMLESS_BLOCK, theirs)
            for at, (_, _, theirs) in TICKETS.items() if theirs]
    if any(held) != all(held):
        raise CodeSpaceError("seamless co-op holds only some of the ticket sites")
    return all(held)


def seamless_in(code: bytes, layout: Layout | None = None) -> bool:
    """The build has seamless co-op (Multijugador total): its hooks hold the ticket sites."""
    try:
        return _seamless(code, layout or load_layout())
    except (CodeSpaceError, struct.error):
        return False


def supports_caravan_net(code: bytes, layout: Layout | None = None) -> bool:
    """Every site holds the update's call or branch, or the hook Layered Gear or seamless co-op put there."""
    layout = layout or load_layout()
    try:
        _layered(code, layout)
        seamless = _seamless(code, layout)
        ok = all(bl_target(code, at) == NET_SEND for at in BOARD_SENDS)
        ok = ok and bl_target(code, TICK, COND_NE) == BOARD_UPDATE and bl_target(code, MEMBER_SET) == CHOSEN_SET
        ok = ok and all(bl_target(code, at) == (_symbol(layout, SEAMLESS_BLOCK, theirs) if seamless and theirs else
                                                 callee) for at, (callee, _, theirs) in TICKETS.items())
        return ok and (_layered(code, layout) or (bl_target(code, ANSWER) == ANSWER_CALLEE and
                                                 code[RECEIVE - BASE_ADDRESS:RECEIVE - BASE_ADDRESS + 4] ==
                                                 branch_word(RECEIVE, RECEIVE_DONE)))
    except (CodeSpaceError, struct.error):
        return False


def quest_filters(curated: dict | None = None) -> list[tuple[int, int, int]]:
    """The Caravan's quests (1 to curated difficulty.json caravan_hall max_quest, VISIBLE), then QUEST_FILTERS."""
    last = (curated or load_tuning())["caravan_hall"]["max_quest"]
    return [(1, last, VISIBLE), *QUEST_FILTERS]


def net_data(parts: int, list_room: int, filters: list[tuple[int, int, int]] | None = None) -> bytes:
    """The block caravan_net_data (caravan_net.c struct caravan_net_data)."""
    rows = quest_filters() if filters is None else filters
    if len(rows) > FILTERS:
        raise CodeSpaceError(f"{DATA}: {len(rows)} quest filters for {FILTERS}")
    caravan_last = next((last for first, last, bits in rows if bits & VISIBLE and first == 1), 0)
    out = struct.pack("<BBHHH", parts, len(rows), list_room, caravan_last, 0)
    for first, last, bits in rows:
        out += struct.pack("<HHB3x", first, last, bits)
    out = out.ljust(DATA_SIZE, b"\0")
    if len(out) != DATA_SIZE:
        raise CodeSpaceError(f"{DATA}: {len(out)} bytes for {DATA_SIZE}")
    return out


def patch_caravan_net(code: bytes, layout: Layout | None = None, caravan: bool = True, story: bool = False,
                      expeditions: bool = False) -> bytes:
    """`code` (the update's executable, extended, after Layered Gear, Mod Settings and the Caravan's quests in the Hall)
    with the Caravan's network part. `caravan`: the build has the Caravan's quests in the Hall (caravan_hall_data
    placed); `story`: story cutscenes together come next (gameplay/story_cutscenes/story_cutscenes.py: this block
    announces their bit); `expeditions`: the build posts the Everwood's expeditions as quests (caravan_hall_data placed
    with them: SEAMLESS is announced only while the quest list holds them, B589); Multijugador total and Layered Gear
    are found at their hooks."""
    layout = layout or load_layout()
    if not supports_caravan_net(code, layout):
        raise CodeSpaceError("the Caravan's network part: a Quest Board send, the board's frame, a ticket's send or "
                             "the session's join or receive is not the update's (another executable, or already "
                             "patched)")
    out = bytearray(code)
    layered, seamless = _layered(code, layout), _seamless(code, layout)
    parts = (PART_CARAVAN if caravan else 0) | (PART_SEAMLESS if seamless else 0) | (PART_LAYERED if layered else 0) \
        | (PART_STORY if story else 0) | (PART_EXPEDITIONS if expeditions else 0)
    save_base.place(out, layout)        # the hunter id of the message: the save's own cards (save_layout.h)
    layout.place(out, BLOCK)
    layout.place(out, DATA, net_data(parts, len(layout.block(CARAVAN_LIST).data) // 2))
    layout.reserve(out, STATE)
    function = lambda name: layout.symbol(BLOCK, name)    # noqa: E731
    for at in BOARD_SENDS:
        layout.hook(out, at, function("caravan_net_board_send"), calls=NET_SEND)
    layout.hook(out, TICK, function("caravan_net_tick"), calls=BOARD_UPDATE, cond=COND_NE)
    for at, (callee, name, theirs) in TICKETS.items():
        layout.hook(out, at, function(name),
                    calls=layout.symbol(SEAMLESS_BLOCK, theirs) if seamless and theirs else callee)
    layout.hook(out, ANSWER, function("caravan_net_answer"),
                calls=layout.symbol(LAYERED_BLOCK, "layered_net_answer") if layered else ANSWER_CALLEE)
    layout.hook(out, RECEIVE, function("caravan_net_receive_hook"), link=False,
                original=bytes(code[RECEIVE - BASE_ADDRESS:RECEIVE - BASE_ADDRESS + 4]))
    layout.hook(out, MEMBER_SET, function("caravan_net_member_set"), calls=CHOSEN_SET)
    return bytes(out)
