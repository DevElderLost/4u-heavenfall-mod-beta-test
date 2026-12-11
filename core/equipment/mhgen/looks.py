"""MH XX's looks for layered equipment: the armor series and
weapons of MH XX whose models the pack brings (pack_run.py), named from the curated names file.

XX's armor series (table\\armorSeriesData of arc/resident.arc, 127 bytes each) give one model id for all their pieces
and both genders; they have no high rank flag, the rank is read from the rarity (low 1-3, high 4-7, G 8 and up).
A weapon (table\\weaponNNBaseData) gives its model at +4 and its rarity at +11. XX has only Japanese text: the names
in the five languages are in `looks_names.json` (research/porting/xx_names.py copies them once from MH Generations
Ultimate's text, where the tables are XX's byte for byte; the 14 series and 4 weapons MHGU names DUMMY keep
Generations' names). A series or weapon with no names there gives no look: the file holds the records of the looks
in the pack, and turning on more looks is writing their names (`xx_names.py --looks --all`).

A set look is the models of one or more series' pieces: a piece the pack brought is at its pack id (both
genders), a piece identical to a model of MH4U or to an earlier pack model keeps that model, a piece neither is
left out. Only series with a piece the pack brought give a look, and the per-part lists show only those pieces,
each model once. A weapon look is a pack weapon model, named after its first weapon (lowest rarity).
"""

import json
import struct
from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from core.game.data.paths import CURATED_DIR
from core.game.files.arc import parse_arc
from core.game.files.text.japanese import JPN
from core.equipment.layered.looks import (
    LANGUAGES, NAME_PARTS, STATE_WEAPONS, ArmorLook, WeaponLook, common_name, order_armor,
)
from core.equipment.mhgen.equipment_pack import ARMOR_PARTS, CLASS_FOLDERS, WEAPON_FOLDERS, PackModel
from core.equipment.mhgen.gear_data import japanese_texts

RESIDENT = "arc/resident.arc"
NAMES_FILE = CURATED_DIR / "looks_names.json"
SERIES_TABLE = "table\\armorSeriesData"
WEAPON_TABLE = "table\\weapon{nn}BaseData"
WEAPON_MESSAGES = "weapon{nn}MsgData"    # its message number per weapon (resident), its texts (`_jpn.gmd`)
SERIES_STRINGS = 10       # armorSeriesData's text: five piece names, then five descriptions, per series
WEAPON_STRINGS = 6        # weaponNNMsgData's text per message number: its name first
TABLE_HEADER = 8          # the tables: a version (float) and a u32 count
SERIES_RECORD = 127
SERIES_PARTS = 6          # u8 per part (ARMOR_PARTS order): the series has that piece
SERIES_MODEL = 11         # u16, every piece's model, both genders
SERIES_GENDERS = 13       # u8 male may wear it, u8 female may
SERIES_HUNTERS = 15       # u8 blademaster, u8 gunner
SERIES_RARITY = 103       # rarity - 1
SERIES_PRICE = 17         # u32, what forging each of its pieces costs
SERIES_PIECES = 5         # the names of a series in the names file: one per piece (ARMOR_PARTS order)
SERIES_COLOURS = 114      # the pieces' default colour, per gender (male, then female): kind, row, entry (3 bytes)
COLOUR_ENTRY, COLOUR_ROW = 0, 1  # kind 0: the palette's entry; kind 1: COLOUR_ROWS_TABLE's row (an entry per piece)
PALETTE_TABLE = "table\\equipBaseColorData"   # the default colours (RGB): a piece's colour fresh from the forge
COLOUR_ROWS_TABLE = "table\\ArmorColorData"   # rows of a palette entry per piece (ARMOR_PARTS order)
NO_COLOUR = 0xFF          # a piece whose default colour is not known
WEAPON_MODEL = 4          # u16
WEAPON_RARITY = 11        # rarity - 1
WEAPON_PRICE = 12         # u32, what forging the line costs (its level 1; gear_weapons.level_price)
LOW_RANK_RARITY, HIGH_RANK_RARITY = 3, 7   # the rarities of low rank (1-3) and high rank (4-7); above: G
# The pack's armor parts and weapon classes -> the randomizer's (equipment/tables/layout.py).
PART_KEYS = dict(zip(ARMOR_PARTS, NAME_PARTS))
CLASS_KEYS = {WEAPON_FOLDERS[folder]: key for key, folder in CLASS_FOLDERS.items()}
HUNTERS = {(1, 0): "blademaster", (0, 1): "gunner"}


