/* The message box's lines of the story cutscenes' notices (gameplay/story_cutscenes/notices.py; docs/gameplay/
 * quest_cutscenes_online.md, "Notices"): story_notices.c queues a line in the game's message box (ui000) as an entry of
 * kind 0 whose message is NOTICE_MESSAGE and whose argument is the line's place in story_notices_state.box, where the
 * line waits, composed in the player's language with the member's name. When the box shows the entry, its filler of
 * kind 0 (FUN_00b9e3cc(pane ref, message, argument), the Dialog file's) is called at three sites of FUN_00b80684: one
 * line, and the first and second lines of the two-line box. Each site now calls story_notices_fill, which writes our
 * line through the text renderer's string slot 0 with Menu #24 (the slot alone, in every language); any other entry
 * goes to the game's filler. The box then sizes itself to the text, as for its own lines.
 *
 * Resident: the box runs in every scene, and a line queued at a quest's end may show in the town.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, ARM; story_notices_fill.ld).
 */

#include "story_notices.h"

#define TEXT_SLOT 0                 /* the text renderer's string slot a message's number node 100 shows */
#define MENU_FILE 3                 /* FUN_005a9164's common file 3, Menu, */
#define SLOT_ALONE 24               /* its message 24: slot 0 alone, in every language (caravan_hall/layout.py) */

void text_slot(u32 slot, const u16 *text, u32 length);     /* FUN_005a99a8 */
void text_common(u32 *ref, u32 file, u32 message);         /* FUN_005a9164 */
u32 dialog_fill(u32 *ref, u32 message, u32 argument);      /* FUN_00b9e3cc */

/* 0xB80AC4, 0xB80BB8, 0xB80CB4: FUN_00b80684's `bl FUN_00b9e3cc` */
u32 story_notices_fill(u32 *ref, u32 message, u32 argument)
{
    const u16 *line;
    u32 length = 0;

    if ((message & 0xFFFF) != NOTICE_MESSAGE || argument >= BOX_LINES)
        return dialog_fill(ref, message, argument);
    line = story_notices_state.box[argument];
    while (length < LINE_CHARS - 1 && line[length] != 0)
        length++;
    text_slot(TEXT_SLOT, line, length);
    text_common(ref, MENU_FILE, SLOT_ALONE);
    return 1;
}
