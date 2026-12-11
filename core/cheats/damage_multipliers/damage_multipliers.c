/* The Cheats group's damage multipliers (cheats/damage_multipliers/damage_multipliers.py), each set during play by its
own row of Mod Settings: the factor is the payload of the row's
 * value (a float, from 0.05x to 10x; x1, the default, changes nothing). damage_multipliers_stub.s hands the game's
 * numbers here:
 *
 *   damage_dealt: FUN_00921f74 (a hit's damage into the monster's damage of the frame, em + 0x4B4 + 2 * region) has
 *     the hit's final damage from FUN_0092bf98 (the hit's value times the monster's rate). A hit of this player's
 *     (hit_owner.h: the hunter, the kinsect, a shot or thrown thing, a bomb it placed or a siege weapon's shot it
 *     fired; never a Felyne's, a monster's or nobody's) takes
 *     the factor, rounded to the nearest, and never brings the region's s16 past 32767 (it would wrap and heal);
 *   damage_type_begin, damage_type_end, damage_type_dealt: FUN_00be9c64 (the hit) hands each of the hit's damage types
 *     0-10 to FUN_00930518, which adds that damage (its own FUN_0092bf98 call) to the species' counter of the type, the
 *     count a tail's sever (the cut) and a species' special break read (em + 0x4C4 + 0x10 * slot + 2 * region). Around
 *     those ten calls the factor of the hit (the same rule as damage_dealt's) is kept in damage_type_factor, and
 *     FUN_00930518's damage takes it, so a sever comes at the same share of the fight as without the multiplier. Any
 *     other caller of FUN_00930518 (a ported monster's code) finds no factor;
 *   damage_taken: the hunter's health change (FUN_00b6b4bc, called by FUN_00b1ac40, the damage with Guts and the
 *     death, and by the others): a loss of this console's hunter (the game's own test, FUN_00d04fbc) takes the factor.
 *     What a loss leaves below one point is carried to the next one, so the whole is exact and a poison tick of one
 *     point still adds up. A heal, another console's hunter and x1 are the game's own.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with damage_multipliers.ld; docs/develop/
 * code_space.md); the game's functions and variables are named in blocks.py GAME_SYMBOLS.
 */

typedef unsigned int u32;
typedef signed int s32;
typedef signed short s16;
typedef unsigned char u8;
typedef signed char s8;

#include "../../interface/damage_numbers/hit_owner.h"

#define NO_OPTION 0xFF          /* damage_multipliers.py NO_OPTION: the multiplier is not in the mod */
#define EM 0xE28                /* uEnemy: its em */
#define REGION_DAMAGE 0x4B4     /* em: the frame's damage of each region, s16 */
#define TYPE_DAMAGE 0x4C4       /* em: the frame's damage of each special type's slot (0x10 each), s16 by region */
#define FRAME_DAMAGE_MAX 0x7FFF

struct damage_multipliers_data {        /* damage_multipliers.py multipliers_data */
    u8 dealt;                   /* mod_options.py OPTION_IDS of each row, NO_OPTION: none */
    u8 taken;
    u8 kept;                    /* 1: the dealt row is hooked, so a class that keeps parts may call damage_dealt_kept
                                   (0 in a mod without the row, and in an executable that has not this block at all) */
    u8 unused;
};

_Static_assert(sizeof(struct damage_multipliers_data) == 4, "blocks.py DAMAGE_MULTIPLIERS_DATA_SIZE");

extern const struct damage_multipliers_data damage_multipliers_data;
extern const u32 *mod_option_payload(int id);   /* mod_options.c: the value in use's two words */
extern int hunter_is_local(u32 hunter);         /* FUN_00d04fbc */
extern float damage_taken_carry;                /* blocks.py: what the last losses left below one point */
extern float damage_type_factor;                /* blocks.py: the factor of the hit FUN_00be9c64 counts, 0: none */

/* The factor of the row `id`: its value's float (the values go from 0.05x to 10x; a gated row the cheats do not allow
 * reads its default, x1); 1 in a mod without the row */
static float factor(u32 id)
{
    union { u32 word; float value; } payload;

    if (id == NO_OPTION)
        return 1.0f;
    payload.word = mod_option_payload((int)id)[0];
    return payload.value > 0.0f ? payload.value : 1.0f;
}

/* The dealt factor of the hit `hit` by `hunter` on `enemy`: the row's for a hit of this player's on a monster with its
 * em, else 1 */
static float hit_factor(u32 enemy, u32 hit, u32 hunter)
{
    float by = factor(damage_multipliers_data.dealt);

    if (by == 1.0f || enemy == 0 || hit == 0 || hit_owner(hit, hunter) != HIT_THIS_PLAYER)
        return 1.0f;
    return *(volatile u32 *)(enemy + EM) ? by : 1.0f;
}