def rank_of(rarity: int) -> int:
    """The rank of a series or weapon of this rarity: 1 low, 2 high, 3 G (XX has no rank flag)."""
    return 1 if rarity <= LOW_RANK_RARITY else 2 if rarity <= HIGH_RANK_RARITY else 3


@dataclass(frozen=True)
class GenSeries:
    index: int
    model: int
    parts: tuple[str, ...]  # its pieces (ARMOR_PARTS)
    genders: str            # who may wear it: "mf", "m" or "f"
    hunter: str             # "blademaster", "gunner" or "both"
    rank: int               # 1 low, 2 high, 3 G
    rarity: int             # 1-11 (rank_of)
    names: dict = field(compare=False, hash=False)  # language -> piece names in ARMOR_PARTS order ("" for none)
    price: int = 0          # what forging one of its pieces costs (XX has one price per series)
    colours: tuple = ()     # (male, female): each piece's default colour (ARMOR_PARTS order), a palette entry; ()
                            # when the game has no colour tables


@dataclass(frozen=True)
class GenWeapon:
    cls: str                # the pack's class (WEAPON_FOLDERS' values)
    index: int
    model: int
    rarity: int
    names: dict = field(compare=False, hash=False)  # language -> name
    price: int = 0          # what forging the line costs (its level 1)


@dataclass(frozen=True)
class GenCatalog:
    """The real armor series and weapons that have names, with their names in every language."""
    series: tuple[GenSeries, ...]
    weapons: tuple[GenWeapon, ...]
    palette: tuple[int, ...] = ()   # the default colours (0xRRGGBB) the series' colours name

    def to_json(self) -> dict:
        return {"series": [[s.index, s.model, list(s.parts), s.genders, s.hunter, s.rank, s.rarity,
                            {lang: list(names) for lang, names in s.names.items()}, s.price,
                            [list(c) for c in s.colours]] for s in self.series],
                "weapons": [[w.cls, w.index, w.model, w.rarity, w.names, w.price] for w in self.weapons],
                "palette": list(self.palette)}

    @classmethod
    def from_json(cls, data: dict) -> "GenCatalog":
        series = tuple(GenSeries(i, model, tuple(parts), genders, hunter, rank, rarity,
                                 {lang: tuple(names) for lang, names in all_names.items()}, price,
                                 tuple(tuple(c) for c in colours))
                       for i, model, parts, genders, hunter, rank, rarity, all_names, price, colours
                       in data["series"])
        return cls(series, tuple(GenWeapon(*w) for w in data["weapons"]), tuple(data["palette"]))


def _records(data: bytes, size: int | None = None) -> list[bytes]:
    count = struct.unpack_from("<I", data, 4)[0]
    size = size or (len(data) - TABLE_HEADER) // count
    return [data[TABLE_HEADER + size * i:TABLE_HEADER + size * (i + 1)] for i in range(count)]


