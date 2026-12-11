/* Scene skip (gameplay/scene_skip/scene_skip.py): while one of the game's event scenes plays,
 * holding A plays it faster and START skips it. The structures are the ones 4u-native's EventSkipStep found.
 *
 * An event scene (a story cutscene, a town's or the Gathering Hall's, an arrival somewhere new) is played by units of the
 * class uScheduler (vtable 0xE5C77C) or uMhScheduler (0xE5EDBC), 0x58 bytes and more: +0x14 the unit's delta, +0x34 the
 * frame (f32), +0x3C the speed (f32), +0x40 paused, +0x41 looping, +0x54 the rScheduler resource, whose path (at
 * resource + 0x08) starts "event\" for every scene. Their update (vtable slot 9, FUN_001d7b14 and FUN_002d2cd8) adds
 * delta x speed to the frame unless paused. The patch points the slot's words (and the one direct call a subclass makes)
 * to the two entries below, which make the game's update with the speed changed:
 *
 *   - A held (the pad's GUI set holds A and its hold counter pad + 0x360, the game's own for the repeat of a button, has
 *     counted `hold_ticks` sixtieths of a second): the speed x `hold_factor` for the call, then back to what it was (not
 *     over a speed the scene's own scripts set during the call). A tap that only advances a text counts less.
 *   - START pressed (the pad's GUI pressed word, the one the Game Menu reads): the speed x `skip_factor`, kept: the scene
 *     plays on at that speed until its units go (a new scene is a new unit with its own speed). Everything the scene does
 *     on its way and at its end still happens, in order: only its clock runs fast. A scene already at that speed, one
 *     paused, looping or not advancing, and one that is not an event scene, is left alone.
 *
 * It does nothing in a multiplayer room (local or online: the test of Solo HP, gameplay/difficulty/difficulty.c), with the
 * row of Mod Settings off, or while the launcher's options have it off (an Android build: LAUNCHER_OFF_SCENE_SKIP).
 *
 * START in a quest during an intro cutscene the game lets the player skip is also the game's own skip (Skip Monster Intro,
 * gameplay/intro_skip/); this block does not touch it: both run, and the scene that ends sooner ends.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, scene_skip.ld); the game's
 * functions and variables are named in blocks.py GAME_SYMBOLS.
 */

typedef unsigned int u32;
typedef unsigned char u8;

#include "../../interface/mod_settings/launcher_options.h"

/* uScheduler */
#define SCHED_FRAME 0x34            /* f32 */
#define SCHED_SPEED 0x3C            /* f32 */
#define SCHED_PAUSED 0x40           /* u8 */
#define SCHED_LOOP 0x41             /* u8 */
#define SCHED_RESOURCE 0x54         /* the rScheduler: 0 for a unit with no scene */
#define RESOURCE_PATH 0x08          /* the resource's path, a string */

/* The pad object (*pad_control) */
#define PAD_GUI_HELD 0x340          /* u32: the GUI buttons held */
#define PAD_GUI_PRESSED 0x348       /* u32: the GUI buttons pressed this frame */
#define PAD_HOLD_COUNT 0x360        /* u16: sixtieths the held set has been the same (24 at most, then 20 to 24) */
#define GUI_A 0x10
#define GUI_START 0x400

#define ONLINE_LOCAL 1              /* online_mode(): a local room */
#define ONLINE_INTERNET 2           /* online_mode(): an online room */
#define NO_OPTION 0xFF

struct scene_skip_data {            /* scene_skip.py data_block */
    u8 option;                      /* the row's number in Mod Settings (NO_OPTION: always on) */
    u8 launcher;                    /* 1: an Android build, whose launcher's options can turn it off */
    u8 hold_ticks;                  /* sixtieths of a second A is held before the scene speeds up */
    u8 pad;
    float hold_factor;              /* the scene's speed x this while A is held */
    float skip_factor;              /* the scene's speed x this once START skipped it */
};

_Static_assert(sizeof(struct scene_skip_data) == 12, "blocks.py SCENE_SKIP_DATA_SIZE");

extern const struct scene_skip_data scene_skip_data;
extern u8 *const pad_control;               /* the variable holding the pad object */
extern u8 *game_control;                    /* the game control (its variable) */
extern int mod_option_value(int id);        /* interface/mod_settings/mod_options.c */
extern int mod_option_count(int id);

