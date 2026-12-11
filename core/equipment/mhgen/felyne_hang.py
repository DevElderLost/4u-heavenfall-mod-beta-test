"""How a Felyne carries MH XX's weapons: MH XX's own places, scales and forms, in MH4U's terms.

On the back both games hang the weapon on the cat's joint 1 with a record: a position under the joint and three angles.
MH4U picks one of four records by model number (FUN_00696120) and gives every other model the first; MH XX gives each
model folder a type (`pl_airou` +8 in its resident archive): 0 its first record (`xx_first`, the same place as MH4U's
first), or one of eleven records of its own (`curated/felyne_weapon_hang.json`, `xx_records`). The two engines turn the
angles in different orders: MH XX rotates by Rz * Ry * Rx (0x943CA0), MH4U's weapon by Ry * Rx * Rz (FUN_006d4708,
order 4), angles of 0x10000 a turn. `mh4u_angles` turns one into the other. In the hand both use joint 9 and MH XX's
hand record (`xx_hand`); the scales are MH XX's (`xx_scale`).

A weapon of two forms (`pl_airou` +4, a form type) shows some mesh groups on the back and others in the hand: MH XX's
gimmick file of the form type says which (`weapon_forms`).

Every MH XX weapon takes MH XX's own place, none of ours. The block felyne_weapon_hangs (`block_data`) holds, per model
number, its record and its form for felyne_hang.c; a model it does not list is MH4U's own and keeps the game's ways.
"""

import json
import math
import struct
from collections.abc import Mapping
from dataclasses import dataclass

from core.game.data.paths import CURATED_DIR
from core.game.files.arc import parse_arc

DATA_FILE = CURATED_DIR / "felyne_weapon_hang.json"
PL_AIROU = "weapon\\airou\\pwl\\pl_airou"     # MH XX's Felyne weapon list, in its resident archive
LIST_HEADER, ROW_SIZE, ROW_TYPE = 8, 16, 8   # u32 version, u32 rows; then a row per model folder, its hang type at +8
ROW_FORM = 4                                 # a row's form type: which gimmick file switches its mesh groups
NEKO_COM = "arc/otomo/neko_com.arc"          # MH XX's Felyne archive that holds the gimmick files
GIMMICK = "weapon\\airou\\pwl\\pl_airou_g{form:02d}"   # rPlayerGimmickType of a form type
GIMMICK_ENTRY = struct.Struct("<Ii4x4s4s")   # state bit, motion, (unused), groups shown, groups hidden (0xFF none)
SHEATHED, DRAWN = 0, 1                       # the states of a quest's cat: weapon on the back, in the hand
NO_GROUP = 0xFF
TURN = 0x10000                               # an angle unit of MH4U's records: 0x10000 a turn
RECORD = struct.Struct("<3f3I")              # felyne_hang.c, struct hang: position (x, y, z), angles (x, y, z)
# felyne_hang.c, struct block: the model bytes' count, the records' offset, the forms' offset, (pad); the hand's
# record (struct hang); the scales on the back and in the hand
HEADER = struct.Struct("<4H3f3I2f")
FORM = struct.Struct("<4I")                  # struct form: groups shown, hidden on the back; shown, hidden in the hand
MASK_GROUPS = 32                             # a model's draw bits (+0x108): group i is bit i
RECORD_BITS = 5                              # a model byte: its record n (1-31) in bits 0-4, its form n (1-7) above
MAX_RECORDS, MAX_FORMS = (1 << RECORD_BITS) - 1, (1 << (8 - RECORD_BITS)) - 1
BLOCK_SIZE = 0x400                           # blocks.py, felyne_weapon_hangs


@dataclass(frozen=True)
class Hang:
    """A place on the back: a position under joint 1 and MH XX's angles in degrees (Rz * Ry * Rx)."""
    position: tuple[float, float, float]
    rotation: tuple[float, float, float]


def _matrix_xx(rotation) -> list[list[float]]:
    """Rz(z) * Ry(y) * Rx(x) of `rotation` in degrees, column vectors."""
    x, y, z = (math.radians(a) for a in rotation)
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    return [[cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx],
            [sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx],
            [-sy, cy * sx, cy * cx]]


def mh4u_angles(rotation) -> tuple[int, int, int]:
    """MH XX's angles (degrees, Rz * Ry * Rx) as MH4U's weapon record holds them: (x, y, z) in TURN units such that
    Ry(y) * Rx(x) * Rz(z) is the same rotation."""
    m = _matrix_xx(rotation)
    # Ry(b) Rx(a) Rz(c): row 1 is (cos a sin c, cos a cos c, -sin a); m[0][2] = sin b cos a, m[2][2] = cos b cos a
    a = math.asin(max(-1.0, min(1.0, -m[1][2])))
    if abs(math.cos(a)) > 1e-6:
        b = math.atan2(m[0][2], m[2][2])
        c = math.atan2(m[1][0], m[1][1])
    else:                       # x at a quarter turn: only b - c (or b + c) counts; c 0
        b = math.atan2(-m[2][0], m[0][0])
        c = 0.0
    return tuple(round(math.degrees(v) * TURN / 360) % TURN for v in (a, b, c))


