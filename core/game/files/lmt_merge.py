"""Put motions of one motion list (LMT, version 67) into the empty slots of another.

The repo's reader (motion_list.py) only reads; this writes, for what the Bubbleblight on the hunter needs: three of MH
Generations' hunter motions (`co_1` slots 0x4B-0x4D) in MH4U's `co_1`, whose slots are empty (bubble_fx.py).

A list is the header (magic, version, slot count, one u32 offset per slot), then one 0x40-byte entry per motion, then
one block per motion, in slot order, back to back: its track table (one 0x24-byte header per track), the 0x20-byte
"extremes" of the tracks that have them, the tracks' buffers, and its event table. The offsets inside a motion are
absolute (from the start of the file): the entry's track table (+0x00) and event table (+0x34), and each track
header's buffer (+0x0C) and extremes (+0x20). So a motion moves as a unit: `merge_motions` appends the source's
entry and block to the end of the target and rebases those offsets. The target's own bytes stay as they are but for
the slots' offsets in the header. The order of a motion's tracks is kept: MH4U's `co_1` has 44 different orders in
its 54 motions, so the engine finds a track by its bone, not by its place. (The last entry of MH4U's `co_1` is
packed 4 bytes into the first block, so its word +0x3C is not used; a carried entry keeps the source's.)

The event table is four groups of 0x48 bytes (a header of eight words' worth, then a (count, offset) pair), followed by
the groups' ranges, 8 bytes each (start frame, end frame); the four offsets of the pairs point into the table. In
MH4U's `co_1` the first word is 0 (two motions: 2), groups 0 and 1 hold the one range (0, frames) in every motion
and 34 of the 54 motions have no other range (32 of them with the first word 0). MH Generations' tables differ even
in the 47 motions that both games share: the first word is 2, 17 or 0x110002 and group 0 holds two ranges, such as
(1, 432) and (0, 1), forms that no MH4U motion has. So the default (EVENTS_MH4U) gives each carried motion MH4U's
plain form: the first word 0 and the range (0, frames) in each of the four groups. EVENTS_KEEP copies the source's
table and rebases its four offsets, for a move between two lists of one game.
"""

from __future__ import annotations

import dataclasses
import struct
from typing import Callable, Iterable

from core.game.files.motion_list import ENTRY, HEADER, MAGIC, VERSION, MotionListError

EVENTS_MH4U = "mh4u"        # MH4U's plain event table: (0, frames) in each group
EVENTS_KEEP = "keep"        # the source's table, its offsets rebased
EventTable = Callable[[int, int, int], bytes]   # (slot, frames, the table's file offset) -> a motion's own table

# ---- the entry (0x40 bytes; 16 words) ----
ENTRY_TRACKS, ENTRY_COUNT, ENTRY_FRAMES, ENTRY_LOOP, ENTRY_EVENTS = 0, 1, 2, 3, 13     # word indexes
ENTRY_FLAGS = 12            # word index: the motion's flags
ENTRY_WORDS = 16
# MH4U's loader (the update's 0x23E5E0 and 0x23E6AC) relocates an entry's track table, then its tracks' buffers and
# extremes unless the flags hold SHARED_TRACKS, and its event table's offsets unless they hold SHARED_EVENTS: a motion
# that uses another's tracks or events (MH XX's 131 uses 130's) has them relocated once, by the other. A carried motion
# always gets its own copies, so it never keeps these bits (B396)
SHARED_TRACKS, SHARED_EVENTS = 0x01000000, 0x02000000
# ---- a track header (0x24 bytes; 9 words) ----
TRACK = 0x24
TRACK_WORDS = 9
TRACK_SIZE, TRACK_BUFFER, TRACK_EXTREMES = 2, 3, 8       # word indexes: the buffer's size, its offset, the extremes'
EXTREMES = 0x20             # bytes of one track's extremes
ROOT_BONE, ROOT_TRACK, STATIC = 0xFF, 4, 1      # the root translation's track (bone byte 3, type byte 1); compression 1
# ---- the event table ----
GROUPS, GROUP_SIZE, GROUP_PAIR = 4, 0x48, 0x40      # groups, their size, the (count, offset) pair at the group's end
RANGES = GROUPS * GROUP_SIZE                        # where the ranges start
EVENTS_SIZE = RANGES + 8 * GROUPS                   # the plain table: one range per group
ALIGN = 16                  # entries start here; so, relative to a block's start, do the extremes and the buffers


@dataclasses.dataclass(frozen=True)
class Track:
    header: tuple[int, ...]     # the nine words, with the offsets (words 3 and 8) as 0
    buffer: bytes               # empty when the track has none
    extremes: bytes             # EXTREMES bytes, or empty


@dataclasses.dataclass(frozen=True)
class MotionData:
    """A motion as the file holds it, without the places: the entry's words but for the offsets, its tracks with their
    buffers and extremes, and the event table with its inner offsets relative to the table."""
    frames: int
    loop: int
    entry: tuple[int, ...]      # the 16 words, the offsets of the tracks and of the events as 0
    tracks: tuple[Track, ...]
    events: bytes


