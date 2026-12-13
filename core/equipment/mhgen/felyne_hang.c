/* How a Felyne carries MH XX's weapons: MH XX's own places, scales and forms, none of ours
 * (core/equipment/mhgen/felyne_hang.py).
 *
 * Two loaders hang a cat's weapon (the unit: +0x30 the actor it follows, +0x34 the joint, +0x40 its position, +0x60
 * its scale, +0x108 its draw bits, group i bit i; +0xD00 its place under the joint, +0xD20 its angles, 0x10000 a turn,
 * turned Ry * Rx * Rz by FUN_00b059f0; +0xD2C drawn).
 *
 * - The village, the lobby and every preview: FUN_00696120(manager, actor, part, ...), part 2, hangs the weapon on the
 *   actor's joint 1 from one of four records, picked by model number (13, 20, 59: 1; 91, 104, 110: 2; 106: 3; any
 *   other 0): the position from felyne_hang_places (a vec4 each) to +0xd00 and the angles from felyne_hang_angles
 *   (three u32 each) to +0xd20; the scale 0.8 outside a quest. Change: its load of the positions' table (0x696368,
 *   record in r3, the cat's pieces in r4) becomes a `b` to felyne_hang_stub (felyne_hang.s), which calls
 *   felyne_weapon_hang(pieces, record) and ends the function as it would have. An MH XX weapon (a model the block
 *   felyne_weapon_hangs lists) takes its record, MH XX's scale on the back and its form's groups on the back; any
 *   other the game's record.
 * - Quests: FUN_001d5ec0(actor, 2, model) hangs the weapon on joint 9, the hand, at MH XX's own hand record (-4.5, -1,
 *   0), angles 0, scale 1, and the cat's per-frame update FUN_0097a938 hides it for some actions: its write of the
 *   weapon's +0xd2c (0x97ACF8, the cat in r5, 1 or 0 in r4) becomes a `b` to felyne_quest_stub, which calls
 *   felyne_quest_carry(cat, drawn) and returns as the function does. An MH XX weapon the game would hide hangs on
 *   the back as in the village and shows, as MH XX carries it when it is not in the hand; in the hand it takes MH XX's
 *   hand record and scale and its form's groups in the hand. One the game hides because the cat holds no weapon (its
 *   parts' +0x2dbc 4) stays hidden. MH4U's own weapons keep the game's ways.
 *   The quest's model numbers are the cats' loader's (felyne_cat_loader: +0x24 + 4 i cat i, +0x64 + 0x5c i + 4 part
 *   its model of `part`).
 *
 * The block (felyne_hang.block_data): struct block, a byte per model number (bits 0-4 its record n, bits 5-7 its form
 * n, 0 none: MH4U's own), the records (struct hang), the forms (struct form).
 */
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

#define PIECES_WEAPON 0xF0          /* the village pieces (status +0x160): the weapon's unit */
#define PIECES_MODEL 0x134          /* the weapon's model number */
#define CAT_PARTS 0xE28             /* a quest cat: its parts */
#define PARTS_WEAPON 0x1F90         /* the parts' weapon unit (unit 2 of 0xE28 bytes from +0x340) */
#define PARTS_HOLDS 0x2DBC          /* the weapon the cat holds: HOLDS_NOTHING for none */
#define HOLDS_NOTHING 4
#define LOADER_CATS 0x24            /* the cats' loader: its two cats */
#define LOADER_MODELS 0x64          /* cat i's model of each part, s32: + LOADER_SLOT * i + 4 * part */
#define LOADER_SLOT 0x5C
#define PART_WEAPON 2
#define QUEST_CATS 2
#define UNIT_JOINT 0x34
#define UNIT_POSITION 0x40
#define UNIT_SCALE 0x60
#define UNIT_DRAW 0x108
#define UNIT_PLACE 0xD00            /* x, y, z, w: its position under the joint */
#define UNIT_ANGLES 0xD20           /* x, y, z: its angles */
#define UNIT_DRAWN 0xD2C
#define JOINT_BACK 1
#define JOINT_HAND 9
#define PLACE_WORDS 4               /* the game's positions: vec4 */
#define ANGLE_WORDS 3
#define RECORD_BITS 5
#define RECORD_MASK ((1u << RECORD_BITS) - 1)

#define AT(base, offset, type) (*(type *)((base) + (offset)))

struct hang {
    u32 place[3];                   /* x, y, z: floats, copied as words */
    u32 angles[3];
};

struct form {
    u32 back_show, back_hide;       /* the draw bits set and cleared on the back */
    u32 hand_show, hand_hide;       /* and in the hand */
};

struct block {
    u16 models;                     /* model bytes */
    u16 records;                    /* the records' offset */
    u16 forms;                      /* the forms' offset */
    u16 pad;
    struct hang hand;               /* MH XX's record in the hand */
    u32 back_scale, hand_scale;     /* floats */
    u8 model[];
};

