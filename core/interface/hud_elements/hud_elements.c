/* HUD Layout's choices (hud_elements.h), a unit of the block mod_settings_code:
 *
 *   - hud_card_store(card), from the card file's writer FUN_002adedc (0x2ADFD8, after its last copy into the plain file
 *     and before its sum; hud_elements_stub.s): the choices are first made the card's hunter's (another hunter's copy
 *     becomes the installed ones), then written at the card's + HUD_CARD_AT with their magic, version and sum. The
 *     game's sum and cipher then cover them. The jukebox's block ends there.
 *   - hud_card_load(card), from the card file's reader FUN_002adc98 (0x2ADDEC, once its copies are done: the file's
 *     sum and hunter checked): the card's hunter becomes the owner and the choices the installed ones, then the file's
 *     block when its magic, version and sum are right.
 *   - hud_check_owner, before every use of the choices, in a quest only: a load whose card was missing, had a bad sum
 *     or another hunter's id never reaches hud_card_load, so a copy of another hunter is reset there (the jukebox's
 *     rule). Never in the load's frames, where the loaded slot's byte still names the slot before (B562).
 *   - hud_minimap_frame, a frame-only entry of the quest's shared hooks (interface/quest_layouts/): in a quest, each
 *     group of the GUI's layout manager whose first pane is a wrapper null of the minimap (hud_elements.py wraps the
 *     children of every root group of the map layouts and of ui250, the map's icons, each null named for its root
 *     group's place, since a layout's names are its own: their hashes are the data's) gets that null's place and scale:
 *     on the top screen the minimap's choice, scaled about its top right corner, on the touch screen the file's (0, 0)
 *     and 1. The game moves the groups themselves (FUN_00b972d8 writes their place), never these nulls.
 *   - app_request, first in hud_minimap_frame in an Android build: the app's HUD editor's requests (mod_mailbox.h
 *     struct hud_request) become the minimap's choice, and the game says what it has now.
 *   - hud_map_hide and hud_map_variants, the quest HUD's calls that hide the minimap while a menu is open
 *     (FUN_00b84170's and FUN_00b826bc's): the minimap's own frame instead while the editor has it open in a quest and
 *     the game has no other reason to hide it (B199).
 *
 * Build: tools/build/build_code_space.py, linked into mod_settings_code (mod_settings.ld).
 */

#include "hud_elements.h"
#include "../../game/executable/save_layout.h"     /* SAVE_OWN_IDS */
#include "../mod_settings/mod_mailbox.h"         /* struct hud_request */

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
typedef signed char s8;

extern u32 save_control;                /* the variable holding the save object */
extern u32 game_control;                /* the variable holding sGameControl */
extern u32 gui_control;                 /* the variable holding the GUI object */
void pane_redraw(u32 group, u32 node);  /* FUN_00ae6bcc */
void minimap_update(void);              /* FUN_00b866dc: the minimap's frame (its layouts and icons shown, placed) */
void minimap_hide(void);                /* FUN_00b98ddc: hides them */
void minimap_variants(int map);         /* FUN_005a7f90: hides the map's other layouts */
int hud_panel_screen(int panel);        /* FUN_00b84f38: where the panel layout puts a touch panel */
int minimap_camera_gate(u32 camera);    /* FUN_00bfd744 */
int minimap_quest_gate(u32 quest);      /* FUN_006b3cb8 */
extern float aspect_way;                /* .bss, cheats/aspect_ratio.c: the picture in use past the installed one on each
                                           side, 200 (w - w0); 0 without the aspect ratio */
extern float aspect_rise;               /* ... at the top and the bottom, 120 (h - h0) */
const short *mod_hud_view(int map);     /* mod_options.c: what the app shows (an Android build), 0 none */
struct hud_request *mod_hud_request(void);      /* mod_options.c: the app's HUD editor's requests (an Android build), 0
                                                   none */
extern u32 camera_control;              /* the variable holding sCamera */
extern u32 quest_manager_4u;            /* the variable holding the quest manager */
extern u8 hud_object[];                 /* the quest HUD's object */
#define MAP_PANEL 6                     /* the map's touch panel (FUN_00b84170 asks FUN_00b84f38(6)) */
#define PANEL_ELSEWHERE 1               /* ... an answer that hides the top-screen minimap */
#define HUD_HUNTER_STATE 0x1BE          /* hud_object: two hunter states that hide the minimap (FUN_00b826bc writes */
#define HUD_HUNTER_OTHER 0x1C5          /* them from the hunter's work every frame) */

