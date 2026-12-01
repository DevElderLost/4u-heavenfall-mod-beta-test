"""Motion lists (`rMotionList`, "LMT" version 67): which motions a monster has, and how long each runs.

Both games use version 67. A monster's archive holds its lists as `...\\mot\\emNNN_L` (MH Generations:
`emNNN_SS_L`; a small monster's is `emsNNN_SS_L`), and the engine plays motion `L << 8 | index`.
"""

import re
import struct
from dataclasses import dataclass

from core.game.files.arc.arc import Arc

TYPE_HASH = 0x76820D81
MAGIC = b"LMT\0"
VERSION = 67
HEADER = 8                   # magic, version u16, number of slots u16; then one u32 offset per slot
ENTRY = 0x40
NO_LOOP = -1
LIST_NAME = re.compile(r"\\mot\\ems?\d{3}(?:_\d{2})?_(\d+)$")


class MotionListError(ValueError):
    pass


@dataclass(frozen=True)
class Motion:
    number: int      # list << 8 | index, as the engine plays it
    frames: int
    loop: int        # the frame it loops back to; NO_LOOP when it plays once
    tracks: int

    def __str__(self) -> str:
        loop = "once" if self.loop == NO_LOOP else f"loop {self.loop}"
        return f"{self.number >> 8}.{self.number & 0xFF} {self.frames}f {loop}"


def parse_lmt(data: bytes, list_no: int) -> tuple[int, dict[int, Motion]]:
    """The number of slots, and the motions present by index (a slot of offset 0 is empty)."""
    if data[:4] != MAGIC:
        raise MotionListError("not a motion list")
    version, slots = struct.unpack_from("<HH", data, 4)
    if version != VERSION:
        raise MotionListError(f"motion list version {version}, this reader knows {VERSION}")
    motions = {}
    for index, offset in enumerate(struct.unpack_from(f"<{slots}I", data, HEADER)):
        if offset:
            if offset + ENTRY > len(data):
                raise MotionListError(f"motion {index} runs past the file")
            _, tracks, frames, loop = struct.unpack_from("<IIIi", data, offset)
            motions[index] = Motion(list_no << 8 | index, frames, loop, tracks)
    return slots, motions


def motion_lists(arc: Arc) -> dict[int, tuple[int, dict[int, Motion]]]:
    """An archive's motion lists by list number (from the name): slots and motions present."""
    lists = {}
    for entry in arc.entries:
        name = LIST_NAME.search(entry.name) if entry.type_hash == TYPE_HASH else None
        if name:
            list_no = int(name.group(1))
            if list_no in lists:
                raise MotionListError(f"two motion lists number {list_no}")
            lists[list_no] = parse_lmt(entry.data, list_no)
    return lists


def motions(lists: dict[int, tuple[int, dict[int, Motion]]]) -> dict[int, Motion]:
    """Every motion present, by motion number."""
    return {m.number: m for _, present in lists.values() for m in present.values()}
