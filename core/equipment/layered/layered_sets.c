/* Layered Sets and Combined Sets: a unit of the
 * town block layered_town.
 *
 * The item box's Equipment Sets line (line 5) opens, while Layered Gear is shown (layered_shown), a column of three
 * types first: Equipment Sets (the game's), Layered Sets and Combined Sets. A type picked turns the same column into
 * the game's four actions (Equip a Set, Register a Set, Reorder Sets, Unregister a Set); B there goes back to the types.
 * The four actions run the game's own list screen (FUN_00a55d78, the box's state 14, screen id 8) with the data of the
 * type picked: every reader and writer of the game's 40 equipment sets the screen calls answers from our sets while
 * our list is up (struct sets_ui.list), so its rows, cursor, tabs, keyboard, confirmations and sounds are the game's.
 * What is ours on it: the title of the list's type over the pieces panel's bar, the help lines that name what a type's
 * action does, what a Combined Set's picks chose and which sets a Combined Set combines, a Combined Set's name asked
 * with the game's keyboard after its picks, and Unregister's second question.
 *
 * Our sets live in the hunter's image (layered_sets.h, layered_sets_now). The screen reads 0x56-byte records (the
 * game's: seven box indices, the name at + 0xE, the decorations): `shadow` holds one per slot of the list up, built
 * from the image when the list opens and after each change, the names the keyboard types written back each frame.
 * A Layered Set's record has its pieces "worn" by an index past the box (MARK_REGISTERED, never a box entry) so the
 * screen counts it registered and draws no piece; a Combined Set's is the referenced equipment set's record (the
 * pieces, decorations, skills and status the game shows and the equip it runs) with the combined set's name.
 *
 * Hooks (layered_equipment.py SETS_CALLS, SETS_JUMPS, SETS_WORDS, SETS_TABLE_WORD; the column's stubs are at the end
 * of this file, line 5's table word through the entry stub sets_word_hook, blocks.py). */

#include "layered.h"
#include "layered_sets.h"

/* ----- the game ------------------------------------------------------------------------------------------------ */

GAME u8 *sets_record_game(u32 save, u32 data, u32 index);            /* FUN_00c1b028: equipment set `index`'s record */
GAME u32 sets_registered_game(u32 save, u32 data, u32 index);        /* FUN_00c1e1b4 */
GAME void sets_status_game(u32 scene, u8 *menu, u8 *s);              /* FUN_00aa35d0: Equip's status, s + 0xA */
GAME void sets_register_game(u32 save, u32 data, u32 index);         /* FUN_00c1f8e0: what is worn, the name kept */
GAME void sets_swap_game(u32 save, u32 data, u32 a, u32 b);          /* FUN_00c1e1e0: two records swapped */
GAME void sets_clear_game(u32 save, u32 data, u32 index);            /* FUN_00c1cb34: unregistered, default name */
GAME u32 sets_equip_game(u32 scene, u8 *menu, u8 *record);           /* FUN_00a8c884: the set's pieces put on */
GAME u32 sets_any_game(u32 save, u32 data);                          /* FUN_00c22ab0: any equipment set registered */
GAME void sets_default_name(u32 save, u16 *name, u32 number, u32 size);   /* FUN_00c1b7c8 */
GAME void sets_list_open_game(u32 scene, u8 *menu, u32 kind, u32 choice);  /* FUN_00a55d78 */
GAME void sets_list_close_game(u32 scene, u8 *menu);                 /* FUN_00a60450 */
GAME void sets_draw_game(u32 scene, u8 *menu);                       /* FUN_00a7da64: screen id 8's commands */
GAME u32 sets_register_screen_game(u32 scene, u8 *menu, u8 *s);      /* FUN_00a86324: Register a Set */
GAME u32 sets_unregister_screen_game(u32 scene, u8 *menu, u8 *s);    /* FUN_00a85c94: Unregister a Set */
GAME u32 window_answer(u32 obj, u32 at, u32 input, u32 mask);        /* FUN_00a66e60: 0 open, 1 yes, 2 no */
GAME u32 window_input(u32 obj);                                      /* FUN_00aa6480 */
GAME void trade_buttons(u32 obj, u32 layout, u32 flags);             /* FUN_00a51a24: (4, 5) the yes / no buttons */
GAME void sets_panel_pieces(u32 gui, u8 *entries);                   /* FUN_00593fc0 */
GAME void sets_panel_skills(u32 gui, u32 shown);                     /* FUN_00595608 */
GAME void sets_panel_status(u32 gui, u32 shown);                     /* FUN_00595610 */
GAME u32 facility_pressed(u32 obj, u32 bits);                        /* FUN_009ac3a4: a button pressed this frame */

#define RECORD_SIZE 0x56         /* an equipment set's record */
#define R_NAME 0xE               /* its name, HFLS_NAME_UNITS units */
#define R_PIECES 7               /* its seven box indices, weapon first */
#define NO_PIECE 0xFFFF          /* a record's index of none: a weapon index of NO_PIECE is "not registered" */
#define MARK_REGISTERED 0xFFFE   /* a Layered Set's pieces in its record: past the box (no entry), not NO_PIECE */
#define BOX_ENTRIES 0x5DC        /* the box's equipment entries; FUN_00a7da64 draws none past them */
#define BOX_EQUIPMENT_AT 0x173E  /* the save's data: the box's equipment entries, RECORD bytes each, the type first */
#define SETS (&D->screen.sets)

/* The box menu (scene + 0xE8B8; layered.h MENU_*): the list screen's sub-object and its fields (study: FUN_00a55d78). */
#define MENU_LIST 0x13C4
#define S_SUB 0                  /* the action's sub-state: 0 the list, 1 the question, ... */
#define S_ACTION 2               /* 0 Equip, 1 Register, 2 Reorder, 3 Unregister */
#define S_ROW 3
#define S_PAGE 4                 /* the set is S_ROW + 8 x S_PAGE */
#define S_STATUS 0xA             /* Equip's status: 0 refused, 1 ok, 2 some decorations missing, 3 not registered */
#define S_DIALOG 0xC             /* the yes / no's cursor */
#define S_QUEUE 0x18             /* the screen's commands: a byte each, their words from S_WORDS, how many at S_QUEUED */
#define S_WORDS 0x20
#define S_QUEUED 0x40
#define QUEUE_ROOM 8
#define SUB_SECOND 3             /* our sub-state of Unregister: the second question (no game code reads 3 there) */
#define ACTION_EQUIP 0
#define ACTION_REGISTER 1
#define ACTION_REORDER 2
#define ACTION_UNREGISTER 3
#define CMD_PANELS 2             /* the screen's commands (FUN_00a7da64): the top panels, */
#define CMD_ROWS 3               /* the rows, */
#define CMD_HELP 4               /* the help line, */
#define CMD_KEYS 5               /* the key hints */
#define SETS_KIND 1              /* FUN_00a55d78's kind of line 5 (SETS_LINE; 0: Item Sets) */
#define ITEM_BOX 0x16            /* ItemBox among the lobby's message files */
#define MSG_LINE 5               /* ItemBox: line 5's word, "Equipment Sets", the first type's */
#define MSG_LINE_HELP 133        /* ItemBox: line 5's own help, the Equipment Sets type's */
#define HELP_SHOWN_BIT 0x10      /* the box menu's frame (+ MENU_FRAME): the help line drawn */
/* Our messages, from fg_sets.msg_first (texts.py SETS_KEYS, in this order) */
enum { SM_LAYERED, SM_COMBINED, SM_HELP_LAYERED, SM_HELP_COMBINED, SM_PICK_EQUIPMENT, SM_PICK_LAYERED, SM_PICK_OTHER,
       SM_SECOND, SM_NONE_BOTH, SM_NONE_EQUIPMENT, SM_NONE_LAYERED, SM_REGISTERED, SM_NAMES_PREVIEW, SM_NAMES_SKILLS,
       SM_ACT_LAYERED, SM_ACT_COMBINED = SM_ACT_LAYERED + 4, SM_ACT_EMPTY = SM_ACT_COMBINED + 4, SM_LINE, SM_COUNT };
