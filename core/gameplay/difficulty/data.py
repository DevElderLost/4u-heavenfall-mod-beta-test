"""The Difficulty overhaul's data: the tuning of
curated/difficulty.json, checked, and the floor table of generated/difficulty_floor.json, packed into the block the
engine reads at run time (`difficulty_data`; its C twin holds the same layout and none of the numbers).

Block (little endian, DATA_SIZE bytes): magic u32 | mode u8 | option u8 | exception_count u8 | floor_count u8 |
guild_low_max u8 | guild_high_max u8 | village_kinds u16 (bit k: town kind k is a village) | star_rank[12] u8 |
off_ranges[4][2] u16 | k[3] f32 |
exceptions[EXCEPTIONS_MAX] (species[2] u16, NO_SPECIES: unused; map u8; 3 bytes of padding; k f32) |
health[3][4] f32 | parts[3][4] f32 | damage[3][4] f32 | caravan (the Caravan quests played from the Hall: max_quest u16,
low_max_stars u8, kind_count u8, town_kinds[4] u8, factor f32) | floor[FLOOR_MAX] (quest u16, species u16, factor f32),
sorted by (quest, species).
"""

import json
import struct

from core.game.data.paths import CURATED_DIR, GENERATED_DIR

# MODE_SOLO_CHEAT keeps the name it had as a cheat: it is Heavenfall Beta's Solo HP (beta) now (solo_hp.py)
MODE_NONE, MODE_HUNTERS, MODE_SOLO_CHEAT = 0, 1, 2
NO_OPTION = 0xFF
NO_RANK = 0xFF              # a quest's stars the rules leave to the game's own values
MAGIC = 0x4F444648          # "HFDO"
RANKS = 3                   # 0 low, 1 high, 2 G
HUNTERS = 4                 # n = 1..4
STARS = 12                  # a quest's stars 0..11
OFF_RANGES = 4
FLOOR_MAX = 128             # entries of the floor table in the block (raise it here and in the C together)
EXCEPTIONS_MAX = 4          # entries of `species_k` in the block (raise it here and in the C together)
EXCEPTION_SPECIES = 2       # species one entry lists: a monster's head and tail (raise it here and in the C together)
EXCEPTION_FORMAT = f"<{EXCEPTION_SPECIES}HB3xf"         # species[] u16, map u8 and 3 bytes of padding, k f32
NO_SPECIES = 0xFFFF         # an unused species of an entry (the quest files' ids are bytes)
VILLAGE_KINDS_MAX = 8      # the villages' town kinds (bits 1-15 of the block's u16: kinds below 16)
CARAVAN_KINDS_MAX = 4       # town kinds of the Caravan quests in the Hall (raise it here and in the C together)
CARAVAN_FORMAT = f"<HBB{CARAVAN_KINDS_MAX}Bf"       # max_quest, low_max_stars, kind_count, town_kinds[], factor
HEADER_SIZE = 256
DATA_SIZE = HEADER_SIZE + 8 * FLOOR_MAX

# Offsets inside the block
OFF_MAGIC, OFF_MODE, OFF_OPTION, OFF_EXCEPTION_COUNT, OFF_FLOOR_COUNT = 0, 4, 5, 6, 7
OFF_GUILD_LOW_MAX, OFF_GUILD_HIGH_MAX, OFF_VILLAGES, OFF_STAR_RANK = 8, 9, 10, 12
OFF_OFF_RANGES, OFF_K, OFF_EXCEPTIONS, OFF_HEALTH, OFF_PARTS, OFF_DAMAGE = 24, 40, 52, 100, 148, 196
OFF_CARAVAN, OFF_FLOOR = 244, 256

TUNING_FILE = CURATED_DIR / "difficulty.json"
FLOOR_FILE = GENERATED_DIR / "difficulty_floor.json"
RANK_KEYS = ("low", "high", "g")


def _fail(key: str, why: str):
    raise ValueError(f"curated/difficulty.json, {key}: {why}")


