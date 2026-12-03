/* Layered Gear's owned zone: the fix of a zone of format 1 (B304). The twin of core/equipment/layered/owned_zone.py
`fix`: the same rules, the same bytes
 * (tests/equipment/layered/test_owned_zone.py). Every build up to 0.3.0 kept the tables at their places of layout A and
 * wrote format 1; 0.3.1 moved them (layout B) and wrote format 1 too; a build since keeps layout A (owned_fixed_bits)
 * and writes format 2, which 0.3.1's purchase or a join with a zone of format 1 turns to 1 again. A bit whose two
 * meanings are the same stays; else a meaning that is no look is dropped, and when both are looks both are kept. */
#ifndef HEAVENFALL_OWNED_ZONE_H
#define HEAVENFALL_OWNED_ZONE_H

#include <stdint.h>
#include "owned_zone_tables.h"

/* The (table, model) the region's `bit` means in `layout` (owned_fixed_bits, owned_written_b); 0 past its tables. */
static int owned_meaning(const uint16_t *layout, uint32_t bit, uint32_t *table, uint32_t *model)
{
    uint32_t start = 0;
    for (uint32_t t = 0; t < OWNED_TABLES; t++) {
        if (bit < start + layout[t]) {
            *table = t;
            *model = bit - start;
            return 1;
        }
        start += layout[t];
    }
    return 0;
}

/* The region's bit of `model` of `table` in the layout kept since 0.3.1 (owned_fixed_bits); -1 past its table. */
static int32_t owned_place(uint32_t table, uint32_t model)
{
    uint32_t start = 0;
    for (uint32_t t = 0; t < table; t++)
        start += owned_fixed_bits[t];
    return model < owned_fixed_bits[table] ? (int32_t)(start + model) : -1;
}

static uint32_t owned_bit(const uint8_t *data, uint32_t bit)
{
    return data[bit >> 3] >> (bit & 7) & 1u;
}

/* `zone` (the whole owned zone) fixed in place to format 2 when `mode` asks for it and its format byte is 1. `valid_a`,
 * `valid_b`: owned_valid_a and owned_valid_b (MH4U), or 0 when every meaning counts as a look (MH4G). 1 when it fixed
 * the zone. */
static int owned_zone_fix(uint8_t *zone, uint32_t mode, const uint8_t *valid_a, const uint8_t *valid_b)
{
    uint8_t region[OWNED_REGION_BYTES];
    uint8_t *out = zone + OWNED_WEAPONS_AT;
    if (mode == OWNED_MODE_NONE || zone[OWNED_FORMAT_AT] != OWNED_FORMAT_WRITTEN)
        return 0;
    for (uint32_t i = 0; i < OWNED_REGION_BYTES; i++) {
        region[i] = out[i];
        out[i] = 0;
    }
    for (uint32_t p = 0; p < OWNED_REGION_BYTES * 8; p++) {
        uint32_t ta = 0, ma = 0, tb = 0, mb = 0;
        int32_t at_a, at_b, first, second = -1;
        int has_a, has_b, ok_a, ok_b;
        if (!owned_bit(region, p))
            continue;
        has_a = owned_meaning(owned_fixed_bits, p, &ta, &ma);
        has_b = owned_meaning(owned_written_b, p, &tb, &mb);
        at_a = has_a ? owned_place(ta, ma) : -1;
        at_b = has_b ? owned_place(tb, mb) : -1;
        if (has_a && has_b && ta == tb && ma == mb) {
            first = at_a;
        } else {
            ok_a = has_a && (!valid_a || owned_bit(valid_a, p));
            ok_b = at_b >= 0 && (!valid_b || owned_bit(valid_b, p));
            if (ok_a && ok_b) {
                first = at_a;
                second = at_b;
            } else if (ok_a) {
                first = at_a;
            } else if (ok_b) {
                first = at_b;
            } else {
                first = has_a ? at_a : at_b;
            }
        }
        if (first >= 0)
            out[first >> 3] |= (uint8_t)(1u << (first & 7));
        if (second >= 0)
            out[second >> 3] |= (uint8_t)(1u << (second & 7));
    }
    zone[OWNED_FORMAT_AT] = OWNED_FORMAT_FIXED;
    return 1;
}

#endif /* HEAVENFALL_OWNED_ZONE_H */