/* `damage` x `by`, rounded to the nearest and at least 1, added to the s16 at `total` never past 32767 (it would wrap);
 * never below the game's own `damage` */
static s32 scaled(s32 damage, float by, volatile s16 *total)
{
    s32 out = (s32)((float)damage * by + 0.5f), room;

    if (out < 1)
        out = 1;
    room = FRAME_DAMAGE_MAX - *total;
    if (out > room)
        out = room > damage ? room : damage;
    return out;
}

/* damage_dealt_hook: `damage` is FUN_0092bf98's answer for the hit `hit` by `hunter` on `enemy`'s `region` */
s32 damage_dealt(s32 damage, u32 enemy, u32 region, u32 hit, u32 hunter)
{
    float by = hit_factor(enemy, hit, hunter);

    if (by == 1.0f || damage <= 0)
        return damage;
    return scaled(damage, by, (volatile s16 *)(*(volatile u32 *)(enemy + EM) + REGION_DAMAGE + 2 * region));
}

/* damage_type_call: FUN_00be9c64 is about to count a damage type of its hit `hit` by `hunter` on `enemy` */
void damage_type_begin(u32 enemy, u32 hit, u32 hunter)
{
    float by = hit_factor(enemy, hit, hunter);

    damage_type_factor = by == 1.0f ? 0.0f : by;
}

/* damage_type_call: FUN_00930518 has returned */
void damage_type_end(void)
{
    damage_type_factor = 0.0f;
}

/* damage_type_rate: `damage` is FUN_0092bf98's answer in FUN_00930518 for `enemy`'s `region`, into its type's `slot` */
s32 damage_type_dealt(s32 damage, u32 enemy, u32 region, u32 slot)
{
    float by = damage_type_factor;
    u32 em;

    if (by == 0.0f || damage <= 0 || enemy == 0)
        return damage;
    em = *(volatile u32 *)(enemy + EM);
    if (em == 0)
        return damage;
    return scaled(damage, by, (volatile s16 *)(em + TYPE_DAMAGE + 0x10 * slot + 2 * region));
}

/* A class that keeps parts of its own (hit kinds 8 and up) is handed the hit before
 * FUN_0092bf98 and damage_dealt_hook's site, by its own branch over FUN_00921f74's first instruction, so its slot 193
 * takes the hit's amount (FUN_00921f74's r2) times the monster's rate as the part's step. damage_dealt_kept gives that
 * amount the same rule as the monster's own hits: a hit of this player's takes the factor, rounded to the nearest, at
 * least 1; any other hit, x1 and an amount of 0 or less are the game's. `hit` (r4) and `hunter` (r6, the attacker) are
 * the caller's own registers at FUN_00921f74's first instruction, the ones damage_dealt_hook reads inside it. The step
 * is an s16 after the rate and the class's two factors (slots 229, 230), so the amount stays under 0x7FFF over the
 * rate and PART_HEADROOM; a hit the game's own amount already passes keeps it */
#define EM_RATE 0x400           /* em: the quest's damage rate (FUN_0092bf98 multiplies by it; at least 1 here) */
#define PART_HEADROOM 2.0f      /* room left for the class's slots 229 and 230 (1.3 in the base) */

s32 damage_dealt_kept(s32 amount, u32 enemy, u32 hit, u32 hunter)
{
    float by = factor(damage_multipliers_data.dealt), rate, room;
    s32 scaled;
    u32 em;

    if (by == 1.0f || amount <= 0 || enemy == 0 || hit == 0 || hit_owner(hit, hunter) != HIT_THIS_PLAYER)
        return amount;
    em = *(volatile u32 *)(enemy + EM);
    if (em == 0)
        return amount;
    rate = *(volatile float *)(em + EM_RATE);
    room = (float)FRAME_DAMAGE_MAX / ((rate > 1.0f ? rate : 1.0f) * PART_HEADROOM);
    scaled = (s32)((float)amount * by + 0.5f);
    if (scaled < 1)
        scaled = 1;
    if ((float)scaled > room)
        scaled = (s32)room > amount ? (s32)room : amount;
    return scaled;
}

/* damage_taken_check, damage_taken_add: the change `change` to `hunter`'s health */
s32 damage_taken(u32 hunter, s32 change)
{
    float by = factor(damage_multipliers_data.taken), owed;
    s32 whole;

    if (by == 1.0f) {
        damage_taken_carry = 0.0f;
        return change;
    }
    if (change >= 0 || hunter == 0 || !hunter_is_local(hunter))
        return change;
    owed = (float)(-change) * by + damage_taken_carry;
    whole = (s32)owed;
    damage_taken_carry = owed - (float)whole;
    return -whole;
}
