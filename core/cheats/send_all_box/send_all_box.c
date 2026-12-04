/* The cheat Send All to Box (cheats/send_all_box/send_all_box.py), turned on and
 * off during play by its option of the START menu's Mod Settings (interface/mod_settings/mod_options.c). It is the
 * Android app's "Send all to the box" (Heavenfall for Android, hooks.cpp QolRewardsSendAll / SendListToBox) as a cheat on
 * every build.
 *
 * The quest's rewards screen (the result scene, FUN_00accd24, its object `scene`) shows a list on each of its pages: the
 * hunter's two (+4 = 1 and 2: 48 slots of {u16 item, s16 count} at scene + 0x4A and + 0x10A) and the Palicoes' two (+4 =
 * 3 "Palico Items": 8 slots at the quest manager's + 0xE2E6; +4 = 4: 32 slots at + 0xE386). On each page +5 is the
 * step: 1 the menu (Take Items, Send to Item Box, Sell Items & Exit), and A on a line sets +5 to the cursor + 2, so 3 is
 * Send to Item Box, where each A sends the slot under the cursor to the item box with these calls, in this order:
 *
 *   box_room(box, box + SAVE_DATA), box_fits(box, item, box + SAVE_OBJ(0x1BA), room)           (box = *save_control)
 *   an item whose record in the item table has bit 0x10 of its byte 2: reward_special(scene, slot), and that is all;
 *   else, if it fits: reward_taken(scene, item) (the hunter's two pages and the Palico's second; not Palico Items),
 *   then left = item_give(box, item, count, out): 0 the slot is emptied, else its count becomes `left`;
 *   if it does not fit: sound 3 and the slot stays.
 *
 * then sound 0x1F, and once no slot is left (rewards_empty for the hunter's pages; the Palico's steps look at every
 * slot) the step goes back to 1 with the cursor on line 2. The hunter's two pages and Palico Items do nothing when
 * local_hunter says nobody is there to give the items to.
 *
 * The hook (send_all_box_stub.s) stands where the game calls the result scene once a frame (two calls in FUN_0065c5b8)
 * and runs send_all_rewards after the call returns. The frame that entered step 3 is then seen, and this runs the
 * same calls for every slot of the page's list, in order, with the game's own functions (the box's room and fit, the
 * special items' handling, the taken note), the sound once. What does not fit stays in the list. Emptied, the page goes
 * back to its menu as after the last A; with rewards left the step stays 3, as the game leaves it (A then sends one by
 * one, as the game does). It runs once for each time the step is entered (send_all_state), so the rewards left are not
 * sent again every frame. With the option off nothing here runs past the option's read: the game is as without it.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with send_all_box.ld);
 * the game's functions and variables are named in blocks.py GAME_SYMBOLS. The save object's offsets go through
 * save_layout.h (MH4G's data starts 4 lower), the quest manager's through send_all_box_data.palico_shift (0x808 in MH4G, as
 * hold_a_quest_shift).
 */

#include "../../game/executable/save_layout.h"    /* SAVE_DATA, SAVE_OBJ: the box's place in the save object */

typedef unsigned int u32;
typedef int s32;
typedef unsigned short u16;
typedef short s16;
typedef unsigned char u8;
typedef signed char s8;

#define NO_OPTION 0xFF          /* send_all_box.py NO_OPTION: the cheat is not hooked */

/* The result scene */
#define SCENE_STATE     4       /* s8: the page (1 and 2 the hunter's lists, 3 Palico Items, 4 the Palico's second) */
#define SCENE_STEP      5       /* s8: 1 the menu, 2 Take Items, 3 Send to Item Box */
#define SCENE_CURSOR    6       /* s8: the menu's line */
#define SCENE_REDRAW    9       /* u8: 1 lays the page out again */
#define LIST_MAIN       0x4A    /* page 1's slots, in the scene */
#define LIST_SECOND     0x10A   /* page 2's */
#define LIST_SLOTS      48
#define STEP_MENU       1
#define STEP_SEND       3
#define MENU_LAST       2       /* the menu's line the game leaves the cursor on after the last item */
/* The quest manager's Palico lists (MH4U's offsets; MH4G's are `palico_shift` lower) */
#define PALICO_ITEMS    0xE2E6
#define PALICO_ITEMS_SLOTS 8
#define PALICO_SECOND   0xE386
#define PALICO_SECOND_SLOTS 32
/* The item table's records: 20 bytes, byte 2's bit 0x10 marks an item the result scene handles itself */
#define ITEM_RECORD     20
#define ITEM_FLAGS      2
#define ITEM_SPECIAL    0x10
#define SOUND_SENT      0x1F    /* the game's sound after a reward went to the box */

struct send_all_data {          /* the block send_all_box_data (send_all_box.py box_data) */
    u8 option;                  /* mod_options.py OPTION_IDS: Send All to Box */
    u8 unused[3];
    u32 palico_shift;           /* how much lower this version has the quest manager's Palico lists (MH4G: 0x808) */
};

_Static_assert(sizeof(struct send_all_data) == 8, "blocks.py SEND_ALL_BOX_DATA_SIZE");

