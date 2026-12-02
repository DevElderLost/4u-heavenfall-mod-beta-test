/* MH XX's gimmick motions on the pack's weapons whose gimmick type MH4U has no motions for (docs/equipment/
 * mhgen_equipment.md, "XX's gimmick motions"; core/equipment/mhgen/xx_gimmick.py writes xx_gimmick_table from
 * core/game/data/curated/xx_gimmick_rules.json; xx_gimmick.s holds the hooks' stubs).
 *
 * Such a weapon keeps the plain poses of a MH4U donor of its class (gimmick_donor.s) and carries its XX type's motion
 * list, converted, in its own archive at a path of ours (one per sub-model: the Lance's and the Dual Blades' sides).
 * Every frame, after MH4U's own gimmick update, three layers of that list play onto the sub-model's joints, so XX's
 * tracks win on the joints they move:
 *   the follow: in a quest, the slot the hunter plays on the weapon list (WEAPON_LIST), at the hunter's frame; slot 1
 *     when the list lacks that slot or the table excludes it (a length unlike MH4U's hunter motion), clamped at the
 *     motion's end for the slots the table clamps; while the hunter plays another list, and outside a quest, slot 0
 *     sheathed and slot 1 drawn or in the craft display (the preview hunter in weapon mode: the main gimmick's +0x267
 *     0xD), as XX's FUN_00a2a43c. A slot not the hunter's plays on the gimmick's own clock.
 *   code layers 2 and 3 (a quest only): the slot of the first of the model's rule rows that matches (XX's per-kind
 *     code, FUN_00a26288), from frame 0 on the gimmick's clock or at the hunter's frame (RULE_SYNC); none matching,
 *     the layer plays nothing. A row reading what MH4U does not send online (RULE_LOCAL) is skipped for the other
 *     hunters.
 * Then, for a model with a display block (XX's display states, rPlayerGimmickType), on sub-model 0's frame: the frame's
 * XX states from MH4U's (display_states), refined by the
 * block's fix rows; each record whose state turned on this frame starts its material animation on the parts of the
 * block's type and draws and hides its groups (XX's FUN_00a28b5c); the block's groups are written into the PartsDisp
 * of every sub-model the block runs on, every frame, so the donor's own group writes lose to XX's records.
 *
 * Changes: FUN_002d6d80 (a sub-model's weapon model is set; its `cpy r1, r0`): xx_gimmick_load first, which asks
 * sResource for the model's list as FUN_00350828 asks for the game's (FUN_00b082f8 calls both) and keeps it.
 * FUN_002d7940 and FUN_002d7980 (the sub-model's destructors): xx_gimmick_release before FUN_00356c84 releases the
 * game's list. FUN_00355c18 (the hunter's frame; its tail call) and FUN_00b082f8 (the first evaluation): FUN_0034c728,
 * then xx_gimmick_frame. evaluate is FUN_003518e8 (one motion at one frame onto a sub-model's joints) with the list as
 * an argument instead of the gimmick's +0x27c.
 *
 * The hunter (uPlayer): +0xe30 its status, whose +0x5bf8 are its weapon's sub-models (SUB_MODEL_SIZE each); +0x244 its
 * motion (list << 8 | slot), +0x290 its frame; +0xa29c its weapon work. A sub-model: +0x224 its joints, +0x228 the
 * table joint number -> joint, +0xe30 its gimmick, whose +4 is the hunter and +8 a byte 0 for a hunter's weapon.
 * The display reads more of FUN_0034c728's: the gimmick's +0x11 (where the weapon is: 2 on the back) and +0x267 (its
 * class state, written by FUN_0034c728 just before), the status' +0x36e (the Long Sword's spirit level); and writes a
 * sub-model's +0x108 (PartsDisp: bit G draws mesh group G) and its parts' material animations (+0xf4 the parts, +0xf8
 * their count; +0x10b0 the part FUN_002d6c6c animates, +0x10b5 its animation).
 */
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
typedef signed short s16;
typedef int s32;

