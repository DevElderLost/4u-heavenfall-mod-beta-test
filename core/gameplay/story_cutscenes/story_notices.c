/* What players are told while a village story cutscene is played together online (gameplay/story_cutscenes/notices.py).
It only reads the story block's view (story_cutscenes.h, the
 * start of story_cutscenes_state, written once a frame in a quest) and draws:
 *   - while this console holds the loaded cutscene for every member (the view's `held`): a black picture and over it
 *     the banner near the picture's top, the members still missing with their state and the count ready/connected,
 *     and the lines that arose meanwhile (a member found the scene, a member left: they wait for this black, the
 *     hunter being on the way to it); the black alone while the quest's end cuts a cutscene short (`cover`);
 *   - from the cutscene's start (START, or none came): the lines of its start (it started without a member; it
 *     started without us, or plays here alone), on every console, one on its way to the area included: the game's
 *     message box would wait for the end of the event the area starts, or freeze half in through the move's area load;
 *     while the cutscene shows here, on a console whose START skips it, once a member who watches it with us asked to
 *     skip, the vote's count (none on a console that watches it apart: START alone skips there), for the data's few
 *     seconds, once in a cutscene, from its first appearance: it never stays or comes back (not for a new count either),
 *     so it puts no pressure on anyone, and START skips as before while it is hidden (the story block's);
 *   - lines in the game's message box (story_notices_fill.c shows them): on a console whose save has seen the scene,
 *     each time its hunter reaches the area while the monster is kept hidden, when it comes out (in the area, where the
 *     block moves no hunter); and once a quest, when a member's game cannot share story scenes (set at the load, while
 *     the block moves no hunter).
 * The game's box holds an entry for 2 seconds whatever its length; our two-line notices are held for the data's time:
 * the frame keeps the entry's timer up while the entry shows (hold_box).
 * A line of the banner shows for the data's time, counted by the game's frame time (main object + 0x5C, in 60ths of a
 * second) while the banner shows it and no area loads here, so as long at 30 or 60 frames a second.
 * Every text is the data's, in the player's language (game control + 0x11), with the members' names (their hunters'
 * status + 0x58, kept for a member who left) and numbers put in.
 *
 * story_notices_frame runs from the quest's shared frame hook (interface/quest_layouts/), after every system's move
 * and before the render, in every frame of every quest. The group (lyt\quest\hf_story, notices_layout.py) is a black
 * null and the lines' null; each line is ui000's box (its caps, its middle piece and its text) as the game sizes it to
 * the text (FUN_00b80684: the caps at half the text's width, the middle piece scaled to it). It is not cached (its flag
 * 0x100 cleared), so plain writes show at once; a line's text is laid out again only when it changes (each layout takes
 * places in the GUI's pools).
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, ARM; story_notices.ld).
 */

#include "story_notices.h"

extern const struct story_view story_cutscenes_state;       /* the story block's view (its state's start) */
extern u32 gui_control;
extern u8 *game_control, *player_manager;
extern u8 text_renderer[];                                  /* the game's text renderer: + 0xA0 the last text's width */
extern u8 *game_main;                                       /* the main object (+ 0x5C: the frame's time) */
u8 *player_get(u8 *players, u32 n);                         /* FUN_00af9ab0 */
void gui_group_show(u32 group, u32 shown);                  /* FUN_00ae53e0 */
void gui_group_order(u32 group, u32 layer, u32 priority);   /* FUN_00ae63c8 */
void text_slot(u32 slot, const u16 *text, u32 length);      /* FUN_005a99a8 */
void text_common(u32 *ref, u32 file, u32 message);          /* FUN_005a9164 */
void text_show(u32 text, u32 visible);                      /* FUN_00ae7618 */
void pane_redraw(u32 group, u32 node);                      /* FUN_00ae6bcc */
/* FUN_00b8c0f8(type, kind, message, a0, a1, a2, a3): a message box entry queued; 0 when the queue is full */
u8 *message_queue(u32 type, u32 kind, u32 message, u32 a0, u32 a1, u32 a2, u32 a3);
/* FUN_00b83f20(kind, message, a0, a1, a2, a3): a line added to the last queued entry (the two-line box) */
int message_append(u32 kind, u32 message, u32 a0, u32 a1, u32 a2, u32 a3);