extern const volatile struct send_all_data send_all_box_data;
extern u32 send_all_state;              /* blocks.py: the scene whose Send to Item Box was handled, 0 none */
extern u8 *const save_control;          /* the variable holding the save object (the item box) */
extern u8 *const quest_manager_4u;      /* the variable holding the quest manager */
extern u8 *const player_manager;        /* the variable holding sPlayer */
extern u8 *const sound_control;         /* the variable holding sSoundControl */
extern const u8 *const item_table_word; /* the word at 0xACD904 (FUN_00accd24's literal): the item table's address */
extern int mod_option_value(int id);    /* interface/mod_settings/mod_options.c */
extern int mod_option_count(int id);

/* Game functions */
u32 box_room(u8 *box, u8 *data);                            /* FUN_00c1daf0 */
u32 box_fits(u8 *box, u32 item, u8 *place, u32 room);       /* FUN_00c20590: 0 it does not fit */
u32 item_give(u8 *box, u32 item, s32 count, u16 *out);      /* FUN_00c1ea50: what did not go in */
void reward_special(u8 *scene, u8 *slot);                   /* FUN_00abfc3c */
void reward_taken(u8 *scene, u32 item);                     /* FUN_00ab8bf0 */
u32 rewards_empty(u8 *scene, u32 list);                     /* FUN_00ab4b64: 1 the hunter's list is empty */
u32 local_hunter(u8 *players);                              /* FUN_00af79a4: 0 when nobody is there */
void sound_play(u8 *control, u32 sound);                    /* FUN_0031294c */

#define U16(p, off) (*(volatile u16 *)((p) + (off)))
#define S16(p, off) (*(volatile s16 *)((p) + (off)))
#define U8(p, off)  (*(volatile u8 *)((p) + (off)))
#define S8(p, off)  (*(volatile s8 *)((p) + (off)))

static int option_on(void)
{
    u32 id = send_all_box_data.option;

    return id != NO_OPTION && mod_option_count((int)id) != 0 && mod_option_value((int)id) != 0;
}

/* The step of Send to Item Box for each slot of a list, with the game's calls in the game's order. `taken`: the page
 * calls reward_taken before the box's add. Counts what went (wholly or partly) and the items the scene handled itself. */
static u32 send_list(u8 *scene, u8 *list, u32 slots, int taken)
{
    u16 out[4];
    u32 sent = 0;

    for (u32 i = 0; i < slots; i++) {
        u8 *slot = list + 4 * i;
        u32 item = U16(slot, 0);
        u8 *box;
        u32 room, fits, left;

        if (item == 0)
            continue;
        box = save_control;
        room = box_room(box, box + SAVE_DATA);
        fits = box_fits(box, item, box + SAVE_OBJ(0x1BA), room);
        if (item_table_word[ITEM_RECORD * item + ITEM_FLAGS] & ITEM_SPECIAL) {
            reward_special(scene, slot);
            sent++;
            continue;
        }
        if (fits == 0)
            continue;
        if (taken)
            reward_taken(scene, item);
        left = item_give(save_control, item, S16(slot, 2), out);
        if (left == 0) {
            U16(slot, 0) = 0;
            U16(slot, 2) = 0;
        } else {
            U16(slot, 2) = (u16)left;
        }
        sent++;
    }
    return sent;
}

/* The result scene after the game's call of a frame: Send to Item Box was just chosen (step 3) on a page */
__attribute__((used, section(".text.entry"))) void send_all_rewards(u8 *scene)
{
    s32 page;
    u8 *list;
    u32 slots, sent;
    int palico, empty = 1;

    if (scene == 0)
        return;
    page = S8(scene, SCENE_STATE);
    if (page < 1 || page > 4 || S8(scene, SCENE_STEP) != STEP_SEND) {
        send_all_state = 0;                 /* left: choosing it again runs again */
        return;
    }
    if (!option_on() || send_all_state == (u32)scene)
        return;
    send_all_state = (u32)scene;
    palico = page >= 3;
    /* the hunter's pages and Palico Items do nothing with nobody to give items to; the Palico's second does not ask */
    if (page != 4 && local_hunter(player_manager) == 0)
        return;
    if (palico && quest_manager_4u == 0)
        return;
    if (page == 1) {
        list = scene + LIST_MAIN;
        slots = LIST_SLOTS;
    } else if (page == 2) {
        list = scene + LIST_SECOND;
        slots = LIST_SLOTS;
    } else if (page == 3) {
        list = quest_manager_4u + PALICO_ITEMS - send_all_box_data.palico_shift;
        slots = PALICO_ITEMS_SLOTS;
    } else {
        list = quest_manager_4u + PALICO_SECOND - send_all_box_data.palico_shift;
        slots = PALICO_SECOND_SLOTS;
    }
    sent = send_list(scene, list, slots, page != 3);
    if (sent != 0)
        sound_play(sound_control, SOUND_SENT);
    if (palico) {                           /* (the Palico's steps look at every slot of their list themselves) */
        for (u32 i = 0; i < slots && empty; i++)
            empty = U16(list, 4 * i) == 0;
    } else {
        empty = rewards_empty(scene, page == 1 ? 0 : 1) != 0;
    }
    if (empty) {
        U8(scene, SCENE_STEP) = STEP_MENU;
        U8(scene, SCENE_CURSOR) = MENU_LAST;
    }
    U8(scene, SCENE_REDRAW) = 1;
}
