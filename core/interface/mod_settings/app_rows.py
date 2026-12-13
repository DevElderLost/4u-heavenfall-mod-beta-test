"""Mod Settings in Heavenfall for Android: the rows file an
Android build's mod has at its root, ROWS_FILE, from which the app's options build their Mod Settings section. It holds
the START menu page's groups, rows and values as that build has them (load_settings with the build's own options, page
gates and wheel), in English and Spanish (curated mod_settings.json: menu_texts, and app_texts where the app has words
of its own), each option's number and the value a character with no choice has, where the save zone keeps each choice,
the item wheel's six fields, the app's switches a row needs, the place of the mailbox (mod_mailbox.h) through which
the app reads the character in play and sends its requests, and the place of hud_view, where the app tells HUD
Layout's editor what it shows of the top screen (B366; a key of its own, which an app of 1.1.1 or older never reads),
and the place of hud_request, through which the app's HUD editor moves and sizes HUD Layout's minimap (a key of its own
too). Only the app reads it; the game never does.

The page's Aspect Ratio (a screen of its own, byte 8's high half) is not in the file: an Android set never has its
switch (the app's wide render does it), and the mailbox carries no request for it."""

import json
import zlib
from collections.abc import Collection
from pathlib import Path
from typing import Any

from core.game.data.paths import CURATED_DIR
from core.game.executable.blocks import HUD_REQUEST_SIZE, HUD_VIEW_SIZE, MOD_MAILBOX_SIZE
from core.game.executable.code_space import Layout, load_layout
from core.interface.mod_settings.mod_options import (
    HUD_REQUEST, HUD_VIEW, MAILBOX, MAILBOX_OPTIONS, OPTION_IDS, ZONE_BYTES, default_value, load_options, option_half,
    page_gates, wide_options,
)
from core.interface.mod_settings.mod_settings import ENTRY_HIDDEN, SCREENS, ModSettingsError, load_settings, load_zone
from core.interface.mod_settings.mod_texts import load_texts, message_indices
from core.save.files import LAUNCHER_OFF_LAYERED, LAUNCHER_OFF_QOL

SETTINGS_FILE = CURATED_DIR / "mod_settings.json"
ROWS_FILE = "mod_settings_rows.json"    # at the mod's root (core/install/title/patchset.py ROOT_FILES)
FORMAT = "heavenfall.mod_settings_rows"
VERSION = 2                     # 2: a wide option's `high`, the zone's mark in byte 9, the mailbox's `screens`
LANGUAGES = (("en", "eng"), ("es", "spa"))  # the app's languages, and the curated texts' keys of each

# mod_mailbox.h: struct mod_mailbox
MAILBOX_MAGIC = 0x424D4648      # "HFMB"
MAILBOX_VERSION = 1
MAILBOX_ZONE_AT = 8             # `zone`: the character's 48 bytes
MAILBOX_ASKED_AT = 56           # `asked`: the app's table from here to the end
MAILBOX_WHEEL = 6               # the wheel's fields, after the options' MAILBOX_OPTIONS requests
ZONE_SERIAL = 9                 # the zone's byte with the newest request applied (mod_mailbox.h ZONE_SERIAL)
MAILBOX_SCREENS_AT = 176        # `screens`: the mod's screens the app counts as menus, written by the game (B235)
SCREEN_HIRE_MENU = 1            # ... Hunters for Hire runs as a menu (mod_mailbox.h SCREEN_HIRE_MENU)
# mod_mailbox.h: struct hud_request
HUD_REQUEST_EXACT = 0x80        # `element`'s bit: the move as asked (the app's Cancel), not kept inside the picture

# The app's switches (its heavenfall_options.json keys) that a launcher's off-bit of a row stands for: a row whose
# options the launcher's options turn off shows only while its switch is on (load_settings' "launcher")
SWITCHES = {LAUNCHER_OFF_LAYERED: "layered_gear", LAUNCHER_OFF_QOL: "quality_of_life"}
CHEATS = "cheats"               # the switch of the Cheats group's rows (the gated options)
HALF = 4