#define S (&hud_elements_state)
#define D (&hud_elements_data)

/* the card file */
#define CARD_HUNTER_ID 0x10             /* 8 bytes: the hunter whose card it is (FUN_002adedc) */
#define HUD_CARD_AT 0x78BC8             /* hud_elements.py CARD_AT: after the jukebox's block, before the file's end */
#define MAGIC_0 'H'
#define MAGIC_1 'E'
#define VERSION 1
#define BLOCK_HEADER 4                  /* magic (2), version, the sum of the choices' bytes */
#define CHOICES (HUD_ELEMENTS * 6)
/* the loaded hunter (as music/jukebox/jukebox_save.c) */
#define LOADED_SLOT 0xA4                /* s8 in sGameControl: the slot loaded, 0-2 */
#define SLOTS 3
#define HUNTER_IDS SAVE_OWN_IDS         /* save + this + slot x HUNTER_STRIDE: the slot's hunter id */
#define HUNTER_STRIDE 0x1200
#define GAME_MODE 0x2B                  /* sGameControl */
/* the GUI */
#define GUI_LAYOUTS 0x100               /* the GUI object: its layout manager */
#define GROUPS 0x154                    /* the manager: its group list, */
#define GROUP_COUNT 0x160               /* and its length */
#define GROUP_LIMIT 0x2000
#define GROUP_FLAGS 0x44                /* a group: bits 14-17 its view, */
#define VIEW_SHIFT 14
#define VIEW_BOTTOM 7                   /* the touch screen's */
#define GROUP_SHOWN 0x400               /* shown */
#define GROUP_FIRST 0x08                /* its first pane, */
#define GROUP_X 0x28                    /* its place x, y, */
#define GROUP_SHIFT_X 0x34              /* the second translate the draw adds, x, y */
#define NODE_DATA 0x08                  /* a pane: its data, */
#define NODE_DIRTY 0x0C                 /* its redraw entry (+ DIRTY_MARK: 3 redraws it) */
#define DIRTY_MARK 0x12
#define NULL_X 0x00                     /* a null's data: x, y, */
#define NULL_SCALE 0x10                 /* scale x, y */

#define W(p, off) (*(volatile u32 *)((p) + (off)))
#define F(p, off) (*(volatile float *)((p) + (off)))

_Static_assert(sizeof(struct hud_choice) == 6, "hud_elements.py CHOICE");
_Static_assert(sizeof(struct hud_element_data) == 32, "hud_elements.py ELEMENT_DATA");
_Static_assert(sizeof(struct hud_data) == 424, "blocks.py HUD_ELEMENTS_DATA_SIZE");
_Static_assert(sizeof(struct hud_state) == 116, "blocks.py HUD_ELEMENTS_STATE_SIZE");

static void clear(void *at, u32 bytes)
{
    volatile u8 *out = at;              /* volatile: no memset call (no library is linked) */
    while (bytes--)
        *out++ = 0;
}

static void copy(void *to, const void *from, u32 bytes)
{
    volatile u8 *out = to;
    const u8 *in = from;
    while (bytes--)
        *out++ = *in++;
}

static u32 sum(const u8 *at, u32 bytes)
{
    u32 total = 0;
    while (bytes--)
        total += *at++;
    return total & 0xFF;
}

int hud_in_quest(void)
{
    const u8 *game = (const u8 *)game_control;
    return game != 0 && game[GAME_MODE] == D->quest_mode;
}

/* The choices are the hunter `id`'s: another hunter's become the installed ones */
static void own(const u8 *id)
{
    int same = S->owned;
    for (int i = 0; i < 8 && same; i++)
        same = S->owner[i] == id[i];
    if (same)
        return;
    copy(S->owner, id, 8);
    S->owned = 1;
    clear(S->choice, sizeof S->choice);
}

void hud_check_owner(void)
{
    const u8 *save = (const u8 *)save_control, *game = (const u8 *)game_control;
    if (!save || !game)
        return;
    int slot = (s8)game[LOADED_SLOT];
    if (slot >= 0 && slot < SLOTS)
        own(save + HUNTER_IDS + slot * HUNTER_STRIDE);
}