typedef struct { float x, y, z, w; } vec4;

#define ENGINE_VFP __attribute__((pcs("aapcs-vfp")))
#define AT(base, offset, type) (*(type *)((const u8 *)(base) + (offset)))

/* the hunter, its status and work (MH4U's FUN_0034c728 reads the same) */
#define HUNTER_STATUS 0xE30
#define HUNTER_WORK 0xA29C
#define HUNTER_MOTION 0x244
#define HUNTER_FRAME 0x290
#define SUB_MODELS 0x5BF8
#define SUB_MODEL_SIZE 0x10F8
#define SUBS 2
#define WEAPON_LIST 5
#define WORK_COOLING 0x5C           /* float: the Gunlance's Wyvern's Fire cooling down */
#define WORK_CHARGE_TIMER 0x170     /* float: the hammer charging */
#define WORK_CHARGE 0x174           /* u8: the hammer's charge level, 0-3 */
#define WORK_LOADED 0x514           /* u8: the bowgun's loaded shots */
/* a sub-model, its joints and its gimmick */
#define MODEL_JOINTS 0x224
#define MODEL_JOINT_TABLE 0x228
#define MODEL_GIMMICK 0xE30
#define JOINT_SIZE 0xA8
#define JOINT_TRANSLATION 0x78
#define NO_JOINT 0xFF
#define GIMMICK_HUNTER 4
#define GIMMICK_OTHER 8
/* a motion list (rMotionList) and its motions (LMT 67) */
#define MOTION_TRACKS 0x0
#define MOTION_TRACK_COUNT 0x4
#define MOTION_FRAMES 0x8
#define MOTION_LOOP 0xC
#define TRACK_SIZE 0x24
#define USAGES 6                    /* 0 / 3 rotation, 1 / 4 translation, 2 / 5 scale (FUN_003518e8's cases) */
/* the scene and the frame's time */
#define CONTROL_SCENE 0x2B          /* sGameControl: 1 in a quest */
#define SCENE_QUEST 1
#define MAIN_DELTA 0x5C             /* the main object's frame time, which FUN_0034c728's clock adds */
#define RESOURCE_GET 0x38           /* sResource's vtable: a resource by its type and name, referenced */
#define LOAD_SYNC 1                 /* read before it returns (B127) */
#define FIRST_WEAPON 7              /* an equipment reference's type byte: 7-20 the weapon classes */
#define CLASSES 14

#define NO_SLOT 0xFFFF              /* a layer playing nothing, a hunter on another list (slots are 0-255) */
#define SLOT_SHEATHED 0
#define SLOT_DRAWN 1
#define FOLLOW 0
#define LAYERS 3                    /* the follow, code layers 2 and 3 */
#define FIRST_CODE_LAYER 2
#define ENTRIES 16

/* xx_gimmick.py's flags and conditions */
#define WHEN_DRAWN 0x01
#define WHEN_SHEATHED 0x02
#define WHEN_CHARGING 0x04
#define WHEN_COOLING 0x08
#define WHEN_CLIP_EMPTY 0x10
#define WHEN_CLIP_LOADED 0x20
#define RULE_SYNC 0x01
#define RULE_CLEAR 0x02
#define RULE_KEEP 0x04
#define RULE_AFTER 0x08
#define RULE_LOCAL 0x10
#define FIX_THROUGH 0x01
#define FIX_OFF_BACK 0x02
#define NO_STATE 0xFF
#define CHARGES 4

