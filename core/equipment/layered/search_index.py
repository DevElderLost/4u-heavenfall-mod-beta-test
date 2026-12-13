"""Layered Gear's search: its curated numbers, and the index each list of the screens is searched by (docs/equipment/
layered_equipment.md, "The search"). The matching itself is C (layered_search.h), run in the game on its own texts.

A look's index entry names the texts beside its own name that a query is compared with, as the game holds them, so that
each language reads its own words and nothing is stored twice: the monster of the look (a message of the monsters'
names), the materials (an item: its price's, and the recipes of the run's real gear that wears it) and, for a weapon
look, the run's real weapons of its class that wear its model (a weapon name) but the one it is named after.

The index is a part of the block layered_rules (its header's `search`), in the town's pack with the screens:

    struct search_index { u32 magic; u8 typos[SEARCH_UNITS + 1], hold; u16 rows, terms, count;
                          u32 term_at, pool_at; u16 msg_line, msg_none; u8 shown, pad[3];
                          struct search_list lists[16]; }
    struct search_list { u16 rows, pad; u32 row_at; }

`lists`: armor, the classes of STATE_WEAPONS, the Felyne rows. A list's `rows` run parallel to the screens' positions
(look_at's: MH4U's looks, then XX's; a Felyne row's number in felyne_rows). `term_at`: the index's terms, a u16 each,
its kind in the top bits (TERM_*) and its number below (a weapon's: its class in STATE_WEAPONS above WEAPON_SHIFT, its
id below); `row_at`: a u16 a row, where its terms start in `pool`; `pool_at`: lists of u16 term indices, each ended by
LIST_END, identical lists stored once. Each term is in the table once, so a query compares each text once
(layered_search.h). `rows` and `terms` are the C's room (SEARCH_ROWS, SEARCH_TERMS), as the build checked the index
against it; `count` the index's terms. `msg_line`, `msg_none`: E_makeshop's key bar of a search (its query in the
string slot) and the notice of one that found nothing; `shown`: the query's characters that line shows (curated).
Offsets are from the block's start."""

from __future__ import annotations

import json
import struct
from collections.abc import Collection, Mapping, Sequence

from core.game.data.paths import CURATED_DIR

SEARCH_UNITS = 32                 # layered_search.h: the folded query's units
SEARCH_CHARS = 28                 # layered_search.h: the keyboard's longest text
MAX_TYPOS = 2                     # an answer keeps 2 bits a word, and SEARCH_NONE (3) is "not found"
SEARCH_MAGIC = 0x48435253         # "SRCH"
SEARCH_LISTS = 16                 # armor, the 14 classes, the Felyne rows
SEARCH_ROWS = 1536                # layered_search.h: the most rows of a list (the C's work arrays)
SEARCH_TERMS = 8192               # layered.h: the most terms of the index (its answers' cache; 4,260 with every port)
TERM_ITEM, TERM_WEAPON, TERM_MONSTER = 0, 1, 2     # a term's kind: itemName, a class' weapon names, emName
TERM_SHIFT = 14
TERM_NUMBER = (1 << TERM_SHIFT) - 1
WEAPON_SHIFT = 10                 # a weapon term's number: its class (STATE_WEAPONS) above, its id below
LIST_END = 0xFFFF
HEADER = struct.Struct(f"<I{SEARCH_UNITS + 1}BB3H2I2HB3x")
LIST = struct.Struct("<2HI")


class SearchError(ValueError):
    pass


def typo_table(curated: Mapping) -> bytes:
    """`forge_screen.search.typos` ([[folded length, typos], ...], lengths rising) as the C reads it: the typos of a
    word of each folded length 0..SEARCH_UNITS, one byte each. A word never has as many typos as units (it would be
    found in any text), nor more than MAX_TYPOS."""
    steps = curated["forge_screen"]["search"]["typos"]
    lengths = [length for length, _ in steps]
    if lengths != sorted(set(lengths)) or not steps or steps[0][0] < 1:
        raise SearchError(f"forge_screen.search.typos: the lengths must rise from 1: {steps}")
    table = [0] * (SEARCH_UNITS + 1)
    for length, typos in steps:
        if not 0 <= typos <= MAX_TYPOS or typos >= length:
            raise SearchError(f"forge_screen.search.typos: {typos} typos for {length} units")
        for n in range(length, SEARCH_UNITS + 1):
            table[n] = typos
    return bytes(table)


