/* The cheat Long Sword Spirit Gauge (P3rd) (cheats/spirit_gauge/spirit_gauge.py): the Long Sword's spirit level loses
one colour when its time is over (red to yellow, yellow
 * to white) instead of all of it, and a Spirit Roundslash that hits at red starts red's time again. From the players'
 * Gateway codes for the USA and EUR updates ("Long Sword Spirit Gauge MHP3rd Mod"), which rewrite the level and its
 * timer of the hunter at a heap address on the emulator's timer; here the game's own two moments are hooked.
 *
 * FUN_00b3ac5c(hunter, delta) adds `delta` to the level (status + 0x36E, 0 to 3), and, unless a gain found it at red
 * already, sets its time (pw + 0x60) to the game's for the new level (the s16 table at 0x100C254). It has two calls:
 *   - spirit_gauge_drop: FUN_00ca9350 (the Long Sword's vtable + 0x108, the local hunter's gauge each frame) ends,
 *     when the level's time is over, with a tail branch to FUN_00b3ac5c(hunter, -3): the level goes to none. With the
 *     row on and the level red or yellow, it loses one colour instead, and its time is the curated one.
 *   - spirit_gauge_gain: FUN_00be9c64 (a hit on a monster) calls FUN_00b3ac5c(attacker, 1) once for an attack that
 *     raises the level (its record's flag 0x4000, cleared at the hit), the Spirit Roundslash's. After it, with the row
 *     on, for this console's hunter (FUN_00d04fbc) in the Spirit Roundslash (group 4, action 0x1E) at red: red's time is
 *     the curated one (the game gives it none when the level was red).
 * Only a Long Sword (status + 0x31 = 7), while the row of Mod Settings has a value other than its first (its id in
 * spirit_gauge_data, NO_OPTION for none). Anything else is the game's own call.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with spirit_gauge.ld);
 * the game's functions are named in blocks.py GAME_SYMBOLS.
 */

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

#define H_PLAYER       0xE30    /* the hunter's player record p */
#define H_WORK         0xA29C   /* the hunter's weapon work pw */
#define P_CLASS        0x31     /* u8: the weapon class */
#define P_LEVEL        0x36E    /* u16: the spirit level, its low byte 0 (none) to 3 (red) */
#define P_GROUP        0x371    /* u8: act_st */
#define P_NUMBER       0x372    /* u16: act_no */
#define W_LEVEL_TIME   0x60     /* float: what is left of the level's time */
#define LONG_SWORD     7
#define WEAPON_GROUP   4        /* act_st of the weapon's own actions */
#define ROUNDSLASH     0x1E     /* the Spirit Roundslash (the Long Sword's frame, vt + 0xD4, sends it to FUN_00caabb0) */
#define WHITE          1
#define YELLOW         2
#define RED            3
#define NO_OPTION      0xFF     /* spirit_gauge.py NO_OPTION: the cheat is not hooked */

struct spirit_gauge_data {      /* the block spirit_gauge_data (spirit_gauge.py spirit_gauge_data) */
    u8 option;                  /* mod_options.py OPTION_IDS of the cheat's row, NO_OPTION: none */
    u8 unused[3];
    u32 yellow;                 /* float bits: yellow's time after red's is over */
    u32 white;                  /* ... white's after yellow's */
    u32 red;                    /* ... red's again after a Spirit Roundslash's hit at red */
};

_Static_assert(sizeof(struct spirit_gauge_data) == 16, "blocks.py SPIRIT_GAUGE_DATA_SIZE");

extern const struct spirit_gauge_data spirit_gauge_data;
extern int mod_option_value(int id);    /* interface/mod_settings/mod_options.c */
extern int mod_option_count(int id);
extern int hunter_is_local(void *hunter);
extern void spirit_level_add(void *hunter, int delta);

static int option_on(void)
{
    u32 id = spirit_gauge_data.option;

    return id != NO_OPTION && mod_option_count((int)id) != 0 && mod_option_value((int)id) != 0;
}

/* The hunter's player record if the hunter holds a Long Sword, else null */
static const u8 *long_sword(void *hunter)
{
    const u8 *p = *(const u8 *const *)((const u8 *)hunter + H_PLAYER);

    return p != 0 && p[P_CLASS] == LONG_SWORD ? p : 0;
}

static u32 level_of(const u8 *p)
{
    return *(const u16 *)(p + P_LEVEL) & 0xFF;
}

static void set_level_time(void *hunter, u32 bits)
{
    u8 *pw = *(u8 **)((u8 *)hunter + H_WORK);

    if (pw != 0)
        *(u32 *)(pw + W_LEVEL_TIME) = bits;
}

/* FUN_00ca9350's tail branch when the level's time is over (delta -3: the level to none) */
__attribute__((used, section(".text.entry"))) void spirit_gauge_drop(void *hunter, int delta)
{
    const u8 *p;
    u32 level;

    if (!option_on() || (p = long_sword(hunter)) == 0 || (level = level_of(p)) < YELLOW) {
        spirit_level_add(hunter, delta);
        return;
    }
    spirit_level_add(hunter, -1);           /* the game's own change: the glow, the new level's time */
    set_level_time(hunter, level == RED ? spirit_gauge_data.yellow : spirit_gauge_data.white);
}

/* FUN_00be9c64's call when an attack that raises the level hits (delta 1) */
__attribute__((used, section(".text.entry"))) void spirit_gauge_gain(void *hunter, int delta)
{
    const u8 *p;

    spirit_level_add(hunter, delta);
    if (!option_on() || (p = long_sword(hunter)) == 0 || p[P_GROUP] != WEAPON_GROUP ||
        *(const u16 *)(p + P_NUMBER) != ROUNDSLASH || level_of(p) != RED || !hunter_is_local(hunter))
        return;
    set_level_time(hunter, spirit_gauge_data.red);
}
