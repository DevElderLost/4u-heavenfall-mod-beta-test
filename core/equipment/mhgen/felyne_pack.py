"""MH Generations' Felyne (Palico) models as MH4U archives, and the executable tables their new model numbers need.

A Felyne's gear is three archives per model number, `data/o_helm<N>`, `o_body<N>` and `o_we<N>`, that MHGen keeps in
`arc/otomo/mod/<N>/{h,b,w}.arc` (and the weapon's sounds in `arc/otomo/wp_se/<N>.arc`). The two games number their
models differently, so a MHGen model is written at a number of MH4U's own (FIRST_MODEL on, past the 113 it has), fixed
per model (model_number). Four per-model tables of the executable end at model 113 (or hold nothing past it): the masks
of the base Felyne's parts that a helm and a body leave showing, the helm's cloth bit and the weapon's sound path. They
move to the extension with the new entries.

The Felyne's base model draws all its parts (head, torso, limbs, ears, eyes, tail); a MH4U armor piece is an overlay
that hides a few of them. MHGen's pieces carry their own skin patches where the base would show, so a converted
piece hides every part it replaces and only lets the ears, eyes and tail show when its display flags say so
(head_mask, body_mask).
"""

import re
import struct
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from core.game.files.arc import Arc, ArcEntry, parse_arc, write_arc
from core.game.executable import session, version_hooks
from core.game.executable.canonical import TRAP
from core.game.executable.code_space import CodeSpaceError, Layout, bl_target, branch_word, load_layout
from core.equipment.mhgen import convert, equipment_pack as pack, felyne_body, felyne_hang, looks, sound
from core.equipment.mhgen.felyne_face import (base_face_samples, carry_coats, draw_in_group_zero, dress_bare_skin,
                                               fit_head, hide_additive, hide_second_form)
from core.equipment.mhgen.gear_data import FELYNE_WEAPON_SIZE, XX_FORMAT, GenGame, japanese_texts
from core.equipment.mhgen.felyne_skin import reweight_cloth
from core.equipment.mhgen.tables import CODE_BASE, hair_flags, repoint

# The ported monsters' Felyne sets: the MHGen model of each, and the MH4U model
# that already is the same look (Alatreon's "F Escador" is MHGen's model 16).
MHGEN_MODELS = {"mizutsune": 124, "great_maccao": 119, "glavenus": 121}
MH4U_MODELS = {"alatreon": 70}

GAME_MODELS = 114              # MH4U's Felyne models 0-113: what its per-model tables hold
FIRST_MODEL = 114              # the first number a MHGen model takes
FIRST_LOOK = 118               # model N of MH XX's folders is number FIRST_LOOK + N (117 is Valstrax's)
LAST_SOURCE = 214              # the highest folder at its own number (215, MHGU's DUMMY records, takes a spare)
SPARE_MODELS = 4               # numbers past the looks: Astalos' 333, folder 215's 334, two for the next sets
                               # (FELYNE_IDS in the 44 bytes of felyne_looks.KNOWN_BYTES)
FELYNE_IDS = FIRST_LOOK + LAST_SOURCE + 1 + SPARE_MODELS      # entries of the moved tables, and the numbers in use
# The ported monsters' sets keep the numbers they first took, so a set never changes number (fix mode).
# 191: Valstrax, 122: Astalos (both XX only). 114-117 were the spares before the
# looks (118 on); the next ported sets take the numbers past the last look: FIRST_LOOK + LAST_SOURCE + 1 (333) on
# The Deviants' sets (folders 184 Boltreaver, 151 Hellblade, 185 Soulseer) wear the number of their own look
# (FIRST_LOOK + folder): the files are the same, so a run with both writes them once (`merged`); no spare is used.
# So do Nargacuga's X set (folder 18, 136) and Silverwind's two G sets (folder 147, 265).
# Lagiacrus's three sets and spears (folder 73, 191) too.
# Thunderlord Zinogre's two sets and spears (folder 148) too.
# 215 (XX's Nyakka collaboration set, a look since its names are ours) would be 333, Astalos' number: it takes the
# next spare, 334; 335 and 336 are the spares left.
MODEL_SLOTS = {124: 114, 119: 115, 121: 116, 191: 117, 122: 333, 184: FIRST_LOOK + 184, 151: FIRST_LOOK + 151,
               185: FIRST_LOOK + 185, 18: FIRST_LOOK + 18, 147: FIRST_LOOK + 147,
               73: FIRST_LOOK + 73, 148: FIRST_LOOK + 148, 215: 334}
PARTS = {"helm": "h", "body": "b", "we": "w"}   # MH4U's archive prefix `o_<part>` -> MHGen's file

# The update's tables (VA; file offset + CODE_BASE) and the literal words their readers load them from. All
# readers of the masks and the cloth bits: FUN_002f8e30 / FUN_002f8e1c (a u16 per model) and FUN_006963d0,
# FUN_006970d0, FUN_0069915c (a byte per helm model, bit 0).
HEAD_MASKS, HEAD_MASK_LITERALS = 0xF5AF60, (0x2F8E40,)
BODY_MASKS, BODY_MASK_LITERALS = 0xF5B044, (0x2F8E2C,)
HEAD_CLOTH, HEAD_CLOTH_LITERALS = 0xFB832C, (0x6963F0, 0x6972C4, 0x6993FC)
# The weapon's sound path, a pointer per model (0 none) read by FUN_0030e8c0 from the literal at 0x30F188: model m
# at SOUND_PATHS + 4 * m. Models 114-117 are free (0); a table of other paths follows, so it moves too.
SOUND_PATHS, SOUND_PATH_LITERALS = 0xEFC4FC, (0x30F188,)
SOUND_SLOT = 32                # a block of FELYNE_IDS - FIRST_MODEL strings of this size
SOUND_PATH = "sound\\se\\otomo\\wp\\snd_otm_wp{:03d}"
LOBBY_JOINTS = 0x697B00        # FUN_00697b00(manager, actor): str r4, [sp, #-4]!, the whole function replaced
QUEST_JOINTS = 0x699D5C        # FUN_00699d5c(manager, actor, model, pair): push {r4-r9, lr}
SCENE_JOINTS = 0x1A15E4        # FUN_001a0ab8: ldr r1, [sp, #8], its body before FUN_006997c4, r4 the actor
JOINT_WORDS = {LOBBY_JOINTS: 0xE52D4004, QUEST_JOINTS: 0xE92D43F0, SCENE_JOINTS: 0xE59D1008}
# A version whose FUN_001a0ab8 keeps the body elsewhere: the site
# is the trap word of a hole in the canonical image, and the patch notes the version's own word: {version key: (its
# address, its word, the stub there)}. MH4G: `ldr r1, [sp, #4]`.
# FUN_00696120, a cat's weapon on its back: `ldr r1, =positions` once the record is picked (felyne_hang.c); MH4G's own
# place: curated/version_hooks.json
HANG_SITE = 0x696368
HANG_WORD = 0xE59F1058
# FUN_0097a938, a quest cat's frame: `ldr r0, [r5, #0xe28]` before its write of the weapon's drawn byte (felyne_hang.c)
QUEST_SITE = 0x97ACF8
QUEST_WORD = 0xE5950E28
VERSION_JOINTS = {SCENE_JOINTS: {"jpn_base": (0x19A894, 0xE59D1004, "felyne_scene_joints_stub_sp4")}}
# A cat's coat on an MH XX piece's skin patch (felyne_coat.c): the
# calls of FUN_006973d0 (a lobby cat's colouring, every frame; one a tail call, `b`) and of FUN_00972e78 (a quest cat's,
# at its setup and every frame), and FUN_001a0ab8's `mov r3, r5` before its helm's and its body's FUN_006997c4 (a
# cutscene cat; MH4G's own places: curated/version_hooks.json).
LOBBY_COLOUR, QUEST_COLOUR = 0x6973D0, 0x972E78
COAT_LOBBY_CALLS = (0xB7A3FC, 0xC3A25C, 0xC3A278, 0xC432B4, 0xC432D0, 0xC43500, 0xC4351C, 0xC4354C)
COAT_LOBBY_JUMP = 0xB7A418
COAT_QUEST_CALLS = (0x991754, 0x9A78F0)
COAT_SCENE_HELM, COAT_SCENE_BODY = 0x1A113C, 0x1A15E8
MOV_R3_R5 = 0xE1A03005

