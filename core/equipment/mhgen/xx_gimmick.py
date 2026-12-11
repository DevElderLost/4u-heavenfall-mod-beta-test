"""MH XX's gimmick motions for the pack's weapons whose gimmick type MH4U has no motions for (docs/equipment/
layered_equipment.md, "XX's models no piece wears"; the research).

MH XX keeps one motion list per weapon class and gimmick type, `arc/weapon/wNN/gTT.arc` (TT the type in decimal, the
`pwl` record's byte 0; the Lance and the Dual Blades a list per side, `wNN_L` / `wNN_R`), its slots numbered as the
hunter's own weapon motions: the weapon plays the slot the hunter plays, at the hunter's frame. A list is converted
whole (every slot it has, at the same number; lmt_merge with MH4U's plain event tables) and carried in the weapon's own
archive under a path of ours, which the executable's code asks for by name.

The executable's side (xx_gimmick.c) reads `table`: each such model's lists' paths per sub-model (the side's list on
sub-model 0 for L, 1 for R) and XX's per-kind code as rule rows, from core/game/data/curated/xx_gimmick_rules.json
(its description says the format).

Six of them also switch mesh groups by weapon state: XX's
`arc/player/com/com.arc` holds, per class and display type (a `pwl` record's byte 4), the records of each state
(`display_records`); the table carries them per model, with the type's refinements from the same curated file.
"""

from __future__ import annotations

import json
import re
import struct
from collections.abc import Mapping, Sequence
from functools import cache
from pathlib import Path
from typing import NamedTuple

from core.game.data.paths import CURATED_DIR
from core.game.files.arc import parse_arc
from core.game.files import lmt_merge
from core.game.files.motion_list import HEADER, MAGIC, VERSION, MotionListError

GIMMICK_ARC = "arc/weapon/{folder}/g{type:02d}.arc"     # XX's list of a class and type (type in decimal)
TYPE_BYTE = 0                                            # the type: a `pwl` record's byte 0 (tables.GIMMICK)
SIDES = {"lan": ("L",), "sou": ("L", "R")}               # classes whose lists are per side (the others: one)
MOTION_LIST = 0x76820D81                                 # rMotionList
OUR_PATH = "weapon\\{cls}\\mot\\xxg{model:03d}{side}"    # the converted list in the model's archive (MH4U's class)
RULES_FILE = CURATED_DIR / "xx_gimmick_rules.json"

# xx_gimmick.c's table (`table`): a head (the model rows' count, then the offsets of the rule rows, the motions' bytes,
# the class sets and the fix rows, 0), the model rows, the rule rows, the fix rows, the display blocks, the motions, a
# class' sets (exclude, clamp: a bit per slot) per equipment class, the paths (NUL-ended). Offsets are from the table's
# start; everything before the motions stays 4-aligned.
HEAD = struct.Struct("<6H")
# class, XX type, model, path per sub-model, first rule, rule count, its display block (0: none), 0
MODEL_ROW = struct.Struct("<BBHHHHHHH")
# layer, sub, slot, when, charge, flags, the motions' count, 0, the motions' offset, from, below, 0
RULE_ROW = struct.Struct("<8BHhhH")
# A display block: the groups its records name (a bit per group), the records' count, the sub-models they run on, the
# part type of its animations, the fix rows' count, the first fix row, 0; then its records: state, anim (-1 none),
# the groups drawn, those not drawn.
DISPLAY = struct.Struct("<IBBBBHH")
DISPLAY_ROW = struct.Struct("<BxhII")
# A fix row: the states it needs on, those it turns on, off, the motions' offset, their count, flags, the frame
# bound, the state per charge level (NO_STATE: none), 0.
FIX_ROW = struct.Struct("<IIIHBBh4BH")
SUBS = 2
SLOTS = 256                                    # a motion list's slots (a hunter's motion: list << 8 | slot)
SET = SLOTS // 8                               # a bit per slot
NO_SLOT = 0xFF                                 # a CLEAR or KEEP row's slot, which the executable does not read
NO_LOWER, NO_UPPER = -0x8000, 0x7FFF
CODE_LAYERS = (2, 3)
CHARGES = 4                                    # the hammer's charge levels 0-3
CONDITIONS = {"drawn": 0x01, "sheathed": 0x02, "charging": 0x04, "cooling": 0x08, "clip_empty": 0x10,
              "clip_loaded": 0x20}