/* XX's display states (xx_gimmick.py; XX's helpers FUN_00a2e5b4, FUN_00a2c440, FUN_00a2be44, FUN_00a2e1d4) */
#define XX_SHEATHED 0
#define XX_DRAWN 1
#define XX_PREVIEW 2
#define XX_CRAFT 3                  /* the craft display: animations jump to their end */
#define XX_UNCHARGED 9              /* the Great Sword and the hammer drawn, not charging */
#define XX_CHARGE_1 10
#define XX_SPIRIT_0 0x14            /* the Long Sword drawn at spirit level 0 (to 0x17 at 3) */
#define XX_DEMON 0x18               /* the Dual Blades drawn in demon mode */
#define XX_NO_DEMON 0x19
#define SPIRIT_TOP 3
/* MH4U's gimmick and its class state (FUN_0034c728) */
#define GIMMICK_POSITION 0x11
#define POSITION_BACK 2
#define GIMMICK_STATE 0x267
#define STATE_PREVIEW 0xC
#define STATE_CRAFT 0xD
#define STATE_CHARGE_1 7            /* 7-9: the Great Sword's and the hammer's charge levels 1-3 */
#define STATE_CHARGE_3 9
#define STATE_DEMON 0xB
#define STATUS_SPIRIT 0x36E         /* the Long Sword's spirit level (its low byte, 0-3) */
/* a sub-model's groups and parts */
#define MODEL_PARTS_DISP 0x108
#define MODEL_PARTS 0xF4
#define MODEL_PART_COUNT 0xF8
#define MODEL_ANIM_PART 0x10B0      /* FUN_002d6ce8's part, +0x10b4 found, +0x10b5 its animation */
#define MODEL_ANIM_FOUND 0x10B4
#define MODEL_ANIM_INDEX 0x10B5
#define PART_KIND 0x18              /* (word & 0x3fffffff) >> 22: the part's type */
#define PART_ANIMS 0x6C
#define PART_FRAME 0x4C
#define ANIMS_LIST 0x10
/* the equipment classes (tables.EQUIPMENT_CLASSES' order, the reference's type less FIRST_WEAPON) */
#define CLASS_GREAT_SWORD 0
#define CLASS_HAMMER 2
#define CLASS_LONG_SWORD 6
#define CLASS_DUAL_BLADES 10

/* xx_gimmick_table (xx_gimmick.py table()): offsets from its start */
struct table_head { u16 models, rules, motions, sets, fixes, pad; };
struct model_row { u8 cls, type; u16 model; u16 path[SUBS]; u16 first_rule, rule_count, display, pad; };
struct rule_row {
    u8 layer, sub, slot, when, charge, flags, motion_count, pad;
    u16 motions;
    s16 from, below;
    u16 pad2;
};
struct class_sets { u8 exclude[32], clamp[32]; };
struct display { u32 mask; u8 records, subs, part_type, fix_count; u16 first_fix, pad; };
struct display_record { u8 state, pad; s16 anim; u32 shown, hidden; };
struct fix_row {
    u32 when, on, off;
    u16 motions;
    u8 motion_count, flags;
    s16 below;
    u8 by_charge[CHARGES];
    u16 pad;
};

_Static_assert(sizeof(struct table_head) == 12, "xx_gimmick.py HEAD");
_Static_assert(sizeof(struct model_row) == 16, "xx_gimmick.py MODEL_ROW");
_Static_assert(sizeof(struct rule_row) == 16, "xx_gimmick.py RULE_ROW");
_Static_assert(sizeof(struct display) == 12, "xx_gimmick.py DISPLAY");
_Static_assert(sizeof(struct display_record) == 12, "xx_gimmick.py DISPLAY_ROW");
_Static_assert(sizeof(struct fix_row) == 24, "xx_gimmick.py FIX_ROW");

struct layer { u16 slot, pad; float frame; };
struct entry {
    u8 *gimmick;                    /* 0: a free entry */
    u32 list;                       /* our list, referenced (0: a display alone) */
    u16 row;
    u8 sub, cls;
    struct layer layers[LAYERS];
    u32 last;                       /* the display: last frame's XX states (XX's weapon + 0x1060) */
    u32 groups;                     /* the groups XX's records drew (XX's PartsDisp) */
};
struct state { struct entry entries[ENTRIES]; };

_Static_assert(sizeof(struct state) == 704, "blocks.py XX_GIMMICK_STATE_SIZE");

/* what the rows test, read once a frame */
struct facts { u32 slot; float frame; u32 when; u32 charge; int local; int craft; };