# The masks' bits: set shows the base model's part (FUN_001a0ab8; a clear bit hides it). The base's other head
# groups are bits 0, 4, 5, 8, the body's 1, 2, 3, 6, 7, 9, 10: a converted piece hides them all.
SHOWN = 0x3FFF                 # a mask that hides nothing: the game's own value for "no equipment"
HEAD_EARS, HEAD_EYES, BODY_TAIL = 0x0800, 0x2000, 0x1000
HEAD_FACE = 0x0031             # the base head: skin (groups 0, 5) and whiskers (group 4), mask bits 0, 4, 5
# MHGen's display flags (rPlayerPartsDisp, per object 2-33; a clear bit hides): ears are bit 0 of the first word,
# eyes bit 1 of the second, tails bit 2 of the first, on objects 2-6 (the tails; the others hold the rest).
EARS_FLAG, EYES_FLAG, TAIL_FLAG = 0x0001, 0x0002, 0x0004
TAIL_OBJECTS = range(2, 7)

MHGEN_SOUNDS = "arc/otomo/wp_se/{:03d}.arc"
SKIN_ARC = "arc/otomo/mod/skin/000.arc"   # the first coat: its texture is the one the pieces name as their skin
COAT_ARC = "arc/otomo/mod/skin/{:03d}.arc"   # MH XX's skin n: MH4U's coat byte n
COATS = 6                                    # MH4U's coat bytes 0-5 (data/otomo001-006)
ARMOR_MODEL, ARMOR_FORMS = 6, 0x1D         # an `otArmorData` record of MH XX: its model, and non-zero for two forms
ARMOR_HEAD = 0x0C                          # its byte that is 0 when the record has no head piece (a whole suit's)
ARMOR_PRICE = 8                            # its u32 price (gear_data.parse_felyne_armor)
ARMOR_DYES = {"head": 0x1F, "body": 0x20}  # its default colour of each part: an entry of XX's palette
# The mesh group of a Felyne piece's plain glow, which MH XX draws only while the cat is in a status (its weapon update
# 0xA2F69C): hidden; every other glow shows.
STATUS_GLOW = 21
WEAPON_MODEL, WEAPON_PRICE = 4, 25         # an `otWeaponData` record: u16 model, u32 price (parse_felyne_weapon)
ARMOR_RARITY, WEAPON_RARITY = 7, 22         # each record's rarity - 1
ARMOR_STRINGS, WEAPON_STRINGS = 4, 2        # their texts per record: head and body name first / the weapon's name first
PLACEHOLDER_NAMES = ("", "Invalid Message", "―")   # XX's Japanese text where a record has no piece of that part
DONOR_WEAPON = "data/o_we001.arc"   # a MH4U Felyne weapon whose sounds a model without its own gets
WAVES, BANK_ENTRIES, MAX_REQUEST = ("down", "up"), 3, 3   # what MH4U's Felyne weapon banks hold (o_we001: 3, 0-3)
FELYNE_FILE = re.compile(r"(?:loc/)?data/o_(?:helm|body|we)(\d{3})\.arc")
SOUND_STRING = re.compile(rb"sound\\se\\otomo\\wp\\[ -~]+?(?=\x00)")
MANIFEST = "mhgen_felyne_files.txt"   # in the mod folder: the archives written into romfs/data
DATA_DIR = Path("romfs") / "data"


@dataclass(frozen=True)
class FelyneModel:
    source: int   # MHGen's model number
    model: int    # the MH4U number it is written at


@dataclass(frozen=True)
class FelyneNeeds:
    """What patch_executable writes, per MH4U model number."""
    head_masks: dict[int, int]       # model -> mask (HEAD_EARS | HEAD_EYES, or 0)
    body_masks: dict[int, int]       # model -> mask (BODY_TAIL or 0, and the base body groups it shows)
    head_cloth: frozenset[int]       # helm models whose archive has cloth (bit 0 of HEAD_CLOTH)
    weapons: frozenset[int]          # weapon models whose archive has sounds (their path slot)
    weapon_hangs: dict[int, felyne_hang.Hang] = field(default_factory=dict)   # MH XX weapon model -> place on the back
    weapon_forms: dict[int, felyne_hang.Form] = field(default_factory=dict)   # one of them -> its two forms' groups


@dataclass(frozen=True)
class FelynePack:
    models: tuple[FelyneModel, ...]
    files: dict[str, bytes]          # path in romfs (data/o_helm114.arc) -> the archive
    needs: FelyneNeeds
    sources: dict[str, tuple[str, ...]] = field(default_factory=dict)   # romfs path -> MH XX files read


def model_number(source: int) -> int:
    """The MH4U number of the Felyne model in folder `source`, whichever others are on (a look, a ported set)."""
    return MODEL_SLOTS.get(source, FIRST_LOOK + source)


