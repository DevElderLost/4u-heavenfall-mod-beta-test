/* HUD Layout's editor, a unit of the block mod_settings_code: the screen
 * a row of Interface > HUD Layout opens (mod_settings.c SCREEN_HUD, the row's element as its argument). Only in a
 * quest, where the elements are: elsewhere the row gives the error sound and its description says so.
 *
 * The game's lists are hidden (mod_list_open, then mod_list_shown(0): the big list's groups; the small list closed),
 * the description stays with the size and the keys. The element is drawn by its own feature from the choice this
 * screen edits (hud_elements.c hud_minimap_frame, horn_songs.c horn_frame), so every change shows the next frame:
 *   - the D-pad moves it one pixel; a direction held past `hold_frames` moves it every frame, faster over
 *     `ramp_frames` up to `max_speed` pixels. Those are frames at 30 per second, counted in the game's time (the main
 *     object's frame time) and a frame's move scaled by its share, so it moves as fast at 60 frames per second (the
 *     Android app's default) as at 30. Only the D-pad's own bits of the pad's raw word count: the menu's words
 *     also carry the Circle Pad's directions (the radial editor's rule), which walks the hunter;
 *   - L and R take the size before or after the one shown, of the curated sizes;
 *   - Y gives back the installed size and place; A keeps what is shown; B and every other way out (the menu closed,
 *     the quest over) put back what the element had when the screen opened.
 * The element always stays inside the top screen's visible pixels at the installed ratio.
 */

#include "hud_elements.h"

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

extern u32 pad_control;                 /* the variable holding the pad object */
extern char *game_main;                 /* the main object: + MAIN_DELTA the frame's time */
extern void *sound_control;
void sound_play(void *control, int sound);      /* FUN_0031294c */
void text_slot(int slot, const void *text, int length);         /* FUN_005a99a8 */
u32 kit_number_text(u16 *out, u32 value);       /* screen_kit.c */
void mod_list_open(void);                       /* mod_settings.c */
void mod_list_shown(int shown);
void mod_list_close(void);
void mod_list_number_help(int message, const u16 *text, int length);

#define S (&hud_elements_state)
#define D (&hud_elements_data)

#define KEY_A 0x10                      /* the menu's words (mod_settings.c) */
#define KEY_B 0x20
#define KEY_Y 0x80
#define KEY_L 0x100
#define KEY_R 0x200
#define PAD_RAW 0x8C                    /* the pad object: the raw buttons held; the D-pad's own bits: */
#define RAW_UP 0x10
#define RAW_RIGHT 0x20
#define RAW_DOWN 0x40
#define RAW_LEFT 0x80
#define SOUND_DECIDE 1
#define SOUND_ERROR 3
#define SOUND_CURSOR 4
#define BACK_CANCEL 1                   /* mod_settings.c screen_frame: back with the cancel sound, */
#define BACK_QUIET 2                    /* or with none (this screen played its own) */

static void play(int sound)
{
    sound_play(sound_control, sound);
}

static float scale_of(int element)
{
    const struct hud_choice *c = &S->choice[element];
    return c->size ? (float)D->sizes[c->size - 1] / 100.0f : D->element[element].scale;
}

/* The size shown, in percent, rounded */
static u32 percent_of(int element)
{
    return (u32)(scale_of(element) * 100.0f + 0.5f);
}

static void show_help(int element)
{
    u32 length = kit_number_text(S->digits, percent_of(element));
    mod_list_number_help(D->help, S->digits, (int)length);
}

static int clamped(int value, float low, float high)
{
    if (low > high)                     /* bigger than the screen: its top right corner stays on it */
        low = high;
    if ((float)value < low)
        return (int)(low + (low < 0.0f ? -0.5f : 0.5f));
    if ((float)value > high)
        return (int)(high + (high < 0.0f ? -0.5f : 0.5f));
    return value;
}

/* The element's box inside the visible pixels: its top right corner moves, its size scales from there */
static void keep_inside(int element)
{
    const struct hud_element_data *e = &D->element[element];
    struct hud_choice *c = &S->choice[element];
    float scale = scale_of(element), width = e->width * scale, height = e->height * scale;
    c->dx = (short)clamped(c->dx, D->left + width - e->right, D->right - e->right);
    c->dy = (short)clamped(c->dy, D->top - e->top, D->bottom - height - e->top);
}