#define W(p, off) (*(volatile u32 *)((p) + (off)))
#define F(p, off) (*(volatile float *)((p) + (off)))
#define B(p, off) (*(volatile u8 *)((p) + (off)))
#define H(p, off) (*(volatile u16 *)((p) + (off)))

#define SHOWN 0x400                 /* group + 0x44: drawn */
#define CACHED 0x100                /* group + 0x44: its vertices are kept between frames */
#define GAME_MODE 0x2B              /* game control: 1 in a quest */
#define QUEST_MODE 1
#define GAME_LANGUAGE 0x11          /* game control: the text language (0 jpn, 1 eng, 2 fre, 3 spa, 4 ger, 5 ita) */
#define LANGUAGE_ENGLISH 1
#define HUNTERS 4                   /* sPlayer's hunters (FUN_00af9ab0's index) */
#define HUNTER_STATUS 0xE30         /* a hunter: its status */
#define STATUS_PLAYER 0x33          /* a status: its quest player, */
#define STATUS_NAME 0x58            /* its name (UTF-16, NUL-ended; FUN_00b9ccec's message 0x43) */
#define RENDER_WIDTH 0xA0           /* the text renderer: the width of the text laid out last (float) */
#define TEXT_SLOT 0                 /* the text renderer's string slot a message's number node 100 shows */
#define MENU_FILE 3                 /* FUN_005a9164's common file 3, Menu, */
#define SLOT_ALONE 24               /* its message 24: slot 0 alone, in every language (caravan_hall/layout.py) */
#define BOX_KIND 0                  /* a box entry of kind 0: its filler is FUN_00b9e3cc's site */
#define ENTRY_USED 0x00             /* a message box entry (FUN_00b8c0f8's, 0x94 bytes; FUN_00b80684 runs it): 0 when its
                                       place is free, */
#define ENTRY_STAGE 0x04            /* its stage (0 starts, 1 slides in, 2 shows, 3 slides out), */
#define ENTRY_TIMER 0x08            /* the time it still shows at stage 2 (a float in 60ths of a second, 120.0 when it
                                       starts; the box takes the frame's time off it and leaves at 0, or at 30.0 when
                                       another entry waits), */
#define ENTRY_KIND 0x34             /* its kind, */
#define ENTRY_MESSAGE 0x36          /* its message */
#define STAGE_SHOWS 2
#define BOX_TAIL 30.0f              /* the box's own tail of an entry's timer: the time we keep up is on top of it */
#define NODE_DATA 0x08              /* a pane's node: its data, */
#define NODE_DIRTY 0x0C             /* its redraw entry (+ DIRTY_MARK: 3 redraws it), */
#define DIRTY_MARK 0x12
#define NODE_KIND 0x10              /* its kind, */
#define NODE_NEXT 0x14              /* its next sibling (a text's: its holder null), */
#define NODE_CHILD 0x20             /* its first child */
enum { KIND_SPRITE, KIND_NULL, KIND_TEXT };
#define NULL_X 0x00                 /* a null's data: x, y, */
#define NULL_SCALE 0x10             /* its scale x, y, */
#define NULL_SHOWN 0x24             /* bit 0: visible */
#define MAIN_FRAME_TIME 0x5C        /* the main object: the frame's time, a float in 60ths of a second (2.0 at 30 frames a
                                       second, 1.0 at 60) */
#define FRAME_TIME_30 2.0f          /* a frame at 30 frames a second: the most a frame counts (the first after a pause,
                                       an area's load, would take it all) */
#define PIECES 3                    /* a line's nulls: the left cap, the right cap, the middle piece */

static u32 bit(u32 p)
{
    return 1u << p;
}

static u32 count_bits(u32 bits)
{
    u32 n = 0;

    for (; bits != 0; bits &= bits - 1)
        n++;
    return n;
}

static u32 find_group(void)
{
    const struct notices_data *data = &story_notices_data;
    u32 gui = gui_control, manager, group;

    if (gui == 0 || (manager = W(gui, 0x100)) == 0 || W(manager, 0x154) == 0)
        return 0;
    if (data->group_index >= W(manager, 0x160))
        return 0;
    group = W(W(manager, 0x154), 4 * data->group_index);
    return group != 0 && W(group, 0) == data->group_hash ? group : 0;
}

static int in_quest(void)
{
    u8 *control = game_control;

    return control != 0 && control[GAME_MODE] == QUEST_MODE;
}