def plan_models(sources: Sequence[int], taken: Collection[int] = ()) -> list[FelyneModel]:
    """The MH4U number of each MHGen Felyne model in `sources`, in order (model_number). `taken`: the numbers MH4U's
    files use. ValueError when a model repeats, its number is taken or past the tables."""
    if len(set(sources)) != len(sources):
        raise ValueError(f"a Felyne model twice in {list(sources)}")
    out = []
    for source in sources:
        model = model_number(source)
        if model >= FELYNE_IDS:
            raise ValueError(f"no Felyne model number for folder {source}: the tables end at {FELYNE_IDS - 1}")
        if model in taken:
            raise ValueError(f"MH4U already has files for Felyne model {model}")
        out.append(FelyneModel(source, model))
    return out


def mh4u_models(m4) -> set[int]:
    """The Felyne model numbers MH4U has files for (`m4`, a RomFS), the downloadable ones in loc/data included."""
    return {int(match[1]) for path in m4.walk() if (match := FELYNE_FILE.fullmatch(path))}


# ----- the parts the base model still shows ------------------------------------------------------------------


def head_mask(arc: Arc) -> int:
    """The head mask of MHGen helm archive `arc`: the ears (HEAD_EARS) and eyes (HEAD_EYES) its display flags
    leave showing, none of the base's other head parts. Everything shows without flags."""
    flags = hair_flags(arc)
    if not flags:
        return HEAD_EARS | HEAD_EYES
    ears = all(first & EARS_FLAG for first, _ in flags.values())
    eyes = all(second & EYES_FLAG for _, second in flags.values())
    return (HEAD_EARS if ears else 0) | (HEAD_EYES if eyes else 0)


def game_head_mask(arc: Arc) -> int:
    """The mask the game gets for helm archive `arc`: head_mask, and where the eyes show also the base head
    (HEAD_FACE: its skin and whiskers), so that the eyes lie on the Felyne's own coat and not on the helm's skin patch,
    which is another colour; the patch, whiskers included, is hidden (felyne_face)."""
    mask = head_mask(arc)
    return mask | HEAD_FACE if mask & HEAD_EYES else mask


def body_mask(arc: Arc, groups: Collection[int] = ()) -> int:
    """The body mask of MHGen body archive `arc`: BODY_TAIL when no tail object is hidden, and the base's body
    `groups` that show under it in place of its skin patch (felyne_body.fit_body), none of its other body parts."""
    flags = hair_flags(arc)
    shown = sum(1 << group for group in set(groups))
    if not flags:
        return BODY_TAIL | shown
    tail = all(flags.get(obj, (0xFFFF, 0xFFFF))[0] & TAIL_FLAG for obj in TAIL_OBJECTS)
    return (BODY_TAIL if tail else 0) | shown


# ----- archives ----------------------------------------------------------------------------------------------


def mhgen_file(source: int, part: str) -> str:
    return f"arc/otomo/mod/{source:03d}/{PARTS[part]}.arc"


def mh4u_file(model: int, part: str) -> str:
    return f"data/o_{part}{model:03d}.arc"


def _renamed(arc: Arc, model: FelyneModel) -> Arc:
    """`arc` with its entries and texture paths at model.model: the model's folder and its numbered files."""
    folder, new_folder = f"otomo\\mod\\ot{model.source:03d}\\", f"otomo\\mod\\ot{model.model:03d}\\"
    number = re.compile(rf"(?<=[a-z]){model.source:03d}(?=_|$)")

    def rename(path: str) -> str:
        return new_folder + number.sub(f"{model.model:03d}", path[len(folder):]) if path.startswith(folder) else path
    return pack._renamed(arc, rename)


def _converted(source: bytes, source_shaders, target_shaders, model: FelyneModel) -> Arc:
    """MHGen archive `source` converted (convert.convert_arc), at the model's number, with its materials fitted to
    MH4U's Felyne gear (convert.fit_felyne_materials)."""
    arc = _renamed(convert.convert_arc(parse_arc(source), source_shaders, target_shaders), model)
    for entry in arc.entries:
        if entry.type_hash == convert.MRL:
            entry.data = convert.fit_felyne_materials(entry.data, target_shaders[1])
    return arc


def form_models(rom) -> frozenset[int]:
    """The Felyne models whose armor has two forms, as MH XX's table marks them (ARMOR_FORMS of `otArmorData`, `rom`
    its RomFS): their groups 1 and 2 are not armor worn together, unlike those of an unmarked model. A game with no
    such byte has none."""
    game = GenGame(rom, names={})
    if game.fmt is not XX_FORMAT:
        return frozenset()
    return frozenset(r[ARMOR_MODEL] for r in game.records("otArmorData", game.fmt.felyne_armor_size) if r[ARMOR_FORMS])


def xx_felyne_dyes(rom) -> dict[tuple[str, int], int]:
    """(part "head" or "body", model folder) -> MH XX's default colour (0xRRGGBB) of that Felyne piece, which MH XX
    puts on its materials of mesh group 3 (FUN_0026045c): the
    entry of XX's palette (looks.PALETTE_TABLE) that `otArmorData` names, +0x1F for the head, +0x20 for the body. Every
    record of a model names the same. A game without the tables (not XX) has none."""
    game = GenGame(rom, names={})
    if game.fmt is not XX_FORMAT:
        return {}
    palette = looks.palette(rom)
    dyes: dict[tuple[str, int], int] = {}
    for record in game.records("otArmorData", game.fmt.felyne_armor_size):
        for part, at in ARMOR_DYES.items():
            if record[at] < len(palette):
                dyes.setdefault((part, record[ARMOR_MODEL]), palette[record[at]])
    return dyes


def xx_felyne_prices(rom) -> dict[tuple[str, int], int]:
    """(part, model folder) -> what forging a Felyne piece of that model costs in MH XX (`rom` its RomFS):
    `otArmorData`'s price (one record serves the head and the body, each forged at it) and `otWeaponData`'s; the
    cheapest record of a model. A game with no such tables (not XX) has none."""
    game = GenGame(rom, names={})
    if game.fmt is not XX_FORMAT:
        return {}
    prices: dict[tuple[str, int], int] = {}

    def keep(key: tuple[str, int], price: int) -> None:
        prices[key] = min(price, prices.get(key, price))

    for record in game.records("otArmorData", game.fmt.felyne_armor_size):
        for part in ("head", "body"):
            keep((part, record[ARMOR_MODEL]), struct.unpack_from("<I", record, ARMOR_PRICE)[0])
    for record in game.records("otWeaponData", FELYNE_WEAPON_SIZE):
        keep(("weapon", struct.unpack_from("<H", record, WEAPON_MODEL)[0]),
             struct.unpack_from("<I", record, WEAPON_PRICE)[0])
    return prices