/* The size before (`up` 0) or after the one shown: its place + 1 in the sizes, 0 when there is none */
static int next_size(int element, int up)
{
    u32 now = percent_of(element);
    if (up) {
        for (int i = 0; i < D->size_count; i++)
            if (D->sizes[i] > now)
                return i + 1;
    } else {
        for (int i = D->size_count - 1; i >= 0; i--)
            if (D->sizes[i] < now)
                return i + 1;
    }
    return 0;
}

#define MAIN_DELTA 0x5C         /* the main object: the frame's time, a float in 60ths of a second (2.0 at 30 frames a
                                   second, 1.0 at 60) */

/* The speed of a direction held `frames` frames at 30 per second (a fraction counts as the frames it has begun),
   past the press's frame: pixels a frame at 30 per second */
static int speed(float frames)
{
    if (frames <= (float)D->hold_frames)
        return 0;
    float past = frames - (float)D->hold_frames, ramp = D->ramp_frames ? (float)D->ramp_frames : 1.0f;
    if (past >= ramp)
        return D->max_speed;
    return 1 + (int)((float)(D->max_speed - 1) * past / ramp);
}

/* How far a direction moves this frame: a pixel on the press's frame, then `speed` times the frame's share of a
   30th of a second, the part of a pixel kept for the next frame */
static int held(int direction, u32 raw, u32 bit)
{
    if (!(raw & bit)) {
        S->held[direction] = 0.0f;
        S->carry[direction] = 0.0f;
        return 0;
    }
    float delta = game_main ? *(const float *)(game_main + MAIN_DELTA) : 2.0f;
    int pressed = S->held[direction] <= 0.0f;
    float limit = 2.0f * (float)(D->hold_frames + D->ramp_frames + 1);
    if (S->held[direction] < limit)
        S->held[direction] += delta;
    if (pressed)
        return 1;
    int now = speed(S->held[direction] * 0.5f);
    if (!now) {
        S->carry[direction] = 0.0f;
        return 0;
    }
    float move = (float)now * delta * 0.5f + S->carry[direction];
    int whole = (int)move;
    S->carry[direction] = move - (float)whole;
    return whole;
}

static void put_back(void)
{
    int element = hud_editing();
    if (element < HUD_ELEMENTS)
        S->choice[element] = S->snapshot;
    S->editing = 0;
}

int hud_editor_open(int element, int title)
{
    (void)title;
    if (element < 0 || element >= HUD_ELEMENTS || !D->element[element].shown || !hud_in_quest())
        return 0;
    hud_check_owner();
    S->snapshot = S->choice[element];
    S->editing = (u8)(element + 1);
    for (int i = 0; i < 4; i++)
        S->held[i] = S->carry[i] = 0.0f;
    mod_list_open();
    mod_list_shown(0);
    show_help(element);
    return 1;
}

int hud_editor_frame(char *menu, u32 pressed, u32 keys)
{
    (void)menu;
    (void)keys;
    int element = hud_editing();
    if (element >= HUD_ELEMENTS)
        return BACK_CANCEL;
    if (!hud_in_quest()) {              /* the quest ended under the menu */
        put_back();
        return BACK_CANCEL;
    }
    struct hud_choice *c = &S->choice[element];
    if (pressed & KEY_B) {
        put_back();
        return BACK_CANCEL;
    }
    if (pressed & KEY_A) {
        S->editing = 0;
        play(SOUND_DECIDE);
        return BACK_QUIET;
    }
    if (pressed & KEY_Y) {
        c->size = 0;
        c->dx = c->dy = 0;
        play(SOUND_DECIDE);
        show_help(element);
    } else if (pressed & (KEY_L | KEY_R)) {
        int size = next_size(element, (pressed & KEY_R) != 0);
        if (size) {
            c->size = (u8)size;
            keep_inside(element);
            play(SOUND_CURSOR);
            show_help(element);
        } else {
            play(SOUND_ERROR);
        }
    }
    u32 raw = pad_control ? *(const u32 *)(pad_control + PAD_RAW) : 0;
    int right = held(3, raw, RAW_RIGHT) - held(2, raw, RAW_LEFT);
    int down = held(1, raw, RAW_DOWN) - held(0, raw, RAW_UP);
    if (right || down) {
        c->dx = (short)(c->dx + right);
        c->dy = (short)(c->dy + down);
        keep_inside(element);
    }
    return 0;
}

void hud_editor_leave(void)
{
    put_back();
}
