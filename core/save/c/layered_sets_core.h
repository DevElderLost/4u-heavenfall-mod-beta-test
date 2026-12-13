/* Layered Sets and Combined Sets: what the game (core/equipment/layered/layered_sets_save.c) and the 3DS launcher
 * (core/install/launcher/c) decide with the file's format (layered_sets_file.h): its checks, its CRC and the order in
 * which the game tries a slot's two files. The PC program's twin is core/save/layered_sets_file.py (header, valid,
 * owned_by, order), compared bit for bit by tests/save/test_layered_sets_file.py.
 *
 * Header-only, freestanding: static functions over bytes (no struct read off a word: a real 3DS faults on some). */

#ifndef HEAVENFALL_LAYERED_SETS_CORE_H
#define HEAVENFALL_LAYERED_SETS_CORE_H

#include <stdint.h>

#include "layered_sets_file.h"

#define HFLS_GENERATION_AT 0x08
#define HFLS_CRC_AT        0x0C
#define HFLS_IDENTITY_AT   0x10
#define HFLS_SLOT_AT       0x18
#define HFLS_TAG_AT        0x20

static inline uint32_t hfls_rd16(const uint8_t *p) { return (uint32_t)p[0] | (uint32_t)p[1] << 8; }

static inline uint32_t hfls_rd32(const uint8_t *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static inline void hfls_wr32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
    p[2] = (uint8_t)(v >> 16);
    p[3] = (uint8_t)(v >> 24);
}

/* CRC32 (zlib's: reflected, 0xEDB88320) of `size` bytes, going on from `crc` (0 to start), without a table */
static inline uint32_t hfls_crc32(uint32_t crc, const uint8_t *p, uint32_t size)
{
    uint32_t k;
    crc = ~crc;
    while (size--) {
        crc ^= *p++;
        for (k = 0; k < 8; k++)
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
    }
    return ~crc;
}

/* 1 when the header's fixed fields are the format's: the magic, the version, the header's size, the counts, the
 * records' sizes and places (layered_sets_file.py header) */
static inline int hfls_header_ok(const uint8_t *h)
{
    return h != 0 && hfls_rd32(h) == HFLS_MAGIC && hfls_rd16(h + 0x04) == HFLS_VERSION &&
           hfls_rd16(h + 0x06) == HFLS_HEADER_SIZE && h[0x1A] == HFLS_SETS && h[0x1B] == HFLS_SETS &&
           hfls_rd16(h + 0x1C) == HFLS_LAYERED_SIZE && hfls_rd16(h + 0x1E) == HFLS_COMBINED_SIZE &&
           hfls_rd16(h + 0x24) == HFLS_LAYERED_AT && hfls_rd16(h + 0x26) == HFLS_COMBINED_AT;
}

/* 1 when the header is the format's and names the hunter `identity` (HFLS_IDENTITY_SIZE bytes) in `slot` (1-3);
 * the CRC is not looked at (layered_sets_file.py owned_by) */
static inline int hfls_owned(const uint8_t *h, const uint8_t *identity, uint32_t slot)
{
    uint32_t i;
    if (!hfls_header_ok(h) || h[HFLS_SLOT_AT] != slot)
        return 0;
    for (i = 0; i < HFLS_IDENTITY_SIZE; i++)
        if (h[HFLS_IDENTITY_AT + i] != identity[i])
            return 0;
    return 1;
}

/* CRC32 of a whole file's bytes past the header */
static inline uint32_t hfls_body_crc(const uint8_t *file)
{
    return hfls_crc32(0, file + HFLS_HEADER_SIZE, HFLS_FILE_SIZE - HFLS_HEADER_SIZE);
}

/* 1 when a whole file (HFLS_FILE_SIZE bytes) is the format's and its CRC holds: a torn file fails */
static inline int hfls_valid(const uint8_t *file)
{
    return hfls_header_ok(file) && hfls_rd32(file + HFLS_CRC_AT) == hfls_body_crc(file);
}

/* The files to try for the hunter `identity` in `slot` (1-3) after a card whose equipment sets' tag is `tag`, given
 * the two files' headers (0: no file, or one that could not be read): in out[0..n), 0 for `a` and 1 for `b`, the one
 * whose tag is `tag` first, else the newer; a tie keeps `a` first. Only headers naming the hunter count. Returns n
 * (layered_sets_file.py order) */
static inline int hfls_order(const uint8_t *a, const uint8_t *b, const uint8_t *identity, uint32_t slot, uint32_t tag,
                             int out[2])
{
    int own_a = a != 0 && hfls_owned(a, identity, slot), own_b = b != 0 && hfls_owned(b, identity, slot);
    int b_first;
    if (!own_a && !own_b)
        return 0;
    if (own_a != own_b) {
        out[0] = own_a ? 0 : 1;
        return 1;
    }
    if ((hfls_rd32(a + HFLS_TAG_AT) == tag) != (hfls_rd32(b + HFLS_TAG_AT) == tag))
        b_first = hfls_rd32(b + HFLS_TAG_AT) == tag;
    else
        b_first = hfls_rd32(b + HFLS_GENERATION_AT) > hfls_rd32(a + HFLS_GENERATION_AT);
    out[0] = b_first;
    out[1] = !b_first;
    return 2;
}

#endif