UNSYNCED = {"charging", "cooling", "clip_empty", "clip_loaded"}   # what MH4U sends no other console
SYNC, CLEAR, KEEP, AFTER, LOCAL = 0x01, 0x02, 0x04, 0x08, 0x10
GROUP_KEYS = {"types", "except_types", "layer", "sub", "local", "description", "rows"}
ROW_KEYS = {"motions", "from", "after", "below", "when", "by_charge", "play", "clear", "keep", "sync", "description"}

# XX's display states
DISPLAY_ARC = "arc/player/com/com.arc"
DISPLAY_FILE = 0x233A2C4D                      # rPlayerGimmickType
DISPLAY_NAME = re.compile(r"weapon\\(w\d\d)\\pwl\\pl_\1_g(\d\d)$")   # wNN, the display type in decimal
DISPLAY_HEAD = struct.Struct("<II")            # version, the records' count
DISPLAY_RECORD = struct.Struct("<Iii4b4b")     # state, anim (-1 none), -1, 4 groups drawn, 4 not (-1 none)
DISPLAY_BYTE = 4                               # the display type: a `pwl` record's byte 4 (0: the class's own)
DISPLAY_STATES = 32                            # states and groups the executable's words hold (a bit each)
DISPLAY_GROUPS = 32
# The classes whose two weapon objects both run the records (XX's FUN_00a2d2d8 for the Gunlance's kinds 0xC and 0xD,
# FUN_00a2e1d4 for the Dual Blades' 0x10 and 0x11); the others, sub-model 0 only.
DISPLAY_SUBS = {"gun": 2, "sou": 2}
PART_TYPES = {"swo": 2}                        # the material part type the records animate (FUN_00a26bac: 2), else 8
PART_TYPE = 8
SHEATHED, DRAWN = 0, 1                         # XX's states 0 and 1, applied first: drawn, then sheathed (the helpers)
NO_STATE = 0xFF
FIX_THROUGH, FIX_OFF_BACK = 0x01, 0x02
DISPLAY_GROUP_KEYS = {"types", "description", "rows"}
FIX_KEYS = {"motions", "below", "through", "while", "off_back", "on", "off", "by_charge", "description"}


class Rule(NamedTuple):
    """A rule row as xx_gimmick.c reads it: on code layer `layer` of sub-model `sub`, the first row matching plays
    `slot` (NO_SLOT for CLEAR and KEEP). `when`: CONDITIONS bits all true; `charge`: a bit per charge level (0 any);
    `motions`: the hunter's weapon-list slots (none: any); the hunter's frame from `start` (exclusive with AFTER) to
    `below`."""
    layer: int
    sub: int
    slot: int
    when: int
    charge: int
    flags: int
    motions: tuple[int, ...]
    start: int
    below: int


class Display(NamedTuple):
    """A record of XX's display states (rPlayerGimmickType): when `state` turns on, material animation `anim` (-1:
    none) starts on the class's parts, then mesh groups `shown` are drawn and `hidden` are not."""
    state: int
    anim: int
    shown: tuple[int, ...]
    hidden: tuple[int, ...]


class Fix(NamedTuple):
    """A fix row as xx_gimmick.c reads it (a display type's refinement of the states, XX's helpers by type): with
    every state of `when` on, the hunter on one of `motions` (none: any) at a frame below `below` (at or below with
    FIX_THROUGH), the weapon off the back with FIX_OFF_BACK, the states of `off` go off and those of `on` on, and
    `by_charge[level]` (NO_STATE: none) for the hammer's charge level."""
    when: int
    on: int
    off: int
    motions: tuple[int, ...]
    below: int
    flags: int
    by_charge: tuple[int, ...]