void hud_card_store(u8 *card)
{
    if (!card)
        return;
    own(card + CARD_HUNTER_ID);
    u8 *block = card + HUD_CARD_AT;
    copy(block + BLOCK_HEADER, S->choice, CHOICES);
    block[0] = MAGIC_0;
    block[1] = MAGIC_1;
    block[2] = VERSION;
    block[3] = (u8)sum(block + BLOCK_HEADER, CHOICES);
}

void hud_card_load(const u8 *card)
{
    if (!card)
        return;
    copy(S->owner, card + CARD_HUNTER_ID, 8);
    S->owned = 1;
    clear(S->choice, sizeof S->choice);
    const u8 *block = card + HUD_CARD_AT;
    if (block[0] == MAGIC_0 && block[1] == MAGIC_1 && block[2] == VERSION
            && block[3] == sum(block + BLOCK_HEADER, CHOICES))
        copy(S->choice, block + BLOCK_HEADER, CHOICES);
    for (int e = 0; e < HUD_ELEMENTS; e++)      /* a size this build does not have is the installed one */
        if (S->choice[e].size > D->size_count)
            S->choice[e].size = 0;
}

static int clamped(int value, float low, float high)
{
    if (low > high)                     /* bigger than the picture: its top right corner stays on it */
        low = high;
    if ((float)value < low)
        return (int)(low + (low < 0.0f ? -0.5f : 0.5f));
    if ((float)value > high)
        return (int)(high + (high < 0.0f ? -0.5f : 0.5f));
    return value;
}

/* The picture shown (`box`: left, top, right, bottom) in the element's own pixels, and where its installed top right
 * corner is drawn in them. In an Android build the app says what it shows (the minimap's rectangle: the app moves and
 * sizes the minimap); else the ratio in use (Azahar) moves the picture's sides and the element's corner with them, by
 * aspect_way and aspect_rise (aspect_ratio.c: the minimap's place, the HUD's anchor the songs keep to): 0 without the
 * aspect ratio, so the installed ratio's pixels */
static void picture(int element, float *box, float *corner_x, float *corner_y)
{
    const struct hud_element_data *e = &D->element[element];
    const short *view = mod_hud_view(element == HUD_MINIMAP);
    float way = view ? 0.0f : aspect_way, rise = view ? 0.0f : aspect_rise;

    box[0] = view ? (float)view[0] : D->left - way;
    box[1] = view ? (float)view[1] : D->top - rise;
    box[2] = view ? (float)view[2] : D->right + way;
    box[3] = view ? (float)view[3] : D->bottom + rise;
    *corner_x = e->right + way;
    *corner_y = e->top - rise;
}

void hud_keep_inside(int element, float scale, short *dx, short *dy)
{
    const struct hud_element_data *e = &D->element[element];
    float box[4], x, y;

    picture(element, box, &x, &y);
    *dx = (short)clamped(*dx, box[0] + e->width * scale - x, box[2] - x);
    *dy = (short)clamped(*dy, box[1] - y, box[3] - e->height * scale - y);
}

int hud_element_place(int element, float *ratio, float *dx, float *dy)
{
    if (element < 0 || element >= HUD_ELEMENTS || !D->element[element].shown)
        return 0;
    hud_check_owner();
    const struct hud_choice *c = &S->choice[element];
    float installed = D->element[element].scale;
    if ((c->size == 0 && c->dx == 0 && c->dy == 0) || !(installed > 0.0f))
        return 0;
    float scale = c->size ? (float)D->sizes[c->size - 1] / 100.0f : installed;
    short x = c->dx, y = c->dy;
    hud_keep_inside(element, scale, &x, &y);       /* on a copy: the choice stays as made */
    *ratio = c->size ? scale / installed : 1.0f;
    *dx = (float)x;
    *dy = (float)y;
    return 1;
}

/* The element's size now, as a scale: its choice's, else the installed one */
static float chosen_scale(int element)
{
    const struct hud_choice *c = &S->choice[element];
    return c->size ? (float)D->sizes[c->size - 1] / 100.0f : D->element[element].scale;
}

static short rounded(float value)
{
    return (short)(value + (value < 0.0f ? -0.5f : 0.5f));
}