static void changed(u32 group, u32 node)
{
    u32 dirty;

    if (node == 0)
        return;
    dirty = W(node, NODE_DIRTY);
    if (dirty != 0)
        B(dirty, DIRTY_MARK) = 3;
    else
        pane_redraw(group, node);
}

static void null_show(u32 group, u32 node, u32 shown)
{
    u32 data = W(node, NODE_DATA);

    if (((W(data, NULL_SHOWN) & 1) != 0) == (shown != 0))
        return;
    W(data, NULL_SHOWN) = (W(data, NULL_SHOWN) & ~1u) | (shown ? 1 : 0);
    changed(group, node);
}

static void copy_view(struct story_view *to, const struct story_view *from)
{
    volatile u8 *out = (volatile u8 *)to;
    const u8 *in = (const u8 *)from;

    for (u32 i = 0; i < sizeof(*to); i++)
        out[i] = in[i];
}

static int same_view(const struct story_view *a, const struct story_view *b)
{
    const u8 *x = (const u8 *)a, *y = (const u8 *)b;

    for (u32 i = 0; i < sizeof(*a); i++)
        if (x[i] != y[i])
            return 0;
    return 1;
}

/* A new group's panes: the black's null, then the lines' null and in it each line's null with its caps', its middle
   piece's and its text; 0 when they are not the layout's */
static int read_panes(u32 group, struct notices_state *s)
{
    const struct notices_data *data = &story_notices_data;
    u32 black = W(group, 8), lines, line, node;

    s->black = 0;
    if (black == 0 || W(black, 0) != data->black_hash || B(black, NODE_KIND) != KIND_NULL || W(black, NODE_DATA) == 0)
        return 0;
    lines = W(black, NODE_NEXT);
    if (lines == 0 || W(lines, 0) != data->lines_hash || B(lines, NODE_KIND) != KIND_NULL)
        return 0;
    line = W(lines, NODE_CHILD);
    for (u32 i = 0; i < NOTICE_LINES; i++, line = W(line, NODE_NEXT)) {
        u32 piece[PIECES], pieces = 0, text = 0;

        if (line == 0 || B(line, NODE_KIND) != KIND_NULL || W(line, NODE_DATA) == 0)
            return 0;
        for (node = W(line, NODE_CHILD); node != 0 && (pieces < PIECES || text == 0); node = W(node, NODE_NEXT)) {
            if (W(node, NODE_DATA) == 0)
                return 0;
            if (B(node, NODE_KIND) == KIND_NULL && pieces < PIECES)
                piece[pieces++] = node;
            else if (B(node, NODE_KIND) == KIND_TEXT && text == 0)
                text = node;
        }
        if (pieces < PIECES || text == 0)
            return 0;
        s->line[i] = line;
        s->left[i] = piece[0];
        s->right[i] = piece[1];
        s->centre[i] = piece[2];
        s->text[i] = text;
    }
    s->laid = 0;                    /* no text laid out yet */
    s->black = black;
    return 1;
}

/* ----- the texts ------------------------------------------------------------------------------------------------- */

static const u16 *text_of(u32 which)
{
    u8 *control = game_control;
    u32 lang = control != 0 ? control[GAME_LANGUAGE] : LANGUAGE_ENGLISH;

    if (lang >= NOTICE_LANGUAGES)
        lang = LANGUAGE_ENGLISH;
    return &story_notices_data.pool[story_notices_data.text[lang][which]];
}

static u32 put_text(u16 *out, u32 at, const u16 *text)
{
    while (text != 0 && *text != 0 && at < LINE_CHARS - 1)
        out[at++] = *text++;
    return at;
}

/* n's decimal digits (the numbers are view bytes, below 1000), by subtraction: the build has no division helper */
static u32 put_number(u16 *out, u32 at, u32 n)
{
    static const u16 tens[] = {100, 10, 1};
    u32 started = 0;

    if (n > 999)
        n = 999;
    for (u32 k = 0; k < sizeof(tens) / sizeof(tens[0]); k++) {
        u32 digit = 0;

        while (n >= tens[k]) {
            n -= tens[k];
            digit++;
        }
        if ((digit == 0 && started == 0 && tens[k] != 1) || at >= LINE_CHARS - 1)
            continue;
        out[at++] = (u16)('0' + digit);
        started = 1;
    }
    return at;
}