def clear_hold_frames(curated: Mapping) -> int:
    """`forge_screen.search.clear_hold_frames`: how long (frames at 30 a second) SELECT is held to clear the search."""
    frames = curated["forge_screen"]["search"]["clear_hold_frames"]
    if not 1 <= frames <= 127:
        raise SearchError(f"forge_screen.search.clear_hold_frames: {frames}, not 1-127")
    return frames


def shown_chars(curated: Mapping) -> int:
    """`forge_screen.search.shown_chars`: the query's characters the key bar shows (layered_forge.c draw_keys)."""
    chars = curated["forge_screen"]["search"]["shown_chars"]
    if not 1 <= chars <= SEARCH_CHARS:
        raise SearchError(f"forge_screen.search.shown_chars: {chars}, not 1-{SEARCH_CHARS}")
    return chars


def term(kind: int, number: int) -> int:
    if not 0 <= number <= TERM_NUMBER:
        raise SearchError(f"a search term of kind {kind} numbered {number}: past {TERM_NUMBER}")
    return kind << TERM_SHIFT | number


def weapon_term(state_class: int, weapon: int) -> int:
    """The term of weapon `weapon` (its id) of class `state_class` (its place in STATE_WEAPONS)."""
    if not 0 <= weapon < 1 << WEAPON_SHIFT:
        raise SearchError(f"a weapon term for weapon {weapon}: past {(1 << WEAPON_SHIFT) - 1}")
    return term(TERM_WEAPON, state_class << WEAPON_SHIFT | weapon)


# ----- the monsters' names --------------------------------------------------------------------------------------------

def monster_entries(ported: Collection[str] | None = None) -> dict[str, int]:
    """English name -> the entry of the game's monsters' names (emName) that shows it: the game's monsters by id
    (curated/monster_names.json), the ported ones of the run (`ported`: their keys) by their entry. None names no
    port, as in an edition without them (a pipeline that does not say which ports run builds the same index in both
    editions: test_edition_beta.py's byte-for-byte test)."""
    names = json.loads((CURATED_DIR / "monster_names.json").read_text(encoding="utf-8"))["names"]
    out = {record["en"]: int(number) for number, record in names.items() if record.get("en")}
    return out


# ----- the block's part -----------------------------------------------------------------------------------------------

def search_block(lists: Sequence[Sequence[Sequence[int]]], typos: bytes, hold: int, base: int,
                 messages: tuple[int, int] = (0, 0), shown: int = SEARCH_CHARS) -> bytes:
    """The index of `lists` (SEARCH_LISTS of them: each a row's terms, the TERM_* words), to be placed at `base` of its
    block (4-aligned: its offsets are the block's). `messages`: msg_line, msg_none; `shown`: shown_chars."""
    if len(lists) != SEARCH_LISTS:
        raise SearchError(f"{len(lists)} lists, not {SEARCH_LISTS}")
    if base % 4:
        raise SearchError("the index starts on a word")
    if len(typos) != SEARCH_UNITS + 1:
        raise SearchError("the typos table has a byte per folded length 0..SEARCH_UNITS")
    terms: dict[int, int] = {}
    pool: list[int] = []
    shared: dict[tuple[int, ...], int] = {}
    starts = []
    for n, rows in enumerate(lists):
        if len(rows) > SEARCH_ROWS:
            raise SearchError(f"search list {n}: {len(rows)} rows, past the C's room {SEARCH_ROWS} "
                              "(layered_search.h SEARCH_ROWS)")
        list_starts = []
        for row in rows:
            indices = tuple(terms.setdefault(word, len(terms)) for word in dict.fromkeys(row))
            if indices not in shared:
                shared[indices] = len(pool)
                pool.extend((*indices, LIST_END))
            list_starts.append(shared[indices])
        starts.append(list_starts)
    if len(terms) > SEARCH_TERMS:
        raise SearchError(f"{len(terms)} search terms, past the C's room {SEARCH_TERMS} "
                          "(layered_search.h SEARCH_TERMS)")
    if len(pool) > LIST_END:
        raise SearchError(f"a search pool of {len(pool)} entries")
    body = bytearray()
    first = base + HEADER.size + LIST.size * SEARCH_LISTS

    def put(data: bytes) -> int:
        body.extend(bytes(-(first + len(body)) % 4))
        at = first + len(body)
        body.extend(data)
        return at

    term_at = put(struct.pack(f"<{len(terms)}H", *terms))
    pool_at = put(struct.pack(f"<{len(pool)}H", *pool))
    records = [LIST.pack(len(rows), 0, put(struct.pack(f"<{len(rows)}H", *rows))) for rows in starts]
    header = HEADER.pack(SEARCH_MAGIC, *typos, hold, SEARCH_ROWS, SEARCH_TERMS, len(terms), term_at, pool_at,
                         *messages, shown)
    return header + b"".join(records) + bytes(body)