enum { PANEL_SKILLS, PANEL_PREVIEW };                      /* a Combined list's top-left panels (sets_ui.panel) */
enum { NAMING_NONE, NAMING_ASKED, NAMING_OPEN };           /* a Combined Set's name after its picks (sets_ui.naming) */
#define MSG_EQUIP_DONE 142       /* ItemBox: "Equipment changed." */
#define LOBBY_HUNTERS_AT 0x123C  /* lobby_hunter_loader: the lobby's hunters, one per player index */
#define GAME_PLAYER_AT 0x2F      /* the game manager: the local player's index */

/* ----- the state -------------------------------------------------------------------------------------------- */

enum { COL_GAME, COL_TYPES, COL_ACTIONS };                 /* sets_ui.column */
enum { T_EQUIPMENT, T_LAYERED, T_COMBINED, TYPES };        /* sets_ui.type, the type column's rows */
enum { L_GAME, L_LAYERED, L_COMBINED };                    /* sets_ui.list: whose records the screen reads */
enum { P_NONE, P_EQUIPMENT, P_LAYERED, P_BEGIN };          /* sets_ui.pick: a Combined Set's register steps (P_BEGIN:
                                                              the slot's yes, the picks start once the game's code ends) */
extern u8 layered_sets_shadow[HFLS_SETS * RECORD_SIZE];     /* the records the screen reads (town) */
#define U (&layered_sets_ui)

static u32 save(void)
{
    return save_control;
}

static u32 data(void)
{
    return save_control + SAVE_DATA;         /* the second argument of the set functions */
}

static u8 *shadow(u32 index)
{
    return layered_sets_shadow + index * RECORD_SIZE;
}

static void sets_text(u32 group, u32 hash, u32 shown, u32 file, u32 message);
static void title_back(void);
static void rows_back(void);
static void pane_shown(u32 group, u32 hash, u32 shown);
static void preview_down(u32 obj);
static u32 panel_key(u32 scene, u8 *s, u32 (*action)(u32, u8 *, u8 *), u8 *menu, u32 *result);

static u32 rd16(const u8 *at)
{
    return at[0] | at[1] << 8;
}

static void wr16(u8 *at, u32 value)
{
    at[0] = (u8)value;
    at[1] = (u8)(value >> 8);
}

/* ----- the image ------------------------------------------------------------------------------------------------- */

static struct hfls_image *image(void)
{
    return layered_sets_now();
}

/* A slot's name in the image: the game's default ("Set n") while it has none. */
static u16 *named(u16 *name, u32 index)
{
    if (!name[0])
        sets_default_name(save(), name, index + 1, HFLS_NAME_UNITS * 2);
    return name;
}

static void combined_drop(struct hfls_image *im, u32 index)
{
    struct hfls_combined *c = &im->combined[index];
    layered_clear(c, sizeof *c);
    named(c->name, index);
}

/* The combined sets that use equipment set `equipment` (or layered set `layered`): a bit each, and how many. */
static u32 combined_users(const struct hfls_image *im, u32 equipment, u32 layered, u32 *mask)
{
    u32 count = 0;
    mask[0] = mask[1] = 0;
    for (u32 i = 0; i < HFLS_SETS; i++) {
        const struct hfls_combined *c = &im->combined[i];
        if (!(c->flags & HFLS_REGISTERED) || (c->equipment != equipment && c->layered != layered))
            continue;
        mask[i >> 5] |= 1u << (i & 31);
        count++;
    }
    return count;
}

/* Equipment sets the game cleared (a piece sold, the load's cleanup) take their combined sets with them; a combined
   set whose equipment set or layered set is not registered any more goes too (a save of another build changed them). */
static void combined_upkeep(struct hfls_image *im)
{
    for (u32 i = 0; i < HFLS_SETS; i++) {
        struct hfls_combined *c = &im->combined[i];
        if (!(c->flags & HFLS_REGISTERED))
            continue;
        u32 e = c->equipment, l = c->layered;
        if (e >= HFLS_SETS || l >= HFLS_SETS || U->cleared[e >> 5] >> (e & 31) & 1
                || !sets_registered_game(save(), data(), e) || !(im->layered[l].flags & HFLS_REGISTERED))
            combined_drop(im, i);
    }
    U->cleared[0] = U->cleared[1] = 0;
}

/* ----- the records the screen reads ----------------------------------------------------------------------------- */

static void shadow_build(struct hfls_image *im, u32 index)
{
    u8 *r = shadow(index);
    layered_clear(r, RECORD_SIZE);
    for (u32 i = 0; i < R_PIECES; i++)
        wr16(r + 2 * i, NO_PIECE);
    if (U->list == L_LAYERED) {
        struct hfls_layered *l = &im->layered[index];
        if (l->flags & HFLS_REGISTERED)
            for (u32 i = 0; i < R_PIECES; i++)
                wr16(r + 2 * i, MARK_REGISTERED);
        layered_copy(r + R_NAME, named(l->name, index), HFLS_NAME_UNITS * 2);
    } else {
        struct hfls_combined *c = &im->combined[index];
        if (c->flags & HFLS_REGISTERED)
            layered_copy(r, sets_record_game(save(), data(), c->equipment), RECORD_SIZE);
        layered_copy(r + R_NAME, named(c->name, index), HFLS_NAME_UNITS * 2);
    }
}

static void shadow_all(void)
{
    struct hfls_image *im = image();
    if (!im || U->list == L_GAME)
        return;
    for (u32 i = 0; i < HFLS_SETS; i++)
        shadow_build(im, i);
}

/* The names the keyboard typed into the records go back to the image. */
static void names_back(void)
{
    struct hfls_image *im = image();
    if (!im || U->list == L_GAME)
        return;
    for (u32 i = 0; i < HFLS_SETS; i++) {
        u16 *name = U->list == L_LAYERED ? im->layered[i].name : im->combined[i].name;
        layered_copy(name, shadow(i) + R_NAME, HFLS_NAME_UNITS * 2);
    }
}

static u32 ours(void)
{
    return U->list != L_GAME && image();
}

static u32 registered(u32 index)
{
    struct hfls_image *im = image();
    if (index >= HFLS_SETS)
        return 0;
    return U->list == L_LAYERED ? im->layered[index].flags & HFLS_REGISTERED
                                : im->combined[index].flags & HFLS_REGISTERED;
}

/* FUN_00c1b028's callers in the screens */
ARM u8 *sets_record(u32 save_object, u32 data_at, u32 index)
{
    if (!ours() || index >= HFLS_SETS)
        return sets_record_game(save_object, data_at, index);
    return shadow(index);
}

/* FUN_00c1e1b4's */
ARM u32 sets_registered(u32 save_object, u32 data_at, u32 index)
{
    if (!ours())
        return sets_registered_game(save_object, data_at, index);
    return registered(index) != 0;
}

/* FUN_00c22ab0's, the box menu's: any set of the type (the type column: yes, nothing greyed) */
ARM u32 sets_any(u32 save_object, u32 data_at)
{
    struct hfls_image *im = image();
    if (U->column == COL_TYPES)
        return 1;
    if (U->column != COL_ACTIONS || U->type == T_EQUIPMENT || !im)
        return sets_any_game(save_object, data_at);
    for (u32 i = 0; i < HFLS_SETS; i++)
        if ((U->type == T_LAYERED ? im->layered[i].flags : im->combined[i].flags) & HFLS_REGISTERED)
            return 1;
    return 0;
}

/* FUN_00aa35d0's: a Layered Set is always worn whole (no piece, no decoration); a Combined Set is its equipment set's
   record, the game's own check */
ARM void sets_status(u32 scene, u8 *menu, u8 *s)
{
    if (U->list != L_LAYERED || !image()) {
        sets_status_game(scene, menu, s);
        return;
    }
    s[S_STATUS] = registered(s[S_ROW] + 8 * s[S_PAGE]) ? 1 : 3;
}

/* ----- the list opens and closes ----------------------------------------------------------------------------- */