def matrix_mh4u(angles) -> list[list[float]]:
    """Ry(y) * Rx(x) * Rz(z) of MH4U's `angles` (TURN units), column vectors."""
    x, y, z = (a * 2 * math.pi / TURN for a in angles)
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    return [[cy * cz + sy * sx * sz, -cy * sz + sy * sx * cz, sy * cx],
            [cx * sz, cx * cz, -sx],
            [-sy * cz + cy * sx * sz, sy * sz + cy * sx * cz, cy * cx]]


def matrix_xx(rotation) -> list[list[float]]:
    return _matrix_xx(rotation)


def load_data(path=DATA_FILE) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _hang(raw: Mapping) -> Hang:
    return Hang(tuple(float(v) for v in raw["position"]), tuple(float(v) for v in raw["rotation"]))


def xx_records(data: Mapping | None = None) -> dict[int, Hang]:
    """MH XX's records on the back by hang type: 0 its first (`xx_first`), 1-11 its table's."""
    data = load_data() if data is None else data
    return {0: _hang(data["xx_first"]), **{int(kind): _hang(raw) for kind, raw in data["xx_records"].items()}}


def xx_hand(data: Mapping | None = None) -> Hang:
    """MH XX's record of a Felyne weapon in the hand (joint 9), MH4U's too (FUN_001d5ec0)."""
    data = load_data() if data is None else data
    return _hang(data["xx_hand"])


def xx_scales(data: Mapping | None = None) -> tuple[float, float]:
    """MH XX's scale of a Felyne weapon on the back and in the hand (0xA2C378)."""
    data = load_data() if data is None else data
    return float(data["xx_scale"]["back"]), float(data["xx_scale"]["hand"])


def hang_types(rom) -> dict[int, int]:
    """MH XX's hang type of each model folder (`rom` its RomFS; `pl_airou` +8); {} for a game without the list."""
    from core.equipment.mhgen.gear_data import XX_FORMAT, GenGame
    game = GenGame(rom, names={})
    if game.fmt is not XX_FORMAT or not rom.exists(game.fmt.resident):
        return {}
    entry = next((e for e in parse_arc(rom.read(game.fmt.resident)).entries if e.name == PL_AIROU), None)
    if entry is None:
        return {}
    return list_types(entry.data)


def list_types(data: bytes) -> dict[int, int]:
    """The hang type of each row (model folder) of a `pl_airou` list."""
    rows = struct.unpack_from("<I", data, 4)[0]
    if LIST_HEADER + rows * ROW_SIZE > len(data):
        raise ValueError("pl_airou: shorter than its rows")
    return {row: data[LIST_HEADER + row * ROW_SIZE + ROW_TYPE] for row in range(rows)}


@dataclass(frozen=True)
class Form:
    """The mesh groups MH XX shows and hides on a weapon of a form type: on the back (a quest's sheathed weapon; the
    lobby, the village and every preview show the same groups) and in the hand."""
    sheathed_show: frozenset[int]
    sheathed_hide: frozenset[int]
    drawn_show: frozenset[int]
    drawn_hide: frozenset[int]


def list_forms(data: bytes) -> dict[int, int]:
    """The form type of each row (model folder) of a `pl_airou` list."""
    rows = struct.unpack_from("<I", data, 4)[0]
    if LIST_HEADER + rows * ROW_SIZE > len(data):
        raise ValueError("pl_airou: shorter than its rows")
    return {row: data[LIST_HEADER + row * ROW_SIZE + ROW_FORM] for row in range(rows)}


def gimmick_form(data: bytes) -> Form:
    """A gimmick file's groups for SHEATHED and DRAWN (u32 0x40000000, u32 entries, then GIMMICK_ENTRY each; its
    reader is MH XX's 0x5D7648, the entry of a state applied by 0xA28B5C when the state begins)."""
    count = struct.unpack_from("<I", data, 4)[0]
    if 8 + count * GIMMICK_ENTRY.size > len(data):
        raise ValueError("pl_airou gimmick: shorter than its entries")
    groups = {}
    for n in range(count):
        state, _, show, hide = GIMMICK_ENTRY.unpack_from(data, 8 + n * GIMMICK_ENTRY.size)
        groups[state] = (frozenset(show) - {NO_GROUP}, frozenset(hide) - {NO_GROUP})
    sheathed, drawn = (groups.get(state, (frozenset(), frozenset())) for state in (SHEATHED, DRAWN))
    return Form(*sheathed, *drawn)


def weapon_forms(rom) -> dict[int, Form]:
    """Model folder -> the form of its weapon, for every folder whose form type switches groups on the back or in the
    hand (`rom` MH XX's RomFS: `pl_airou` +4 and the gimmick files); {} for a game without them."""
    from core.equipment.mhgen.gear_data import XX_FORMAT, GenGame
    game = GenGame(rom, names={})
    if game.fmt is not XX_FORMAT or not rom.exists(game.fmt.resident) or not rom.exists(NEKO_COM):
        return {}
    entry = next((e for e in parse_arc(rom.read(game.fmt.resident)).entries if e.name == PL_AIROU), None)
    if entry is None:
        return {}
    files = {e.name: e.data for e in parse_arc(rom.read(NEKO_COM)).entries}
    out = {}
    for folder, kind in list_forms(entry.data).items():
        name = GIMMICK.format(form=kind)
        if name in files and any(gimmick_form(files[name]).__dict__.values()):
            out[folder] = gimmick_form(files[name])
    return out


