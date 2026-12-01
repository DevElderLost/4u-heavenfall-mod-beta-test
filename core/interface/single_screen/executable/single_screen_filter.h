/* Single-screen mode: a filter of GUI group name hashes, shared by the frames block
 * (single_screen_frames.c) and the scan block (single_screen_scan.c).
 *
 * 1024 bits, a hash's bit chosen by its top ten. A group whose bit is clear has none of the names, which tells most of a
 * list's groups apart with one load: the passes over the GUI manager's group list meet every group each frame, some
 * 700 in the Smithy's lists. */
#ifndef SINGLE_SCREEN_FILTER_H
#define SINGLE_SCREEN_FILTER_H

#define FILTER_WORDS 32

struct filter { unsigned int bits[FILTER_WORDS]; };

static inline void filter_clear(struct filter *f)
{
    for (unsigned int i = 0; i < FILTER_WORDS; i++)
        f->bits[i] = 0;
}

static inline void filter_add(struct filter *f, unsigned int hash)
{
    f->bits[hash >> 27] |= 1u << ((hash >> 22) & 31);
}

static inline unsigned int filter_may(const struct filter *f, unsigned int hash)
{
    return (f->bits[hash >> 27] >> ((hash >> 22) & 31)) & 1;
}

#endif
