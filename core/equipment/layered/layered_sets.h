/* Layered Sets and Combined Sets: what the
 * screens (layered_sets.c, block layered_town) and the save (layered_sets_save.c) share.
 *
 * The loaded hunter's sets are one image in memory, the file's own format (core/save/c/layered_sets_file.h): the
 * save reads it at the card's load and writes it at the card's save; the screens read and change it in place. */

#ifndef HEAVENFALL_LAYERED_SETS_H
#define HEAVENFALL_LAYERED_SETS_H

#include "../../save/c/layered_sets_file.h"

/* The loaded hunter's sets, or 0 while they cannot be used (no hunter loaded, or the files could not be read: the
 * store then never writes over them). An image of another hunter (the owner rule) is emptied first. In the
 * resident code: the town block calls it by address. */
struct hfls_image *layered_sets_now(void);

#endif
