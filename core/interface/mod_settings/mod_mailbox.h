/* Mod Settings in the app: the mailbox an Android build's game
 * shares with Heavenfall for Android, the variable mod_mailbox (blocks.py MOD_MAILBOX_SIZE), which only a build with the
 * launcher's gate reserves (mod_options.py patch_mod_options' `launcher`). The app reads and writes it in the game's
 * memory, at the address the mod's rows file gives (interface/mod_settings/app_rows.py), between two of the game's frames.
 *
 * Each frame mod_options.c (mailbox_frame) writes the magic and the version, and a copy of the save zone of the
 * character the save object holds (zeros without one), which the app shows. The app writes its requests below: for
 * each option (by its number, mod_options.py OPTION_IDS) and each of the item wheel's six fields, the value's place + 1
 * it asks for (0: none) and the serial it was asked at. The game applies a request to a character once, when the
 * character's zone has not seen it yet: the zone's byte 9 keeps the newest serial applied (ZONE_SERIAL). The app keeps
 * the same requests in a file of its own (hfmodreq, checked by its magic, size and sum) and writes them here whole,
 * between two frames.
 *
 * After the app's part, `screens` says which of the mod's screens hold the hunter as a menu does while the game's own
 * tests see no menu (B235): the app counts the town as a menu then (its faded buttons, its menu pad).
 *
 * PC port: plain C, a struct and constants.
 */
#ifndef MOD_MAILBOX_H
#define MOD_MAILBOX_H

#define MAILBOX_MAGIC 0x424D4648u       /* "HFMB" */
#define MAILBOX_VERSION 1u
#define MAILBOX_OPTIONS 52              /* the options of half a byte (mod_options.c ZONE_OPTIONS): option n's request at n; a bit
                                           option has none (the installed app's table has 52 places) */
#define MAILBOX_WHEEL 6                 /* the wheel's fields: radial_choose's CHOOSE_POSITION + n (radial_choices.h) */
#define MAILBOX_ZONE 48                 /* the save zone (curated mod_settings.json save_zone) */
#define MAILBOX_ASKED 1u                /* `asked`: the requests below are the app's */
#define ZONE_SERIAL 9                   /* the zone's byte of the newest serial applied (0: none) */
#define SCREEN_HIRE_MENU 1u             /* `screens`: Hunters for Hire runs as a menu (touch_rows.c hire_menu) */

struct mod_mailbox {
    unsigned int magic;                 /* 0: MAILBOX_MAGIC once the game's frame has run */
    unsigned char version;              /* 4: MAILBOX_VERSION */
    unsigned char character;            /* 5: 1 while `zone` is the save object's (a character), 0 without one */
    unsigned char frame;                /* 6: the game's frames, counted */
    unsigned char wheel;                /* 7: 1 the mod has the item wheel, whose fields' requests it applies */
    unsigned char zone[MAILBOX_ZONE];   /* 8: the character's save zone as it is after this frame's requests */
    /* written by the app */
    unsigned char asked;                /* 56: MAILBOX_ASKED: the requests are the app's; anything else: none */
    unsigned char serial;               /* 57: the newest serial of the requests (1-255; 0: none) */
    unsigned char asked_version;        /* 58: MAILBOX_VERSION */
    unsigned char pad;                  /* 59 */
    unsigned char code[MAILBOX_OPTIONS];        /* 60: option n's value place + 1 asked (0: none) */
    unsigned char at[MAILBOX_OPTIONS];          /* 112: the serial it was asked at */
    unsigned char wheel_code[MAILBOX_WHEEL];    /* 164: the wheel's field n's value + 1 asked (0: none) */
    unsigned char wheel_at[MAILBOX_WHEEL];      /* 170 */
    /* written by the game, after the app's part (which the app writes whole) */
    unsigned char screens;              /* 176: SCREEN_* bits, as the last frame left them */
    unsigned char screens_pad[3];
};

_Static_assert(__builtin_offsetof(struct mod_mailbox, zone) == 8, "app_rows.py MAILBOX_ZONE_AT");
_Static_assert(__builtin_offsetof(struct mod_mailbox, asked) == 56, "app_rows.py MAILBOX_ASKED_AT");
_Static_assert(__builtin_offsetof(struct mod_mailbox, wheel_at) == 170, "app_rows.py");
_Static_assert(__builtin_offsetof(struct mod_mailbox, screens) == 176, "app_rows.py MAILBOX_SCREENS_AT");
_Static_assert(sizeof(struct mod_mailbox) == 180, "blocks.py MOD_MAILBOX_SIZE");

extern struct mod_mailbox mod_mailbox;

/* What the app shows of the top screen, which HUD Layout's editor keeps its elements in (B366; docs/interface/
 * hud_elements.md, "The screen's edge"): the variable hud_view (blocks.py HUD_VIEW_SIZE), reserved with the mailbox, at
 * the address the rows file gives under its own key (`hud_view`: an app of 1.1.1 or older checks every key of the
 * mailbox's entry, and never reads this one). The app writes it each frame; zeros until it does (an older app never
 * does). Each rectangle: left, top, right, bottom. */
struct hud_view {
    short screen[4];                    /* 0: the picture shown, in the game's top-screen pixels (wider than its 400 with
                                           a wide picture), for an element the app leaves where the game draws it */
    short map[4];                       /* 8: the same picture in the minimap's own pixels: the app moves the minimap
                                           (out of the touch controls' way, the player's offset) and draws it at its own
                                           size, which these take back */
};

_Static_assert(sizeof(struct hud_view) == 16, "blocks.py HUD_VIEW_SIZE");

extern struct hud_view hud_view;

/* The app's HUD editor ("Customize controls and HUD": its map piece) moves and sizes HUD Layout's minimap, the same
 * choice as the START menu's editor's: the variable hud_request
 * (blocks.py HUD_REQUEST_SIZE), reserved with the mailbox, at the address the rows file gives under its own key
 * (`hud_request`, which an older app never reads). The app writes its part between two frames; each frame the game
 * applies a new request (hud_elements.c app_request) and writes what the element has now. Zeros until then. */
#define HUD_REQUEST_EXACT 0x80u         /* `element`'s bit: the move as asked (the app's Cancel puts a choice back as it
                                           was), not kept inside the picture */