/* Text `which` into `out` (LINE_CHARS, NUL-ended) with its marks filled: `name`, `member`, a/b and `area` */
static void compose(u16 *out, u32 which, const u16 *name, const u16 *member, u32 a, u32 b, u32 area)
{
    const u16 *t = text_of(which);
    u32 at = 0;

    for (; *t != 0 && at < LINE_CHARS - 1; t++) {
        if (*t == MARK_NAME)
            at = put_text(out, at, name);
        else if (*t == MARK_MEMBER)
            at = put_text(out, at, member);
        else if (*t == MARK_COUNT) {
            at = put_number(out, at, a);
            if (at < LINE_CHARS - 1)
                out[at++] = '/';
            at = put_number(out, at, b);
        } else if (*t == MARK_AREA)
            at = put_number(out, at, area);
        else
            out[at++] = *t;
    }
    out[at] = 0;
}

/* Each quest player's hunter name while his hunter is there (sPlayer's hunter whose status + 0x33 is that player): the
   game's ten characters at most, never half of a surrogate pair, a control character as a space */
static void read_names(struct notices_state *s)
{
    u8 *players = player_manager, *h, *status;

    if (players == 0)
        return;
    for (u32 n = 0; n < HUNTERS; n++) {
        const u16 *name;
        u32 p, k;

        if ((h = player_get(players, n)) == 0 || (status = *(u8 **)(h + HUNTER_STATUS)) == 0)
            continue;
        p = status[STATUS_PLAYER];
        if (p >= STORY_PLAYERS)
            continue;
        name = (const u16 *)(status + STATUS_NAME);
        for (k = 0; k < NAME_LETTERS && name[k] != 0; k++)
            s->name[p][k] = name[k] < 0x20 ? ' ' : name[k];
        if (k > 0 && s->name[p][k - 1] >= 0xD800 && s->name[p][k - 1] <= 0xDBFF)
            k--;                        /* a pair cut at the limit: its first half goes too */
        if (k > 0)
            s->name[p][k] = 0;
    }
}

static const u16 *name_of(const struct notices_state *s, u32 p)
{
    return p < STORY_PLAYERS && s->name[p][0] != 0 ? s->name[p] : text_of(T_HUNTER);
}

/* Member p's text: the name and, when known, his state */
static void member_text(u16 *out, const struct notices_state *s, const struct story_view *v, u32 p)
{
    u32 status = p < STORY_PLAYERS ? v->status[p] : 0, which = T_MEMBER;

    if (status == STORY_TRAVELLING)
        which = T_MEMBER_TRAVELLING;
    else if (status == STORY_CART)
        which = T_MEMBER_CART;
    else if (status == STORY_LOADING || status == STORY_THERE)     /* there but not ready: the scene loads */
        which = T_MEMBER_LOADING;
    compose(out, which, name_of(s, p), 0, 0, 0, 0);
}

/* ----- the message box ------------------------------------------------------------------------------------------- */

/* The next place of box takes `line` (the box fills it when it shows the entry: written in the frame it is queued) */
static u32 box_line(struct notices_state *s, const u16 *line)
{
    u32 at = s->box_next & (BOX_LINES - 1), k;

    s->box_next = (u8)((at + 1) & (BOX_LINES - 1));
    for (k = 0; k < LINE_CHARS - 1 && line[k] != 0; k++)
        s->box[at][k] = line[k];
    s->box[at][k] = 0;
    return at;
}

/* `first` (and `second`, when it holds a line: the two-line box) in the game's message box: 1 when its queue took the
   entry. A place is taken only then, so a refused entry never overwrites one still waiting */
static int box(struct notices_state *s, const u16 *first, const u16 *second)
{
    u8 *entry = message_queue(0, BOX_KIND, NOTICE_MESSAGE, s->box_next & (BOX_LINES - 1), 0, 0, 0);

    if (entry == 0)
        return 0;
    s->entry = (u32)entry;
    s->box_held = 0;
    box_line(s, first);
    if (second != 0 && second[0] != 0)
        message_append(BOX_KIND, NOTICE_MESSAGE, box_line(s, second), 0, 0, 0);
    return 1;
}

/* A line pair that arose (the gathering's, the start's): in the banner, never the box, on every console. In the
   scene's area the box would wait for the end of the event the area starts; away from it the block moves the hunter
   there at once and the box froze half in through the move's area load (B478) */
