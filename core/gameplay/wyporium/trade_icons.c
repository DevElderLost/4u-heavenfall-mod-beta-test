/* The item icon of a grey row of the Wyporium's lists, Trade Materials and the Rare Materials Exchange, drawn lighter.
 *
 * The game function it changes: FUN_009e2b20 (trade_draw), case 10, which draws the 8 rows of the Wyporium's trade
 * list from the state block's entries (both lists: the Exchange's screens are drawn by the same case). A row whose
 * entry has flags (it cannot be traded) goes through FUN_00a7cb7c(obj, row), which greys it: its four text panes take
 * the colour 0xFF646464, and its icon pane's brightness (a float at +0x54 of the pane's data; FUN_009fd9d0 writes 1.0
 * for a drawn icon) takes 0.65, a constant of its own. At 0.65 a red or dark icon (the deviants' scraps) is lost
 * against the row. The hook calls FUN_00a7cb7c as the game does, then writes the curated brightness
 * (curated/wyporium.json `grey_icon`, trade_icons_data) over the icon's, and marks the pane for redraw as
 * FUN_00a7cb7c does. The texts keep the game's grey. Other lists that grey their rows with FUN_00a7cb7c (Give Nectar
 * to Kinsect and three more) call it from their own code and keep the game's 0.65.
 *
 * Hook (gameplay/wyporium/trade_icons.py points the game at it):
 *   trade_row_grey   0x9E3124  "bl FUN_00a7cb7c" in FUN_009e2b20's case 10: r0 the lobby object, r1 the row (0-7)
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with trade_icons.ld).
 */

typedef unsigned int u32;
typedef unsigned char u8;

#define GAME __attribute__((long_call))
#define ARM __attribute__((target("arm"), noinline))

#define ROWS 8                    /* the trade list's rows */
#define OBJ_ROWS_GROUP 0x9D68     /* the lobby object: the rows' group, and their parent node (FUN_00a7cb7c's reads) */
#define OBJ_ROWS_PARENT 0x9D6C
#define NODE_DATA 0x8             /* a node: its pane's data, */
#define NODE_HOLDER 0xC           /* the holder whose mark asks for a redraw, */
#define DATA_BRIGHTNESS 0x54      /* the icon's brightness (float: 1.0 drawn, 0.65 the game's grey) */
#define HOLDER_MARK 0x12          /* 3: redraw */

struct node_list {                /* what FUN_00de4030 fills: up to 8 child nodes of a parent and their count */
    u8 *node[ROWS];
    u32 count;
};

GAME void trade_row_dim(u32 obj, u32 row);                              /* FUN_00a7cb7c: the game's grey row */
GAME void node_children(struct node_list *list, u32 parent);            /* FUN_00de4030 */
GAME void pane_redraw(u32 group, u32 node);                             /* FUN_00ae6bcc */

extern const u32 trade_icons_data;  /* the grey row icon's brightness, a float's bits (trade_icons.py) */

ARM void trade_row_grey(u32 obj, u32 row)
{
    struct node_list rows;
    u8 *node, *holder;

    trade_row_dim(obj, row);
    if (row >= ROWS)
        return;
    node_children(&rows, *(u32 *)(obj + OBJ_ROWS_PARENT));
    if (row >= rows.count)
        return;
    node = rows.node[row];
    *(u32 *)(*(u8 **)(node + NODE_DATA) + DATA_BRIGHTNESS) = trade_icons_data;
    holder = *(u8 **)(node + NODE_HOLDER);
    if (holder)
        holder[HOLDER_MARK] = 3;
    else
        pane_redraw(*(u32 *)(obj + OBJ_ROWS_GROUP), (u32)node);
}
