/* HUD Layout: the size and place of some of the quest HUD's elements, chosen by the
 * player in the START menu's Mod Settings and kept per hunter in the card file's tail. Shared by its units
 * (hud_elements.c, hud_editor.c: units of the block mod_settings_code) and the features that draw an element
 * (horn_songs.c, gameplay/ultimate/ring.c, which only call the functions at the end). */

#ifndef HUD_ELEMENTS_H
#define HUD_ELEMENTS_H

#define HUD_ELEMENTS 8              /* hud_elements.py ELEMENTS: room for this many elements */
#define HUD_MINIMAP 0               /* hud_elements.py ELEMENT_IDS */
#define HUD_HORN 1
#define HUD_ULTIMATE 2             /* the Ultimate Move's ring (gameplay/ultimate/ring.c) */
#define HUD_SIZES 16                /* hud_elements.py MAX_SIZES */
#define HUD_NONE 0xFF               /* hud_editing: no element */
#define HUD_MAP_WRAPPERS 8          /* hud_elements.py MAP_WRAPPERS: the map layouts' wrapper nulls, one per root group
                                       (a map's have up to 7), */
#define HUD_ICON_WRAPPERS 24        /* ICON_WRAPPERS: then ui250's, the map's icons (22 root groups) */
#define HUD_WRAPPERS (HUD_MAP_WRAPPERS + HUD_ICON_WRAPPERS)

/* An element's choice, as the card's block keeps it (6 bytes) */
struct hud_choice {
    unsigned char size;             /* 0: the installed size, else the place + 1 of a size of hud_data.sizes */
    unsigned char pad;
    short dx, dy;                   /* top-screen pixels from the installed place: right and down */
};

/* What the install gives each element (hud_elements.py data_block), 32 bytes */
struct hud_element_data {
    float scale;                    /* the installed scale (1.0: the element at its full size) */
    float right, top;               /* the installed top right corner, top-screen pixels at the installed ratio */
    float width, height;            /* its box at scale 1.0, pixels */
    float anchor_x, anchor_y;       /* the minimap's: that corner in its groups' layout coordinates */
    unsigned char shown, pad[3];    /* 1: the mod has the element's row */
};

struct hud_data {                   /* the block hud_elements_data (hud_elements.py data_block), 424 bytes */
    unsigned int wrappers[HUD_WRAPPERS];    /* the name hashes of the minimap's wrapper nulls (a layout's names are
                                               its own: a map layout's k-th root group's is the k-th, ui250's
                                               k-th the (HUD_MAP_WRAPPERS + k)-th) */
    float left, right, top, bottom; /* the top screen's visible pixels at the installed ratio */
    unsigned char sizes[HUD_SIZES]; /* the sizes the player chooses from, percent, smallest first */
    unsigned char size_count;
    unsigned char sample_set;       /* the note set the songs show while edited with no horn held */
    unsigned char quest_mode;       /* sGameControl + 0x2B in a quest */
    unsigned char hold_frames;      /* a direction held this long moves every frame, */
    unsigned char ramp_frames;      /* faster over this many frames, */
    unsigned char max_speed;        /* up to this many pixels a frame (frames at 30 per second, in the game's time) */
    unsigned short help;            /* the editor's description: a message of the menu's file, the size in its slot */
    struct hud_element_data element[HUD_ELEMENTS];
};

struct hud_state {                  /* the variable hud_elements_state, 116 bytes */
    unsigned char owner[8];         /* the hunter these choices are of (the card's + 0x10) */
    unsigned char owned;            /* 1: `owner` is set */
    unsigned char editing;          /* the element the editor has open + 1, 0 none (a boot's zeros: none) */
    unsigned char pad[2];
    struct hud_choice snapshot;     /* its choice when the editor opened: B puts it back */
    unsigned char spare[4];
    unsigned char pad2[2];
    struct hud_choice choice[HUD_ELEMENTS];
    unsigned short digits[6];       /* the size's text for the description's slot */
    float held[4];                  /* the game's time (60ths of a second) the D-pad's up, down, left and right have
                                       been held, this frame's included */
    float carry[4];                 /* each direction's part of a pixel its moves have not reached yet */
};

extern const struct hud_data hud_elements_data;
extern struct hud_state hud_elements_state;

/* The element's size and place now: 1 with a choice, 0 for the installed ones. `ratio`: its size against the
 * installed one (the files are at the installed size, so this is what scales them), `dx`, `dy`: its move in
 * top-screen pixels, right and down, kept inside the picture shown now (hud_keep_inside: a choice made on a wider
 * picture is drawn at a narrower one's edge, the choice kept). */
int hud_element_place(int element, float *ratio, float *dx, float *dy);
/* The move (`dx`, `dy`) of the element at `scale` kept inside the picture shown now (B366): the ratio in use in
 * Azahar (aspect_way, aspect_rise), what the app shows in an Android build (mod_options.c mod_hud_view), else the
 * installed ratio's pixels. Its top right corner stays on the picture when the box is bigger than it. */
void hud_keep_inside(int element, float scale, short *dx, short *dy);
/* The element the editor has open, HUD_NONE without one. */
int hud_editing(void);
/* The note set the Hunting Horn's songs show while the editor has them open and the hunter holds no horn. */
int hud_horn_sample(void);
/* In a quest (sGameControl + 0x2B). */
int hud_in_quest(void);
/* The loaded hunter's choices: another hunter's copy is reset first. */
void hud_check_owner(void);

#endif