static void tell(struct notices_state *s, const u16 *first, const u16 *second)
{
    for (u32 k = 0; k < LINE_CHARS; k++) {
        s->extra[0][k] = first[k];
        s->extra[1][k] = second != 0 ? second[k] : 0;
    }
    s->extra_time = story_notices_data.line_time;
}

/* The game's time this frame in LINE_TIME_UNITs, a frame at most FRAME_TIME_30 */
static u32 frame_time(void)
{
    float t = game_main != 0 ? *(const volatile float *)(game_main + MAIN_FRAME_TIME) : FRAME_TIME_30;

    if (!(t >= 0.0f))
        t = 0.0f;
    if (t > FRAME_TIME_30)
        t = FRAME_TIME_30;
    return (u32)(t * (float)LINE_TIME_UNIT);
}

/* The game's box holds an entry for 120 sixtieths of a second, 2 seconds whatever its length: our two long lines could
   not be read (B598). While our last entry shows (stage 2) its timer is kept at the time we still hold it plus the
   box's own tail, so it leaves after `box_time`; once the time is out the timer is left to the box. An entry that is
   gone, its place free or taken by another message, is no longer watched */
static void hold_box(struct notices_state *s)
{
    u32 entry = s->entry, t;

    if (entry == 0)
        return;
    if (B(entry, ENTRY_USED) == 0 || H(entry, ENTRY_KIND) != BOX_KIND || H(entry, ENTRY_MESSAGE) != NOTICE_MESSAGE ||
        B(entry, ENTRY_STAGE) > STAGE_SHOWS) {
        s->entry = 0;
        return;
    }
    if (B(entry, ENTRY_STAGE) != STAGE_SHOWS)
        return;
    if (!s->box_held) {
        s->box_held = 1;
        s->box_left = story_notices_data.box_time;
    }
    t = frame_time();
    s->box_left = (u16)(s->box_left > t ? s->box_left - t : 0);
    if (s->box_left != 0)
        F(entry, ENTRY_TIMER) = (float)s->box_left * (1.0f / (float)LINE_TIME_UNIT) + BOX_TAIL;
}

/* The skip vote's line shows once in a cutscene, for `vote_time` from the first frame it is due (a member who watches it
   with us voted, not all did); it then goes for the rest of that cutscene, a new count included, so it puts no pressure
   on anyone, and START goes on skipping, which is the story block's, not ours. The cutscene's end (it no longer
   shows) readies the next one's */
static void vote_step(struct notices_state *s, const struct story_view *v)
{
    u32 t;

    if (!(v->phase == STORY_PLAY && v->showing)) {
        s->vote_done = 0;
        s->vote_left = 0;
        return;
    }
    if (!(v->can_skip && !v->alone && v->votes > 0 && v->votes < v->needed)) {
        s->vote_left = 0;
        return;
    }
    if (!s->vote_done) {
        s->vote_done = 1;
        s->vote_left = story_notices_data.vote_time;
    }
    t = frame_time();
    s->vote_left = (u16)(s->vote_left > t ? s->vote_left - t : 0);
}