def display_records(data: bytes) -> tuple[Display, ...]:
    """The records of rPlayerGimmickType file `data` that name a group or an animation, in the file's order; of a
    state's records only the first counts (XX's FUN_00a28b5c applies the first record of the state)."""
    count = DISPLAY_HEAD.unpack_from(data)[1]
    if DISPLAY_HEAD.size + DISPLAY_RECORD.size * count > len(data):
        raise ValueError(f"{count} display records run past the file")
    out, seen = [], set()
    for i in range(count):
        state, anim, _, *groups = DISPLAY_RECORD.unpack_from(data, DISPLAY_HEAD.size + DISPLAY_RECORD.size * i)
        shown, hidden = (tuple(g for g in part if g >= 0) for part in (groups[:4], groups[4:]))
        if state not in seen and (anim >= 0 or shown or hidden):
            out.append(Display(state, anim, shown, hidden))
        seen.add(state)
    return tuple(out)


def xx_displays(xx) -> dict[tuple[str, int], tuple[Display, ...]]:
    """(class folder wNN, display type) -> its records (display_records), of every file of MH XX's DISPLAY_ARC in its
    RomFS `xx`; empty when XX has no such archive."""
    if not xx.exists(DISPLAY_ARC):
        return {}
    out = {}
    for entry in parse_arc(xx.read(DISPLAY_ARC)).entries:
        match = DISPLAY_NAME.search(entry.name)
        if entry.type_hash == DISPLAY_FILE and match:
            out[(match.group(1), int(match.group(2)))] = display_records(entry.data)
    return out


def empty_list(slots: int) -> bytes:
    """A motion list (LMT v67) of `slots` empty slots."""
    if not 0 < slots <= 0xFFFF:
        raise MotionListError(f"a list of {slots} slots")
    return MAGIC + struct.pack("<HH", VERSION, slots) + bytes(4 * slots)


def used_slots(data: bytes) -> list[int]:
    """The slots of motion list `data` that hold a motion."""
    if data[:4] != MAGIC:
        raise MotionListError("not a motion list")
    count = struct.unpack_from("<H", data, 6)[0]
    return [slot for slot, at in enumerate(struct.unpack_from(f"<{count}I", data, HEADER)) if at]


def _align(out: bytearray) -> None:
    out.extend(bytes(-len(out) % lmt_merge.ALIGN))


def _carry(out: bytearray, data: bytes, at: int) -> int:
    """Append the motion whose entry is at `at` of `data` to `out`, piece by piece (XX's lists keep the track tables,
    the buffers and the event tables of their motions in separate places, not one block per motion): its entry, its
    track table, each track's extremes and buffer (16-aligned), then MH4U's plain event table. Returns the new entry's
    offset."""
    entry = list(struct.unpack_from(f"<{lmt_merge.ENTRY_WORDS}I", data, at))
    tracks, count = entry[lmt_merge.ENTRY_TRACKS], entry[lmt_merge.ENTRY_COUNT]
    if tracks + count * lmt_merge.TRACK > len(data):
        raise MotionListError(f"a track table at {tracks:#x} runs past the list")
    _align(out)
    entry_at = len(out)
    out.extend(bytes(lmt_merge.ENTRY))
    _align(out)
    table_at = len(out)
    headers = [list(struct.unpack_from(f"<{lmt_merge.TRACK_WORDS}I", data, tracks + lmt_merge.TRACK * i))
               for i in range(count)]
    out.extend(bytes(lmt_merge.TRACK * count))
    for header in headers:
        size, buffer, extremes = (header[lmt_merge.TRACK_SIZE], header[lmt_merge.TRACK_BUFFER],
                                  header[lmt_merge.TRACK_EXTREMES])
        if extremes:
            if extremes + lmt_merge.EXTREMES > len(data):
                raise MotionListError(f"extremes at {extremes:#x} run past the list")
            _align(out)
            header[lmt_merge.TRACK_EXTREMES] = len(out)
            out.extend(data[extremes:extremes + lmt_merge.EXTREMES])
        if buffer:
            if buffer + size > len(data):
                raise MotionListError(f"a buffer at {buffer:#x} runs past the list")
            _align(out)
            header[lmt_merge.TRACK_BUFFER] = len(out)
            out.extend(data[buffer:buffer + size])
    for i, header in enumerate(headers):
        struct.pack_into(f"<{lmt_merge.TRACK_WORDS}I", out, table_at + lmt_merge.TRACK * i, *header)
    _align(out)
    events_at = len(out)
    out.extend(lmt_merge.mh4u_events(entry[lmt_merge.ENTRY_FRAMES], events_at))
    entry[lmt_merge.ENTRY_TRACKS], entry[lmt_merge.ENTRY_EVENTS] = table_at, events_at
    entry[lmt_merge.ENTRY_FLAGS] = lmt_merge.own_flags(entry[lmt_merge.ENTRY_FLAGS])    # its own copies (B396)
    struct.pack_into(f"<{lmt_merge.ENTRY_WORDS}I", out, entry_at, *entry)
    return entry_at