def xx_felyne_names(rom) -> dict[tuple[str, int], str]:
    """(part, model folder) -> MH XX's own Japanese name of a Felyne piece of that model (`rom` its RomFS), what
    MH4G's Japanese text names a look by (read from the player's game, never copied
    into the repository): the name of the model's first record by rarity, then index, that has a real one (not
    PLACEHOLDER_NAMES; `otWeaponData`'s record 0 is a test record). A game with no such text (not XX) has none."""
    game = GenGame(rom, names={})
    armor, weapons = japanese_texts(rom, "otArmorData"), japanese_texts(rom, "otWeaponData")
    if game.fmt is not XX_FORMAT or armor is None or weapons is None:
        return {}
    found: dict[tuple[str, int], tuple[int, int, str]] = {}

    def keep(key: tuple[str, int], rarity: int, index: int, name: str) -> None:
        if name.strip() not in PLACEHOLDER_NAMES and (rarity, index) < found.get(key, (rarity, index + 1, ""))[:2]:
            found[key] = (rarity, index, name)

    for index, record in enumerate(game.records("otArmorData", game.fmt.felyne_armor_size)):
        for offset, part in enumerate(("head", "body")):
            if ARMOR_STRINGS * index + offset < len(armor):
                keep((part, record[ARMOR_MODEL]), record[ARMOR_RARITY], index, armor[ARMOR_STRINGS * index + offset])
    for index, record in enumerate(game.records("otWeaponData", FELYNE_WEAPON_SIZE)):
        if index and WEAPON_STRINGS * index < len(weapons):
            keep(("weapon", struct.unpack_from("<H", record, WEAPON_MODEL)[0]), record[WEAPON_RARITY], index,
                 weapons[WEAPON_STRINGS * index])
    return {key: name for key, (_, _, name) in found.items()}


def skin_texture(rom) -> ArcEntry | None:
    """The placeholder skin that MH XX's and MHGen's Felyne pieces name (the first coat's texture, `rom`'s RomFS),
    as MH4U reads it; None for a game without the file."""
    if not rom.exists(SKIN_ARC):
        return None
    entry = next((e for e in parse_arc(rom.read(SKIN_ARC)).entries if e.type_hash == convert.TEX), None)
    return None if entry is None else ArcEntry(entry.name, entry.type_hash, convert.convert_tex(entry.data),
                                               convert.MH4U_FLAGS.get(entry.type_hash, convert.MH4U_DEFAULT_FLAGS))


def coat_textures(rom) -> list[ArcEntry]:
    """MH XX's skin textures of MH4U's coats 0 to COATS - 1 (`rom`'s RomFS: COAT_ARC), as MH4U reads them, in order;
    none for a game that lacks one."""
    if not all(rom.exists(COAT_ARC.format(n)) for n in range(COATS)):
        return []
    out = []
    for n in range(COATS):
        entry = next((e for e in parse_arc(rom.read(COAT_ARC.format(n))).entries if e.type_hash == convert.TEX), None)
        if entry is None:
            return []
        out.append(ArcEntry(entry.name, entry.type_hash, convert.convert_tex(entry.data),
                            convert.MH4U_FLAGS.get(entry.type_hash, convert.MH4U_DEFAULT_FLAGS)))
    return out


def _armor_arc(source: bytes, source_shaders, target_shaders, model: FelyneModel, cloth: bool,
               skin: ArcEntry | None = None, forms: bool = False, dye: int | None = None) -> Arc:
    """MHGen armor archive `source` converted. `skin`: the texture a material with none gets (dress_bare_skin);
    `forms`: the model's armor has two forms, of which it keeps the game's at rest (hide_second_form). `cloth`: it
    keeps its CTC. `dye`: MH XX's default colour of the piece (0xRRGGBB, xx_felyne_dyes) on its dyed materials
    (convert.dye_materials)."""
    arc = _converted(source, source_shaders, target_shaders, model)
    if dye is not None:
        for entry in arc.entries:
            if entry.type_hash == convert.MRL:
                entry.data = convert.dye_materials(entry.data, target_shaders[1], dye)
    if skin is not None:
        dress_bare_skin(arc, target_shaders[1], skin)
    if forms:
        hide_second_form(arc)
    if not cloth:
        arc.entries = [e for e in arc.entries if e.type_hash != convert.CTC]
        for entry in arc.entries:
            if entry.type_hash == convert.MOD:
                entry.data = reweight_cloth(entry.data)
    return arc


def head_arc(source: bytes, source_shaders, target_shaders, model: FelyneModel,
             faces: Mapping[str, Sequence] | None = None, skin: ArcEntry | None = None, forms: bool = False,
             dye: int | None = None) -> Arc:
    """MHGen helm archive `source` as MH4U's `o_helm<N>`, keeping its cloth (CTC): the game loads it for the
    helms whose bit of HEAD_CLOTH is set. A helm that shows the base's eyes or ears (head_mask) gets every surface
    that lies on them sunk behind them (felyne_face.fit_head; `faces`: face_samples of the base Felyne): the two
    would share their depth and win some pixels in each frame. Without `faces` only the skin patch of a helm that
    shows the eyes is hidden. `skin`, `forms`, `dye`: as _armor_arc; a helm's bare copy of the head is such a patch.
    Its glows show but the status glow (STATUS_GLOW). Last, every mesh it draws goes to group 0, the one the game draws
    on a helm (felyne_face.draw_in_group_zero)."""
    arc = _armor_arc(source, source_shaders, target_shaders, model, True, skin, forms, dye)
    mask = game_head_mask(parse_arc(source))
    samples = [p for bit, kind in ((HEAD_EYES, "eyes"), (HEAD_EARS, "ears")) if mask & bit and faces
               for p in faces[kind]]
    head = faces["head"] if mask & HEAD_FACE and faces and "head" in faces else ()
    fit_head(arc, target_shaders[1], samples, bool(mask & HEAD_EYES), head)
    hide_additive(arc, target_shaders[1], groups={STATUS_GLOW})
    draw_in_group_zero(arc)
    return arc


def body_arc(source: bytes, source_shaders, target_shaders, model: FelyneModel, skin: ArcEntry | None = None,
             forms: bool = False, dye: int | None = None) -> Arc:
    """MHGen body archive `source` as MH4U's `o_body<N>`, without its cloth: the game's Felyne body path
    (FUN_001a0ab8) attaches no chain, and no MH4U body archive has a CTC or weights a cloth joint, so the weight of
    those joints goes to their parent (reweight_cloth). `skin`, `forms`, `dye`: as _armor_arc. Its glows show but the
    status glow (STATUS_GLOW)."""
    arc = _armor_arc(source, source_shaders, target_shaders, model, False, skin, forms, dye)
    hide_additive(arc, target_shaders[1], groups={STATUS_GLOW})
    return arc