def _slot_offsets(data: bytes) -> tuple[int, ...]:
    if data[:4] != MAGIC:
        raise MotionListError("not a motion list")
    version, slots = struct.unpack_from("<HH", data, 4)
    if version != VERSION:
        raise MotionListError(f"motion list version {version}, this knows {VERSION}")
    return struct.unpack_from(f"<{slots}I", data, HEADER)


def slot_offsets(data: bytes) -> tuple[int, ...]:
    """The offset of each slot's entry in motion list `data` (0: an empty slot)."""
    return _slot_offsets(data)


def _entry(data: bytes, at: int) -> list[int]:
    if at < HEADER or at + ENTRY > len(data):
        raise MotionListError(f"an entry at {at:#x} runs past the file")
    return list(struct.unpack_from(f"<{ENTRY_WORDS}I", data, at))


def _block(data: bytes, offsets: tuple[int, ...], slot: int) -> tuple[list[int], int, int]:
    """(the entry's words, the block's start, the block's end) of `slot`: the block runs to the next motion's track
    table or entry (a merged list has an entry before each block it appended), or to the end of the file."""
    if slot >= len(offsets) or not offsets[slot]:
        raise MotionListError(f"slot {slot:#x} holds no motion")
    entry = _entry(data, offsets[slot])
    start = entry[ENTRY_TRACKS]
    later = [t for at in offsets if at for t in (at, _entry(data, at)[ENTRY_TRACKS]) if t > start]
    end = min(later + [len(data)])
    events, tables = entry[ENTRY_EVENTS], start + entry[ENTRY_COUNT] * TRACK
    if not tables <= events <= end:
        raise MotionListError(f"slot {slot:#x}: its event table is outside its block")
    return entry, start, end


def read_motion(data: bytes, slot: int) -> MotionData:
    """The motion of `slot`, checked: every offset inside its block (the track table, then the extremes and buffers,
    then the event table)."""
    offsets = _slot_offsets(data)
    entry, start, end = _block(data, offsets, slot)
    events = entry[ENTRY_EVENTS]
    tracks = []
    for index in range(entry[ENTRY_COUNT]):
        header = list(struct.unpack_from(f"<{TRACK_WORDS}I", data, start + TRACK * index))
        size, buffer, extremes = header[TRACK_SIZE], header[TRACK_BUFFER], header[TRACK_EXTREMES]
        if buffer and not (start <= buffer and buffer + size <= events):
            raise MotionListError(f"slot {slot:#x}: track {index}'s buffer is outside its block")
        if extremes and not start <= extremes <= events - EXTREMES:
            raise MotionListError(f"slot {slot:#x}: track {index}'s extremes are outside its block")
        header[TRACK_BUFFER] = header[TRACK_EXTREMES] = 0
        tracks.append(Track(tuple(header), data[buffer:buffer + size] if buffer else b"",
                            data[extremes:extremes + EXTREMES] if extremes else b""))
    end = _events_end(data, events, end)
    table = _rebased(data[events:end], events, end, -events)
    loop = struct.unpack_from("<i", data, offsets[slot] + 4 * ENTRY_LOOP)[0]
    entry[ENTRY_TRACKS] = entry[ENTRY_EVENTS] = 0
    return MotionData(entry[ENTRY_FRAMES], loop, tuple(entry), tuple(tracks), table)


def own_flags(flags: int) -> int:
    """An entry's `flags` for a motion that holds its own tracks and event table: without SHARED_TRACKS and
    SHARED_EVENTS, which would keep MH4U's loader from relocating them (B396)."""
    return flags & ~(SHARED_TRACKS | SHARED_EVENTS)


def mh4u_events(frames: int, at: int = 0) -> bytes:
    """MH4U's plain event table for a motion of `frames` frames: four groups of one range (0, frames). `at`: where
    the table will be in the file (its pairs hold the ranges' offsets from the file's start)."""
    out = bytearray(EVENTS_SIZE)
    for group in range(GROUPS):
        struct.pack_into("<II", out, group * GROUP_SIZE + GROUP_PAIR, 1, at + RANGES + 8 * group)
        struct.pack_into("<II", out, RANGES + 8 * group, 0, frames)
    return bytes(out)


def _events_end(data: bytes, events: int, end: int) -> int:
    """Where the event table at `events` ends: after its last range (a block's padding is not the table's). `end` is
    the block's; a table that does not look like the four groups is taken whole."""
    if events + EVENTS_SIZE > end:
        return end
    last = events + RANGES
    for group in range(GROUPS):
        count, at = struct.unpack_from("<II", data, events + group * GROUP_SIZE + GROUP_PAIR)
        if events <= at < end:
            last = max(last, at + 8 * count)
    return min(last, end)


def _rebased(table: bytes, low: int, high: int, delta: int) -> bytes:
    """`table` (the span [low, high) of its file) with every aligned word that points into the span moved by `delta`."""
    out = bytearray(table)
    for at in range(0, len(out) - 3, 4):
        value = struct.unpack_from("<I", out, at)[0]
        if low <= value < high:
            struct.pack_into("<I", out, at, value + delta)
    return bytes(out)