def _numbers(tuning: dict, key: str, count: int, low: float, high: float) -> None:
    value = tuning[key]
    if not (isinstance(value, list) and len(value) == count
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) and low < v <= high for v in value)):
        _fail(key, f"{count} numbers above {low} and up to {high}")


def _exceptions(entries) -> None:
    """`species_k`: up to EXCEPTIONS_MAX entries (name, species, map, k), each species in one entry only."""
    def number(v) -> bool:
        return isinstance(v, (int, float)) and not isinstance(v, bool)

    def whole(v, high: int) -> bool:
        return isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= high

    what = (f"up to {EXCEPTIONS_MAX} entries of name, species (1 to {EXCEPTION_SPECIES} different u16 ids, each in one "
            "entry only), map (u8) and k (above 0, up to 2)")
    if not (isinstance(entries, list) and len(entries) <= EXCEPTIONS_MAX
            and all(isinstance(e, dict) and set(e) == {"name", "species", "map", "k"} for e in entries)):
        _fail("species_k", what)
    seen: list[int] = []
    for e in entries:
        species = e["species"]
        if not (isinstance(e["name"], str) and e["name"] and isinstance(species, list)
                and 1 <= len(species) <= EXCEPTION_SPECIES and all(whole(s, NO_SPECIES - 1) for s in species)
                and whole(e["map"], 0xFF) and number(e["k"]) and 0 < e["k"] <= 2):
            _fail("species_k", what)
        seen += species
    if len(seen) != len(set(seen)):
        _fail("species_k", what)


def _caravan_hall(rule) -> None:
    """`caravan_hall`: the Caravan quests played from a Gathering Hall (rule 9)."""
    def factor(v) -> bool:
        return isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v <= 10

    what = (f"max_quest (1 to 65535), town_kinds (1 to {CARAVAN_KINDS_MAX} different bytes from 1), village_kinds "
            f"(1 to {VILLAGE_KINDS_MAX} different town kinds from 1 to 15, none of town_kinds) and factor_hunters, "
            "factor_solo (above 0, up to 10)")
    kinds = rule.get("town_kinds") if isinstance(rule, dict) else None
    villages = rule.get("village_kinds") if isinstance(rule, dict) else None
    keys = {"max_quest", "town_kinds", "village_kinds", "factor_hunters", "factor_solo"}
    if not (isinstance(rule, dict) and set(rule) == keys
            and isinstance(villages, list) and 1 <= len(villages) <= VILLAGE_KINDS_MAX
            and len(set(villages)) == len(villages) and not set(villages) & set(kinds or ())
            and all(isinstance(k, int) and not isinstance(k, bool) and 1 <= k <= 15 for k in villages)
            and isinstance(rule["max_quest"], int) and not isinstance(rule["max_quest"], bool)
            and 1 <= rule["max_quest"] <= 0xFFFF and isinstance(kinds, list)
            and 1 <= len(kinds) <= CARAVAN_KINDS_MAX and len(set(kinds)) == len(kinds)
            and all(isinstance(k, int) and not isinstance(k, bool) and 1 <= k <= 0xFF for k in kinds)
            and factor(rule["factor_hunters"]) and factor(rule["factor_solo"])):
        _fail("caravan_hall", what)