/* The one-off lines: what changed since the last frame's view */
static void edges(struct notices_state *s, const struct story_view *v)
{
    const struct story_view *was = &s->last;
    u32 own = v->own, mine = own < STORY_PLAYERS ? bit(own) : 0, players = (1u << v->count) - 1;
    int there = own < STORY_PLAYERS && v->status[own] == STORY_THERE, waiting;
    u16 first[LINE_CHARS], second[LINE_CHARS];

    /* The gathering's lines wait for the black on every console: one in the area holds the scene, one away is moved
       there at once (the banner shows them once held) */
    if (v->phase == STORY_GATHER && was->phase != STORY_GATHER && v->finder < STORY_PLAYERS) {
        if (v->finder == own)
            compose(first, T_FOUND_OWN_1, 0, 0, 0, 0, 0);
        else
            compose(first, T_FOUND_1, name_of(s, v->finder), 0, 0, 0, 0);
        compose(second, T_FOUND_2, 0, 0, 0, 0, v->area);
        tell(s, first, second);
    }
    if (v->phase == STORY_GATHER && was->phase == STORY_GATHER) {
        u32 gone = was->connected & ~v->connected & players & ~mine;

        for (u32 p = 0; p < STORY_PLAYERS; p++)
            if (gone & bit(p)) {
                compose(first, T_LEFT, name_of(s, p), 0, 0, 0, 0);
                tell(s, first, 0);
            }
    }
    if (v->phase == STORY_PLAY && was->phase != STORY_PLAY) {
        u32 apart = v->without & players & ~mine, n = 0;

        s->extra_time = 0;              /* the gathering's lines stay off the cutscene */
        if (v->alone == STORY_ALONE_LATE) {
            compose(first, T_LATE_1, 0, 0, 0, 0, 0);
            compose(second, T_LATE_2, 0, 0, 0, 0, 0);
            tell(s, first, second);
        } else if (v->alone == STORY_ALONE_NO_START) {
            compose(first, T_ALONE, 0, 0, 0, 0, 0);
            tell(s, first, 0);
        } else if (apart != 0) {
            second[0] = 0;
            for (u32 p = 0; p < STORY_PLAYERS && n < 2; p++)
                if (apart & bit(p))
                    compose(n++ ? second : first, T_WITHOUT, name_of(s, p), 0, 0, 0, 0);
            tell(s, first, second);
        }
    }
    if (v->phase != STORY_GATHER && v->phase != STORY_PLAY)
        s->extra_time = 0;
    waiting = v->phase == STORY_WAIT && (v->seen & mine) != 0 && there;
    if (waiting && !s->there) {
        compose(first, T_MONSTER_1, 0, 0, 0, 0, 0);
        compose(second, T_MONSTER_2, 0, 0, 0, 0, 0);
        box(s, first, second);
    }
    s->there = (u8)waiting;
}

/* ----- the banner ------------------------------------------------------------------------------------------------ */

/* FNV-1a over a line's characters: what the line holds, kept small (the extension's variables are full) */
static u32 text_hash(const u16 *text)
{
    u32 h = 2166136261u;

    for (u32 k = 0; k < LINE_CHARS && text[k] != 0; k++)
        h = (h ^ text[k]) * 16777619u;
    return h;
}

/* Line i shows `text` (laid out again only when it changed), its box sized to it as the game sizes ui000's */
static void line_set(u32 group, struct notices_state *s, u32 i, const u16 *text)
{
    u32 length = 0, ref[2], h = text_hash(text);
    float width;

    if ((s->laid & bit(i)) == 0 || s->shown[i] != h) {
        while (length < LINE_CHARS - 1 && text[length] != 0)
            length++;
        s->shown[i] = h;
        s->laid |= (u8)bit(i);
        ref[0] = group, ref[1] = s->text[i];
        text_slot(TEXT_SLOT, text, length);
        text_common(ref, MENU_FILE, SLOT_ALONE);
        text_show(W(s->text[i], NODE_DATA), 1);
        changed(group, W(s->text[i], NODE_NEXT));
        width = F((u32)text_renderer, RENDER_WIDTH);
        if (!(width >= 0.0f))
            width = 0.0f;
        F(W(s->left[i], NODE_DATA), NULL_X) = width * 0.5f;
        F(W(s->right[i], NODE_DATA), NULL_X) = -width * 0.5f;
        F(W(s->centre[i], NODE_DATA), NULL_SCALE) = width / story_notices_data.centre_width;
        changed(group, s->left[i]);
        changed(group, s->right[i]);
        changed(group, s->centre[i]);
    }
    null_show(group, s->line[i], 1);
}

static void hide(struct notices_state *s)
{
    if (s->group != 0 && s->shown_group) {
        gui_group_show(s->group, 0);
        s->shown_group = 0;
    }
}