def _bank_paths(data: bytes) -> list[str]:
    """The wave path of each entry of a MH4U sound bank (one group)."""
    at = sound.BANK_HEADER
    out = []
    for _ in range(struct.unpack_from("<I", data, 0x0C)[0]):
        end = data.find(b"\x00", at)
        out.append(data[at:end].decode("ascii"))
        at = end + 5 + sound.BANK_ENTRY
    return out


def _trim_bank(data: bytes, keep: int) -> bytes:
    """MH4U sound bank `data` (one group) with its first `keep` entries only."""
    count = struct.unpack_from("<I", data, 0x0C)[0]
    if struct.unpack_from("<I", data, sound.BANK_GROUPS)[0] != 1 or count < keep:
        raise ValueError("a Felyne sound bank of another layout")
    at = sound.BANK_HEADER
    for _ in range(keep):
        at = data.find(b"\x00", at) + 5 + sound.BANK_ENTRY
    out = bytearray(data[:at] + data[len(data) - sound.BANK_TRAILER:])
    struct.pack_into("<I", out, 0x0C, keep)
    out[sound.BANK_FLAGS_AT - 1] = 2 * keep   # the group's descriptor: 2 x its entries
    return bytes(out)


def _trim_requests(data: bytes, max_id: int) -> bytes:
    """MH4U sound requests `data` with the records of ids up to `max_id`."""
    count, end = struct.unpack_from("<II", data, 8)
    records = [data[sound.REQUEST_HEADER + i * sound.REQUEST:sound.REQUEST_HEADER + (i + 1) * sound.REQUEST]
               for i in range(count)]
    kept = [r for r in records if struct.unpack_from("<H", r)[0] <= max_id]
    new_end = sound.REQUEST_HEADER + len(kept) * sound.REQUEST
    return (b"SREQ" + struct.pack("<III", sound.REQUEST_VERSION, len(kept), new_end) + b"".join(kept)
            + struct.pack("<I", new_end + 4) + data[end + 4:])


def weapon_sounds(source: Arc, model: FelyneModel) -> list[ArcEntry]:
    """MHGen's Felyne weapon sound archive `source` (`wp_se/<N>.arc`) as the sound entries of a MH4U `o_we<N>` at
    model.model: the weapon's own waves, a bank of the first BANK_ENTRIES entries and the requests up to
    MAX_REQUEST (the shape of MH4U's own). MHGen adds the shared hit and whoosh waves and requests 11-14, which
    MH4U's code never asks for. ValueError when an entry does not convert."""
    old, new = f"{model.source:03d}", f"{model.model:03d}"

    def rename(path: str) -> str:
        return (path.replace("\\se\\neko\\wp\\", "\\se\\otomo\\wp\\").replace("\\wav\\", "\\wave\\")
                .replace("neko_wp" + old, "otm_wp" + new))

    waves, bank, requests = {}, None, None
    for entry in source.entries:
        if entry.type_hash == sound.GEN_WAVE:
            waves[rename(entry.name)] = sound.convert_wave(entry.data)
        elif entry.type_hash == sound.GEN_BANK:
            bank = _trim_bank(sound.convert_bank(entry.data, rename), BANK_ENTRIES)
            name = rename(entry.name)
        elif entry.type_hash == sound.GEN_REQUESTS:
            requests = entry.data
        else:
            raise ValueError(f"a sound entry of unknown type {entry.type_hash:#010x}: {entry.name}")
    if bank is None or requests is None:
        raise ValueError("a Felyne weapon sound archive without its bank or its requests")
    out = []
    for path in dict.fromkeys(_bank_paths(bank)):
        if path not in waves:
            raise ValueError(f"the bank names {path}, which the archive lacks")
        out.append(ArcEntry(path, sound.WAVE, waves[path], convert.MH4U_DEFAULT_FLAGS))
    requests = _trim_requests(sound.convert_requests(requests, rename), MAX_REQUEST)
    out.append(ArcEntry(name, sound.SOUND_BANK, bank, convert.MH4U_DEFAULT_FLAGS))
    out.append(ArcEntry(name, sound.SOUND_REQUEST, requests, convert.MH4U_DEFAULT_FLAGS))
    return out


def _donor_sounds(donor: Arc, model: FelyneModel) -> list[ArcEntry]:
    """The sound entries of MH4U Felyne weapon archive `donor`, named for model.model (same length)."""
    entries = [e for e in donor.entries if e.type_hash in sound.SOUND_TYPES]
    bank = next((re.search(r"wp(\d{3})", e.name) for e in entries if e.type_hash == sound.SOUND_BANK), None)
    if bank is None:
        raise ValueError("the donor archive has no weapon sounds")
    old, new = f"wp{bank[1]}", f"wp{model.model:03d}"
    return [ArcEntry(e.name.replace(old, new), e.type_hash, e.data.replace(old.encode(), new.encode()), e.flags)
            for e in entries]


def weapon_arc(source: bytes, source_shaders, target_shaders, model: FelyneModel, donor: Arc | None = None,
               own_sounds: Arc | None = None, donor_used: list | None = None) -> Arc:
    """MHGen weapon archive `source` as MH4U's `o_we<N>`, with MHGen's own sounds (`own_sounds`, wp_se/<N>.arc;
    weapon_sounds) or, without them or when they do not convert, those of MH4U Felyne weapon archive `donor`
    renamed (`donor_used`, when given, then gets a True appended). A weapon with neither has no sound. Its glows show
    but the status glow (STATUS_GLOW, felyne_face.hide_additive); a weapon of two forms keeps both, which the game
    switches (felyne_hang.c)."""
    arc = _converted(source, source_shaders, target_shaders, model)
    hide_additive(arc, target_shaders[1], groups={STATUS_GLOW})
    if own_sounds is not None:
        try:
            arc.entries += weapon_sounds(own_sounds, model)
            return arc
        except ValueError:
            pass  # the donor's then
    if donor is not None:
        arc.entries += _donor_sounds(donor, model)
        if donor_used is not None:
            donor_used.append(True)
    return arc