def weapon_hang(folder: int, types: Mapping[int, int], data: Mapping | None = None) -> Hang:
    """The place on the back of MH XX's weapon model `folder`: MH XX's record of its type (0: its first)."""
    return xx_records(data)[types.get(folder, 0)]


def record_bytes(hang: Hang) -> bytes:
    return RECORD.pack(*hang.position, *mh4u_angles(hang.rotation))


def form_masks(form: Form) -> bytes:
    """`form` as felyne_hang.c applies it to a model's draw bits (FORM): only groups of MASK_GROUPS (the others, as
    the shadow's copy, MH4U never draws)."""
    def mask(groups):
        return sum(1 << group for group in groups if group < MASK_GROUPS)
    return FORM.pack(mask(form.sheathed_show), mask(form.sheathed_hide), mask(form.drawn_show), mask(form.drawn_hide))


def block_data(hangs: Mapping[int, Hang], forms: Mapping[int, Form], models: int,
               data: Mapping | None = None) -> bytes:
    """The block felyne_weapon_hangs for MH XX's weapon models `hangs` (model number -> its place on the back) and the
    forms of those of them with two (`forms`): HEADER, a byte per model number (0: MH4U's own; else its record n and
    form n, RECORD_BITS), then the records (RECORD each) and the forms (FORM each). The same place is one record."""
    for model in (*hangs, *forms):
        if not 0 <= model < models:
            raise ValueError(f"a weapon place for Felyne model {model}: only 0-{models - 1}")
    if set(forms) - set(hangs):
        raise ValueError(f"forms for Felyne models without a place: {sorted(set(forms) - set(hangs))}")
    return _block({model: record_bytes(hang) for model, hang in hangs.items()},
                  {model: form_masks(form) for model, form in forms.items()}, models, data)


def read_block(block: bytes) -> tuple[dict[int, bytes], dict[int, bytes]]:
    """(model number -> its record's bytes, model number -> its form's bytes), from a block block_data made."""
    models, records_at, forms_at = HEADER.unpack_from(block)[:3]
    table = block[HEADER.size:HEADER.size + models]
    records, forms = {}, {}
    for model, byte in enumerate(table):
        record, form = byte & MAX_RECORDS, byte >> RECORD_BITS
        if record:
            records[model] = block[records_at + (record - 1) * RECORD.size:records_at + record * RECORD.size]
        if form:
            forms[model] = block[forms_at + (form - 1) * FORM.size:forms_at + form * FORM.size]
    return records, forms


def merged_data(block: bytes, hangs: Mapping[int, Hang], forms: Mapping[int, Form],
                data: Mapping | None = None) -> bytes:
    """A block block_data made, with `hangs` and `forms` added (a second call: ported sets, then Layered Gear)."""
    models = HEADER.unpack_from(block)[0]
    old_records, old_forms = read_block(block)
    new_records, new_forms = read_block(block_data(hangs, forms, models, data))
    return _block({**old_records, **new_records}, {**old_forms, **new_forms}, models, data)


def _block(records_of: Mapping[int, bytes], forms_of: Mapping[int, bytes], models: int, data: Mapping | None) -> bytes:
    records = list(dict.fromkeys(record for _, record in sorted(records_of.items())))
    forms = list(dict.fromkeys(form for _, form in sorted(forms_of.items())))
    if len(records) > MAX_RECORDS or len(forms) > MAX_FORMS:
        raise ValueError(f"{len(records)} weapon places and {len(forms)} forms: the block holds {MAX_RECORDS} and "
                         f"{MAX_FORMS}")
    table = bytearray(models)
    for model, record in records_of.items():
        table[model] = records.index(record) + 1
    for model, form in forms_of.items():
        table[model] |= (forms.index(form) + 1) << RECORD_BITS
    hand = xx_hand(data)
    records_at = (HEADER.size + models + 3) & ~3
    forms_at = records_at + len(records) * RECORD.size
    out = HEADER.pack(models, records_at, forms_at, 0, *hand.position, *mh4u_angles(hand.rotation), *xx_scales(data))
    out += bytes(table) + bytes(records_at - HEADER.size - models) + b"".join(records) + b"".join(forms)
    if len(out) > BLOCK_SIZE:
        raise ValueError(f"the weapon places take {len(out)} bytes: the block holds {BLOCK_SIZE}")
    return out + bytes(BLOCK_SIZE - len(out))


def model_hangs(folders: Mapping[int, int], types: Mapping[int, int], data: Mapping | None = None) -> dict[int, Hang]:
    """MH4U model number -> its weapon's place on the back, for MH XX's weapon models `folders` (model number -> its
    folder; weapon_hang)."""
    data = load_data() if data is None else data
    return {model: weapon_hang(folder, types, data) for model, folder in folders.items()}