/* FUN_009c9ee0's call of FUN_00a55d78 for the box's lines 2 and 5: the list of the type picked */
ARM void sets_list_open(u32 scene, u8 *menu, u32 kind, u32 choice)
{
    struct hfls_image *im = image();
    U->list = L_GAME;
    U->pick = P_NONE;
    U->preview = 0;
    U->notice = 0;
    U->naming = NAMING_NONE;
    U->cursor_was = 0xFF;
    U->menu = (u32)menu;
    if (kind == SETS_KIND && U->column == COL_ACTIONS && U->type != T_EQUIPMENT && im) {
        combined_upkeep(im);
        U->list = U->type == T_LAYERED ? L_LAYERED : L_COMBINED;
        shadow_all();
    }
    U->panel = U->list == L_COMBINED ? PANEL_PREVIEW : PANEL_SKILLS;    /* a Combined list opens on its preview */
    sets_open = U->list != L_GAME;
    sets_list_open_game(scene, menu, kind, choice);
}

/* FUN_00a9a38c's way out of states 4 and 14, Item Sets' and Equipment Sets' list (B, or the box closed by force):
   ours down when it was up */
ARM void sets_list_close(u32 scene, u8 *menu)
{
    names_back();
    preview_down(scene);
    if (U->list != L_GAME || U->pick != P_NONE)
        title_back();
    rows_back();
    U->list = L_GAME;
    U->pick = P_NONE;
    U->naming = NAMING_NONE;
    sets_open = 0;
    sets_list_close_game(scene, menu);
}

/* ----- the actions ------------------------------------------------------------------------------------------- */

/* Register a Set's write (FUN_00c1f8e0) */
ARM void sets_register(u32 save_object, u32 data_at, u32 index)
{
    struct hfls_image *im = image();
    if (!ours() || index >= HFLS_SETS) {
        if (U->list == L_GAME && im) {
            combined_upkeep(im);     /* a set cleared earlier takes its combined sets before the slot is reused */
        }
        sets_register_game(save_object, data_at, index);
        return;
    }
    if (U->list != L_LAYERED) {  /* a Combined Set is registered by its picks (sets_register_screen) */
        U->slot = (u8)index;
        U->pick = P_BEGIN;
        return;
    }
    struct hfls_layered *l = &im->layered[index];
    u32 hunter = *(u32 *)(lobby_hunter_loader + LOBBY_HUNTERS_AT + 4 * game_control[GAME_PLAYER_AT]);
    const u8 *status = hunter ? *(const u8 **)(hunter + HUNTER_STATUS) : 0;
    u32 type = status ? weapon_on(status)[0] : 0;
    layered_copy(l->armor, layered_state.armor, sizeof l->armor);
    layered_copy(l->dye, layered_state.dye, sizeof l->dye);
    l->weapon_class = type >= WEAPON_TYPE && type < WEAPON_TYPE + CLASSES ? (u8)type : 0;
    l->weapon_look = l->weapon_class ? layered_state.weapon[type - WEAPON_TYPE] : 0;
    l->flags = HFLS_REGISTERED;
    l->zero3e = 0;
    named(l->name, index);
    shadow_build(im, index);
}

/* Reorder Sets' swap (FUN_00c1e1e0): our records, and the combined sets that name either slot follow it */
ARM void sets_swap(u32 save_object, u32 data_at, u32 a, u32 b)
{
    struct hfls_image *im = image();
    if (U->list == L_GAME || !im || a >= HFLS_SETS || b >= HFLS_SETS) {
        sets_swap_game(save_object, data_at, a, b);
        if (im && a < HFLS_SETS && b < HFLS_SETS)
            for (u32 i = 0; i < HFLS_SETS; i++) {
                u8 *e = &im->combined[i].equipment;
                *e = *e == a ? (u8)b : *e == b ? (u8)a : *e;
            }
        return;
    }
    if (U->list == L_LAYERED) {
        struct hfls_layered t = im->layered[a];
        im->layered[a] = im->layered[b];
        im->layered[b] = t;
        for (u32 i = 0; i < HFLS_SETS; i++) {
            u8 *l = &im->combined[i].layered;
            *l = *l == a ? (u8)b : *l == b ? (u8)a : *l;
        }
    } else {
        struct hfls_combined t = im->combined[a];
        im->combined[a] = im->combined[b];
        im->combined[b] = t;
    }
    shadow_build(im, a);
    shadow_build(im, b);
}

/* Unregister a Set's clear (FUN_00c1cb34), past the game's question. When combined sets use the set, a second question
   first (SUB_SECOND, sets_unregister_screen): the clear waits for its yes. */
ARM void sets_clear(u32 save_object, u32 data_at, u32 index)
{
    struct hfls_image *im = image();
    u32 mask[2];
    if (index >= HFLS_SETS || !im) {
        sets_clear_game(save_object, data_at, index);
        return;
    }
    if (U->list != L_COMBINED
            && combined_users(im, U->list == L_GAME ? index : HFLS_NO_SET,
                              U->list == L_LAYERED ? index : HFLS_NO_SET, mask)) {
        u8 *s = (u8 *)(U->menu + MENU_LIST);
        s[S_SUB] = SUB_SECOND;
        s[S_DIALOG] = 0;
        U->second = (u8)index;
        return;
    }
    if (U->list == L_GAME) {
        sets_clear_game(save_object, data_at, index);
        return;
    }
    if (U->list == L_LAYERED) {
        layered_clear(&im->layered[index], sizeof im->layered[index]);
        named(im->layered[index].name, index);
    } else {
        combined_drop(im, index);
    }
    shadow_build(im, index);
}

/* ----- Equip a Set ------------------------------------------------------------------------------------------- */

static u32 local_hunter(void)
{
    return *(u32 *)(lobby_hunter_loader + LOBBY_HUNTERS_AT + 4 * game_control[GAME_PLAYER_AT]);
}

/* What a Layered Set gives to wear: its five parts (a part with no look takes the look off), their colours, and the
   look of the weapon class it was registered with (no other class touched); a look this build lacks is none. */
static void wear(struct layered_state *st, const struct hfls_layered *l)
{
    for (u32 part = 0; part < ARMOR_PARTS; part++) {
        for (u32 female = 0; female < 2; female++) {
            u32 model = l->armor[part][female];
            st->armor[part][female] = model && known_armor(part, female, model) ? (u16)model : 0;
        }
        st->dye[part] = l->dye[part];
    }
    if (l->weapon_class >= WEAPON_TYPE && l->weapon_class < WEAPON_TYPE + CLASSES) {
        u32 index = l->weapon_class - WEAPON_TYPE, model = l->weapon_look;
        st->weapon[index] = model && known_weapon(index, model) ? (u16)model : 0;
    }
}

/* Equip a Set's yes (FUN_00a8c884; reached only once the list's status let it): a Layered Set's looks; a Combined Set's
   equipment set (the game's own equip, on the game's own record), then its layered set's looks. FUN_00a8c884 gives 0
   for a record whose weapon is NO_PIECE (not registered) and does nothing; its caller (0xA7D690) reads no answer. */
ARM u32 sets_equip(u32 scene, u8 *menu, u8 *record)
{
    struct hfls_image *im = image();
    const u8 *s = menu + MENU_LIST;
    u32 index = s[S_ROW] + 8 * s[S_PAGE], result = 1;
    if (!ours() || index >= HFLS_SETS)
        return sets_equip_game(scene, menu, record);
    const struct hfls_layered *l = &im->layered[index];
    if (U->list == L_COMBINED) {
        const struct hfls_combined *c = &im->combined[index];
        result = sets_equip_game(scene, menu, sets_record_game(save(), data(), c->equipment));
        shadow_build(im, index);
        if (!result)             /* the equipment set not registered: nothing put on, nor the looks */
            return result;
        l = &im->layered[c->layered];
    }
    wear(&layered_state, l);
    layered_dress_now(scene, local_hunter(), 0);
    return result;
}

/* ----- Register a Set: a Combined Set's picks ---------------------------------------------------------------- */