struct hud_request {
    /* written by the app */
    unsigned char serial;               /* 0: a new request while it is not `applied` (1-255; 0: none) */
    unsigned char element;              /* 1: the element (hud_elements.h HUD_MINIMAP), | HUD_REQUEST_EXACT */
    unsigned char percent;              /* 2: its size in percent: 0 the installed one, else the nearest of the sizes */
    unsigned char pad;
    short dx, dy;                       /* 4: its move, top-screen pixels right and down (struct hud_choice) */
    /* written by the game, each frame */
    unsigned char applied;              /* 8: the last serial seen (applied, or dropped: out of a quest, or while the
                                           START menu's editor has the element open) */
    unsigned char shown;                /* 9: 1 in a quest, with the element's row: the app's editor offers it */
    unsigned char now_percent;          /* 10: its size now, in percent (the installed one's too) */
    unsigned char installed;            /* 11: 1 at the installed size (the choice's size 0) */
    short now_dx, now_dy;               /* 12: its choice's move */
    short box[4];                       /* 16: where it is drawn now (left, top, right, bottom), in its own top-screen
                                           pixels: the app draws its piece there */
};

_Static_assert(__builtin_offsetof(struct hud_request, applied) == 8, "the app's heavenfall_modset.h");
_Static_assert(__builtin_offsetof(struct hud_request, box) == 16, "the app's heavenfall_modset.h");
_Static_assert(sizeof(struct hud_request) == 24, "blocks.py HUD_REQUEST_SIZE");

extern struct hud_request hud_request;

#endif