extern const u8 xx_gimmick_table[];
extern struct state xx_gimmick_state;
extern u32 resource_manager, game_main;
extern const u8 *game_control;
extern const u32 motion_list_dti[];
const u8 *motion_list_motion(u32 list, u32 slot);        /* FUN_00cd7bd8: the slot's motion, 0 for none */
void track_state_init(u32 *state, const u8 *track);     /* FUN_00ae98e0 */
ENGINE_VFP vec4 track_sample(u32 *state, float frame);  /* FUN_00aea788 */
void joint_set_quat(u8 *joint, const vec4 *value);      /* FUN_00960244 */
void joint_set_scale(u8 *joint, const vec4 *value);     /* FUN_00960270 */
void resource_release(u32 resource);                     /* FUN_00be2768 */
int weapon_drawn(const u8 *hunter);                      /* FUN_00b08520 */
int hunter_is_local(const u8 *hunter);                   /* FUN_00d04fbc */
void part_play_anim(u8 *part, u32 slot, u32 anim);       /* FUN_00636b64: the part's material animation slot */

typedef u32 (*resource_get)(u32 manager, const u32 *type, const char *name, u32 flags);

static const struct table_head *head(void)
{
    return (const struct table_head *)xx_gimmick_table;
}

static const struct model_row *model_rows(void)
{
    return (const struct model_row *)(xx_gimmick_table + sizeof(struct table_head));
}

static int bit(const u8 *set, u32 n)
{
    return set[n >> 3] >> (n & 7) & 1;
}

static float motion_end(const u8 *motion)
{
    return (float)AT(motion, MOTION_FRAMES, s32);
}

static const u8 *slot_motion(u32 list, u32 slot)
{
    return slot == NO_SLOT ? 0 : motion_list_motion(list, slot);
}

static struct entry *entry_of(const u8 *gimmick)
{
    struct entry *entry = xx_gimmick_state.entries;
    u32 i;

    for (i = 0; i < ENTRIES; i++, entry++)
        if (entry->gimmick == gimmick)
            return entry;
    return 0;
}

/* FUN_003518e8 with the list `list`: motion `slot` at `frame` onto the hunter's sub-model `sub`. */
static void evaluate(const u8 *hunter, u32 sub, u32 list, u32 slot, float frame)
{
    const u8 *motion, *tracks, *table, *model;
    u8 *joints;
    u32 count, i;

    if (!list || frame < 0.0f || !(motion = slot_motion(list, slot)))
        return;
    model = AT(hunter, HUNTER_STATUS, const u8 *) + SUB_MODELS + sub * SUB_MODEL_SIZE;
    joints = AT(model, MODEL_JOINTS, u8 *);
    table = AT(model, MODEL_JOINT_TABLE, const u8 *);
    if (!joints || !table)
        return;
    tracks = AT(motion, MOTION_TRACKS, const u8 *);
    count = AT(motion, MOTION_TRACK_COUNT, u32);
    for (i = 0; i < count; i++) {
        const u8 *track = tracks + i * TRACK_SIZE;
        u32 word = AT(track, 0, u32), number = table[word >> 24], usage = word >> 8 & 0xFF;
        u32 state[4];
        vec4 value;
        u8 *joint;

        if (number == NO_JOINT || usage >= USAGES)
            continue;
        joint = joints + number * JOINT_SIZE;
        track_state_init(state, track);
        value = track_sample(state, frame);
        if (usage >= USAGES / 2)
            usage -= USAGES / 2;
        if (usage == 0) {
            joint_set_quat(joint, &value);
        } else if (usage == 1) {
            value.w = 0.0f;
            AT(joint, JOINT_TRANSLATION, vec4) = value;
        } else {
            value.w = 0.0f;
            joint_set_scale(joint, &value);
        }
    }
}