def convert_models(gen, m4, sources: Sequence[int], xx=None, xx_sources: Collection[int] = (),
                   parts: Mapping[int, Collection[str]] | None = None) -> FelynePack:
    """The archives of MHGen's Felyne models `sources` (`gen`, a RomFS of MH Generations) at MH4U numbers
    (plan_models against the files of `m4`, a RomFS), and what the executable needs for them. A model MHGen lacks
    a part of gets no archive for it. ValueError for a model MHGen has none of, or one that does not convert.
    The models of `xx_sources` (those a monster ported from MH XX wears) are read from `xx`, MH XX's RomFS, which
    holds the same files; `gen` may then be None. `parts`: only these parts of a model (PARTS' keys), default all."""
    models = plan_models(sources, mh4u_models(m4))
    m4_shaders = convert.shader_records(m4.read(pack.SHADER_PACKAGE))
    shaders_of, looks_of, types_of, dyes_of = {}, {}, {}, {}

    def source_of(model: int):
        """(RomFS, shader records) the Felyne model `model` is read from."""
        rom = xx if model in xx_sources else gen
        if rom is None:
            raise ValueError(f"Felyne model {model} needs {'MH XX' if model in xx_sources else 'MH Generations'}")
        if id(rom) not in shaders_of:
            shaders_of[id(rom)] = (convert.shader_records(rom.read(pack.SHADER_PACKAGE)), m4_shaders)
            looks_of[id(rom)] = (skin_texture(rom), form_models(rom), coat_textures(rom))
            dyes_of[id(rom)] = xx_felyne_dyes(rom)
            types_of[id(rom)] = (felyne_hang.hang_types(rom), felyne_hang.weapon_forms(rom))
        return rom, shaders_of[id(rom)]

    donor = parse_arc(m4.read(DONOR_WEAPON)) if m4.exists(DONOR_WEAPON) else None
    faces = None   # the base Felyne's eyes and ears, read when the first helm needs them
    # model folder -> the base groups its body, or its helm that hides the eyes, shows (felyne_body)
    under = {part: felyne_body.load_groups(kind) for part, kind in (("body", "bodies"), ("helm", "helms"))}
    bases = None   # the base Felyne's model of each coat, read when the first piece shows some

    def shown(arc: Arc, part: str, keep=()) -> tuple[int, ...]:
        """The base groups the `part` of this model shows, its patch hidden (felyne_body.show_base)."""
        nonlocal bases
        groups = under[part].get(model.source, ())
        if groups and bases is None:
            bases = felyne_body.base_models(m4)
        return felyne_body.show_base(arc, m4_shaders[1], bases or (), groups, keep)
    files: dict[str, bytes] = {}
    xx_read: dict[str, tuple[str, ...]] = {}   # the archives made from `xx` -> the files read
    head_masks, body_masks, cloth, weapons, hangs, weapon_forms = {}, {}, set(), set(), {}, {}
    for model in models:
        rom, shaders = source_of(model.source)      # the game this model is read from
        skin, marked, coats = looks_of[id(rom)]
        forms = model.source in marked
        found = [part for part in PARTS if rom.exists(mhgen_file(model.source, part))
                 and (parts is None or part in parts[model.source])]
        if not found:
            raise ValueError(f"MH Generations has no Felyne model {model.source}")
        for part in found:
            read = [mhgen_file(model.source, part)]
            source = rom.read(read[0])
            if part == "helm":
                faces = faces or base_face_samples(m4)
                dye = dyes_of[id(rom)].get(("head", model.source))
                arc = head_arc(source, *shaders, model, faces, skin, forms, dye)
                mask = game_head_mask(parse_arc(source))
                if not mask & HEAD_EYES:
                    mask |= sum(1 << g for g in shown(arc, part, faces["ears"] if mask & HEAD_EARS else ()))
                head_masks[model.model] = mask
                if convert.CTC in {e.type_hash for e in arc.entries}:
                    cloth.add(model.model)
            elif part == "body":
                arc = body_arc(source, *shaders, model, skin, forms, dyes_of[id(rom)].get(("body", model.source)))
                body_masks[model.model] = body_mask(parse_arc(source), shown(arc, part))
            else:
                own = MHGEN_SOUNDS.format(model.source)
                if rom.exists(own):
                    read.append(own)
                arc = weapon_arc(source, *shaders, model, donor, parse_arc(rom.read(own)) if rom.exists(own) else None,
                                 donor_used=(used := []))
                if used:
                    read.append("mh4u:" + DONOR_WEAPON)
                if any(e.type_hash in sound.SOUND_TYPES for e in arc.entries):
                    weapons.add(model.model)
                types, forms_of = types_of[id(rom)]
                if types:
                    hangs[model.model] = felyne_hang.weapon_hang(model.source, types)
                    if model.source in forms_of:
                        weapon_forms[model.model] = forms_of[model.source]
            if part != "we" and carry_coats(arc, m4_shaders[1], coats):
                read += [COAT_ARC.format(n) for n in range(COATS)]   # the coats' textures, for the skin patch
            elif skin is not None and any(e.data is skin.data for e in arc.entries):
                read.append(SKIN_ARC)      # dress_bare_skin added the skin texture, bytes of the coat's archive
            files[mh4u_file(model.model, part)] = write_arc(arc)
            if rom is xx:
                xx_read[mh4u_file(model.model, part)] = tuple(read)
    return FelynePack(tuple(models), files, FelyneNeeds(head_masks, body_masks, frozenset(cloth), frozenset(weapons),
                                                        hangs, weapon_forms), xx_read)


def merged(first: FelynePack | None, second: FelynePack | None) -> FelynePack | None:
    """Both packs as one, for the files of a run (a number is one model, so a file both hold is the same)."""
    if first is None or second is None:
        return first or second
    needs = FelyneNeeds({**first.needs.head_masks, **second.needs.head_masks},
                        {**first.needs.body_masks, **second.needs.body_masks},
                        first.needs.head_cloth | second.needs.head_cloth, first.needs.weapons | second.needs.weapons,
                        {**first.needs.weapon_hangs, **second.needs.weapon_hangs},
                        {**first.needs.weapon_forms, **second.needs.weapon_forms})
    models = tuple(dict.fromkeys(first.models + second.models))
    return FelynePack(models, {**first.files, **second.files}, needs, {**first.sources, **second.sources})


def file_names(felyne: FelynePack) -> list[str]:
    return [path.split("/")[-1] for path in felyne.files]


def written_names(mod_dir: Path) -> set[str]:
    """The names of the archives in `mod_dir`/romfs/data that a run wrote (MANIFEST)."""
    manifest = mod_dir / MANIFEST
    return {Path(name).name for name in manifest.read_text(encoding="utf-8").split()} if manifest.is_file() else set()


def remove_files(mod_dir: Path) -> None:
    """Delete the archives an earlier run wrote into `mod_dir`/romfs/data (its MANIFEST) and the manifest."""
    for name in written_names(mod_dir):
        (mod_dir / DATA_DIR / name).unlink(missing_ok=True)
    (mod_dir / MANIFEST).unlink(missing_ok=True)