#define S_TOUCHED 0xB            /* a row tapped: as A (FUN_00a7419c) */
#define PAD_A 0x10               /* FUN_009ac3a4's buttons in the sets screens */
#define PAD_B 0x20
#define PAD_Y 0x80

static void queue(u8 *s, u32 command, u32 word)
{
    u32 *count = (u32 *)(s + S_QUEUED);
    if (*count >= QUEUE_ROOM)
        return;
    s[S_QUEUE + *count] = (u8)command;
    *(u32 *)(s + S_WORDS + 4 * *count) = word;
    (*count)++;
}

static void redraw(u8 *s)
{
    queue(s, CMD_PANELS, 1);
    queue(s, CMD_ROWS, 0);
    queue(s, CMD_HELP, 0);
    queue(s, CMD_KEYS, 0);
}

static void cursor_on(u8 *s, u32 index)
{
    s[S_ROW] = (u8)(index & 7);
    s[S_PAGE] = (u8)(index >> 3);
}

/* The step of the picks the screen shows: whose records, and the cursor */
static void pick_step(u8 *s, u32 pick, u32 list, u32 index)
{
    U->pick = (u8)pick;
    U->list = (u8)list;
    shadow_all();
    cursor_on(s, index);
    redraw(s);
}

/* Register a Set's yes on a slot of the Combined list (FUN_00c1f8e0's call: sets_register, which writes nothing there):
   the picks begin, on the game's equipment sets */
static void picks_begin(u8 *s, u32 slot)
{
    U->slot = (u8)slot;
    pick_step(s, P_EQUIPMENT, L_GAME, 0);
}

/* A, or a row tapped, while picking */
static void picked(u8 *s, u32 index)
{
    struct hfls_image *im = image();
    if (U->pick == P_EQUIPMENT) {
        if (!sets_registered_game(save(), data(), index)) {
            play(SOUND_ERROR);
            return;
        }
        play(SOUND_DECIDE);
        U->equipment = (u8)index;
        pick_step(s, P_LAYERED, L_LAYERED, 0);
        return;
    }
    if (!(im->layered[index].flags & HFLS_REGISTERED)) {
        play(SOUND_ERROR);
        return;
    }
    play(SOUND_DECIDE);
    struct hfls_combined *c = &im->combined[U->slot];
    c->flags = HFLS_REGISTERED;
    c->equipment = U->equipment;
    c->layered = (u8)index;
    c->zero03 = 0;
    named(c->name, U->slot);
    pick_step(s, P_NONE, L_COMBINED, U->slot);
    U->naming = NAMING_ASKED;            /* its name next: the game's keyboard (sets_register_screen) */
}

static void pick_back(u8 *s)
{
    play(SOUND_CANCEL);
    if (U->pick == P_LAYERED)
        pick_step(s, P_EQUIPMENT, L_GAME, U->equipment);
    else
        pick_step(s, P_NONE, L_COMBINED, U->slot);
}

static void help(u8 *menu, u32 message);

static u32 any_layered(void)
{
    struct hfls_image *im = image();
    for (u32 i = 0; im && i < HFLS_SETS; i++)
        if (im->layered[i].flags & HFLS_REGISTERED)
            return 1;
    return 0;
}

/* A Combined Set needs a registered equipment set and a registered layered set: 0 when both are there, else the word
   naming what is missing (SM_NONE_*) */
static u32 combine_missing(void)
{
    u32 equipment = image() && sets_any_game(save(), data()), layered = any_layered();
    if (equipment && layered)
        return 0;
    return !equipment && !layered ? SM_NONE_BOTH : !equipment ? SM_NONE_EQUIPMENT : SM_NONE_LAYERED;
}

/* The name of a Combined Set just picked: the game's own Y of Register a Set (FUN_00a86324's sub-state 0 tests the
   pressed word through FUN_009ac3a4: a keyboard on the record at the cursor, the slot's, then its sub-state 2), the
   pad's pressed word saying Y alone for that one call. Once the keyboard is back (OK or B: a name or the default),
   the help line says the set was registered. */
extern u8 *pad_control;
#define PAD_PRESSED 0x348        /* the pad object: the GUI's buttons pressed this frame (FUN_009ac3a4 reads it) */
#define SUB_KEYBOARD 2           /* Register a Set's sub-state with its keyboard up */

static u32 naming_frame(u32 scene, u8 *menu, u8 *s)
{
    u32 result;
    if (U->naming == NAMING_ASKED) {
        u32 *pressed = (u32 *)(pad_control + PAD_PRESSED), was = *pressed;
        s[S_TOUCHED] = 0;
        *pressed = PAD_Y;
        result = sets_register_screen_game(scene, menu, s);
        *pressed = was;
        if (s[S_SUB] == SUB_KEYBOARD)
            U->naming = NAMING_OPEN;     /* else (the screen's input locked this frame) asked again next frame */
        return result;
    }
    result = sets_register_screen_game(scene, menu, s);
    if (s[S_SUB] == 0) {
        U->naming = NAMING_NONE;
        U->notice = SM_REGISTERED + 1;
        queue(s, CMD_HELP, 0);
    }
    return result;
}

/* FUN_00a7419c's call of Register a Set (FUN_00a86324): the game's, but while picking its list's A and B are ours (and
   Y does nothing: the Combined Set is named once both sets are picked), then the name (naming_frame). With nothing to
   combine, A on a slot of the Combined list asks nothing: the error sound, and the help line says which set to
   register first (B452). */
ARM u32 sets_register_screen(u32 scene, u8 *menu, u8 *s)
{
    u32 result, missing;
    if (U->naming != NAMING_NONE && U->list == L_COMBINED)
        return naming_frame(scene, menu, s);
    if (panel_key(scene, s, sets_register_screen_game, menu, &result))
        return result;
    if (U->list == L_COMBINED && U->pick == P_NONE && s[S_SUB] == 0
            && (facility_pressed(scene, PAD_A) || s[S_TOUCHED]) && (missing = combine_missing())) {
        s[S_TOUCHED] = 0;
        play(SOUND_ERROR);
        help(menu, missing);
        return 0;
    }
    if (U->pick == P_NONE || s[S_SUB] != 0) {
        result = sets_register_screen_game(scene, menu, s);
        if (U->pick == P_BEGIN)
            picks_begin(s, U->slot);
        return result;
    }
    if (facility_pressed(scene, PAD_B)) {
        pick_back(s);
        return 0;
    }
    if (facility_pressed(scene, PAD_Y))
        return 0;
    if (facility_pressed(scene, PAD_A) || s[S_TOUCHED]) {
        s[S_TOUCHED] = 0;
        picked(s, s[S_ROW] + 8 * s[S_PAGE]);
        return 0;
    }
    return sets_register_screen_game(scene, menu, s);
}

/* ----- Unregister a Set: the second question --------------------------------------------------------------- */

/* The second question's yes: the combined sets that use the set go, then the set */
static void second_yes(u8 *s)
{
    struct hfls_image *im = image();
    u32 index = U->second, mask[2];
    combined_users(im, U->list == L_GAME ? index : HFLS_NO_SET, U->list == L_LAYERED ? index : HFLS_NO_SET, mask);
    for (u32 i = 0; i < HFLS_SETS; i++)
        if (mask[i >> 5] >> (i & 31) & 1)
            combined_drop(im, i);
    if (U->list == L_GAME) {
        sets_clear_game(save(), data(), index);
    } else {
        layered_clear(&im->layered[index], sizeof im->layered[index]);
        named(im->layered[index].name, index);
        shadow_build(im, index);
    }
    redraw(s);
}