/* Game functions */
extern int game_online(const u8 *game);                 /* FUN_002b5ac8: game + 0x5D */
extern int online_mode(void);                           /* FUN_002b1040: 0 none, 1 a local room, 2 online */
void scheduler_update(u8 *self, u32 arg);               /* FUN_001d7b14: uScheduler's update (vtable slot 9) */
void mh_scheduler_update(u8 *self, u32 arg);            /* FUN_002d2cd8: uMhScheduler's update */

#define U32(p, off) (*(volatile u32 *)((p) + (off)))
#define U16(p, off) (*(volatile unsigned short *)((p) + (off)))
#define U8(p, off)  (*(volatile u8 *)((p) + (off)))
#define F32(p, off) (*(volatile float *)((p) + (off)))

/* The player is in a multiplayer room, local or online (difficulty.c in_room) */
static int in_room(void)
{
    int mode;

    if (!game_control || !game_online(game_control))
        return 0;
    mode = online_mode();
    return mode == ONLINE_LOCAL || mode == ONLINE_INTERNET;
}

/* The feature acts: the row is on (or there is none), the launcher has not turned it off, and no room */
static int acts(void)
{
    const struct scene_skip_data *data = &scene_skip_data;

    if (data->launcher && launcher_turned_off(LAUNCHER_OFF_SCENE_SKIP))
        return 0;
    if (data->option != NO_OPTION && (mod_option_count(data->option) == 0 || mod_option_value(data->option) == 0))
        return 0;
    return !in_room();
}

/* The scheduler's resource is an event scene's: its path starts "event\" */
static int is_event(const u8 *self)
{
    const u8 *resource = *(u8 *const *)(self + SCHED_RESOURCE);
    const char *path = (const char *)(resource + RESOURCE_PATH);
    static const char prefix[] = "event\\";
    int k;

    if (!resource)
        return 0;
    for (k = 0; k < (int)sizeof(prefix) - 1; k++)
        if (path[k] != prefix[k])
            return 0;
    return 1;
}

/* The scheduler's speed for this call: its own (0 for no change), x skip_factor (START, kept), or x hold_factor (A held,
 * for this call). `held` returns 1 for the hold's, which the caller undoes. */
static float changed_speed(u8 *self, int *held)
{
    const struct scene_skip_data *data = &scene_skip_data;
    u8 *pad = pad_control;
    float speed = F32(self, SCHED_SPEED);

    *held = 0;
    if (!pad || !acts() || !is_event(self) || U8(self, SCHED_PAUSED) || U8(self, SCHED_LOOP) || !(speed > 0.0f))
        return 0.0f;
    if (speed >= data->skip_factor)
        return 0.0f;                                    /* skipped already (or a scene as fast as a skip) */
    if (U32(pad, PAD_GUI_PRESSED) & GUI_START) {
        F32(self, SCHED_SPEED) = speed * data->skip_factor;
        return 0.0f;
    }
    if ((U32(pad, PAD_GUI_HELD) & GUI_A) && U16(pad, PAD_HOLD_COUNT) >= data->hold_ticks) {
        F32(self, SCHED_SPEED) = speed * data->hold_factor;
        *held = 1;
        return speed;
    }
    return 0.0f;
}

/* The game's update with the speed changed for the call. When the call itself changed the speed (a script of the scene),
 * that is left. */
static void step(u8 *self, u32 arg, void (*update)(u8 *, u32))
{
    int held;
    float own = changed_speed(self, &held);
    float set = F32(self, SCHED_SPEED);

    update(self, arg);
    if (held && F32(self, SCHED_SPEED) == set)
        F32(self, SCHED_SPEED) = own;
}

/* uScheduler's update (FUN_001d7b14) for the vtable slots and the subclass's call */
__attribute__((used, section(".text.entry"))) void scene_skip_scheduler(u8 *self, u32 arg)
{
    step(self, arg, scheduler_update);
}

/* uMhScheduler's update (FUN_002d2cd8) */
__attribute__((used)) void scene_skip_mh_scheduler(u8 *self, u32 arg)
{
    step(self, arg, mh_scheduler_update);
}