def _field(at: int, shift: int, mask: int, codes: list[int], high: int | None = None) -> dict:
    """Where a choice is in the zone: (zone[at] >> shift) & mask is the code kept, codes[place] the code of each value
    (0: no choice, the default). `high` (a wide option's second half, mod_options.wide_options): the code's high four
    bits are in that half, `{"byte": half / 2, "shift": 4 for the high half}`, ORed in above the first's."""
    field = {"byte": at, "shift": shift, "mask": mask, "codes": codes}
    if high is not None:
        field["high"] = {"byte": high >> 1, "shift": (high & 1) * HALF}
    return field


def _wheel_fields(radial: dict, sizes: int, texts: int) -> list[tuple[str, str, list[str], int, dict]]:
    """The wheel's fields in radial_choose's order (radial_choices.h CHOOSE_POSITION on; mod_mailbox.h MAILBOX_WHEEL):
    (id, name's text, values' texts, default place, where the zone keeps it), the zone's bytes as radial_wheel.c
    keeps them (radial_menu.py wheel_zone: byte 6 the position and the size, byte 7 on / off, Auto-Combine and the
    trigger, byte 8 the text size)."""
    from core.interface.radial_menu.radial_draw import load_draw_settings
    from core.interface.radial_menu.radial_editor import size_key, text_key
    from core.interface.radial_menu.radial_menu import POSITIONS, TRIGGERS, ZONE_ENABLED, ZONE_POSITION, ZONE_TEXT

    draw = load_draw_settings()
    if len(draw["sizes"]) != sizes or len(draw["text_sizes"]) != texts:
        raise ModSettingsError("radial_menu.json: the wheel's sizes are not the ones its settings count")
    places = lambda count: list(range(1, count + 1))  # noqa: E731
    return [
        ("position", "wheel_position", ["position_center", "position_right", "position_bottom_left"][:POSITIONS],
         radial["position"], _field(ZONE_POSITION, 0, 0xF, places(POSITIONS))),
        ("enabled", "wheel_enabled", ["wheel_off", "wheel_on"], radial["enabled"], _field(ZONE_ENABLED, 0, 3, [2, 1])),
        ("size", "wheel_size", [size_key(size) for size in draw["sizes"]], radial["size"],
         _field(ZONE_POSITION, HALF, 0xF, places(sizes))),
        ("autocraft", "wheel_autocraft", ["autocraft_off", "autocraft_on"], radial["autocraft"],
         _field(ZONE_ENABLED, 2, 3, [2, 1])),
        ("trigger", "wheel_trigger", ["trigger_tilt", "trigger_flick", "trigger_release", "trigger_zr"][:TRIGGERS],
         radial["trigger"], _field(ZONE_ENABLED, HALF, 7, places(TRIGGERS))),
        ("text", "wheel_text", [text_key(size) for size in draw["text_sizes"]], radial["text"],
         _field(ZONE_TEXT, 0, 0xF, places(texts))),
    ]


def load_app_texts(path: Path = SETTINGS_FILE) -> dict[str, dict[str, str]]:
    """The curated app_texts: {key: {language: text}}, each with every language of LANGUAGES. Refuses a repeated key,
    a language missing or a text that is empty."""
    raw = json.loads(Path(path).read_text(encoding="utf-8")).get("app_texts")
    entries = raw.get("value") if isinstance(raw, dict) else None
    if not isinstance(entries, list):
        raise ModSettingsError("mod_settings.json: app_texts must be {\"value\": [texts], \"description\": ...}")
    texts: dict[str, dict[str, str]] = {}
    for entry in entries:
        key = entry.get("key") if isinstance(entry, dict) else None
        if not isinstance(key, str) or key in texts:
            raise ModSettingsError(f"mod_settings.json: app_texts: the key {key!r} is missing or repeated")
        for _, language in LANGUAGES:
            if not isinstance(entry.get(language), str) or not entry[language].strip():
                raise ModSettingsError(f"mod_settings.json: app_texts: {key} has no {language} text")
        texts[key] = {language: entry[language] for _, language in LANGUAGES}
    return texts