def converted(data: bytes) -> bytes:
    """XX's motion list `data` as MH4U plays it: every motion at its slot, in a list of as many slots, each motion's
    pieces copied as they are (tracks, extremes, buffers) with MH4U's plain event table (lmt_merge.mh4u_events)."""
    if data[:4] != MAGIC or struct.unpack_from("<H", data, 4)[0] != VERSION:
        raise MotionListError("not a motion list of version 67")
    slots = struct.unpack_from("<H", data, 6)[0]
    offsets = struct.unpack_from(f"<{slots}I", data, HEADER)
    out = bytearray(empty_list(slots))
    for slot, at in enumerate(offsets):
        if at:
            struct.pack_into("<I", out, HEADER + 4 * slot, _carry(out, data, at))
    return bytes(out)


def _side_of(name: str, folder: str) -> str | None:
    """The side of an entry of a gimmick archive: "" for a class's one list, "L" / "R" for a side's, None for the
    lists the hunter's other styles play (`_sa_`), which MH4U's hunter never plays."""
    tail = name.rsplit("\\", 1)[-1]
    if "_sa_" in tail:
        return None
    for side in ("L", "R"):
        if tail.startswith(f"wg{folder[1:]}_{side}_"):
            return side
    return ""


def xx_lists(xx, folder: str, gimmick: int) -> dict[str, bytes]:
    """The converted lists of class folder `folder` (wNN) and type `gimmick` in MH XX's RomFS `xx`: side ("" or "L" /
    "R") -> list. Empty when XX has no such archive or list (a type whose code plays no list)."""
    path = GIMMICK_ARC.format(folder=folder, type=gimmick)
    if not xx.exists(path):
        return {}
    out = {}
    for entry in parse_arc(xx.read(path)).entries:
        side = _side_of(entry.name, folder)
        if entry.type_hash == MOTION_LIST and side is not None and used_slots(entry.data):
            out[side] = converted(entry.data)
    return out


def our_path(cls: str, model: int, side: str = "") -> str:
    """The path of a model's converted list in its archive: `cls` MH4U's class name (equipment_pack's slot)."""
    return OUR_PATH.format(cls=cls, model=model, side=f"_{side}" if side else "")


def gimmick_types(records: Mapping[str, list[bytes]], wanted: Mapping[str, set[int]]) -> dict[tuple[str, int], int]:
    """(class, XX model) -> its gimmick type, for the models of `wanted` (class -> models) that `records` (XX's `pwl`
    records per class, tables.pwl_records) holds."""
    return {(cls, model): records[cls][model][TYPE_BYTE] for cls, models in wanted.items() for model in models
            if model < len(records.get(cls, ()))}