/* FUN_00a7419c's call of Unregister a Set (FUN_00a85c94): the game's, but in SUB_SECOND our yes / no */
ARM u32 sets_unregister_screen(u32 scene, u8 *menu, u8 *s)
{
    u32 result;
    if (panel_key(scene, s, sets_unregister_screen_game, menu, &result))
        return result;
    if (s[S_SUB] != SUB_SECOND || !image())
        return sets_unregister_screen_game(scene, menu, s);
    u32 answer = window_answer(scene, (u32)(s + S_DIALOG), window_input(scene) & 0xFFFF, 0xFFFF);
    if (!answer)
        return 0;
    s[S_SUB] = 0;
    if (answer == 1) {
        play(SOUND_DECIDE);
        second_yes(s);
    } else {
        play(SOUND_CANCEL);
        queue(s, CMD_HELP, 0);
        queue(s, CMD_KEYS, 0);
    }
    return 0;
}

/* ----- the preview ------------------------------------------------------------------------------------------------ */

GAME u32 preview_ready(u32 obj, u32 hunter);                         /* FUN_00a64e9c: every part loaded */
GAME void hunter_equip(u32 hunter, const u8 *record);                /* FUN_00b0ab90: an armor piece */
GAME void hunter_weapon(u32 hunter, const u8 *record, u32 now);      /* FUN_00b0af84 */
GAME void hunter_load(u32 loader, u32 hunter);                       /* FUN_0065fca8: the models requested */
#define PV_SCREENS 1             /* sets_ui.preview: the Smithy's set-up made (box_screens_open), */
#define PV_MODEL 2               /* the model on, */
#define PV_DRESS 4               /* what it wears changed: dressed again once its last load has ended */
GAME void model_frame(void);                                         /* FUN_002727c8: ui034_model_waku and its keys */
GAME void preview_frame_show(u32 frame, u32 mode);                   /* FUN_0059f56c: ui445's touch board; 0 hides it */
#define TWO_SCREENS (SETS->wide_way == 0.0f)    /* the list is on the touch screen, where the board would cover it */
#define FRAME_PRIORITY 0x22      /* ui034's groups (its binder FUN_0027fc9c) */
#define FRAME_BOUND 0x50         /* layered_menu.c: the preview's frame widget bound (obj + OBJ_FRAME + this) */
static const u8 status_piece[ARMOR_PARTS] = {2, 3, 4, 5, 1};   /* the status' armor records: the record's pieces */
static const u8 piece_type[R_PIECES] = {7, 5, 1, 2, 3, 4, 6};  /* a record's pieces' equipment types (none worn) */

/* The preview shows a Layered list's set, and a Combined list's once X brought it up */
static u32 preview_wanted(void)
{
    return image() && (U->list == L_LAYERED || (U->list == L_COMBINED && U->panel == PANEL_PREVIEW));
}

static u32 cursor_set(void)
{
    const u8 *s = (const u8 *)U->menu + MENU_LIST;
    return s[S_ROW] + 8 * s[S_PAGE];
}

/* What the model wears: the looks worn now with the set's on them, as Equip a Set would leave them */
static void preview_looks(void)
{
    struct hfls_image *im = image();
    u32 index = cursor_set();
    layered_copy(&layered_preview.state, &layered_state, sizeof layered_state);
    if (index >= HFLS_SETS)
        return;
    const struct hfls_layered *l = &im->layered[index];
    if (U->list == L_COMBINED) {
        const struct hfls_combined *c = &im->combined[index];
        if (!(c->flags & HFLS_REGISTERED))
            return;
        l = &im->layered[c->layered];
    }
    if (l->flags & HFLS_REGISTERED)
        wear(&layered_preview.state, l);
}

/* A piece of the equipment set `record` names, as the status holds it: its box entry, or none of that type */
static void set_piece_entry(u8 *out, const u8 *record, u32 piece)
{
    u32 index = rd16(record + 2 * piece);
    layered_clear(out, RECORD);
    if (index < BOX_ENTRIES)
        layered_copy(out, (const u8 *)data() + BOX_EQUIPMENT_AT + index * RECORD, RECORD);
    else
        out[0] = piece_type[piece];
}

/* The model dressed again, once its last load has ended: a Combined Set's equipment set's pieces, else the real gear
   (the preview's own status) */
static void preview_dress(u32 obj)
{
    u32 hunter = *(u32 *)(obj + OBJ_PREVIEW);
    if (!(U->preview & PV_DRESS) || !hunter || !preview_ready(obj, hunter))
        return;
    U->preview &= ~PV_DRESS;
    struct hfls_image *im = image();
    u32 index = cursor_set();
    const struct hfls_combined *c = U->list == L_COMBINED && index < HFLS_SETS ? &im->combined[index] : 0;
    if (!c || !(c->flags & HFLS_REGISTERED)) {
        hunter_reload(hunter, 0);
        return;
    }
    const u8 *record = sets_record_game(save(), data(), c->equipment);
    u8 piece[RECORD];
    for (u32 i = 0; i < ARMOR_PARTS; i++) {
        set_piece_entry(piece, record, status_piece[i]);
        hunter_equip(hunter, piece);
    }
    if (rd16(record) < BOX_ENTRIES) {        /* its weapon: else the real one stays */
        set_piece_entry(piece, record, 0);
        hunter_weapon(hunter, piece, 1);
    }
    hunter_load((u32)lobby_hunter_loader, hunter);
}

static void preview_off(u32 obj)
{
    if (U->preview & PV_MODEL) {
        forge_preview_off(obj);
        kit_group_show(kit_group(SETS->preview_frame), 0, FRAME_PRIORITY);
    }
    U->preview &= ~(PV_MODEL | PV_DRESS);
}

extern float aspect_side_way;    /* .bss, cheats/aspect_ratio.c: 200 (w - 1) on a wider picture; 0 without it */

/* The preview's rectangle: single-screen mode's frame of it grows on a wider picture (single_screen.json's wide frames
B458), in a straight line from 5:3's rectangle to the wide one as aspect_side_way grows to wide_way */
ARM static void sets_camera_now(int *out)
{
    float t = 0.0f;
    if (SETS->wide_way > 0.0f && aspect_side_way > 0.0f) {
        t = aspect_side_way / SETS->wide_way;
        if (t > 1.0f)
            t = 1.0f;
    }
    for (u32 i = 0; i < 4; i++) {
        float step = t * (float)(SETS->camera_wide[i] - SETS->camera[i]);
        out[i] = SETS->camera[i] + (int)(step < 0.0f ? step - 0.5f : step + 0.5f);
    }
}

/* Every frame of the list: the model on or off as the list wants it, dressed, turned by the stick */
static void preview_frame(u32 obj, u32 changed)
{
    if (!preview_wanted()) {
        preview_off(obj);
        return;
    }
    if (!(U->preview & PV_SCREENS)) {
        layered_ui.box_state = *(u8 *)(obj + OBJ_FRAME + FRAME_BOUND) ? BOX_FRAME : 0;
        layered_ui.sub = 0;
        box_screens_open(obj);
        U->preview |= PV_SCREENS;
    }
    if (!(U->preview & PV_MODEL)) {
        int camera[4];
        sets_camera_now(camera);
        forge_preview_on(obj, camera);
        if (TWO_SCREENS)
            preview_frame_show(obj + OBJ_FRAME, 0);
        model_frame();
        U->preview |= PV_MODEL;
        changed = 1;
    }
    if (changed) {
        preview_looks();
        U->preview |= PV_DRESS;
    }
    preview_dress(obj);
    forge_preview_controls(obj, !TWO_SCREENS);
}

/* The list goes: the model and the Smithy's set-up with it */
static void preview_down(u32 obj)
{
    preview_off(obj);
    if (U->preview & PV_SCREENS)
        box_screens_close(obj);
    U->preview = 0;
}

/* ----- X on a Combined list: skills, their second page, the preview ------------------------------------------------ */

#define PAD_X 0x4000
#define S_SKILLS_PAGE 0x44

/* Before an action's frame on a Combined list's slots: X goes the preview (where the list opens) -> skills -> their
   second page (the game's, with more than ten skills) -> the preview; the help line follows (it names what X shows
   next). 1: the frame is ours (the game's action not run) */