def write_files(mod_dir: Path, felyne: FelynePack) -> list[str]:
    """Write the archives into `mod_dir`/romfs/data, replacing an earlier run's, and list their names."""
    remove_files(mod_dir)
    names = file_names(felyne)
    if names:
        (mod_dir / DATA_DIR).mkdir(parents=True, exist_ok=True)
        for path, data in felyne.files.items():
            (mod_dir / DATA_DIR / path.split("/")[-1]).write_bytes(data)
        # LF on every system: the web page's mod is the program's, byte for byte
        (mod_dir / MANIFEST).write_bytes("".join(f"{name}\n" for name in names).encode("utf-8"))
    return names


# ----- the executable ----------------------------------------------------------------------------------------


def _check_models(models: Collection[int], what: str) -> None:
    for model in models:
        if not GAME_MODELS <= model < FELYNE_IDS:
            raise ValueError(f"{what} for Felyne model {model}: only {GAME_MODELS}-{FELYNE_IDS - 1} are new")


def _game_entries(code: bytes, address: int, fmt: str) -> list[int]:
    return list(struct.unpack_from(f"<{GAME_MODELS}{fmt}", code, address - CODE_BASE))


def moved_masks(code: bytes, address: int, masks: dict[int, int]) -> bytes:
    """A mask table (HEAD_MASKS or BODY_MASKS) of FELYNE_IDS u16: the game's entries, SHOWN for the new models and
    then `masks` (model -> value)."""
    _check_models(masks, "a mask")
    table = _game_entries(code, address, "H") + [SHOWN] * (FELYNE_IDS - GAME_MODELS)
    for model, value in masks.items():
        table[model] = value
    return struct.pack(f"<{FELYNE_IDS}H", *table)


def moved_head_cloth(code: bytes, cloth: Collection[int]) -> bytes:
    """The helm cloth table of FELYNE_IDS bytes: the game's, then bit 0 set for the models of `cloth`."""
    _check_models(cloth, "a cloth bit")
    table = _game_entries(code, HEAD_CLOTH, "B") + [0] * (FELYNE_IDS - GAME_MODELS)
    for model in cloth:
        table[model] |= 1
    return bytes(table)


def sound_paths(weapons: Collection[int]) -> bytes:
    """The block of path strings, SOUND_SLOT bytes for each model from FIRST_MODEL on."""
    _check_models(weapons, "a sound path")
    out = bytearray((FELYNE_IDS - FIRST_MODEL) * SOUND_SLOT)
    for model in weapons:
        path = SOUND_PATH.format(model).encode() + b"\x00"
        out[(model - FIRST_MODEL) * SOUND_SLOT:(model - FIRST_MODEL) * SOUND_SLOT + len(path)] = path
    return bytes(out)


def moved_sound_table(code: bytes, weapons: Collection[int], paths: int) -> bytes:
    """The sound table of FELYNE_IDS pointers: the game's, then the paths of `weapons` in the block at `paths`. A slot
    past the game's that is not free means another executable."""
    _check_models(weapons, "a sound path")
    free = struct.unpack_from(f"<{FIRST_LOOK - GAME_MODELS}I", code, SOUND_PATHS + 4 * GAME_MODELS - CODE_BASE)
    if any(free):
        raise ValueError("the sound table's free slots are not free: not the update's executable")
    table = _game_entries(code, SOUND_PATHS, "I") + [0] * (FELYNE_IDS - GAME_MODELS)
    for model in weapons:
        table[model] = paths + (model - FIRST_MODEL) * SOUND_SLOT
    return struct.pack(f"<{FELYNE_IDS}I", *table)


def patch_executable(code: bytes, needs: FelyneNeeds, layout: Layout | None = None) -> bytes:
    """`code` (the update's executable) with the per-model tables of `needs` (a Felyne model past 113): the head
    and body masks, the helm cloth bits and the weapons' sound paths moved to the extension with their readers
    repointed; with a body, the Felyne takes the body's skeleton (patch_joints); with a helm or a body, a piece's skin
    patch shows the cat's coat and colour (patch_coats); MH XX's weapons hang, scale and switch forms as there
    (patch_weapon_hang). A second call adds its models to the tables the first moved (ported sets, then
    Layered Gear). Nothing to patch leaves `code` alone; refuses another."""
    if not (needs.head_masks or needs.body_masks or needs.head_cloth or needs.weapons or needs.weapon_hangs):
        return code
    layout = layout or load_layout()
    out = bytearray(code)
    for name, address, literals, masks in (("felyne_head_masks", HEAD_MASKS, HEAD_MASK_LITERALS, needs.head_masks),
                                           ("felyne_body_masks", BODY_MASKS, BODY_MASK_LITERALS, needs.body_masks)):
        if not masks:
            continue
        if struct.unpack_from("<I", out, literals[0] - CODE_BASE)[0] == layout.address(name):
            _check_models(masks, "a mask")
            for model, value in masks.items():
                struct.pack_into("<H", out, layout.address(name) + 2 * model - CODE_BASE, value)
        else:
            layout.place(out, name, moved_masks(code, address, masks))
            out = bytearray(repoint(bytes(out), literals, address, layout.address(name)))
    if needs.head_masks or needs.head_cloth:
        cloth = layout.address("felyne_head_cloth")
        if struct.unpack_from("<I", out, HEAD_CLOTH_LITERALS[0] - CODE_BASE)[0] == cloth:
            _check_models(needs.head_cloth, "a cloth bit")
            for model in needs.head_cloth:
                out[cloth + model - CODE_BASE] |= 1
        else:
            layout.place(out, "felyne_head_cloth", moved_head_cloth(code, needs.head_cloth))
            out = bytearray(repoint(bytes(out), HEAD_CLOTH_LITERALS, HEAD_CLOTH, cloth))
    if needs.weapons:
        paths, table = layout.address("felyne_sound_paths"), layout.address("felyne_sound_table")
        if struct.unpack_from("<I", out, SOUND_PATH_LITERALS[0] - CODE_BASE)[0] == table:
            added = sound_paths(needs.weapons)
            for model in needs.weapons:
                at = (model - FIRST_MODEL) * SOUND_SLOT
                out[paths + at - CODE_BASE:paths + at + SOUND_SLOT - CODE_BASE] = added[at:at + SOUND_SLOT]
                struct.pack_into("<I", out, table + 4 * model - CODE_BASE, paths + at)
        else:
            layout.place(out, "felyne_sound_paths", sound_paths(needs.weapons))
            layout.place(out, "felyne_sound_table", moved_sound_table(code, needs.weapons, paths))
            # the game's entries: pointers to its strings, which a version may hold where no map pairs them
            for model in range(GAME_MODELS):
                session.note_version_copy(table + 4 * model, SOUND_PATHS + 4 * model)
            out = bytearray(repoint(bytes(out), SOUND_PATH_LITERALS, SOUND_PATHS, table))
    if needs.body_masks:
        patch_joints(out, layout)
    if needs.head_masks or needs.body_masks:
        patch_coats(out, layout)
    if needs.weapon_hangs:
        patch_weapon_hang(out, needs.weapon_hangs, layout, needs.weapon_forms)
    return bytes(out)