/* The place + 1 of the size nearest `percent` (the smaller of two as near); 0 for 0, the installed size */
static int nearest_size(int percent)
{
    int best = 0, gap = 0x7FFF;
    if (percent == 0)
        return 0;
    for (int i = 0; i < D->size_count; i++) {
        int off = D->sizes[i] > percent ? D->sizes[i] - percent : percent - D->sizes[i];
        if (off < gap) {
            gap = off;
            best = i + 1;
        }
    }
    return best;
}

/* What the element has now, for the app's editor: its size in percent, its choice's move, and where it is drawn (as
 * hud_element_place places it: the move kept inside the picture shown, on a copy), in its own top-screen pixels */
static void app_now(struct hud_request *r, int element)
{
    const struct hud_element_data *e = &D->element[element];
    const struct hud_choice *c = &S->choice[element];
    float scale = chosen_scale(element), picture_box[4], right, top;
    short x = c->dx, y = c->dy;

    if (c->size || x || y)
        hud_keep_inside(element, scale, &x, &y);
    picture(element, picture_box, &right, &top);
    right += (float)x;
    top += (float)y;
    r->now_percent = (u8)(scale * 100.0f + 0.5f);
    r->installed = c->size == 0;
    r->now_dx = c->dx;
    r->now_dy = c->dy;
    r->box[0] = rounded(right - e->width * scale);
    r->box[1] = rounded(top);
    r->box[2] = rounded(right);
    r->box[3] = rounded(top + e->height * scale);
}

/* The app's HUD editor (Heavenfall for Android), each frame of
 * an Android build: a new request (its serial not the one seen last) becomes the element's choice as the START menu's
 * editor leaves it (the nearest of the sizes; the move kept inside the picture shown, unless the request puts a choice
 * back as it was), the loaded hunter's, kept with the card at its next save. Out of a quest, or while the START menu's
 * editor has the element open (its B would put back another choice), a request is dropped. Then what the element has
 * now. Nothing in another build, which never reserves hud_request */
static void app_request(void)
{
    struct hud_request *r = mod_hud_request();
    if (!r)
        return;
    int element = r->element & ~HUD_REQUEST_EXACT;
    int ours = element < HUD_ELEMENTS && D->element[element].shown;
    int shown = ours && hud_in_quest();

    /* In a quest only: this runs every frame of every scene, and the load's frames still name the slot loaded before
       (FUN_005dd674 writes it a frame after the card's read): there the check reset the choice just read (B562) */
    if (shown)
        hud_check_owner();
    if (r->serial != 0 && r->serial != r->applied) {
        if (shown && hud_editing() != element) {
            struct hud_choice *c = &S->choice[element];
            c->size = (u8)nearest_size(r->percent);
            c->dx = r->dx;
            c->dy = r->dy;
            if (!(r->element & HUD_REQUEST_EXACT))
                hud_keep_inside(element, chosen_scale(element), &c->dx, &c->dy);
        }
        r->applied = r->serial;
    }
    r->shown = (u8)shown;
    if (ours)
        app_now(r, element);
}

int hud_editing(void)
{
    return S->editing ? S->editing - 1 : HUD_NONE;
}

int hud_horn_sample(void)
{
    return D->sample_set;
}

/* Write `value` when its bits differ; 1 if it wrote */
static u32 put(u32 data, u32 offset, float value)
{
    union { float f; u32 u; } v;
    v.f = value;
    if (W(data, offset) == v.u)
        return 0;
    W(data, offset) = v.u;
    return 1;
}

static void place(u32 group, u32 pane, float x, float y, float scale)
{
    u32 data = W(pane, NODE_DATA);
    if (!data)
        return;
    u32 changed = put(data, NULL_X, x);
    changed |= put(data, NULL_X + 4, y);
    changed |= put(data, NULL_SCALE, scale);
    changed |= put(data, NULL_SCALE + 4, scale);
    if (!changed)
        return;
    u32 node = W(pane, NODE_DIRTY);
    if (node)
        *(volatile u8 *)(node + DIRTY_MARK) = 3;
    else
        pane_redraw(group, pane);
}

/* The game's reasons to hide the minimap other than an open menu (FUN_00b84170's test, the menu's terms left out):
 * the map's panel elsewhere in the panel layout, the camera's and the quest's gates, the hunter's two states */
static int hidden_anyway(void)
{
    const volatile u8 *hud = hud_object;
    return hud_panel_screen(MAP_PANEL) == PANEL_ELSEWHERE || !minimap_camera_gate(camera_control)
        || minimap_quest_gate(quest_manager_4u) || hud[HUD_HUNTER_STATE] != 0 || hud[HUD_HUNTER_OTHER] == 1;
}