static u32 panel_key(u32 scene, u8 *s, u32 (*action)(u32, u8 *, u8 *), u8 *menu, u32 *result)
{
    if (U->list != L_COMBINED || U->pick != P_NONE || s[S_SUB] != 0 || !facility_pressed(scene, PAD_X))
        return 0;
    if (U->panel == PANEL_PREVIEW) {
        U->panel = PANEL_SKILLS;
        s[S_SKILLS_PAGE] = 0;
    } else if (s[S_SKILLS_PAGE]) {
        U->panel = PANEL_PREVIEW;
        s[S_SKILLS_PAGE] = 0;
    } else {
        *result = action(scene, menu, s);
        if (s[S_SKILLS_PAGE])
            return 1;            /* the game's second page */
        U->panel = PANEL_PREVIEW;
        queue(s, CMD_PANELS, 1);
        queue(s, CMD_HELP, 0);
        play(SOUND_PAGE);
        return 1;
    }
    *result = 0;
    queue(s, CMD_PANELS, 1);
    queue(s, CMD_HELP, 0);
    play(SOUND_PAGE);
    return 1;
}

GAME u32 sets_equip_screen_game(u32 scene, u8 *menu, u8 *s);         /* FUN_00a7d2c0: Equip a Set */
GAME u32 sets_reorder_screen_game(u32 scene, u8 *menu, u8 *s);       /* FUN_00a869a8: Reorder Sets */

ARM u32 sets_equip_screen(u32 scene, u8 *menu, u8 *s)
{
    u32 result;
    if (panel_key(scene, s, sets_equip_screen_game, menu, &result))
        return result;
    return sets_equip_screen_game(scene, menu, s);
}

ARM u32 sets_reorder_screen(u32 scene, u8 *menu, u8 *s)
{
    u32 result;
    if (panel_key(scene, s, sets_reorder_screen_game, menu, &result))
        return result;
    return sets_reorder_screen_game(scene, menu, s);
}

/* ----- the screen's commands ----------------------------------------------------------------------------------- */

GAME void sets_help_line(u32 frame, u32 kind, u32 file, u32 message);   /* FUN_00589e2c */

static void help(u8 *menu, u32 message)
{
    sets_help_line((u32)menu + MENU_FRAME, 1, MAKESHOP, SETS->msg_first + message);
}

/* The equipment set's weapon type: its weapon's box entry's */
static u32 weapon_type_of(u32 equipment)
{
    u32 index = rd16(sets_record_game(save(), data(), equipment));
    return index < BOX_ENTRIES ? *(const u8 *)(data() + BOX_EQUIPMENT_AT + index * RECORD) : 0;
}

/* A name into the text renderer's string slot `slot` (a number node of the next message shows it; the slot keeps the
   address, so the name must stay where it is: the save's or the image's) */
static void slot_name(u32 slot, const u16 *name)
{
    u32 length = 0;
    while (length < HFLS_NAME_UNITS && name[length])
        length++;
    text_slot(slot, name, length);
}

static const u16 *equipment_name(u32 equipment)
{
    return (const u16 *)(sets_record_game(save(), data(), equipment) + R_NAME);
}

/* The help line while picking: the Combined Set's name and which set to choose next (with the equipment set picked
   named), and on a Layered Set whose weapon look is of another weapon type than the equipment set's weapon, the
   warning */
static void pick_help(u8 *menu, const u8 *s)
{
    struct hfls_image *im = image();
    if (U->pick == P_EQUIPMENT) {
        slot_name(0, named(im->combined[U->slot].name, U->slot));
        help(menu, SM_PICK_EQUIPMENT);
        return;
    }
    const struct hfls_layered *l = &im->layered[s[S_ROW] + 8 * s[S_PAGE]];
    u32 other = l->flags & HFLS_REGISTERED && l->weapon_class && l->weapon_class != weapon_type_of(U->equipment);
    slot_name(0, equipment_name(U->equipment));
    help(menu, other ? SM_PICK_OTHER : SM_PICK_LAYERED);
}

/* A Combined list's help line on a registered set: its equipment set's and its layered set's names, and what X shows */
static void combined_help(u8 *menu, u32 index)
{
    struct hfls_image *im = image();
    const struct hfls_combined *c = &im->combined[index];
    slot_name(0, equipment_name(c->equipment));
    slot_name(1, named(im->layered[c->layered].name, c->layered));
    help(menu, U->panel == PANEL_PREVIEW ? SM_NAMES_PREVIEW : SM_NAMES_SKILLS);
}

/* Unregister's second question: how many combined sets go with the set */
static void second_help(u8 *menu)
{
    u32 mask[2], count = combined_users(image(), U->list == L_GAME ? U->second : HFLS_NO_SET,
                                        U->list == L_LAYERED ? U->second : HFLS_NO_SET, mask);
    text_slot(0, U->count_text, kit_number_text(U->count_text, count));
    help(menu, SM_SECOND);
}

/* The pieces panel's title bar (ui031): the list's type, or while picking the type of the list the pick is from, over
   the bar the game's lists cover with the set's name tab (the set's name is on the list's plate), the title's box as
   wide as the bar; title_back gives the game's lists their tab and box back. */
static void title_set(u32 file, u32 message)
{
    struct ref r;
    u32 group = kit_group(SETS->titles), *text;
    if (!group)
        return;
    for (u32 i = 0; i < 5; i++)
        pane_shown(group, SETS->name_tab[i], 0);
    kit_text_hide(group, SETS->name_text);
    for (u32 i = 0; i < 3; i++)
        pane_shown(group, SETS->title_bar[i], 1);
    text = kit_text(&r, group, SETS->title);
    if (!text)
        return;
    if (text[TX_W] != SETS->title_width) {        /* the floats' words: no float compare in Thumb code */
        U->title_was = text[TX_W];
        text[TX_W] = SETS->title_width;
    }
    text_lobby(&r, file, message);
    text_show((u32)text, 1);
    kit_text_changed(&r);
}

static void title_back(void)
{
    struct ref r;
    u32 group = kit_group(SETS->titles), *text;
    if (!group)
        return;
    for (u32 i = 0; i < 5; i++)
        pane_shown(group, SETS->name_tab[i], 1);
    if ((text = kit_text(&r, group, SETS->name_text))) {
        text_show((u32)text, 1);
        kit_text_changed(&r);
    }
    if ((text = kit_text(&r, group, SETS->title))) {
        if (text[TX_W] == SETS->title_width && U->title_was)
            text[TX_W] = U->title_was;
        text_show((u32)text, 0);
        kit_text_changed(&r);
    }
}

/* FUN_009fd87c's draw of screen id 8 (FUN_00a7da64): the game's (while picking as Equip a Set's, so its rows grey the
   sets not registered), then what is ours: the names typed go back to the image, the title, the help line (the
   second question, a word left for it, the picks, a Combined Set's two sets) */
ARM void sets_draw(u32 scene, u8 *menu)
{
    u8 *s = menu + MENU_LIST;
    u32 at = s[S_ROW] + 8 * s[S_PAGE];
    /* Register's help line is one message, which the game draws again only when asked: a cursor move on a Combined
       list asks for it (the game's on an empty slot, the names on a registered one) */
    if (U->column == COL_ACTIONS && U->list == L_COMBINED && U->pick == P_NONE && s[S_SUB] == 0
            && at != U->cursor_was) {
        U->cursor_was = (u8)at;
        queue(s, CMD_HELP, 0);
    }
    u32 queued = *(u32 *)(s + S_QUEUED), helped = 0, panels = 0, action = s[S_ACTION];
    u32 picking = U->column == COL_ACTIONS && (U->pick == P_EQUIPMENT || U->pick == P_LAYERED);
    if (queued > QUEUE_ROOM)
        queued = QUEUE_ROOM;
    for (u32 i = 0; i < queued; i++) {
        helped |= s[S_QUEUE + i] == CMD_HELP;
        panels |= s[S_QUEUE + i] == CMD_PANELS;
    }
    if (picking)
        s[S_ACTION] = ACTION_EQUIP;
    sets_draw_game(scene, menu);
    s[S_ACTION] = (u8)action;
    if (U->column != COL_ACTIONS || !image())
        return;
    names_back();
    preview_frame(scene, panels);
    if (panels && U->pick == P_EQUIPMENT)
        title_set(ITEM_BOX, MSG_LINE);
    else if (panels && U->list != L_GAME)
        title_set(MAKESHOP, SETS->msg_first + (U->list == L_LAYERED ? SM_LAYERED : SM_COMBINED));
    if (!helped)
        return;
    if (action == ACTION_UNREGISTER && s[S_SUB] == SUB_SECOND) {
        second_help(menu);
        trade_buttons(scene, 4, 5);
    } else if (U->notice) {
        help(menu, U->notice - 1u);
        U->notice = 0;
    } else if (picking && action == ACTION_REGISTER && s[S_SUB] == 0) {
        pick_help(menu, s);
    } else if (U->list == L_COMBINED && U->pick == P_NONE && s[S_SUB] == 0
               && (action != ACTION_EQUIP || s[S_STATUS] == 1) && registered(cursor_set())) {
        combined_help(menu, cursor_set());
    }
}

