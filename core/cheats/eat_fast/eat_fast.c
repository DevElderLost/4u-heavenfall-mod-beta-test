/* The cheat Eat and Drink Faster (cheats/eat_fast/eat_fast.py), turned on
 * and off during play by its own row of the START menu's Mod Settings (interface/mod_settings/mod_options.c). The row's
 * values: 0 No, 1 Yes (the speed of the Speed Eating skill), 2 Faster Still (drinks at the row's own speed, which its
 * value hands as a float: curated mod_settings.json).
 *
 * The game. The hunter's motion speed is a float at `*(hunter + 0xE30) + 0x39C`. FUN_00b3cf18(hunter, kind), the speed an
 * item's action starts with, and FUN_00b57b7c(hunter, 0 / 1), the drink's and the meal's action, choose it by asking
 * FUN_00d04f5c(hunter, skill) (has_skill): Speed Eating (0xD1) gives a drink 1.7 and a meal 1.8.
 *
 * eat_fast_skill stands in for the three calls of has_skill(hunter, 0xD1): it makes the game's call and, with the row on
 * and this console's hunter (FUN_00d04fbc), answers yes for Speed Eating. Nothing is written to the hunter's skills (the
 * list is the game's own state); the other skills the same functions ask (0xD2, 0x10F) are the game's.
 * eat_fast_drink stands in for the drink's last step, the branch to FUN_00b3cf18 (the speed's function; r1 = 0): it
 * makes the game's call, then, at Faster Still and for this console's hunter, replaces the 1.7 the game wrote by the
 * row's speed. A speed the game did not write (an item with none to speed) is left alone.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with eat_fast.ld); the
 * game's functions are named in blocks.py GAME_SYMBOLS.
 */

typedef unsigned int u32;
typedef unsigned char u8;

#define NO_OPTION      0xFF     /* eat_fast.py NO_OPTION: the cheat is not hooked */
#define SPEED_EATING   0xD1     /* the skill */
#define H_STATE        0xE30    /* the hunter's state */
#define S_SPEED        0x39C    /* f32: the hunter's motion speed */
#define DRINK_SPEED    0x3FD9999A   /* the game's 1.7 (Speed Eating's drink), the float's bits */
#define VALUE_FASTER   2        /* the row's third value */

struct eat_fast_data {          /* the block eat_fast_data (eat_fast.py eat_fast_data) */
    u8 option;                  /* mod_options.py OPTION_IDS of the row, NO_OPTION: none */
    u8 unused[3];
};

_Static_assert(sizeof(struct eat_fast_data) == 4, "blocks.py EAT_FAST_DATA_SIZE");

extern const struct eat_fast_data eat_fast_data;
extern int mod_option_value(int id);                    /* interface/mod_settings/mod_options.c */
extern int mod_option_count(int id);
extern const u32 *mod_option_payload(int id);           /* the value in use's two words (the faster speed's bits) */
extern int hunter_is_local(u32 hunter);                 /* FUN_00d04fbc */
extern int has_skill(u32 hunter, u32 skill);            /* FUN_00d04f5c */
extern void item_speed(u32 hunter, u32 kind);           /* FUN_00b3cf18 */

/* The row's value in use, 0 when the mod has no row */
static int level(void)
{
    u32 id = eat_fast_data.option;

    return id != NO_OPTION && mod_option_count((int)id) != 0 ? mod_option_value((int)id) : 0;
}

__attribute__((used, section(".text.entry"))) int eat_fast_skill(u32 hunter, u32 skill)
{
    int has = has_skill(hunter, skill);

    if (!has && skill == SPEED_EATING && level() != 0 && hunter_is_local(hunter))
        return 1;
    return has;
}

__attribute__((used, section(".text.entry"))) void eat_fast_drink(u32 hunter, u32 kind)
{
    volatile u32 *speed;
    u32 faster;

    item_speed(hunter, kind);
    if (level() != VALUE_FASTER || !hunter_is_local(hunter))
        return;
    faster = mod_option_payload((int)eat_fast_data.option)[0];
    speed = (volatile u32 *)(*(volatile u32 *)(hunter + H_STATE) + S_SPEED);
    if (faster != 0 && *speed == DRINK_SPEED)
        *speed = faster;
}
