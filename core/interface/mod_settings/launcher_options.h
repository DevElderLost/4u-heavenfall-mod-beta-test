/* The launcher's options (core/save/files.py LAUNCHER_OPTIONS): what an Android build's title has read of the app's
file `hfoption`, which turns some of the mod's
 * features off, and one on, without another build. mod_options.c launcher_frame reads it once a launch
 * (save/launcher_files.c launcher_options_read), into the variable launcher_options (blocks.py
 * LAUNCHER_OPTIONS_SIZE), which only a build with the gate reserves (mod_options.py patch_mod_options' `launcher`).
 * A feature it turns off reads the variable only when its own data says the build has the gate (jukebox.h
 * jukebox_data.launcher); every other build never reads it and the feature is as installed, as before.
 *
 * PC port: plain C, a struct and inline readers.
 */
#ifndef LAUNCHER_OPTIONS_H
#define LAUNCHER_OPTIONS_H

/* The off-bits (the file's second word): options that start on */
#define LAUNCHER_OFF_LAYERED 0x01u      /* files.py LAUNCHER_OFF_LAYERED: Layered Gear */
#define LAUNCHER_OFF_JUKEBOX 0x02u      /* files.py LAUNCHER_OFF_JUKEBOX: the Jukebox */
#define LAUNCHER_OFF_BY_RANK 0x04u      /* files.py LAUNCHER_OFF_BY_RANK: looks and XX trades by rank (off: all open) */
#define LAUNCHER_OFF_EXCHANGE 0x08u     /* files.py LAUNCHER_OFF_EXCHANGE: the Rare Materials Exchange */
#define LAUNCHER_OFF_XX_SONGS 0x10u     /* files.py LAUNCHER_OFF_XX_SONGS: MH XX's songs in the Jukebox */
#define LAUNCHER_OFF_QOL 0x20u          /* files.py LAUNCHER_OFF_QOL: the quality-of-life module */
#define LAUNCHER_OFF_CARAVAN 0x40u      /* files.py LAUNCHER_OFF_CARAVAN: reserved, ignored (the Caravan's quests no longer
                                           have a switch: Seamless Co-op's row and the Caravan's own decide); in a Mod Settings
                                           entry's launcher byte the same bit is ENTRY_HIDDEN */
#define ENTRY_HIDDEN 0x40u              /* mod_entry.launcher: the row is off the page while the option
                                           mod_options_data.hide_by is On (mod_options.c mod_row_hidden) */
#define LAUNCHER_OFF_SCENE_SKIP 0x80u   /* files.py LAUNCHER_OFF_SCENE_SKIP: Scene Skip */
/* The on-bits (the file's last word): options that start off */
#define LAUNCHER_ON_SKIP_INTRO 0x01u    /* files.py LAUNCHER_ON_SKIP_INTRO: the intro skip */

struct launcher_options {
    unsigned char off;          /* the options the file turned off (LAUNCHER_OFF_*); 0: none, also for no file */
    unsigned char answered;     /* 1: `off` and `on` are final; 0: the file is read again once `wait` is 0 */
    unsigned char on;           /* the options the file turned on (LAUNCHER_ON_*); 0: none, also for no file */
    unsigned char wait;         /* the frames until the next read */
    int io;                     /* the last read's result (launcher_options_read), for a save state's reader */
};

_Static_assert(sizeof(struct launcher_options) == 8, "blocks.py LAUNCHER_OPTIONS_SIZE");

extern struct launcher_options launcher_options;

/* Any option of `bits` (LAUNCHER_OFF_*) is off in a build with the gate: the file turned it off, or the title has no
 * answer yet (the answer comes in the title screen, once MH4U's extdata is mounted, before any character is loaded; a
 * session whose extdata never mounts keeps it off) */
static inline int launcher_turned_off(unsigned int bits)
{
    return !launcher_options.answered || (launcher_options.off & bits) != 0;
}

/* Option `bit` (LAUNCHER_ON_*) is on in a build with the gate: the title has the answer and the file turned it on */
static inline int launcher_turned_on(unsigned int bit)
{
    return launcher_options.answered && (launcher_options.on & bit) != 0;
}

#endif