/* ----- the pieces panel: a Layered Set's looks by name ------------------------------------------------------------- */

GAME void text_common(void *ref, u32 file, u32 message);             /* FUN_005a9164 */
#define CUSTOM_NAME 0x8000       /* layered_forge.c: a weapon name that is an E_makeshop message */
#define WEAPON_NAMES 27          /* layered_forge.c: LswordName, the first weapon name list among the common files */
#define DATA_GENDER 0x18         /* the save's data: 0 male */
#define PIECE_ROWS 7
static const u8 piece_part[PIECE_ROWS] = {0xFF, 4, 0, 1, 2, 3, 0xFF};   /* the panel's rows: layered_state's parts */

/* The armor look whose part `part` of that gender is `model`: its name's message (E_makeshop), or 0 */
static u32 armor_name(u32 part, u32 female, u32 model)
{
    for (u32 c = 0; c < 2; c++) {
        const struct catalog *k = &D->catalogs[c];
        const struct set *sets = (const struct set *)(layered_data + k->sets_offset);
        const struct parts *own = k->parts_offset ? (const struct parts *)(layered_data + k->parts_offset) : 0;
        for (u32 i = 0; i < k->set_count; i++)
            if (sets[i].parts >> part & 1
                    && (own ? own[i].models[part][female] : female ? sets[i].female : sets[i].male) == model)
                return sets[i].message;
    }
    return 0;
}

/* A text of the pieces panel: the look's name, or nothing. The game drew the row as an entry without equipment (the
   record's pieces are past the box), its name grey (FUN_0026e4c0: 0xFF646464); a look's name is white, as a bought
   look's on the Layered Gear screens (B451). 1 when a name is shown. */
static u32 piece_text(u32 group, u32 hash, const struct hfls_layered *l, u32 row, u32 female)
{
    struct ref r;
    u32 *text = kit_text(&r, group, hash), shown = 0;
    if (!text)
        return 0;
    kit_text_colour(text, D->screen.colours[C_BOUGHT]);   /* before the string: its glyphs take it */
    u32 part = piece_part[row];
    if (!(l->flags & HFLS_REGISTERED)) {
    } else if (part < ARMOR_PARTS) {
        u32 model = l->armor[part][female], message = model ? armor_name(part, female, model) : 0;
        if (message) {
            text_lobby(&r, MAKESHOP, message);
            shown = 1;
        }
    } else if (row == 0 && l->weapon_look && l->weapon_class >= WEAPON_TYPE
               && l->weapon_class < WEAPON_TYPE + CLASSES) {
        u32 class = l->weapon_class - WEAPON_TYPE;
        for (u32 c = 0; c < 2 && !shown; c++) {
            const struct catalog *k = &D->catalogs[c];
            const struct weapon *w = (const struct weapon *)(layered_data + k->weapon_offset[class]);
            for (u32 i = 0; i < k->weapon_count[class] && !shown; i++) {
                if (w[i].model != l->weapon_look)
                    continue;
                if (w[i].name & CUSTOM_NAME)
                    text_lobby(&r, MAKESHOP, w[i].name & ~CUSTOM_NAME);
                else
                    text_common(&r, WEAPON_NAMES + class, w[i].name);
                shown = 1;
            }
        }
    }
    text_show((u32)text, shown);
    kit_text_changed(&r);
    return shown;
}

/* ui031's object (FUN_00593ffc): a ref (group, node) to the null whose children are the rows' icons, in row order */
#define ICON_REF 0x328
#define NODE_CHILD 0x20

/* The icon of row `row` of a name shown: the colour of a bought look, over the game's grey of an entry without
   equipment (FUN_0026e3d0: 0xFFA5A5A5) */
static void piece_icon(u32 gui, u32 row)
{
    struct ref r = {*(const u32 *)(gui + ICON_REF), 0};
    const u8 *null = *(u8 *const *)(gui + ICON_REF + 4);
    u8 *node = null ? *(u8 **)(null + NODE_CHILD) : 0;
    for (u32 i = 0; i < row && node; i++)
        node = *(u8 **)(node + NODE_NEXT);
    if (!node)
        return;
    r.node = node;
    kit_sprite_colour(*(u32 **)(node + NODE_DATA), D->screen.colours[C_BOUGHT]);
    kit_sprite_changed(&r);
}

/* The rows a Layered list hid, shown again: the game's panel shows every row's text and never shows one again (the
   talisman's row stayed empty on the lists after a Layered one) */
static void rows_back(void)
{
    u32 group = U->rows_hidden ? kit_group(SETS->pieces) : 0;
    for (u32 row = 0; group && row < PIECE_ROWS; row++)
        if (U->rows_hidden >> row & 1)
            sets_text(group, SETS->piece_texts[row], 1, 0, 0);
    U->rows_hidden = 0;
}

/* FUN_00a7da64's pieces (FUN_00593fc0, its command 2; `entries`: the seven pieces' box entries, the weapon's first):
   the game's panel, then in a Layered list the looks' names in its rows (the record's pieces are past the box: the game
   draws none) with their icons lit, the rows without a look hidden until another list's panel (the title: sets_draw,
   after the game's name tab). A row's icon is its entry's type's, and a weapon past the box is a Great Sword there: the
   entry says the set's weapon class while the panel is drawn. */
ARM void sets_pieces(u32 gui, u8 *entries)
{
    struct hfls_image *im = image();
    if (!im || U->list != L_LAYERED) {
        sets_panel_pieces(gui, entries);
        rows_back();
        return;
    }
    const u8 *s = (const u8 *)U->menu + MENU_LIST;
    const struct hfls_layered *l = &im->layered[s[S_ROW] + 8 * s[S_PAGE]];
    if (l->flags & HFLS_REGISTERED && l->weapon_class >= WEAPON_TYPE && l->weapon_class < WEAPON_TYPE + CLASSES) {
        u8 type = entries[0];
        entries[0] = l->weapon_class;
        sets_panel_pieces(gui, entries);
        entries[0] = type;                   /* the game's status panel reads the entries next */
    } else {
        sets_panel_pieces(gui, entries);
    }
    u32 pieces = kit_group(SETS->pieces);
    u32 female = ((const u8 *)data())[DATA_GENDER] != 0;
    for (u32 row = 0; row < PIECE_ROWS; row++) {
        if (piece_text(pieces, SETS->piece_texts[row], l, row, female))
            piece_icon(gui, row);
        else
            U->rows_hidden |= (u8)(1u << row);
    }
}

/* The top panels (FUN_00a7da64's command 2): a Layered list shows no skills nor status (the preview is there), nor
   does a Combined list with its preview up */
static u32 panels_hidden(void)
{
    return image() && (U->list == L_LAYERED || (U->list == L_COMBINED && U->panel == PANEL_PREVIEW));
}

ARM void sets_skills_shown(u32 gui, u32 shown)
{
    sets_panel_skills(gui, panels_hidden() ? 0 : shown);
}

ARM void sets_status_shown(u32 gui, u32 shown)
{
    sets_panel_status(gui, panels_hidden() ? 0 : shown);
}