def load_tuning() -> dict:
    """curated/difficulty.json as {key: value}, checked (a ValueError names the key): `caravan_windows` comes with
    integer keys and (first, last) tuples, `star_ranks` and `left_out_quests` as tuples."""
    raw = json.loads(TUNING_FILE.read_text(encoding="utf-8"))
    tuning = {key: entry["value"] for key, entry in raw.items() if key != "description"}
    for key in ("k", "species_k", "floor", "caravan_windows", "caravan_health", "addition", "hunters_factor",
                "damage_one", "damage_group", "parts_share", "guild_bands", "star_ranks", "left_out_quests",
                "caravan_hall"):
        if key not in tuning:
            _fail(key, "missing")
    _numbers(tuning, "k", RANKS, 0, 2)
    _numbers(tuning, "addition", HUNTERS - 1, 0, 10)
    _numbers(tuning, "hunters_factor", RANKS, 0, 10)
    _numbers(tuning, "damage_one", RANKS, 0, 10)
    _numbers(tuning, "damage_group", RANKS, 0, 10)
    share = tuning["parts_share"]
    if not (isinstance(share, (int, float)) and 0 <= share <= 1):
        _fail("parts_share", "a number from 0 to 1")
    _exceptions(tuning["species_k"])
    _caravan_hall(tuning["caravan_hall"])
    floor = tuning["floor"]
    if not (set(floor) == {"factor", "slack"} and floor["factor"] >= 1 and isinstance(floor["slack"], int)
            and floor["slack"] >= 0):
        _fail("floor", "factor (1 or more) and slack (whole stars, 0 or more)")
    windows = {}
    for stars, window in tuning["caravan_windows"].items():
        if not (stars.isdigit() and len(window) == 2 and 1 <= window[0] <= window[1]):
            _fail("caravan_windows", "Hall stars -> [first, last] Caravan stars")
        windows[int(stars)] = (window[0], window[1])
    tuning["caravan_windows"] = windows
    health = tuning["caravan_health"]
    if not (set(health) == {"low_max_stars", "low", "high"} and health["low_max_stars"] >= 1
            and 0 < health["low"] <= 1 and 0 < health["high"] <= 1):
        _fail("caravan_health", "low_max_stars, low and high (factors above 0, up to 1)")
    if not 0 <= health["low_max_stars"] <= 0x7F:
        _fail("caravan_health", "low_max_stars below 128 (the quest's stars are a signed byte)")
    bands = tuning["guild_bands"]
    if not (set(bands) == {"low_max", "high_max"} and 1 <= bands["low_max"] < bands["high_max"] <= 0xFF):
        _fail("guild_bands", "low_max below high_max, both bytes")
    ranks = tuning["star_ranks"]
    seen = [stars for key in RANK_KEYS for stars in ranks.get(key, ())]
    if not (set(ranks) <= set(RANK_KEYS) and len(seen) == len(set(seen)) and all(0 <= s < STARS for s in seen)):
        _fail("star_ranks", f"low / high / g lists of different stars from 0 to {STARS - 1}")
    tuning["star_ranks"] = {key: tuple(ranks.get(key, ())) for key in RANK_KEYS}
    ranges = tuning["left_out_quests"]
    if not (len(ranges) <= OFF_RANGES and all(len(r) == 2 and 0 <= r[0] <= r[1] < 0xFFFF for r in ranges)):
        _fail("left_out_quests", f"up to {OFF_RANGES} [first, last] ranges of quest ids")
    tuning["left_out_quests"] = tuple((first, last) for first, last in ranges)
    return tuning


def floor_entries() -> list[tuple[int, int, float]]:
    """generated/difficulty_floor.json: (quest id, species, factor) sorted by quest and species, each pair once; the
    species is the id the quest files use (tools/build/build_difficulty_floor.py)."""
    raw = json.loads(FLOOR_FILE.read_text(encoding="utf-8"))
    entries = [(e["quest"], e["species"], float(e["factor"])) for e in raw["entries"]]
    if entries != sorted(entries) or len({entry[:2] for entry in entries}) != len(entries):
        raise ValueError("generated/difficulty_floor.json: entries not sorted by (quest, species) or repeated")
    return entries


def health_multipliers(tuning: dict) -> list[list[float]]:
    """M(n) for each rank (low, high, G) and n = 1..4: 1 + B x (A2 + ... + An)."""
    additions = tuning["addition"]
    return [[1 + tuning["hunters_factor"][rank] * sum(additions[:n - 1]) for n in range(1, HUNTERS + 1)]
            for rank in range(RANKS)]


def parts_multipliers(tuning: dict) -> list[list[float]]:
    """What n hunters multiply each region's stagger and sever health by: 1 + share x (M(n) - 1)."""
    share = tuning["parts_share"]
    return [[1 + share * (m - 1) for m in row] for row in health_multipliers(tuning)]