/* The editor has the minimap open in a quest, and nothing but the menu hides it */
static int minimap_edited(void)
{
    return D->element[HUD_MINIMAP].shown && hud_editing() == HUD_MINIMAP && hud_in_quest() && !hidden_anyway();
}

/* The quest HUD's calls of FUN_00b98ddc with a menu open (B199: FUN_00b84170's with the START menu, FUN_00b826bc's
 * with another): they hide the minimap every frame, so while the editor has it open the minimap's own frame runs
 * instead and the player sees what they place */
void hud_map_hide(void)
{
    if (minimap_edited())
        minimap_update();
    else
        minimap_hide();
}

/* ... and its call of FUN_005a7f90 right after, left out while the minimap's frame ran (that frame makes the call
 * itself before it shows the map) */
void hud_map_variants(int map)
{
    if (!minimap_edited())
        minimap_variants(map);
}

/* The wrapper a group's first pane is: its place in the data's hashes, -1 for none */
static int wrapper_of(u32 group)
{
    u32 pane = W(group, GROUP_FIRST);
    if (!pane)
        return -1;
    u32 hash = W(pane, 0);
    for (int k = 0; k < HUD_WRAPPERS; k++)
        if (D->wrappers[k] == hash)
            return k;
    return -1;
}

static int on_top(u32 group)
{
    return ((W(group, GROUP_FLAGS) >> VIEW_SHIFT) & 0xF) != VIEW_BOTTOM;
}

/* Where the group is drawn from: its place (FUN_00b972d8's) plus the second translate the draw adds */
static float group_x(u32 group) { return F(group, GROUP_X) + F(group, GROUP_SHIFT_X); }
static float group_y(u32 group) { return F(group, GROUP_X + 4) + F(group, GROUP_SHIFT_X + 4); }

void hud_minimap_frame(void)
{
    app_request();
    u32 gui = gui_control, manager = gui ? W(gui, GUI_LAYOUTS) : 0;
    if (!manager || !D->element[HUD_MINIMAP].shown || !hud_in_quest())
        return;
    const struct hud_element_data *e = &D->element[HUD_MINIMAP];
    float scale = 1.0f, dx = 0.0f, dy = 0.0f;
    hud_element_place(HUD_MINIMAP, &scale, &dx, &dy);
    u32 slots = W(manager, GROUPS), count = W(manager, GROUP_COUNT);
    if (!slots)
        return;
    if (count > GROUP_LIMIT)
        count = GROUP_LIMIT;
    /* The corner is the map's (its layouts' groups' place this frame, a shown one on the top screen): the game places
       some of the icons' groups elsewhere (the player's arrow over the visible circle, 50 px aside: B200), so each
       group is scaled about that same point of the screen. With no map layout shown, each about its own place. */
    int mapped = 0;
    float map_x = 0.0f, map_y = 0.0f;
    for (u32 i = 0; i < count && !mapped; i++) {
        u32 group = W(slots, 4 * i);
        int k = group ? wrapper_of(group) : -1;
        if (k >= 0 && k < HUD_MAP_WRAPPERS && on_top(group) && (W(group, GROUP_FLAGS) & GROUP_SHOWN)) {
            mapped = 1;
            map_x = group_x(group);
            map_y = group_y(group);
        }
    }
    for (u32 i = 0; i < count; i++) {
        u32 group = W(slots, 4 * i);
        if (!group || wrapper_of(group) < 0)
            continue;
        u32 pane = W(group, GROUP_FIRST);
        if (!on_top(group)) {
            place(group, pane, 0.0f, 0.0f, 1.0f);       /* the touch screen's map keeps the installed one */
            continue;
        }
        /* about the corner; a layout's x grows to the left and its y upwards */
        float corner_x = e->anchor_x + (mapped ? map_x - group_x(group) : 0.0f);
        float corner_y = e->anchor_y + (mapped ? map_y - group_y(group) : 0.0f);
        if (scale == 1.0f)                              /* the installed size: +0, never -0, when not moved */
            place(group, pane, 0.0f - dx, 0.0f - dy, 1.0f);
        else
            place(group, pane, corner_x * (1.0f - scale) - dx, corner_y * (1.0f - scale) - dy, scale);
    }
}