/* The layer goes on with its slot on the gimmick's clock: at the end, back to the loop frame, or held there. */
static void advance(u32 list, struct layer *layer, float delta)
{
    const u8 *motion = slot_motion(list, layer->slot);
    float end, frame;
    s32 loop;

    if (!motion)
        return;
    end = motion_end(motion);
    loop = AT(motion, MOTION_LOOP, s32);
    frame = layer->frame + delta;
    if (frame >= end) {
        if (loop >= 0 && (float)loop < end) {
            frame = (float)loop + (frame - end);
            if (frame >= end)
                frame = (float)loop;
        } else {
            frame = end;
        }
    }
    layer->frame = frame;
}

/* The layer plays `slot` on the gimmick's clock: from frame 0 when it starts. */
static void play(u32 list, struct layer *layer, u32 slot, float delta)
{
    if (layer->slot != slot) {
        layer->slot = slot;
        layer->frame = 0.0f;
    } else {
        advance(list, layer, delta);
    }
}

/* The follow (XX's FUN_00a2a43c): in a quest, the hunter's slot on the weapon list; otherwise, and outside a quest
   for every hunter (B206), slot 0 sheathed and slot 1 drawn or in the craft display (MH4U's preview hunter in weapon
   mode); slot 1 when the list has no slot 0. */
static void follow(struct entry *entry, const struct facts *facts, int quest, float delta)
{
    const struct class_sets *sets = (const struct class_sets *)(xx_gimmick_table + head()->sets) + entry->cls;
    struct layer *layer = &entry->layers[FOLLOW];
    const u8 *motion;
    u32 slot = SLOT_DRAWN;

    if (quest && facts->slot != NO_SLOT) {
        if (!bit(sets->exclude, facts->slot) && (motion = slot_motion(entry->list, facts->slot)) != 0) {
            float frame = facts->frame;

            if (bit(sets->clamp, facts->slot) && frame > motion_end(motion))
                frame = motion_end(motion);
            layer->slot = facts->slot;
            layer->frame = frame;
            return;
        }
    } else if (!facts->craft && !(facts->when & WHEN_DRAWN) && slot_motion(entry->list, SLOT_SHEATHED)) {
        slot = SLOT_SHEATHED;
    }
    play(entry->list, layer, slot, delta);
}

/* `slot` among a row's `count` motions at `offset` of the table's motions (a hunter on another list: none). */
static int has_motion(u32 offset, u32 count, u32 slot)
{
    const u8 *motions = xx_gimmick_table + head()->motions + offset;
    u32 i;

    if (slot == NO_SLOT)
        return 0;
    for (i = 0; i < count; i++)
        if (motions[i] == slot)
            return 1;
    return 0;
}

static const struct rule_row *rule_for(const struct model_row *row, u32 layer, u32 sub, const struct facts *facts)
{
    const struct rule_row *rule = (const struct rule_row *)(xx_gimmick_table + head()->rules) + row->first_rule;
    const struct rule_row *end = rule + row->rule_count;

    for (; rule < end; rule++) {
        if (rule->layer != layer || rule->sub != sub || ((rule->flags & RULE_LOCAL) && !facts->local))
            continue;
        if ((rule->when & facts->when) != rule->when || (rule->charge && !(rule->charge >> facts->charge & 1)))
            continue;
        if (rule->motion_count && !has_motion(rule->motions, rule->motion_count, facts->slot))
            continue;
        if ((rule->flags & RULE_AFTER) ? facts->frame <= (float)rule->from : facts->frame < (float)rule->from)
            continue;
        if (facts->frame >= (float)rule->below)
            continue;
        return rule;
    }
    return 0;
}

static void code_layer(struct entry *entry, const struct model_row *row, u32 index, const struct facts *facts,
                       float delta)
{
    struct layer *layer = &entry->layers[index];
    const struct rule_row *rule = rule_for(row, FIRST_CODE_LAYER + index - 1, entry->sub, facts);

    if (!rule || (rule->flags & RULE_CLEAR)) {
        layer->slot = NO_SLOT;
    } else if (rule->flags & RULE_KEEP) {
        advance(entry->list, layer, delta);
    } else if (rule->flags & RULE_SYNC) {
        const u8 *motion = slot_motion(entry->list, rule->slot);

        layer->slot = rule->slot;
        layer->frame = motion && facts->frame > motion_end(motion) ? motion_end(motion) : facts->frame;
    } else {
        play(entry->list, layer, rule->slot, delta);
    }
}