def damage_multipliers(tuning: dict) -> list[list[float]]:
    """The attack's factor for each rank and n = 1..4: n = 1 one hunter's, 2-4 the group's."""
    return [[tuning["damage_one"][rank] if n == 1 else tuning["damage_group"][rank] for n in range(1, HUNTERS + 1)]
            for rank in range(RANKS)]


def star_ranks(tuning: dict) -> list[int]:
    """A quest's stars 0..11 -> 0 low, 1 high, 2 G, NO_RANK for the game's own."""
    table = [NO_RANK] * STARS
    for rank, key in enumerate(RANK_KEYS):
        for stars in tuning["star_ranks"][key]:
            table[stars] = rank
    return table


def pack_data(mode: int, option: int | None = None) -> bytes:
    """The data block of `mode` (MODE_*) and the cheat's Mod Settings number `option` (None: NO_OPTION), DATA_SIZE
    bytes."""
    if mode not in (MODE_NONE, MODE_HUNTERS, MODE_SOLO_CHEAT):
        raise ValueError(f"unknown difficulty mode {mode}")
    if option is not None and not 0 <= option < NO_OPTION:
        raise ValueError(f"option {option} does not fit the block's byte")
    tuning = load_tuning()
    floor = floor_entries()
    if len(floor) > FLOOR_MAX:
        raise ValueError(f"the floor table has {len(floor)} entries, the block holds {FLOOR_MAX} (data.FLOOR_MAX)")
    exceptions, bands, caravan = tuning["species_k"], tuning["guild_bands"], tuning["caravan_hall"]
    ranges = list(tuning["left_out_quests"]) + [(0xFFFF, 0)] * (OFF_RANGES - len(tuning["left_out_quests"]))
    out = bytearray(DATA_SIZE)
    struct.pack_into("<IBBBBBB", out, 0, MAGIC, mode, NO_OPTION if option is None else option, len(exceptions),
                     len(floor), bands["low_max"], bands["high_max"])
    struct.pack_into(f"<{STARS}B", out, OFF_STAR_RANK, *star_ranks(tuning))
    struct.pack_into(f"<{2 * OFF_RANGES}H", out, OFF_OFF_RANGES, *(v for pair in ranges for v in pair))
    struct.pack_into(f"<{RANKS}f", out, OFF_K, *tuning["k"])
    for i in range(EXCEPTIONS_MAX):
        entry = exceptions[i] if i < len(exceptions) else {"species": [], "map": 0, "k": 0.0}
        species = entry["species"] + [NO_SPECIES] * (EXCEPTION_SPECIES - len(entry["species"]))
        struct.pack_into(EXCEPTION_FORMAT, out, OFF_EXCEPTIONS + struct.calcsize(EXCEPTION_FORMAT) * i, *species,
                         entry["map"], entry["k"])
    for offset, table in ((OFF_HEALTH, health_multipliers(tuning)), (OFF_PARTS, parts_multipliers(tuning)),
                          (OFF_DAMAGE, damage_multipliers(tuning))):
        struct.pack_into(f"<{RANKS * HUNTERS}f", out, offset, *(v for row in table for v in row))
    struct.pack_into("<H", out, OFF_VILLAGES, sum(1 << k for k in caravan["village_kinds"]))
    kinds = caravan["town_kinds"] + [0] * (CARAVAN_KINDS_MAX - len(caravan["town_kinds"]))
    struct.pack_into(CARAVAN_FORMAT, out, OFF_CARAVAN, caravan["max_quest"], tuning["caravan_health"]["low_max_stars"],
                     len(caravan["town_kinds"]), *kinds,
                     caravan["factor_solo"] if mode == MODE_SOLO_CHEAT else caravan["factor_hunters"])
    for i, (quest, species, factor) in enumerate(floor):
        struct.pack_into("<HHf", out, OFF_FLOOR + 8 * i, quest, species, factor)
    return bytes(out)