/* ----- the type column ----------------------------------------------------------------------------------------- */

#define MENU_QUEUE_AT 0x1D64     /* the box menu's commands (layered_menu.c MENU_QUEUE, MENU_QUEUED) */
#define MENU_QUEUED_AT 0x1D8C
#define SETS_CHOICES 4           /* the game's choices of line 5 */
#define BOX_HELP 1               /* facility_help's kind of the box's help */

static u32 types_on(void)
{
    return layered_shown() && !layered_gone() && image();
}

u32 sets_line_message(void)
{
    return types_on() ? SETS->msg_first + SM_LINE : 0;
}

static void menu_queue(u8 *menu, u32 command, u32 word)
{
    u32 *count = (u32 *)(menu + MENU_QUEUED_AT);
    if (*count >= QUEUE_ROOM)
        return;
    menu[MENU_QUEUE_AT + *count] = (u8)command;
    *(u32 *)(menu + MENU_QUEUE_AT + 8 + 4 * *count) = word;
    (*count)++;
}

/* FUN_00a46694's A on line 5 (its store of the choices' count): the type column first, while Layered Gear is shown */
ARM u32 sets_column_count(u8 *menu, u32 line, u32 count)
{
    (void)menu;
    U->column = COL_GAME;
    if (line != SETS_LINE || !types_on())
        return count;
    U->column = COL_TYPES;
    return TYPES;
}

/* A on a choice of line 5's column: in the type column, the type picked and the same column turned into its actions
   (1: done here); else the game's own A (0) */
ARM u32 sets_column_pick(u8 *menu)
{
    if (U->column != COL_TYPES || menu[MENU_LINE] != SETS_LINE)
        return 0;
    U->type = menu[MENU_CHOICE] < TYPES ? menu[MENU_CHOICE] : T_EQUIPMENT;
    U->column = COL_ACTIONS;
    menu[MENU_CHOICES] = SETS_CHOICES;
    menu[MENU_CHOICE] = 0;
    play(SOUND_DECIDE);
    menu_queue(menu, 2, 2);
    menu_queue(menu, 3, 2);
    return 1;
}

/* B in line 5's column (its button test, FUN_009ac3a4): from a type's actions back to the types (the test then says
   "no B"); else the game's */
ARM u32 sets_column_back(u32 scene, u32 button, u8 *menu)
{
    u32 pressed = facility_pressed(scene, button);
    if (!pressed || menu[MENU_LINE] != SETS_LINE || U->column != COL_ACTIONS)
        return pressed;
    U->column = COL_TYPES;
    menu[MENU_CHOICES] = TYPES;
    menu[MENU_CHOICE] = U->type;
    play(SOUND_CANCEL);
    menu_queue(menu, 2, 2);
    menu_queue(menu, 3, 2);
    return 0;
}

static void pane_shown(u32 group, u32 hash, u32 shown)
{
    struct ref r;
    u32 *sprite = kit_sprite(&r, group, hash);
    if (!sprite || !(sprite[SP_FLAGS] & SP_SHOWN) == !shown)
        return;
    sprite[SP_FLAGS] ^= SP_SHOWN;
    kit_sprite_changed(&r);
}

/* A text on or off; with a `file`, its message written first */
static void sets_text(u32 group, u32 hash, u32 shown, u32 file, u32 message)
{
    struct ref r;
    u32 *text = kit_text(&r, group, hash);
    if (!text)
        return;
    if (shown && file)
        text_lobby(&r, file, message);
    text_show((u32)text, shown);
    kit_text_changed(&r);
}

/* The help of a type's action in line 5's column: what it does with that type's sets, none registered yet for the
   ones that need a set, and for a Combined Set's Register what is missing to combine */
static u32 action_help(u32 choice)
{
    u32 missing;
    if (U->type == T_COMBINED && choice == ACTION_REGISTER && (missing = combine_missing()))
        return missing;
    if (choice != ACTION_REGISTER && !sets_any(save(), data()))
        return SM_ACT_EMPTY;
    return (U->type == T_LAYERED ? SM_ACT_LAYERED : SM_ACT_COMBINED) + choice;
}

/* layered_box_commands, after the game's: line 5's column as the types want it (three rows, ours, a frame one row
   shorter) or as the game's (its four rows and frame: the game writes its texts at each show), and the types' help or
   the help of a type's actions */
void sets_column_commands(u8 *menu, u32 shown, u32 cursor)
{
    /* lines 2 and 3 show the same column (FUN_00588414's modes 3 and 4 touch none of its panes): the game's back (B449) */
    u32 types = menu[MENU_LINE] == SETS_LINE && U->column == COL_TYPES;
    u32 group = shown ? kit_group(SETS->column) : 0;
    if (group) {
        for (u32 i = 0; i < 3; i++) {
            pane_shown(group, SETS->frame[0][i], !types);
            pane_shown(group, SETS->frame[1][i], types);
        }
        pane_shown(group, SETS->last_row[0], !types);
        pane_shown(group, SETS->last_row[1], !types);
        sets_text(group, SETS->last_row[2], !types, 0, 0);
        if (types) {
            sets_text(group, SETS->texts[T_EQUIPMENT], 1, ITEM_BOX, MSG_LINE);
            sets_text(group, SETS->texts[T_LAYERED], 1, MAKESHOP, SETS->msg_first + SM_LAYERED);
            sets_text(group, SETS->texts[T_COMBINED], 1, MAKESHOP, SETS->msg_first + SM_COMBINED);
        }
    }
    u32 actions = menu[MENU_LINE] == SETS_LINE && U->column == COL_ACTIONS && U->type != T_EQUIPMENT;
    if (!cursor || !menu[MENU_COLUMN] || !(menu[MENU_FRAME] & HELP_SHOWN_BIT))
        return;
    if (types) {
        u32 choice = menu[MENU_CHOICE];
        if (choice == T_EQUIPMENT)
            facility_help(BOX_HELP, ITEM_BOX, MSG_LINE_HELP);
        else
            facility_help(BOX_HELP, MAKESHOP, SETS->msg_first + (choice == T_LAYERED ? SM_HELP_LAYERED
                                                                                   : SM_HELP_COMBINED));
    } else if (actions && image() && menu[MENU_CHOICE] < SETS_CHOICES) {
        facility_help(BOX_HELP, MAKESHOP, SETS->msg_first + action_help(menu[MENU_CHOICE]));
    }
}

/* ----- the hooks the town block's code takes (the box is in the town scenes only: the pack is in) ---------------- */

__asm__(
    "   .section .text.layered_sets_hooks, \"ax\", %progbits\n"
    "   .arm\n"
    "   .global sets_count_hook, sets_word_hook, sets_back_hook\n"
    /* FUN_00a46694's store of the opened line's choices' count (r0 4: lines 2, 3, 5; r9 the line, r4 the menu) */
    "sets_count_hook:\n"
    "   push    {r1-r3, lr}\n"
    "   mov     r2, r0\n"
    "   mov     r1, r9\n"
    "   mov     r0, r4\n"
    "   bl      sets_column_count\n"
    "   strb    r0, [r4, #" STR(MENU_CHOICES) "]\n"
    "   pop     {r1-r3, lr}\n"
    "   bx      lr\n"
    /* the word of line 5 in FUN_00a46694's A switch of the choices (r0 the save's variable, r4 the menu, r5 0): the
       type column's A, then the end of the function; else the game's case */
    "sets_word_hook:\n"
    "   push    {r0-r3}\n"
    "   mov     r0, r4\n"
    "   bl      sets_column_pick\n"
    "   cmp     r0, #0\n"
    "   pop     {r0-r3}\n"
    "   ldrne   pc, =sets_column_done\n"
    "   ldr     pc, =sets_column_line5\n"
    /* FUN_00a46694's B test in a line's choices (bl FUN_009ac3a4: r0 the scene, r1 the button; r4 the menu) */
    "sets_back_hook:\n"
    "   mov     r2, r4\n"
    "   b       sets_column_back\n"
    "   .ltorg\n"
);