@cache
def _rules_file(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_rules(path: Path = RULES_FILE) -> dict:
    """The curated rules (the format: the file's description)."""
    return _rules_file(path)


def _slot(value, what: str) -> int:
    slot = int(value, 0) if isinstance(value, str) else value
    if not isinstance(slot, int) or not 0 <= slot < SLOTS:
        raise ValueError(f"{what}: {value!r} is no slot (0-255)")
    return slot


def _frame(value, what: str) -> int:
    if not isinstance(value, int) or not NO_LOWER < value < NO_UPPER:
        raise ValueError(f"{what}: {value!r} is no frame")
    return value


def _rows(group: dict, layer: int, sub: int, local: bool, where: str) -> list[Rule]:
    out = []
    for i, row in enumerate(group["rows"]):
        what = f"{where} row {i}"
        if set(row) - ROW_KEYS:
            raise ValueError(f"{what}: unknown keys {sorted(set(row) - ROW_KEYS)}")
        outcomes = [key for key in ("play", "by_charge", "clear", "keep") if key in row]
        if len(outcomes) != 1 or row.get("sync") and outcomes[0] not in ("play", "by_charge"):
            raise ValueError(f"{what}: one of play, by_charge, clear, keep (sync only with a slot)")
        if "from" in row and "after" in row:
            raise ValueError(f"{what}: from or after, not both")
        when = 0
        for word in row.get("when", ()):
            if word not in CONDITIONS:
                raise ValueError(f"{what}: unknown condition {word!r}")
            when |= CONDITIONS[word]
        flags = (SYNC if row.get("sync") else 0) | (CLEAR if row.get("clear") else 0) | \
            (KEEP if row.get("keep") else 0) | (AFTER if "after" in row else 0)
        if local or UNSYNCED & set(row.get("when", ())):
            flags |= LOCAL
        motions = tuple(_slot(m, what) for m in row.get("motions", ()))
        start = _frame(row["after"], what) if "after" in row else _frame(row["from"], what) if "from" in row \
            else NO_LOWER
        below = _frame(row["below"], what) if "below" in row else NO_UPPER
        if "by_charge" in row:
            slots: dict[int, int] = {}                 # slot -> its levels, in the order the file names them
            for level, value in row["by_charge"].items():
                if not 0 <= int(level) < CHARGES:
                    raise ValueError(f"{what}: charge level {level!r}")
                slot = _slot(value, what)
                slots[slot] = slots.get(slot, 0) | 1 << int(level)
            out += [Rule(layer, sub, slot, when, charge, flags, motions, start, below)
                    for slot, charge in slots.items()]
        else:
            slot = _slot(row["play"], what) if "play" in row else NO_SLOT
            out.append(Rule(layer, sub, slot, when, 0, flags, motions, start, below))
    return out


def rule_rows(rules: dict, cls: str, gimmick: int) -> list[Rule]:
    """The rule rows of a model of class `cls` (MH4U's name) and XX gimmick type `gimmick`: the rows of every group of
    the class for that type, in the file's order."""
    out = []
    for g, group in enumerate(rules.get("classes", {}).get(cls, {}).get("rules", ())):
        where = f"{cls} group {g}"
        if set(group) - GROUP_KEYS:
            raise ValueError(f"{where}: unknown keys {sorted(set(group) - GROUP_KEYS)}")
        if group.get("layer") not in CODE_LAYERS or group.get("sub", 0) not in range(SUBS):
            raise ValueError(f"{where}: layer {group.get('layer')!r} (2 or 3), sub {group.get('sub')!r} (0 or 1)")
        rows = _rows(group, group["layer"], group.get("sub", 0), bool(group.get("local")), where)
        if gimmick in group.get("types", (gimmick,)) and gimmick not in group.get("except_types", ()):
            out += rows
    return out


def _states(values, what: str) -> int:
    mask = 0
    for value in values:
        if not isinstance(value, int) or not 0 <= value < DISPLAY_STATES:
            raise ValueError(f"{what}: {value!r} is no display state (0-{DISPLAY_STATES - 1})")
        mask |= 1 << value
    return mask


def _fix(row: dict, what: str) -> Fix:
    if set(row) - FIX_KEYS:
        raise ValueError(f"{what}: unknown keys {sorted(set(row) - FIX_KEYS)}")
    if "below" in row and "through" in row:
        raise ValueError(f"{what}: below or through, not both")
    by_charge = [NO_STATE] * CHARGES
    for level, state in row.get("by_charge", {}).items():
        if not 0 <= int(level) < CHARGES:
            raise ValueError(f"{what}: charge level {level!r}")
        _states([state], what)
        by_charge[int(level)] = state
    flags = (FIX_THROUGH if "through" in row else 0) | (FIX_OFF_BACK if row.get("off_back") else 0)
    bound = _frame(row["through"], what) if "through" in row else _frame(row["below"], what) if "below" in row \
        else NO_UPPER
    return Fix(_states(row.get("while", ()), what), _states(row.get("on", ()), what),
               _states(row.get("off", ()), what), tuple(_slot(m, what) for m in row.get("motions", ())), bound, flags,
               tuple(by_charge))


def fix_rows(rules: dict, cls: str, display: int) -> list[Fix]:
    """The fix rows of a model of class `cls` (MH4U's name) and XX display type `display`: the rows of every display
    group of the class listing that type, in the file's order."""
    out = []
    for g, group in enumerate(rules.get("classes", {}).get(cls, {}).get("display", ())):
        where = f"{cls} display group {g}"
        if set(group) - DISPLAY_GROUP_KEYS or "types" not in group:
            raise ValueError(f"{where}: keys {sorted(group)} (types and rows)")
        rows = [_fix(row, f"{where} row {i}") for i, row in enumerate(group["rows"])]
        if display in group["types"]:
            out += rows
    return out


def _groups(groups, what: str) -> int:
    mask = 0
    for group in groups:
        if not 0 <= group < DISPLAY_GROUPS:
            raise ValueError(f"{what}: group {group} (the executable holds 0-{DISPLAY_GROUPS - 1})")
        mask |= 1 << group
    return mask


def _display_order(record: Display) -> tuple[int, int]:
    """XX's helpers apply the drawn state first, then the sheathed one, then the class's states in their order."""
    return (0 if record.state == DRAWN else 1 if record.state == SHEATHED else 2, record.state)


def display_block(cls: str, records: Sequence[Display], first_fix: int, fixes: int) -> bytes:
    """A model's display block (DISPLAY, then its records in XX's order); ValueError for a state, group or animation
    the executable cannot hold."""
    rows = bytearray()
    mask = 0
    for record in sorted(records, key=_display_order):
        what = f"{cls} display state {record.state}"
        _states([record.state], what)
        if not -1 <= record.anim <= 0x7FFF:
            raise ValueError(f"{what}: animation {record.anim}")
        shown, hidden = _groups(record.shown, what), _groups(record.hidden, what)
        mask |= shown | hidden
        rows += DISPLAY_ROW.pack(record.state, record.anim, shown, hidden)
    if len(records) > 0xFF or fixes > 0xFF:
        raise ValueError(f"{cls}: {len(records)} display records, {fixes} fix rows")
    return DISPLAY.pack(mask, len(records), DISPLAY_SUBS.get(cls, 1), PART_TYPES.get(cls, PART_TYPE), fixes,
                        first_fix, 0) + bytes(rows)


def _bits(slots, what: str) -> bytes:
    out = bytearray(SET)
    for value in slots:
        slot = _slot(value, what)
        out[slot >> 3] |= 1 << (slot & 7)
    return bytes(out)


def _ranged(rows: tuple, ranges: dict, every: list) -> tuple[int, int]:
    """(first, count) of `rows` in `every`, appended once for every model with the same rows."""
    if rows not in ranges:
        ranges[rows] = (len(every), len(rows))
        every += rows
    return ranges[rows]


def table(gimmicks: Mapping[tuple[str, int], int], classes: Sequence[str], rules: dict | None = None,
          size: int | None = None,
          displays: Mapping[tuple[str, int], tuple[int, Sequence[Display]]] | None = None) -> bytes:
    """xx_gimmick.c's table for the pack's weapons `gimmicks` ((class, pack model) -> XX gimmick type;
    tables.ExecutableNeeds.xx_gimmicks), `classes` the equipment classes in the reference's type order
    (tables.EQUIPMENT_CLASSES), with `rules` (default: the curated file) and, for those of `displays` ((class, pack
    model) -> (XX display type, its records); ExecutableNeeds.xx_displays), a display block with the type's fix rows.
    Padded with zeros to `size` bytes; refused when it does not fit, or for a rule the executable cannot hold."""
    rules = load_rules() if rules is None else rules
    displays = displays or {}
    known = rules.get("classes", {})
    if set(known) - set(classes):
        raise ValueError(f"rules for unknown classes {sorted(set(known) - set(classes))}")
    keys = sorted(gimmicks, key=lambda key: (classes.index(key[0]), key[1]))
    rule_ranges: dict[tuple[Rule, ...], tuple[int, int]] = {}
    fix_ranges: dict[tuple[Fix, ...], tuple[int, int]] = {}
    of_model: dict[tuple[str, int], tuple[int, int]] = {}
    fixes_of: dict[tuple[str, int], tuple[int, int]] = {}
    all_rules: list[Rule] = []
    all_fixes: list[Fix] = []
    for key in keys:
        of_model[key] = _ranged(tuple(rule_rows(rules, key[0], gimmicks[key])), rule_ranges, all_rules)
        if key in displays:
            fixes_of[key] = _ranged(tuple(fix_rows(rules, key[0], displays[key][0])), fix_ranges, all_fixes)
    motions = bytearray()
    motion_at: dict[tuple[int, ...], int] = {}
    for row in [*all_rules, *all_fixes]:
        if row.motions and row.motions not in motion_at:
            motion_at[row.motions] = len(motions)
            motions += bytes(row.motions)
    rules_at = HEAD.size + MODEL_ROW.size * len(keys)
    fixes_at = rules_at + RULE_ROW.size * len(all_rules)
    blocks = bytearray()
    block_at = {}
    displays_at = fixes_at + FIX_ROW.size * len(all_fixes)
    for key in keys:
        if key in displays:
            block_at[key] = displays_at + len(blocks)
            blocks += display_block(key[0], displays[key][1], *fixes_of[key])
    motions_at = displays_at + len(blocks)
    sets_at = motions_at + len(motions)
    out = bytearray(HEAD.pack(len(keys), rules_at, motions_at, sets_at, fixes_at, 0))
    paths = bytearray()
    paths_at = sets_at + 2 * SET * len(classes)
    rows = []
    for cls, model in keys:
        if not 0 <= model <= 0xFFFF or not 0 <= gimmicks[(cls, model)] <= 0xFF:
            raise ValueError(f"{cls} {model}: a model the table cannot hold")
        sides = SIDES.get(cls, ("",))
        offsets = []
        for side in sides:
            offsets.append(paths_at + len(paths))
            paths += our_path(cls, model, side).encode("ascii") + b"\0"
        offsets += [0] * (SUBS - len(sides))
        rows.append(MODEL_ROW.pack(classes.index(cls), gimmicks[(cls, model)], model, *offsets,
                                   *of_model[(cls, model)], block_at.get((cls, model), 0), 0))
    for row in rows:
        out += row
    for rule in all_rules:
        out += RULE_ROW.pack(rule.layer, rule.sub, rule.slot, rule.when, rule.charge, rule.flags, len(rule.motions),
                             0, motion_at.get(rule.motions, 0), rule.start, rule.below, 0)
    for fix in all_fixes:
        out += FIX_ROW.pack(fix.when, fix.on, fix.off, motion_at.get(fix.motions, 0), len(fix.motions), fix.flags,
                            fix.below, *fix.by_charge, 0)
    out += blocks
    out += motions
    for cls in classes:
        sets = known.get(cls, {})
        out += _bits(sets.get("exclude", ()), f"{cls} exclude") + _bits(sets.get("clamp", ()), f"{cls} clamp")
    out += paths
    if len(out) > 0xFFFF or size is not None and len(out) > size:
        raise ValueError(f"the table takes {len(out)} bytes, more than its block's {size}")
    return bytes(out) + bytes((size or len(out)) - len(out))