def app_rows(settings: Any, available: Collection[str], wheel: bool = False, cheats_gate: bool = False,
             module: Collection[str] = (), layout: Layout | None = None, path: Path = SETTINGS_FILE) -> dict:
    """The rows file of an Android build whose page has the options `available`, the wheel's row with `wheel`, the
    Cheats group behind the launcher's flag with `cheats_gate` and the quality-of-life module's options `module`, as
    patch_mod_options' `launcher` page has them (page_gates); `settings`: the build's installer options (each option's
    default, default_value). The mailbox's address is `layout`'s (default: the generated layout, the one
    patch_mod_options links the page's code with). Refuses a text missing in English or Spanish and a row that needs
    more than one of the app's switches."""
    from core.interface.hud_elements.hud_elements import ELEMENT_IDS
    layout = layout or load_layout()
    gated, _, launcher_rows = page_gates(available, wheel, cheats_gate, True, module)
    # credits=False: a Credits row opens nothing, so the app has no row for it, and its Other list keeps the plain help
    table = load_settings(path, available=available, aspect=False, wheel=wheel, gated=gated,
                          launcher_rows=launcher_rows, credits=False)
    menu = dict(load_texts(path))
    own = load_app_texts(path)
    keys = {index: key for key, index in message_indices().items()}
    options = {OPTION_IDS[option["key"]]: option for option in load_options(path)}
    wide = wide_options(path)
    gated_ids = {OPTION_IDS[key] for key in gated}

    def text(key: str) -> dict[str, str]:
        found = own.get(key) or menu.get(key)
        if found is None:
            raise ModSettingsError(f"mod_settings.json: no text {key!r} for the app")
        return {app: " ".join(found[language].split("\n")) for app, language in LANGUAGES}

    def needs(row: dict, number: int | None = None) -> list[str]:
        # a row the game hides behind a row of its own page (hidden_by: the START row while Seamless Co-op, a card-zone
        # row the app does not have, is On) needs no switch: the app cannot read that row, and the game's rule applies
        bits = row.get("launcher", 0) & ~ENTRY_HIDDEN
        switches = [switch for bit, switch in SWITCHES.items() if bits & bit]
        if bits & ~sum(SWITCHES) or len(switches) > 1:
            raise ModSettingsError(f"a row the launcher's options {bits:#x} take off: the app has no one switch for it")
        return switches + ([CHEATS] if number in gated_ids else [])

    def option_row(row: dict) -> dict:
        number = row["option"]
        option = options[number]
        half = option_half(number)
        count = len(option["values"])
        return {"kind": "option", "id": option["key"], "option": number, "name": text(option["name"]),
                "help": text(option["help"]), "values": [text(value["label"]) for value in option["values"]],
                "default": default_value(option, settings),
                "zone": _field(half >> 1, (half & 1) * HALF, 0xF, list(range(1, count + 1)), wide.get(option["key"])),
                "needs": needs(row, number)}

    def wheel_row(row: dict) -> dict:
        from core.interface.radial_menu.radial_menu import load_settings as radial_settings
        radial = radial_settings()
        fields = [{"field": at, "id": key, "name": text(name), "values": [text(value) for value in values],
                   "default": default, "zone": zone}
                  for at, (key, name, values, default, zone) in
                  enumerate(_wheel_fields(radial, radial["sizes"], radial["texts"]))]
        return {"kind": "wheel", "id": keys[row["name"]], "name": text(keys[row["name"]]),
                "help": text(keys[row["help"]]),
                "fields": fields, "note": text("edit_slots_note"), "needs": needs(row)}

    def node(row: dict) -> dict | None:
        if "entries" in row:
            inner = [made for made in (node(entry) for entry in row["entries"]) if made is not None]
            if not inner:
                return None
            made = {"kind": "list", "name": text(keys[row["name"]]), "help": text(keys[row["help"]]), "rows": inner}
            if "help_off" in row:   # the list's help without the wheel, for while the wheel's switch is off
                made.update(help_off=text(keys[row["help_off"]]), help_needs=needs({"launcher": row["help_bits"]}))
            return made
        if "option" in row:
            # the bit option (Solo HP (beta)) and the card zone's options (53 on) are out of the app's table of 52
            # requests, whose mailbox copies the first zone only: only the game's page has them
            return option_row(row) if row["option"] < MAILBOX_OPTIONS else None
        if SCREENS[row["screen"]] == "radial_menu":
            return wheel_row(row)
        return None     # the aspect ratio's list (see the module's description)

    rows = [made for made in (node(row) for row in table["entries"]) if made is not None]
    zone = load_zone(path)
    return {"format": FORMAT, "version": VERSION, "signature": _signature(rows),
            "title": text("mod_settings"), "help": text("page_help"), "shown_from": text("shown_from"),
            "shown_none": text("shown_none"),
            "zone": {"size": ZONE_BYTES, "magic": zone["magic"].decode("ascii"), "version": zone["version"],
                     "mark": ZONE_SERIAL},
            "mailbox": {"address": layout.address(MAILBOX), "size": MOD_MAILBOX_SIZE, "magic": MAILBOX_MAGIC,
                        "version": MAILBOX_VERSION, "zone_at": MAILBOX_ZONE_AT, "asked_at": MAILBOX_ASKED_AT,
                        "options": MAILBOX_OPTIONS, "wheel": MAILBOX_WHEEL, "screens_at": MAILBOX_SCREENS_AT,
                        "screens": {"hire_menu": SCREEN_HIRE_MENU}},
            "hud_view": {"address": layout.address(HUD_VIEW), "size": HUD_VIEW_SIZE},
            "hud_request": {"address": layout.address(HUD_REQUEST), "size": HUD_REQUEST_SIZE,
                            "minimap": ELEMENT_IDS["minimap"], "exact": HUD_REQUEST_EXACT},
            "rows": rows}