/* The state the rows read from the hunter's weapon work (a quest's only). */
static void work_facts(const u8 *hunter, struct facts *facts)
{
    const u8 *work = AT(hunter, HUNTER_WORK, const u8 *);
    u32 charge;

    facts->local = hunter_is_local(hunter);
    if (!work)
        return;
    charge = AT(work, WORK_CHARGE, u8);
    facts->charge = charge < 8 ? charge : 7;
    if (AT(work, WORK_CHARGE_TIMER, float) > 0.0f)
        facts->when |= WHEN_CHARGING;
    if (AT(work, WORK_COOLING, float) > 0.0f)
        facts->when |= WHEN_COOLING;
    facts->when |= AT(work, WORK_LOADED, u8) ? WHEN_CLIP_LOADED : WHEN_CLIP_EMPTY;
}

/* XX's class states of a drawn weapon from MH4U's class state `state` (FUN_0034c728's +0x267): the Great Sword's
   charge levels 1-3 (7-9) are XX's 10-12; the hammer's (W + 0x174, which is XX's vt + 0x7DC) level 1 is XX's 11 and
   2-3 its 12 (XX's level 0 while charging, 10, is MH4U's state 1: 9); the Long Sword's spirit level; the Dual Blades'
   demon mode (0xB). */
static u32 class_states(u32 cls, u32 state, const u8 *status)
{
    int charged = state >= STATE_CHARGE_1 && state <= STATE_CHARGE_3;
    u32 level;

    switch (cls) {
    case CLASS_GREAT_SWORD:
        return 1u << (charged ? XX_CHARGE_1 + state - STATE_CHARGE_1 : XX_UNCHARGED);
    case CLASS_HAMMER:
        return 1u << (!charged ? XX_UNCHARGED : state == STATE_CHARGE_1 ? XX_CHARGE_1 + 1 : XX_CHARGE_1 + 2);
    case CLASS_LONG_SWORD:
        level = AT(status, STATUS_SPIRIT, u8);
        return 1u << (XX_SPIRIT_0 + (level < SPIRIT_TOP ? level : SPIRIT_TOP));
    case CLASS_DUAL_BLADES:
        return 1u << (state == STATE_DEMON ? XX_DEMON : XX_NO_DEMON);
    }
    return 0;
}

/* The display type's refinements (XX's helpers' motion windows): the first fix row that matches changes `states`. */
static u32 fixed_states(const struct display *display, u32 states, const struct facts *facts, int back)
{
    const struct fix_row *fix = (const struct fix_row *)(xx_gimmick_table + head()->fixes) + display->first_fix;
    const struct fix_row *end = fix + display->fix_count;
    u32 level = facts->charge < CHARGES ? facts->charge : CHARGES - 1;

    for (; fix < end; fix++) {
        if ((states & fix->when) != fix->when || ((fix->flags & FIX_OFF_BACK) && back))
            continue;
        if (fix->motion_count && !has_motion(fix->motions, fix->motion_count, facts->slot))
            continue;
        if ((fix->flags & FIX_THROUGH) ? facts->frame > (float)fix->below : facts->frame >= (float)fix->below)
            continue;
        states = (states & ~fix->off) | fix->on;
        if (fix->by_charge[level] != NO_STATE)
            states |= 1u << fix->by_charge[level];
        break;
    }
    return states;
}

/* This frame's XX states (a bit each; XX's FUN_00a26288 and the class's helper): a preview's alone; else drawn (out
   and not on the back, as MH4U's +0x267 = 1) with the class's, or sheathed; then the fix rows. */