@cache
def _names_of(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_names(path: Path | None = None) -> dict:
    """The names file: {"series": {index: {lang: [five piece names]}}, "weapons": {class: {index: {lang: name}}}}."""
    return _names_of(path or NAMES_FILE)


def palette(xx) -> tuple[int, ...]:
    """MH XX's default colours (0xRRGGBB, PALETTE_TABLE of its resident archive; `xx` a RomFS); none without it."""
    tables = {e.name: e.data for e in parse_arc(xx.read(RESIDENT)).entries}
    if PALETTE_TABLE not in tables:
        return ()
    return tuple(r << 16 | g << 8 | b for r, g, b in _records(tables[PALETTE_TABLE], 3))


def read_catalog(xx, names: Mapping | None = None) -> GenCatalog:
    """The catalog of MH XX's romfs `xx` (a RomFS): series with a model, pieces and a wearer, weapons with a model,
    named by `names` (the names file's content by default) and, in Japanese (`jpn`), by XX's own text (MH4G's Japanese
    texts; never copied into the repository). A record the names lack gives no
    look."""
    names = load_names() if names is None else names
    tables = {e.name: e.data for e in parse_arc(xx.read(RESIDENT)).entries}
    palette, rows = _palette(tables)
    japanese = japanese_texts(xx, SERIES_TABLE.split("\\")[-1])
    series = []
    for index, record in enumerate(_records(tables[SERIES_TABLE], SERIES_RECORD)):
        model = struct.unpack_from("<H", record, SERIES_MODEL)[0]
        parts = tuple(part for i, part in enumerate(ARMOR_PARTS) if record[SERIES_PARTS + i])
        genders = "".join(g for g, allowed in zip("mf", record[SERIES_GENDERS:SERIES_GENDERS + 2]) if allowed)
        if not model or not parts or not genders or str(index) not in names["series"]:
            continue
        named = names["series"][str(index)]
        piece_names = {lang: tuple(named[lang][i] if part in parts else "" for i, part in enumerate(ARMOR_PARTS))
                       for lang in LANGUAGES}
        if japanese is not None and len(japanese) >= SERIES_STRINGS * (index + 1):
            piece_names[JPN] = tuple(japanese[SERIES_STRINGS * index + i] if part in parts else ""
                                     for i, part in enumerate(ARMOR_PARTS))
        hunter = HUNTERS.get(tuple(min(b, 1) for b in record[SERIES_HUNTERS:SERIES_HUNTERS + 2]), "both")
        rarity = record[SERIES_RARITY] + 1
        series.append(GenSeries(index, model, parts, genders, hunter, rank_of(rarity), rarity, piece_names,
                                struct.unpack_from("<I", record, SERIES_PRICE)[0], _colours(record, rows, palette)))
    weapons = []
    for folder, cls in WEAPON_FOLDERS.items():
        table = WEAPON_TABLE.format(nn=folder[1:])
        if table not in tables:
            continue
        named = names["weapons"].get(cls, {})
        messages = WEAPON_MESSAGES.format(nn=folder[1:])
        japanese = japanese_texts(xx, messages) if f"table\\{messages}" in tables else None
        numbers = _message_numbers(tables[f"table\\{messages}"]) if japanese is not None else ()
        for index, record in enumerate(_records(tables[table])):
            model = struct.unpack_from("<H", record, WEAPON_MODEL)[0]
            if model and str(index) in named:
                weapon_names = dict(named[str(index)])
                if index < len(numbers) and WEAPON_STRINGS * numbers[index] < len(japanese):
                    weapon_names[JPN] = japanese[WEAPON_STRINGS * numbers[index]]
                weapons.append(GenWeapon(cls, index, model, record[WEAPON_RARITY] + 1, weapon_names,
                                         struct.unpack_from("<I", record, WEAPON_PRICE)[0]))
    return GenCatalog(tuple(series), tuple(weapons), palette)


def _message_numbers(data: bytes) -> tuple[int, ...]:
    """An un-suffixed `weaponNNMsgData`: a u32 message number per weapon."""
    count = struct.unpack_from("<I", data, 4)[0]
    return struct.unpack_from(f"<{count}I", data, TABLE_HEADER)


EXTRA_SERIES_INDEX = 100000   # the index of the first series of ours (xx_extra_series): past every record of XX's table


def with_extras(catalog: GenCatalog, parts: Mapping, series: Iterable[Mapping]) -> GenCatalog:
    """`catalog` with what XX's files hold but no record names (curated layered_looks.json): `parts`, series index
    (text) -> {"part": an ARMOR_PARTS part,
    "names": {language: the piece's name}}, a piece of the series' model its record lacks (Plesioth X's waists); and
    `series`, series of ours for a model no record wears ({"model", "parts", "genders", "hunter", "rarity",
    "names": {language: five names}}), indexed from EXTRA_SERIES_INDEX in their order. A part or series already there
    is not added twice."""
    out = []
    for s in catalog.series:
        extra = parts.get(str(s.index))
        if extra and extra["part"] not in s.parts:
            at = ARMOR_PARTS.index(extra["part"])
            s = GenSeries(s.index, s.model, tuple(p for p in ARMOR_PARTS if p in s.parts or p == extra["part"]),
                          s.genders, s.hunter, s.rank, s.rarity,
                          {lang: tuple(extra["names"].get(lang, extra["names"]["eng"]) if i == at else name
                                       for i, name in enumerate(names))
                           for lang, names in s.names.items()}, s.price, s.colours)
        out.append(s)
    known = {s.model for s in out}
    for i, row in enumerate(series):
        if row["model"] in known:
            continue
        out.append(GenSeries(EXTRA_SERIES_INDEX + i, row["model"], tuple(p for p in ARMOR_PARTS if p in row["parts"]),
                             row["genders"], row["hunter"], rank_of(row["rarity"]), row["rarity"],
                             {lang: tuple(names) for lang, names in row["names"].items()}))
    return GenCatalog(tuple(out), catalog.weapons, catalog.palette)


def _palette(tables: Mapping[str, bytes]) -> tuple[tuple[int, ...], list[bytes]]:
    """XX's default colours (0xRRGGBB) and its rows of per-piece entries; nothing when the game lacks either table."""
    if PALETTE_TABLE not in tables or COLOUR_ROWS_TABLE not in tables:
        return (), []
    palette = tuple(r << 16 | g << 8 | b for r, g, b in _records(tables[PALETTE_TABLE], 3))
    return palette, _records(tables[COLOUR_ROWS_TABLE], len(ARMOR_PARTS))


def _colours(record: bytes, rows: list[bytes], palette: tuple[int, ...]) -> tuple:
    """A series' default colour of each piece, per gender (male, female): palette entries in ARMOR_PARTS order, or
    NO_COLOUR (an unknown kind, a row past the table or an entry past the palette)."""
    if not palette:
        return ()
    genders = []
    unknown = (NO_COLOUR,) * len(ARMOR_PARTS)
    for gender in range(2):
        kind, row, entry = record[SERIES_COLOURS + 3 * gender:SERIES_COLOURS + 3 * gender + 3]
        if kind == COLOUR_ROW:
            entries = tuple(rows[row]) if row < len(rows) else unknown
        else:
            entries = (entry,) * len(ARMOR_PARTS) if kind == COLOUR_ENTRY else unknown
        genders.append(tuple(e if e < len(palette) else NO_COLOUR for e in entries))
    return tuple(genders)


# ----- the looks ---------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class GenSet:
    look: ArmorLook          # pieces: part -> the catalog positions of the series naming it (one per gender)
    models: dict = field(compare=False, hash=False)  # NAME_PARTS part -> (male, female) MH4U model ids
    listed: tuple[str, ...]  # the parts it shows in the per-part lists (NAME_PARTS order)
    model: int = 0           # its series' model in MH XX (series_model): the look's owned bit, whatever the order
    # NAME_PARTS part -> (male, female) default colour (0xRRGGBB) of the series naming it for that gender, None unknown
    colours: dict = field(default_factory=dict, compare=False, hash=False)


@dataclass
class GenLooks:
    sets: list[GenSet]
    weapons: dict[str, list[WeaponLook]]  # STATE_WEAPONS key -> looks (names: language -> MHGen's name)
    catalog: GenCatalog
    prices: dict[str, int] = field(default_factory=dict)  # look key -> what forging its real gear costs in XX
    # (pack class, XX model) -> the model its look wears: the pack's, or MH4U's that it is identical to (no look of
    # MH4U wears it); the weapons of XX each weapon look stands for
    weapon_models: dict[tuple[str, int], int] = field(default_factory=dict)
    # (STATE_WEAPONS key, a weapon look's model) -> the model the Layered Gear screens' preview wears for it: the copy
    # that draws the parts MH XX shows only in its craft display (equipment_pack.DisplayParts)
    preview_models: dict[tuple[str, int], int] = field(default_factory=dict)

    @property
    def empty(self) -> bool:
        return not self.sets and not any(self.weapons.values())

    def piece_names(self, lang: str) -> dict[str, dict[int, str]]:
        """Part (NAME_PARTS) -> catalog position -> piece name, what layered.looks.armor_labels names sets by (a
        language the catalog lacks, Japanese without XX's text: the English names)."""
        return {key: {pos: (s.names.get(lang) or s.names["eng"])[ARMOR_PARTS.index(part)]
                      for pos, s in enumerate(self.catalog.series)}
                for part, key in PART_KEYS.items()}


def _naming_order(series: GenSeries) -> tuple:
    return series.rank, series.rarity, series.index


def series_model(series: Iterable[GenSeries], models: Mapping[str, tuple[int, int]],
                 ported: Mapping[tuple[str, int], int]) -> int:
    """The MH XX model of a set look made by `series` (wearing `models`, ARMOR_PARTS part -> (male, female)): the model
    of a series with a part the pack brought from that model, the lowest if several. Every series of a real set has the
    same model, and no two sets share one; a series
    whose parts are all copies of other models' (`same`) never decides it, so turning on more series keeps it."""
    series = list(series)
    own = [s.model for s in series if any(ported.get((part, s.model)) == male for part, (male, _) in models.items())]
    return min(own or [s.model for s in series])


def _set_colour(catalog: GenCatalog, position: int, female: int, part: str) -> int | None:
    """The default colour (0xRRGGBB) of the piece `part` (ARMOR_PARTS) of the series at `position` for a gender, or
    None when the catalog does not know it."""
    colours = catalog.series[position].colours
    entry = colours[female][ARMOR_PARTS.index(part)] if colours else NO_COLOUR
    return None if entry == NO_COLOUR else catalog.palette[entry]


def _brought(pair: tuple[int, int], pack_models: Collection[int]) -> bool:
    """A piece of a set (male, female) wears a model the pack brought: the male's, or the female's when XX made the
    piece for women alone (male 0)."""
    male, female = pair
    return male in pack_models if male else female in pack_models


def gen_looks(catalog: GenCatalog, plan: Iterable[PackModel],
              same: Mapping[tuple[str, int], tuple[int, ...]] | None = None,
              taken: Mapping[str, Collection[int]] | None = None,
              previews: Mapping[tuple[str, int], int] | None = None,
              key_ids: Mapping[tuple[str, int], int] | None = None) -> GenLooks:
    """The looks of the pack `plan`. `same`: (slot, MHGen model) -> the MH4U models ((male, female) for armor)
    identical to a model the pack left out. `taken`: weapon class key -> the MH4U models a look of MH4U wears; a weapon
    identical to a model of MH4U that none wears is a look at that model (None: every MH4U model has its look).
    `previews`: GenLooks.preview_models. `key_ids`: (slot, MHGen model) -> the id its look's key names instead of the
    model it wears (equipment_pack.look_key_ids: a look keeps its MH4U name on MH4G). Raises for two looks of one
    name."""
    plan, same, key_ids = list(plan), same or {}, key_ids or {}
    ported = {(p.slot, p.source): p.model for p in plan}
    genders_of = {(p.slot, p.source): p.genders for p in plan}
    pack_models = defaultdict(set)
    for p in plan:
        pack_models[p.slot].add(p.model)
    by_models: dict[tuple, list[int]] = {}
    key_names: dict[tuple, tuple] = {}     # a look's models -> the models its key names
    for position, series in enumerate(catalog.series):
        models, names = {}, {}
        for part in series.parts:
            if (part, series.model) in ported:
                model, genders = ported[(part, series.model)], genders_of[(part, series.model)]
                # a piece XX made for one gender: 0 for the other (the screens list the look for that gender alone)
                models[part] = tuple(model if g in genders else 0 for g in "mf")
            elif (part, series.model) in same:
                models[part] = tuple(same[(part, series.model)])
            else:
                continue
            row = key_ids.get((part, series.model))
            names[part] = models[part] if row is None else tuple(row if m else 0 for m in models[part])
        if any(_brought(pair, pack_models[part]) for part, pair in models.items()):
            by_models.setdefault(tuple(models.items()), []).append(position)
            key_names.setdefault(tuple(models.items()), tuple(names.items()))

    looks, models_of, prices, model_of, colours_of = [], {}, {}, {}, {}
    for key, positions in by_models.items():
        reps = [min((p for p in positions if gender in catalog.series[p].genders),
                    key=lambda p: _naming_order(catalog.series[p]), default=None) for gender in "mf"]
        halves = tuple(dict.fromkeys(p for p in reps if p is not None))
        models = {PART_KEYS[part]: pair for part, pair in key}
        parts = tuple(part for part in NAME_PARTS if part in models)
        hunters = {catalog.series[p].hunter for p in halves}
        group = "/".join(dict.fromkeys(
            common_name(name for name in catalog.series[p].names["eng"] if name) for p in halves))
        first = models[parts[0]]
        look = ArmorLook("gen-" + "-".join(f"{m}.{f}" for _, (m, f) in key_names[key]), first[0], first[1], parts,
                         {part: halves for part in parts}, min(catalog.series[p].rank for p in positions),
                         hunters.pop() if len(hunters) == 1 else "both", group, len(parts) >= 2)
        looks.append(look)
        models_of[look.key] = models
        named = [halves[0] if rep is None else rep for rep in reps]   # the series naming it for each gender
        colours_of[look.key] = {PART_KEYS[part]: tuple(_set_colour(catalog, named[g], g, part) for g in range(2))
                                for part, _ in key}
        model_of[look.key] = series_model((catalog.series[p] for p in positions), dict(key), ported)
        # each piece the look offers at its series' price (the cheapest of the series that make it)
        prices[look.key] = len(parts) * min(catalog.series[p].price for p in halves)
    sets, seen = [], defaultdict(set)
    for look in order_armor(looks):
        models = models_of[look.key]
        listed = []
        for part, (male, female) in models.items():
            pack_part = ARMOR_PARTS[NAME_PARTS.index(part)]
            if _brought((male, female), pack_models[pack_part]) and (male, female) not in seen[part]:
                seen[part].add((male, female))
                listed.append(part)
        sets.append(GenSet(look, models, tuple(listed), model_of[look.key], colours_of[look.key]))
    weapons, weapon_prices, weapon_models = _weapon_looks(catalog, plan, same, taken, key_ids)
    keys = [look.key for look in looks] + [look.key for class_looks in weapons.values() for look in class_looks]
    if len(keys) != len(set(keys)):
        twice = sorted({key for key in keys if keys.count(key) > 1})
        raise ValueError(f"two looks of one name, which the looks' data keys by: {twice[:5]}")
    return GenLooks(sets, weapons, catalog, {**prices, **weapon_prices}, weapon_models, dict(previews or {}))


def _weapon_looks(catalog: GenCatalog, plan: list[PackModel], same: Mapping[tuple[str, int], tuple[int, ...]],
                  taken: Mapping[str, Collection[int]] | None, key_ids: Mapping[tuple[str, int], int]
                  ) -> tuple[dict[str, list[WeaponLook]], dict[str, int], dict[tuple[str, int], int]]:
    """The weapon looks by class, what forging each look's weapon (its first, of lowest rarity) costs, and the model of
    each XX model with a look (GenLooks.weapon_models): the pack's models, and the models of MH4U no look of MH4U wears
    that a weapon of XX is identical to (`same`, `taken`), each once; a look's key names the id of `key_ids` where it
    has one (gen_looks)."""
    looks: dict[str, list[WeaponLook]] = {key: [] for key in STATE_WEAPONS}
    prices = {}
    weapon_models: dict[tuple[str, int], int] = {}
    for cls, key in CLASS_KEYS.items():
        models = {p.source: p.model for p in plan if p.slot == cls}
        if taken is not None:
            used = set(taken.get(key, ())) | set(models.values())
            for (slot, source), twins in sorted(same.items()):
                if slot == cls and source not in models and twins[0] not in used:
                    models[source] = twins[0]
                    used.add(twins[0])
        weapon_models.update({(cls, source): model for source, model in models.items()})
        firsts: dict[int, GenWeapon] = {}
        for weapon in catalog.weapons:
            if weapon.cls == cls and weapon.model in models:
                current = firsts.get(weapon.model)
                if current is None or (weapon.rarity, weapon.index) < (current.rarity, current.index):
                    firsts[weapon.model] = weapon
        for weapon in sorted(firsts.values(), key=lambda w: (w.rarity, w.index)):
            model = models[weapon.model]
            looks[key].append(WeaponLook(f"{key}-gen{key_ids.get((cls, weapon.model), model)}", model, -1,
                                         rank_of(weapon.rarity),
                                         f"rarity{weapon.rarity}", names=dict(weapon.names)))
            prices[looks[key][-1].key] = weapon.price
    return looks, prices, weapon_models