def read_search(block: bytes, at: int) -> dict:
    """The index at `at` of `block` read back: typos, hold, the room it was built for, its terms and per list its rows'
    terms (TERM_* words), for the tests and the screens' emulation."""
    magic, *rest = HEADER.unpack_from(block, at)
    if magic != SEARCH_MAGIC:
        raise SearchError(f"no search index at {at:#x}")
    typos = bytes(rest[:SEARCH_UNITS + 1])
    hold, rows_room, terms_room, count, term_at, pool_at, msg_line, msg_none, shown = rest[SEARCH_UNITS + 1:]
    terms = struct.unpack_from(f"<{count}H", block, term_at)
    lists = []
    for n in range(SEARCH_LISTS):
        rows, _, row_at = LIST.unpack_from(block, at + HEADER.size + n * LIST.size)
        out = []
        for start in struct.unpack_from(f"<{rows}H", block, row_at):
            row, i = [], pool_at + 2 * start
            while (index := struct.unpack_from("<H", block, i)[0]) != LIST_END:
                row.append(terms[index])
                i += 2
            out.append(tuple(row))
        lists.append(out)
    return {"typos": typos, "hold": hold, "rows": rows_room, "terms_room": terms_room, "terms": terms,
            "term_at": term_at, "pool_at": pool_at, "messages": (msg_line, msg_none), "shown": shown,
            "lists": lists}


# ----- a run's terms --------------------------------------------------------------------------------------------------

class _Gear:
    """What run_terms reads of the run's equipment tables (`tables`; None: none): the items of each piece's create
    recipes and of each weapon's upgrade, and the real pieces (the game's with a name, the ported monsters') by the
    model they wear."""

    def __init__(self, tables):
        from core.equipment.mhgen.equipment_pack import FALLBACK_MODEL
        from core.equipment.tables.layout import ARMOR_PARTS, PALICO_TABLES, WEAPON_CLASSES
        from core.randomizer.equipment.catalog import is_real_name, load_equipment_names
        self.created: dict[tuple, set[int]] = {}
        self.upgraded: dict[tuple, set[int]] = {}
        self.weapons: dict[str, dict[int, list[int]]] = {}          # class key -> model -> ids
        self.armor: dict[str, dict[tuple[int, int], list[int]]] = {}   # part key -> (male, female) -> ported ids
        self.palico: dict[str, dict[int, list[int]]] = {}           # table key -> model -> ported ids
        if tables is None:
            return
        for recipe in (*tables.armor_recipes, *tables.weapon_recipes):
            if recipe.data[0] != 0xFF and recipe["equipment_id"]:
                self._add(self.created, (recipe.data[0], recipe["equipment_id"]), recipe.materials)
        for key, recipes in tables.palico_recipes.items():
            for recipe in recipes:
                if recipe["equipment_id"]:
                    self._add(self.created, (key, recipe["equipment_id"]), recipe.materials)
        names = load_equipment_names()["weapons"]
        for cls in WEAPON_CLASSES:
            for index, upgrade in enumerate(tables.upgrades[cls.key]):
                self._add(self.upgraded, (cls.key, index), upgrade.materials)
            models = self.weapons[cls.key] = {}
            for index, record in enumerate(tables.weapons[cls.key]):
                # A weapon of the game without a real name is a placeholder; a ported one (past the game's) has its own.
                named = index >= cls.count or is_real_name(names[cls.key][index])
                if record is not None and named and record["model"] not in (0, FALLBACK_MODEL):
                    models.setdefault(record["model"], []).append(index)
        # The game's armor and Felyne pieces are the looks' own (Look.pieces, FelyneRow.pieces); the ported monsters'
        # wear a look by its models, as layered_rules._ported finds them.
        for part in ARMOR_PARTS:
            pairs = self.armor[part.key] = {}
            for index in range(part.count, len(tables.armor[part.key])):
                record = tables.armor[part.key][index]
                pair = (record["model_m"], record["model_f"]) if record is not None else (0, 0)
                if any(pair) and pair != (FALLBACK_MODEL, FALLBACK_MODEL):
                    pairs.setdefault(pair, []).append(index)
        for table in PALICO_TABLES:
            models = self.palico[table.key] = {}
            for index in range(table.count, len(tables.palico[table.key])):
                record = tables.palico[table.key][index]
                if record is not None and record["model"] != FALLBACK_MODEL:
                    models.setdefault(record["model"], []).append(index)

    @staticmethod
    def _add(out: dict, key: tuple, materials) -> None:
        found = {item for item, _ in materials or () if item}
        if found:
            out.setdefault(key, set()).update(found)