extern const struct block felyne_weapon_hangs;
extern const u32 felyne_hang_places[];      /* the game's records (GAME_SYMBOLS) */
extern const u32 felyne_hang_angles[];
extern u8 *felyne_cat_loader;               /* the quest cats' loader (GAME_SYMBOLS) */
void piece_angles(u8 *unit);                /* FUN_00b059f0: the unit's quaternion from its angles */

/* The block's byte of model `model`: 0 for MH4U's own. */
static u32 entry_of(int model)
{
    return model >= 0 && model < felyne_weapon_hangs.models ? felyne_weapon_hangs.model[model] : 0;
}

static const struct hang *record_of(u32 entry)
{
    const u8 *base = (const u8 *)&felyne_weapon_hangs + felyne_weapon_hangs.records;
    return (const struct hang *)base + (entry & RECORD_MASK) - 1;
}

static const struct form *form_of(u32 entry)
{
    const u8 *base = (const u8 *)&felyne_weapon_hangs + felyne_weapon_hangs.forms;
    return entry >> RECORD_BITS ? (const struct form *)base + (entry >> RECORD_BITS) - 1 : 0;
}

/* `unit` draws the groups of its form for the back (`hand` 0) or the hand. */
static void show_form(u8 *unit, u32 entry, int hand)
{
    const struct form *form = form_of(entry);

    if (form)
        AT(unit, UNIT_DRAW, u32) = (AT(unit, UNIT_DRAW, u32) | (hand ? form->hand_show : form->back_show))
                                   & ~(hand ? form->hand_hide : form->back_hide);
}

static void place(u8 *unit, const u32 *position, const u32 *angles, u32 scale)
{
    u32 *to = (u32 *)(unit + UNIT_PLACE);
    u32 i;

    for (i = 0; i < 3; i++) {
        to[i] = position[i];
        AT(unit, UNIT_POSITION + 4 * i, u32) = position[i];
        AT(unit, UNIT_ANGLES + 4 * i, u32) = angles[i];
        AT(unit, UNIT_SCALE + 4 * i, u32) = scale;
    }
    to[3] = 0;
}

/* The weapon of the village cat's pieces `pieces` takes its place: the block's record of its model, its scale and
 * form on the back, or the game's `record`. */
void felyne_weapon_hang(const u8 *pieces, u32 record)
{
    u8 *weapon = AT(pieces, PIECES_WEAPON, u8 *);
    u32 entry = entry_of(AT(pieces, PIECES_MODEL, int));
    const u32 *place_of = felyne_hang_places + record * PLACE_WORDS;
    const u32 *angles = felyne_hang_angles + record * ANGLE_WORDS;
    u32 *to;

    if (entry & RECORD_MASK) {
        place(weapon, record_of(entry)->place, record_of(entry)->angles, felyne_weapon_hangs.back_scale);
        show_form(weapon, entry, 0);
        return;
    }
    to = (u32 *)(weapon + UNIT_PLACE);
    to[0] = place_of[0];
    to[1] = place_of[1];
    to[2] = place_of[2];
    to[3] = 0;
    to = (u32 *)(weapon + UNIT_ANGLES);
    to[0] = angles[0];
    to[1] = angles[1];
    to[2] = angles[2];
}

/* The weapon model of quest cat `cat`, from the cats' loader; -1 if it holds no such cat. */
static int quest_model(const u8 *cat)
{
    const u8 *loader = felyne_cat_loader;
    u32 i;

    for (i = 0; loader && i < QUEST_CATS; i++)
        if (AT(loader, LOADER_CATS + 4 * i, const u8 *) == cat)
            return AT(loader, LOADER_MODELS + LOADER_SLOT * i + 4 * PART_WEAPON, int);
    return -1;
}

/* Quest cat `cat`'s weapon, which the game draws (`drawn` 1) or hides (0) this frame: an MH XX weapon is in the hand
 * when drawn, else on the back; any other as the game says. */
void felyne_quest_carry(u8 *cat, u32 drawn)
{
    u8 *parts = AT(cat, CAT_PARTS, u8 *);
    u8 *weapon = parts + PARTS_WEAPON;
    u32 entry = entry_of(quest_model(cat));
    int hand = drawn != 0;

    if ((entry & RECORD_MASK) && parts[PARTS_HOLDS] != HOLDS_NOTHING) {
        u32 joint = hand ? JOINT_HAND : JOINT_BACK;

        if (AT(weapon, UNIT_JOINT, u32) != joint) {
            const struct hang *at = hand ? &felyne_weapon_hangs.hand : record_of(entry);

            AT(weapon, UNIT_JOINT, u32) = joint;
            place(weapon, at->place, at->angles, hand ? felyne_weapon_hangs.hand_scale : felyne_weapon_hangs.back_scale);
            piece_angles(weapon);
        }
        show_form(weapon, entry, hand);
        drawn = 1;
    }
    weapon[UNIT_DRAWN] = (u8)drawn;
}