def patch_weapon_hang(code: bytearray, hangs: Mapping[int, felyne_hang.Hang], layout: Layout,
                      forms: Mapping[int, felyne_hang.Form] | None = None) -> None:
    """MH XX's weapons `hangs` (model number -> its place on the back; `forms`: those of two forms -> their groups) are
    carried as MH XX carries them (felyne_hang.c):
    FUN_00696120's load of its positions' table and the quest cat's write of its weapon's drawn byte branch to the
    stubs, which read the block. A second call adds its places and forms to the block; another executable is
    refused."""
    forms = forms or {}
    _check_models(hangs, "a weapon place")
    start = layout.address("felyne_weapon_hangs") - CODE_BASE
    if len(code) >= start + felyne_hang.HEADER.size and felyne_hang.HEADER.unpack_from(code, start)[0] == FELYNE_IDS:
        end = start + felyne_hang.BLOCK_SIZE
        code[start:end] = felyne_hang.merged_data(bytes(code[start:end]), hangs, forms)
        return
    word = struct.unpack_from("<I", code, HANG_SITE - CODE_BASE)[0]
    if word != HANG_WORD and not version_hooks.in_hole(code, HANG_SITE):
        raise CodeSpaceError("unexpected code where a Felyne's weapon takes its place: not the update's executable")
    if struct.unpack_from("<I", code, QUEST_SITE - CODE_BASE)[0] != QUEST_WORD:
        raise CodeSpaceError("unexpected code where a quest Felyne draws its weapon: not the update's executable")
    layout.place(code, "felyne_hang")
    layout.place(code, "felyne_hang_stub")
    layout.place(code, "felyne_weapon_hangs", felyne_hang.block_data(hangs, forms, FELYNE_IDS))
    stub = layout.symbol("felyne_hang_stub", "felyne_hang_stub")
    if word != HANG_WORD:
        version_hooks.hook(code, HANG_SITE, stub, link=False)
    else:
        layout.hook(code, HANG_SITE, stub, original=struct.pack("<I", HANG_WORD), link=False)
    layout.hook(code, QUEST_SITE, layout.symbol("felyne_hang_stub", "felyne_quest_stub"),
                original=struct.pack("<I", QUEST_WORD), link=False)


def patch_coats(code: bytearray, layout: Layout) -> None:
    """A cat shows its own coat and fur colour on an MH XX piece's skin patch (felyne_coat.c; docs/equipment/
    mhgen_equipment.md, "Skin textures"): the lobby's and the quest's calls of the cats' colouring go to the block's
    functions, which make them, and FUN_001a0ab8's moves before its helm's and body's effects through the block's
    stubs. A second call finds it done; another executable is refused."""
    lobby = layout.symbol("felyne_coat", "felyne_coat_lobby")
    if bl_target(code, COAT_LOBBY_CALLS[0]) == lobby:
        return
    scenes = {COAT_SCENE_HELM: "felyne_coat_scene_helm", COAT_SCENE_BODY: "felyne_coat_scene_body"}
    if (any(bl_target(code, at) != LOBBY_COLOUR for at in COAT_LOBBY_CALLS)
            or code[COAT_LOBBY_JUMP - CODE_BASE:COAT_LOBBY_JUMP - CODE_BASE + 4] != branch_word(COAT_LOBBY_JUMP,
                                                                                               LOBBY_COLOUR)
            or any(bl_target(code, at) != QUEST_COLOUR for at in COAT_QUEST_CALLS)
            or any(struct.unpack_from("<I", code, at - CODE_BASE)[0] != MOV_R3_R5
                   and not version_hooks.in_hole(code, at) for at in scenes)):
        raise CodeSpaceError("unexpected code where a Felyne is coloured: not the update's executable")
    layout.place(code, "felyne_coat")
    layout.place(code, "felyne_coat_stubs")
    for at in COAT_LOBBY_CALLS:
        layout.hook(code, at, lobby, calls=LOBBY_COLOUR)
    layout.hook(code, COAT_LOBBY_JUMP, lobby, link=False, original=branch_word(COAT_LOBBY_JUMP, LOBBY_COLOUR))
    for at in COAT_QUEST_CALLS:
        layout.hook(code, at, layout.symbol("felyne_coat", "felyne_coat_quest"), calls=QUEST_COLOUR)
    for at, stub in scenes.items():
        target = layout.symbol("felyne_coat_stubs", stub)
        if struct.unpack_from("<I", code, at - CODE_BASE)[0] == MOV_R3_R5:
            layout.hook(code, at, target, original=struct.pack("<I", MOV_R3_R5))
        else:
            version_hooks.hook(code, at, target)


def patch_joints(code: bytearray, layout: Layout) -> None:
    """A Felyne takes its body piece's skeleton (felyne_joints.c): FUN_00697b00 becomes the block's lobby function, and
    FUN_00699d5c's start and FUN_001a0ab8's body go
    through its stubs. A second call finds it done; another executable is refused."""
    lobby = layout.symbol("felyne_joints", "felyne_lobby_joints")
    if code[LOBBY_JOINTS - CODE_BASE:LOBBY_JOINTS - CODE_BASE + 4] == branch_word(LOBBY_JOINTS, lobby):
        return
    if any(struct.unpack_from("<I", code, at - CODE_BASE)[0] not in (word, *([TRAP] if at in VERSION_JOINTS else []))
           for at, word in JOINT_WORDS.items()):
        raise CodeSpaceError("unexpected code where a Felyne takes its body's joints: not the update's executable")
    layout.place(code, "felyne_joints")
    layout.place(code, "felyne_joints_stubs")
    for at, target, link in ((LOBBY_JOINTS, lobby, False),
                             (QUEST_JOINTS, layout.symbol("felyne_joints_stubs", "felyne_quest_joints_entry"), False),
                             (SCENE_JOINTS, layout.symbol("felyne_joints_stubs", "felyne_scene_joints_stub"), True)):
        if struct.unpack_from("<I", code, at - CODE_BASE)[0] == TRAP:
            session.note_version_word(at, {key: (here, old, struct.unpack("<I", branch_word(
                here, layout.symbol("felyne_joints_stubs", stub), link=link))[0])
                for key, (here, old, stub) in VERSION_JOINTS[at].items()})
        else:
            layout.hook(code, at, target, original=struct.pack("<I", JOINT_WORDS[at]), link=link)