def run_terms(looks, gen, rows: Sequence, *, monsters: Mapping[tuple, str | None], materials: Mapping[tuple, Sequence],
              tables, xx_recipes: Mapping[str, Mapping[str, Mapping]], resolve, entries: Mapping[str, int],
              classes: Sequence[str]) -> list[list[tuple[int, ...]]]:
    """Every list's rows' terms (search_block's `lists`). `monsters`: look_order.run_monsters; `materials`: each look's
    price materials by its place in layered_rules ((kind, catalog, class, position) -> ((item, quantity), ...));
    `tables`: the run's equipment tables (the real gear's recipes and models; None: none); `xx_recipes`:
    generated/layered_xx_monsters.json `recipes` (XX's looks' recipes by English item names); `resolve`: an item's
    English name -> its id in this run, or None; `entries`: monster_entries; `classes`: STATE_WEAPONS."""
    from core.equipment.layered.layered_rules import KIND_ARMOR, KIND_FELYNE, KIND_WEAPON
    from core.equipment.tables.layout import ARMOR_PARTS, WEAPON_CLASSES
    gear = _Gear(tables)
    recipe_type = {part.key: part.recipe_type for part in ARMOR_PARTS}
    recipe_type.update({cls.key: cls.recipe_type for cls in WEAPON_CLASSES})

    def monster(section: str, *at: int) -> list[int]:
        name = monsters.get((section, *at))
        return [term(TERM_MONSTER, entries[name])] if name in entries else []

    def priced(place: tuple) -> list[int]:
        return [term(TERM_ITEM, item) for item, _ in materials.get(place, ()) if item]

    def xx_items(kind: str, key: str) -> list[int]:
        record = xx_recipes.get(kind, {}).get(key)
        found = [resolve(name) for name, _ in (record or {}).get("materials", ())]
        return [term(TERM_ITEM, item) for item in found if item]

    def items(found) -> list[int]:
        return [term(TERM_ITEM, item) for item in sorted(found)]

    def armor_items(worn: Mapping[str, Sequence[int]]) -> set[int]:
        return {item for part, ids in worn.items() for index in ids
                for item in gear.created.get((recipe_type[part], index), ())}

    def weapon_items(key: str, ids: Sequence[int]) -> set[int]:
        return {item for index in ids
                for item in (*gear.created.get((recipe_type[key], index), ()), *gear.upgraded.get((key, index), ()))}

    armor = []
    for i, look in enumerate(looks.armor):
        pair = look.male, look.female
        worn = {part: [*look.pieces.get(part, ()), *gear.armor.get(part, {}).get(pair, ())]
                for part in {*look.pieces, *look.parts}}
        armor.append((*monster("armor", 0, 0, i), *priced((KIND_ARMOR, 0, 0, i)), *items(armor_items(worn))))
    for i, s in enumerate(gen.sets if gen else ()):
        worn = {part: gear.armor.get(part, {}).get(tuple(pair), ()) for part, pair in s.models.items()}
        armor.append((*monster("armor", 1, 0, i), *priced((KIND_ARMOR, 1, 0, i)), *xx_items("armor", s.look.key),
                      *items(armor_items(worn))))
    weapons = []
    for c, key in enumerate(classes):
        by_model = gear.weapons.get(key, {})
        class_rows = []
        for i, look in enumerate(looks.weapons[key]):
            sharing = [index for index in by_model.get(look.model, ()) if index != look.weapon]
            class_rows.append((*(weapon_term(c, index) for index in sharing), *monster("weapons", 0, c, i),
                               *priced((KIND_WEAPON, 0, c, i)), *items(weapon_items(key, (look.weapon, *sharing)))))
        for i, look in enumerate(gen.weapons[key] if gen else ()):
            worn = by_model.get(look.model, ())
            class_rows.append((*(weapon_term(c, index) for index in worn), *monster("weapons", 1, c, i),
                               *priced((KIND_WEAPON, 1, c, i)), *xx_items("weapons", look.key),
                               *items(weapon_items(key, worn))))
        weapons.append(class_rows)
    felyne = []
    for i, row in enumerate(rows):
        worn = [(part, index) for part, index in getattr(row, "pieces", {}).items()]
        worn += [(part, index) for part, models in gear.palico.items() for index in models.get(row.number, ())]
        felyne.append((*monster("felyne", 0, 0, i), *priced((KIND_FELYNE, 0, 0, i)),
                       *items({item for part, index in worn for item in gear.created.get((part, index), ())})))
    return [armor, *weapons, felyne]