static u32 display_states(const u8 *gimmick, const u8 *hunter, u32 cls, const struct display *display,
                          const struct facts *facts)
{
    u32 state = gimmick[GIMMICK_STATE], states;
    int back = gimmick[GIMMICK_POSITION] == POSITION_BACK;

    if (state == STATE_PREVIEW)
        return 1u << XX_PREVIEW;
    if (state == STATE_CRAFT)
        return 1u << XX_CRAFT;
    if ((facts->when & WHEN_DRAWN) && !back)
        states = 1u << XX_DRAWN | class_states(cls, state, AT(hunter, HUNTER_STATUS, const u8 *));
    else
        states = 1u << XX_SHEATHED;
    return fixed_states(display, states, facts, back);
}

/* XX's FUN_00a28b5c's animation: `anim` on every part of `part_type` with animations (FUN_00636b64, frame 0); with
   `jump` (the craft display) at the longest of the part's animations' frame counts. The part FUN_002d6c6c animates
   keeps its index, so the game's next change is not skipped as the same. */
static void play_anim(u8 *model, u32 part_type, u32 anim, int jump)
{
    u8 **parts = AT(model, MODEL_PARTS, u8 **);
    u32 count = AT(model, MODEL_PART_COUNT, u32), i, k;

    if (!parts)
        return;
    for (i = 0; i < count; i++) {
        u8 *part = parts[i];
        const u32 *anims;
        float end = 0.0f;

        if (!part || (AT(part, PART_KIND, u32) & 0x3FFFFFFF) >> 22 != part_type || !AT(part, PART_ANIMS, const u8 *))
            continue;
        part_play_anim(part, 0, anim);
        if (jump) {
            anims = AT(AT(part, PART_ANIMS, const u8 *), ANIMS_LIST, const u32 *);
            for (k = 0; anims && k < anims[0]; k++)
                if ((float)*(const u32 *)anims[k + 1] > end)
                    end = (float)*(const u32 *)anims[k + 1];
            AT(part, PART_FRAME, float) = end;
        }
        if (AT(model, MODEL_ANIM_FOUND, u8) && AT(model, MODEL_ANIM_PART, u8 *) == part)
            AT(model, MODEL_ANIM_INDEX, u8) = (u8)anim;
    }
}

/* The display step, on sub-model 0's frame: the records of the states that turned on, then the groups written into
   the PartsDisp of every sub-model the block runs on. */
static void display_step(struct entry *entry, const u8 *gimmick, const u8 *hunter, const struct model_row *row,
                         const struct facts *facts)
{
    const struct display *block = (const struct display *)(xx_gimmick_table + row->display);
    const struct display_record *record = (const struct display_record *)(block + 1);
    u8 *models = AT(hunter, HUNTER_STATUS, u8 *) + SUB_MODELS;
    u32 states = display_states(gimmick, hunter, entry->cls, block, facts), i, sub;

    for (i = 0; i < block->records; i++, record++) {
        if (!(states >> record->state & 1) || (entry->last >> record->state & 1))
            continue;
        if (record->anim >= 0)
            for (sub = 0; sub < block->subs; sub++)
                play_anim(models + sub * SUB_MODEL_SIZE, block->part_type, (u32)record->anim,
                          record->state == XX_CRAFT);
        entry->groups = (entry->groups | record->shown) & ~record->hidden;
    }
    entry->last = states;
    for (sub = 0; sub < block->subs; sub++) {
        u32 *groups = &AT(models + sub * SUB_MODEL_SIZE, MODEL_PARTS_DISP, u32);

        *groups = (*groups & ~block->mask) | (entry->groups & block->mask);
    }
}

