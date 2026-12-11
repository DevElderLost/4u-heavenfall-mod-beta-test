/* Layered Sets' bigger list in a two-screen build: a unit of the town block layered_town, which layered_sets.c calls as
the list opens (sets_list_big), each
 * frame of it after the screen's commands (sets_list_frame) and as it closes (sets_list_big(0)).
 *
 * While Layered Sets or Combined Sets is up, the touch screen's sets list (lyt\lobby\ui417's groups of the equipment
 * sets: the shadow, the five page tabs, the eight rows, the cursor, and the touch boxes of the rows and of the tabs;
 * struct fg_sets list_groups) is drawn larger: every layout point p of those groups goes to list_at + list_scale * p,
 * the map box_row.py sets_list_fit makes from the curated box. A single-screen build gets a scale of 0 and keeps the
 * game's list (its frames place it). The game's Equipment Sets and Item Sets lists keep the game's places.
 *
 * A root group has a translate and no scale, so the map goes to the
 * panes right under each group, as the GUI engine's frames write a pane directly: a null, a sprite or a text
 * at q with the scale b gets the position at + (scale - 1) * T - D + scale * q and the scale scale * b, T the
 * group's translate (+ 0x28) and D its second one (+ 0x34), both of which the draw and the touch test add: D is the
 * touch menu bar's shift (30 up with the bar at the bottom), which the box leaves out, so the list fills its box
 * wherever the player keeps the bar. A text's glyphs hang
 * under its holder, the null after it, which takes its own place and scale; the text's position is written too, because
 * the game copies it into the holder each time it lays the string out (FUN_00ae37a4). A touch box's rectangle (+ 0x20:
 * left, top, right, bottom, made from its place by FUN_00ae87dc at load) is what the game's hit test (FUN_00d03988)
 * compares the touched point with, so it takes the map as well (corner to corner, as a position); nothing reads a
 * touch box's own place and scale after the load, so they stay. q, b and the rectangle are the values the panes had as
 * our list opened.
 *
 * The game moves the cursor by its group's translate (FUN_0059bdcc: the column and the line of the row), so the map is
 * written again every frame after the screen's commands; a value is written only when its bits change, and a drawn pane
 * that changed is redrawn. Every value goes back as the list closes, and as any list opens. */

#include "layered.h"

#define FIT (&D->screen.sets)
#define LIST_PANES 40            /* the panes right under the groups: 38 in the game's ui417 */
#define NODE_KIND 0x10           /* a pane's node: its kind (a byte), */
enum { K_SPRITE, K_NULL, K_TEXT, K_BOUNDARY, KINDS };
#define GROUP_FIRST 8            /* a root group: its first pane, */
#define GROUP_MOVE 10            /* in words: its translate (x, y), */
#define GROUP_SHIFT 13           /* and its second one (the touch menu bar's shift) */

struct list_pane {
    u8 *group, *node;
    u32 native[4];               /* as the list opened, float bits: x, y and the scale (x, y; a text has none), or a
                                    touch box's rectangle (left, top, right, bottom) */
};
struct list_big {
    u32 count;                   /* the panes moved; 0: the game's places */
    struct list_pane panes[LIST_PANES];
};
_Static_assert(sizeof(struct list_big) == 4 + 24 * LIST_PANES, "layered_sets_list size (game/executable/blocks.py)");
extern struct list_big layered_sets_list;
#define LIST (&layered_sets_list)

/* Each kind's words of its data that take the map, in words: where its position (a touch box: its rectangle, which
   alternates x and y as a position does) starts, how many words it has, and where its scale is (0: none) */
static const u8 place_at[KINDS] = {4, 0, 6, 8};
static const u8 place_words[KINDS] = {2, 2, 2, 4};
static const u8 scale_at[KINDS] = {10, 4, 0, 0};

ARM static float value_of(u32 bits)
{
    union { u32 bits; float value; } number = {bits};
    return number.value;
}

ARM static u32 put(u32 *at, float value)
{
    union { float value; u32 bits; } number = {value};
    if (*at == number.bits)
        return 0;
    *at = number.bits;
    return 1;
}

ARM static u32 fitted(void)
{
    return FIT->list_scale > 0.0f;
}

static void redraw(u8 *group, u8 *node)
{
    struct ref r = {(u32)group, node};
    kit_sprite_changed(&r);
}

static void note(void)
{
    LIST->count = 0;
    for (u32 i = 0; i < SETS_LIST_GROUPS; i++) {
        u8 *group = (u8 *)kit_group(FIT->list_groups[i]);
        for (u8 *node = group ? *(u8 **)(group + GROUP_FIRST) : 0; node; node = *(u8 **)(node + NODE_NEXT)) {
            u32 kind = node[NODE_KIND], *data = *(u32 **)(node + NODE_DATA);
            if (kind >= KINDS || !data || LIST->count == LIST_PANES)
                continue;
            struct list_pane *p = &LIST->panes[LIST->count++];
            p->group = group;
            p->node = node;
            layered_clear(p->native, sizeof p->native);
            layered_copy(p->native, data + place_at[kind], 4 * place_words[kind]);
            if (scale_at[kind])
                layered_copy(p->native + 2, data + scale_at[kind], 8);
        }
    }
}

/* A pane at its larger place */
ARM static void place(const struct list_pane *p)
{
    u8 *group = p->group, *node = p->node;
    u32 kind = node[NODE_KIND], *data = *(u32 **)(node + NODE_DATA), changed = 0;
    const float *move = (const float *)group + GROUP_MOVE, *shift = (const float *)group + GROUP_SHIFT;
    float s = FIT->list_scale;
    float x = FIT->list_at[0] + (s - 1.0f) * move[0] - shift[0], y = FIT->list_at[1] + (s - 1.0f) * move[1] - shift[1];
    for (u32 i = 0; i < place_words[kind]; i++)
        changed |= put(data + place_at[kind] + i, (i & 1 ? y : x) + s * value_of(p->native[i]));
    if (scale_at[kind])
        changed |= put(data + scale_at[kind], s * value_of(p->native[2]))
                  | put(data + scale_at[kind] + 1, s * value_of(p->native[3]));
    if (changed && (kind == K_SPRITE || kind == K_NULL))
        redraw(group, node);
}

/* Every pane at the game's place */
static void back(void)
{
    for (u32 i = 0; i < LIST->count; i++) {
        const struct list_pane *p = &LIST->panes[i];
        u32 kind = p->node[NODE_KIND], *data = *(u32 **)(p->node + NODE_DATA);
        layered_copy(data + place_at[kind], p->native, 4 * place_words[kind]);
        if (scale_at[kind])
            layered_copy(data + scale_at[kind], p->native + 2, 8);
        if (kind == K_SPRITE || kind == K_NULL)
            redraw(p->group, p->node);
    }
    LIST->count = 0;
}

void sets_list_big(u32 ours)
{
    back();
    if (!ours || !fitted())
        return;
    note();
    sets_list_frame();
}

void sets_list_frame(void)
{
    for (u32 i = 0; i < LIST->count; i++)
        place(&LIST->panes[i]);
}