def _leaves(rows: list[dict]):
    for row in rows:
        if row["kind"] == "list":
            yield from _leaves(row["rows"])
        else:
            yield row


def _signature(rows: list[dict]) -> int:
    """What a request of the app means: each option's number and its values, the wheel's fields and theirs (in
    English), as a CRC-32. The app keeps it in its request file and drops requests made for another (a set whose values
    changed: a place would name another value)."""
    shape = []
    for row in _leaves(rows):
        if row["kind"] == "option":
            shape.append([row["option"], [value["en"] for value in row["values"]]])
        else:
            shape += [[MAILBOX_OPTIONS + field["field"], [value["en"] for value in field["values"]]]
                      for field in row["fields"]]
    return zlib.crc32(json.dumps(sorted(shape), ensure_ascii=False).encode("utf-8"))


def write_app_rows(mod: Path, rows: dict | None) -> Path:
    """`rows` (app_rows) written as the mod folder `mod`'s ROWS_FILE, one record per line; None removes an earlier
    run's. Returns the file's path."""
    out = Path(mod) / ROWS_FILE
    if rows is None:
        out.unlink(missing_ok=True)
        return out
    head = {key: value for key, value in rows.items() if key != "rows"}
    lines = [json.dumps(head, ensure_ascii=False)[:-1] + ', "rows": [']
    lines += ["  " + json.dumps(row, ensure_ascii=False) + ("," if at < len(rows["rows"]) - 1 else "")
              for at, row in enumerate(rows["rows"])]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines + ["]}"]) + "\n", encoding="utf-8", newline="\n")
    return out


__all__ = ["FORMAT", "ROWS_FILE", "VERSION", "app_rows", "load_app_texts", "write_app_rows"]