/* After FUN_0034c728(gimmick): our layers onto the gimmick's sub-model, then the model's display. */
void xx_gimmick_frame(u8 *gimmick)
{
    struct entry *entry = entry_of(gimmick);
    const struct model_row *row;
    const u8 *hunter;
    struct facts facts;
    u32 motion, i;
    int quest;
    float delta;

    if (!gimmick || !entry || !(hunter = AT(gimmick, GIMMICK_HUNTER, const u8 *)) || gimmick[GIMMICK_OTHER])
        return;
    row = model_rows() + entry->row;
    quest = game_control[CONTROL_SCENE] == SCENE_QUEST;
    delta = AT(game_main, MAIN_DELTA, float);
    motion = AT(hunter, HUNTER_MOTION, u16);
    facts.slot = motion >> 8 == WEAPON_LIST ? (motion & 0xFF) : NO_SLOT;
    facts.frame = AT(hunter, HUNTER_FRAME, float);
    facts.when = weapon_drawn(hunter) ? WHEN_DRAWN : WHEN_SHEATHED;
    facts.charge = 0;
    facts.local = 0;
    facts.craft = AT(hunter, HUNTER_STATUS, const u8 *)[SUB_MODELS + MODEL_GIMMICK + GIMMICK_STATE] == STATE_CRAFT;
    if (entry->list) {
        follow(entry, &facts, quest, delta);
        evaluate(hunter, entry->sub, entry->list, entry->layers[FOLLOW].slot, entry->layers[FOLLOW].frame);
    }
    if (quest)
        work_facts(hunter, &facts);
    for (i = FOLLOW + 1; entry->list && i < LAYERS; i++) {
        if (quest)
            code_layer(entry, row, i, &facts, delta);
        else
            entry->layers[i].slot = NO_SLOT;
        evaluate(hunter, entry->sub, entry->list, entry->layers[i].slot, entry->layers[i].frame);
    }
    if (row->display && entry->sub == 0)
        display_step(entry, gimmick, hunter, row, &facts);
}

/* Before FUN_00356c84(gimmick) (a sub-model's destructor), and before a new model for it: our list released. */
void xx_gimmick_release(u8 *gimmick)
{
    struct entry *entry = entry_of(gimmick);
    u32 i;

    if (!gimmick || !entry)
        return;
    if (entry->list)
        resource_release(entry->list);
    for (i = 0; i < sizeof(*entry); i++)
        ((u8 *)entry)[i] = 0;
}

/* At FUN_002d6d80(sub-model, ref)'s `cpy r1, r0`: the sub-model whose gimmick is `gimmick` takes weapon `model` of
   equipment type `type`. A model of the table on a hunter's sub-model it has a list for: that list asked for and
   kept; on sub-model 0, a model with a display block keeps an entry without a list too. */
void xx_gimmick_load(u8 *gimmick, u32 type, u32 model)
{
    const struct model_row *row = model_rows();
    const u8 *hunter, *status, *sub_model = gimmick - MODEL_GIMMICK;
    struct entry *entry;
    u32 cls = type - FIRST_WEAPON, sub, i, list;

    xx_gimmick_release(gimmick);
    if (cls >= CLASSES || !(hunter = AT(gimmick, GIMMICK_HUNTER, const u8 *)) || gimmick[GIMMICK_OTHER] ||
            !(status = AT(hunter, HUNTER_STATUS, const u8 *)))
        return;
    if (sub_model == status + SUB_MODELS)
        sub = 0;
    else if (sub_model == status + SUB_MODELS + SUB_MODEL_SIZE)
        sub = 1;
    else
        return;
    for (i = 0; i < head()->models && (row[i].cls != cls || row[i].model != model); i++)
        ;
    if (i == head()->models || !(entry = entry_of(0)))
        return;
    list = !row[i].path[sub] ? 0 : ((resource_get)AT(AT(resource_manager, 0, u32), RESOURCE_GET, u32))(
        resource_manager, motion_list_dti, (const char *)xx_gimmick_table + row[i].path[sub], LOAD_SYNC);
    if (!list && (sub || !row[i].display))
        return;
    entry->gimmick = gimmick;
    entry->list = list;
    entry->row = i;
    entry->sub = sub;
    entry->cls = cls;
    for (sub = 0; sub < LAYERS; sub++) {
        entry->layers[sub].slot = NO_SLOT;
        entry->layers[sub].frame = 0.0f;
    }
    entry->last = 0;
    entry->groups = ~0u;
}