def _still_root(block: bytearray, count: int, base: int) -> None:
    """The root-translation track (bone 0xFF, track type 4) of the motion whose block is `block` (`count` tracks, the
    track table at 0, the buffers' and extremes' offsets absolute, `base` the file offset of the block's first byte)
    made static: MH4U's still root, such as the Snowman's struggle 0x33 has (compression 1, no buffer, no extremes, the
    vector (0, 0, 0, 1)), with the old buffer and extremes zeroed. The motion then plays in place."""
    for index in range(count):
        at = TRACK * index
        word = struct.unpack_from("<I", block, at)[0]
        if word >> 24 != ROOT_BONE or (word >> 8) & 0xFF != ROOT_TRACK:
            continue
        size = struct.unpack_from("<I", block, at + 4 * TRACK_SIZE)[0]
        buffer = struct.unpack_from("<I", block, at + 4 * TRACK_BUFFER)[0]
        extremes = struct.unpack_from("<I", block, at + 4 * TRACK_EXTREMES)[0]
        if buffer:
            block[buffer - base:buffer - base + size] = bytes(size)
        if extremes:
            block[extremes - base:extremes - base + EXTREMES] = bytes(EXTREMES)
        struct.pack_into(f"<{TRACK_WORDS}I", block, at, (word & 0xFFFFFF00) | STATIC, 0x3F800000, 0, 0, 0, 0, 0,
                         0x3F800000, 0)
        return
    raise MotionListError("a motion with no root-translation track cannot have a still root")


def _append_motion(out: bytearray, data: bytes, offsets: tuple[int, ...], slot: int, events: str | EventTable,
                   still_root: bool = False) -> int:
    """Append the motion of `slot` of `data` (entry, then block) to `out`; the offset of its new entry. `still_root`:
    its root-translation track static (_still_root)."""
    entry, start, end = _block(data, offsets, slot)
    read_motion(data, slot)                     # checks every offset
    old_events = entry[ENTRY_EVENTS]
    out.extend(bytes(-len(out) % ALIGN))
    entry_at = len(out)
    out.extend(bytes(ENTRY))
    out.extend(bytes((start - len(out)) % ALIGN))      # the block keeps its place modulo ALIGN (extremes, buffers)
    new_start = len(out)
    block = bytearray(data[start:old_events])
    for index in range(entry[ENTRY_COUNT]):
        for word in (TRACK_BUFFER, TRACK_EXTREMES):
            at = TRACK * index + 4 * word
            value = struct.unpack_from("<I", block, at)[0]
            if value:
                struct.pack_into("<I", block, at, value - start + new_start)
    if still_root:
        _still_root(block, entry[ENTRY_COUNT], new_start)
    out.extend(block)
    new_events = len(out)
    if events == EVENTS_MH4U:
        out.extend(mh4u_events(entry[ENTRY_FRAMES], new_events))
    elif events == EVENTS_KEEP:
        end = _events_end(data, old_events, end)
        out.extend(_rebased(data[old_events:end], old_events, end, new_events - old_events))
    elif callable(events):
        out.extend(events(slot, entry[ENTRY_FRAMES], new_events))
    else:
        raise ValueError(f"events {events!r}: {EVENTS_MH4U!r} or {EVENTS_KEEP!r}")
    entry[ENTRY_TRACKS], entry[ENTRY_EVENTS] = new_start, new_events
    entry[ENTRY_FLAGS] = own_flags(entry[ENTRY_FLAGS])
    struct.pack_into(f"<{ENTRY_WORDS}I", out, entry_at, *entry)
    return entry_at


def merge_motions(target: bytes, source: bytes, slots: Iterable[int], *, events: str | EventTable = EVENTS_MH4U,
                  still_root: Iterable[int] = ()) -> bytes:
    """`target` with the motions of `source`'s `slots` in the same slots of `target`, which must be empty. The new
    motions are appended after the target's last byte (entry, then block) and the header's offsets of the slots
    point at them; every other byte stays. `events`: EVENTS_MH4U (default) or EVENTS_KEEP, see the module, or a
    function (slot, frames, the table's file offset) -> the motion's event table, which goes where the others do.
    `still_root`: slots (among `slots`) whose root-translation track is made static, so the motion plays in place."""
    wanted = sorted(set(slots))
    still = set(still_root)
    if not still <= set(wanted):
        raise MotionListError(f"still root for {sorted(still - set(wanted))}: not among the slots merged")
    held, carried = _slot_offsets(target), _slot_offsets(source)
    for slot in wanted:
        if slot >= len(held):
            raise MotionListError(f"slot {slot:#x}: the target has {len(held)} slots")
        if held[slot]:
            raise MotionListError(f"slot {slot:#x} of the target is not empty")
        if slot >= len(carried) or not carried[slot]:
            raise MotionListError(f"slot {slot:#x} of the source holds no motion")
    out = bytearray(target)
    for slot in wanted:
        struct.pack_into("<I", out, HEADER + 4 * slot,
                         _append_motion(out, source, carried, slot, events, slot in still))
    return bytes(out)
