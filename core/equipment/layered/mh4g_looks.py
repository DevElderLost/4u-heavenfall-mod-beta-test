"""Layered Gear's catalog on MH4G.

A run of MH4G (its game layout, game_layout.MH4G's name) offers the looks of MH4G's own equipment that MH4U lacks, and
none of MH4U's whose models MH4G's RomFS lacks. generated/layered_mh4g.json (tools/build/build_layered_mh4g.py, from
MH4G 1.2 (Rev 1)) holds them against MH4U's catalog (generated/layered_looks.json and the curated extra looks):

* `armor`, `weapons`, `felyne`: the looks only MH4G has, in layered_looks.json's format (their pieces, MH4G's ids, rank
  and forge rule); an armor look whose models' owned bit a look of MH4U's catalog holds has a key and a `bit` of its own
  (MH4G's Sgt. Frog Mask is helm 250, the curated Captain's number);
* `prices`: what each one costs (layered_prices.json's records, by the same rules as MH4U's looks);
* `monster_of`: the monster each list puts one under when its price record names none (look_order.py's curated
  `monster_of`, found from its English name when the file was built);
* `gone`: the keys of MH4U's looks MH4G lacks (and Felyne rows, by number);
* `other`: the keys of MH4U's looks MH4G draws with models of its own at the same numbers (the same pieces), which
  the curated and generated "alike" decisions compared with MH4U's models.

The file names no piece: the screens name every look from the player's MH4G text, as they do MH4U's. A run of MH4U
reads none of it."""

import json
from collections.abc import Mapping
from functools import cache

from core.game.data.paths import GENERATED_DIR
from core.game.files import game_layout

MH4G_PATH = GENERATED_DIR / "layered_mh4g.json"
SECTIONS = ("armor", "weapons", "felyne")


def on_mh4g() -> bool:
    """Whether the run is one of MH4G (the current game layout)."""
    return game_layout.current().name == game_layout.MH4G.name


@cache
def load_mh4g() -> dict:
    return json.loads(MH4G_PATH.read_text(encoding="utf-8"))


def catalog(armor: list, weapons: Mapping[str, list], data: Mapping | None = None) -> tuple[list, dict]:
    """MH4U's armor looks and weapon looks by class (looks.ArmorLook / WeaponLook) as MH4G's catalog: without the
    `gone` ones, with MH4G's own after them (`data`: default the generated file)."""
    from core.equipment.layered.looks import _armor_from_json, _weapon_from_json
    data = load_mh4g() if data is None else data
    gone = data["gone"]
    armor = [look for look in armor if look.key not in gone["armor"]] + \
        [_armor_from_json(record) for record in data["armor"]]
    weapons = {key: [look for look in looks if look.key not in gone["weapons"]] +
               [_weapon_from_json(key, record, {}) for record in data["weapons"].get(key, ())]
               for key, looks in weapons.items()}
    return armor, weapons


def felyne_rows(rows: list[dict], data: Mapping | None = None) -> list[dict]:
    """The game's Felyne rows (looks.build_felyne_rows' records) as MH4G's: without the `gone` numbers, with MH4G's own,
    by number."""
    data = load_mh4g() if data is None else data
    gone = set(data["gone"]["felyne"])
    return sorted([row for row in rows if row["number"] not in gone] + list(data["felyne"]),
                  key=lambda row: row["number"])


def prices(table: Mapping, data: Mapping | None = None) -> dict:
    """The price table (prices.load_prices) with the records of MH4G's own looks, less those of the looks it lacks."""
    data = load_mh4g() if data is None else data
    out = dict(table)
    for section in SECTIONS:
        gone = {str(key) for key in data["gone"][section]}
        out[section] = {key: record for key, record in table.get(section, {}).items() if key not in gone}
        out[section].update(data["prices"][section])
    return out


def monster_of(overrides: Mapping[str, Mapping[str, str]], data: Mapping | None = None) -> dict:
    """look_order.monster_overrides with the monsters of MH4G's own looks (the curated ones win)."""
    data = load_mh4g() if data is None else data
    return {section: {**{str(key): value for key, value in data["monster_of"].get(section, {}).items()},
                      **overrides.get(section, {})} for section in SECTIONS}


def alike(found: Mapping, data: Mapping | None = None) -> dict:
    """layered_alike.json with the curated decisions (looks.load_alike) for MH4G: a look of XX hidden as the same as a
    look of MH4U that MH4G lacks (`gone`) or draws with its own models (`other`) is not hidden, so MH4G keeps what MH4U
    showed through that look."""
    data = load_mh4g() if data is None else data
    unlike = {f"felyne-{key}" if section == "felyne" else key
              for section in SECTIONS for kind in ("gone", "other") for key in data[kind].get(section, ())}

    def kept(record: Mapping) -> bool:
        return record.get("kept") not in unlike

    out = dict(found)
    out["hidden"] = {key: {sex: record for sex, record in sexes.items() if kept(record)}
                     for key, sexes in found.get("hidden", {}).items()}
    out["hidden"] = {key: sexes for key, sexes in out["hidden"].items() if sexes}
    out["weapons"] = {cls: {**kind, "hidden": {key: record for key, record in kind.get("hidden", {}).items()
                                               if kept(record)}}
                      for cls, kind in found.get("weapons", {}).items()}
    felyne = found.get("felyne", {})
    out["felyne"] = {**felyne, "hidden": {key: record for key, record in felyne.get("hidden", {}).items()
                                          if kept(record)}}
    return out
