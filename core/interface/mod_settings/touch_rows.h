/* The START menu's rows for the touch screen's buttons (touch_rows.c; interface/mod_settings/touch_rows.py): what
mod_settings.c, which draws the page and the small list, asks of them. */

#ifndef TOUCH_ROWS_H
#define TOUCH_ROWS_H

#define TOUCH_ACTION 0x15       /* touch_rows.py FIRST_ACTION: the rows' actions, after Mod Settings' 0x14 */
#define TOUCH_KINDS 3           /* Hunters for Hire, Players, Hunter Search */
#define TOUCH_LIST_ROWS 5       /* the members' panel's list: four members and Close */

/* The page's line table (8 of u16 file, u16 message): Mod Settings' line `first`, then the rows usable now, packed, then
   the placeholder; returns how many touch rows it holds */
int touch_page(const char *menu, const unsigned short *first, int file, int placeholder);
const void *touch_lines(void);
int touch_line_action(int row);         /* the page's row 1 on: its action, 0xFF for a placeholder */
int touch_help(int action);             /* a row's description (a message of the menu's file) */
/* A on a touch row: 0 when the menu closes and the row's screen opens after it; else the rows of the panel's list */
int touch_pick(int action);
int touch_list_count(void);             /* the list's rows */
/* The page's row the list stands beside, as FUN_005e87b4's action: FUN_00618b64 finds the row of an action in the game's
   tables (0xDF3060 the town's, 0xDF3070 the quest's), which hold action r on row r for the rows 0 to 4 in both */
int touch_list_beside(void);
int touch_list_help(void);
/* A row of the list: its message; a hunter's name row also gives the name (u16 text, its length) for the string slot */
int touch_list_row(int row, const unsigned short **name, int *length);
void touch_list_choose(int row);        /* A on a row: what runs once the menu is closed */

#endif