/* The banner's lines into `lines`: their count; `black`: the picture is to be black */
static u32 banner(const struct notices_state *s, const struct story_view *v, u16 lines[][LINE_CHARS], int *black)
{
    u32 own = v->own, mine = own < STORY_PLAYERS ? bit(own) : 0, players = (1u << v->count) - 1, n = 0;

    *black = v->cover != 0;
    if (v->phase == STORY_OFF)
        return 0;
    if (v->held) {
        u32 connected = v->connected & players, missing = connected & ~v->ready & ~mine;
        u32 ready = count_bits(v->ready & connected), all = count_bits(connected);
        u16 member[LINE_CHARS];

        *black = 1;
        if (count_bits(missing) == 1) {
            for (u32 p = 0; p < STORY_PLAYERS; p++)
                if (missing & bit(p))
                    member_text(member, s, v, p);
            compose(lines[n++], T_WAIT_ONE, 0, member, ready, all, 0);
        } else {
            compose(lines[n++], T_WAIT_MANY, 0, 0, ready, all, 0);
            for (u32 p = 0; p < STORY_PLAYERS && n < NOTICE_LINES; p++)
                if (missing & bit(p))
                    member_text(lines[n++], s, v, p);
        }
        for (u32 k = 0; k < 2 && s->extra_time != 0 && s->extra[k][0] != 0 && n < NOTICE_LINES; k++, n++)
            lines[n][put_text(lines[n], 0, s->extra[k])] = 0;
    } else if (v->phase == STORY_PLAY) {
        /* the start's lines from START on, on the way to the area too */
        for (u32 k = 0; k < 2 && s->extra_time != 0 && s->extra[k][0] != 0; k++, n++)
            lines[n][put_text(lines[n], 0, s->extra[k])] = 0;
        /* the members who watch it with us: their votes, their number (alone, START alone skips: no count) */
        if (s->vote_left != 0 && v->showing && v->can_skip && !v->alone && v->votes > 0 && v->votes < v->needed)
            compose(lines[n++], T_VOTE, 0, 0, v->votes, v->needed, 0);
    }
    return n;
}

/* A story cutscene queued and a member's game cannot share them: the box says so once for each load that set the
   view's number (again next frame if its queue refused the entry); a number already told, a quest earlier's still in
   the view included, says nothing */
static void apart_line(struct notices_state *s, const struct story_view *v)
{
    u16 first[LINE_CHARS], second[LINE_CHARS];

    if (v->apart == 0 || v->apart == s->told)
        return;
    compose(first, T_APART_1, 0, 0, 0, 0, 0);
    compose(second, T_APART_2, 0, 0, 0, 0, 0);
    if (box(s, first, second))
        s->told = v->apart;
}

/* the quest's shared frame hook: sMhMain::frame, after every system's move and before the render */
void story_notices_frame(void)
{
    const struct notices_data *data = &story_notices_data;
    struct notices_state *s = &story_notices_state;
    const struct story_view *v = &story_cutscenes_state;
    u32 group = find_group(), n;
    int black;

    if (group != s->group) {            /* a new quest's group, or none */
        s->group = group;
        s->shown_group = 0;
        s->armed = 0;
        s->there = 0;
        s->extra_time = 0;
        s->black = 0;
        s->vote_done = 0;
        s->vote_left = 0;
        for (u32 p = 0; p < STORY_PLAYERS; p++)
            s->name[p][0] = 0;
        copy_view(&s->stale, v);
        if (group != 0) {
            W(group, 0x44) &= ~CACHED;
            read_panes(group, s);
        }
    }
    hold_box(s);
    if (group == 0 || s->black == 0)
        return;
    if (in_quest())
        apart_line(s, v);
    if (!s->armed) {                    /* the view may still be the last quest's until the block's first frame */
        if ((v->phase != STORY_OFF || v->cover) && same_view(v, &s->stale)) {
            hide(s);
            return;
        }
        s->armed = 1;
        copy_view(&s->last, v);
    }
    if (!in_quest() || (v->phase == STORY_OFF && !v->cover)) {
        s->there = 0;
        s->extra_time = 0;
        s->vote_done = 0;
        s->vote_left = 0;
        copy_view(&s->last, v);
        hide(s);
        return;
    }
    read_names(s);
    edges(s, v);
    vote_step(s, v);
    copy_view(&s->last, v);
    n = banner(s, v, s->next, &black);
    if (n == 0 && !black) {
        hide(s);
        return;
    }
    /* the lines count while the banner shows them (held, or from the start on) and no area loads here */
    if (s->extra_time != 0 && (v->held || v->phase == STORY_PLAY) &&
        !(v->own < STORY_PLAYERS && v->status[v->own] == STORY_LOADING)) {
        u32 t = frame_time();

        s->extra_time = (u16)(s->extra_time > t ? s->extra_time - t : 0);
    }
    null_show(group, s->black, (u32)black);
    for (u32 i = 0; i < NOTICE_LINES; i++) {
        if (i < n)
            line_set(group, s, i, s->next[i]);
        else
            null_show(group, s->line[i], 0);
    }
    if (!s->shown_group) {
        gui_group_show(group, 1);
        gui_group_order(group, data->layer, data->priority);
        s->shown_group = 1;
    }
}
