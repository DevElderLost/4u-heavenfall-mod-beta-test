/* Layered Gear's search: what a query finds in a text, with no game
 * call and no library, so that the town block (layered_forge.c) and the host driver of the tests
 * (tests/equipment/layered/search_driver.c) build the very same code.
 *
 * A query is the keyboard's text cut into words at its spaces. A word and a text are compared folded: letters in one
 * case and without their accents, full-width letters and digits as ASCII, katakana as hiragana, and no spaces, signs or
 * the game's icon glyphs ("Kut-Ku" is "kutku"). A word is found anywhere in a text (a piece of a word counts) with at
 * most the typos its folded length allows (the curated table: a typo is a unit wrong, missing or extra), by Myers'
 * bit-parallel edit distance in Sellers' search form: every word of the query in one 32-bit vector, O(text).
 *
 * Every word of a query shares one table of masks (a bit per folded unit of the whole query): `ascii` for the units
 * below 0x80, the few others in a list. A text's answer is 2 bits a word (SEARCH_WORDS of them in a u16): the fewest
 * typos it was found with, SEARCH_NONE where it was not found within the word's typos. */
#ifndef HEAVENFALL_LAYERED_SEARCH_H
#define HEAVENFALL_LAYERED_SEARCH_H

#include <stdint.h>

/* The matching's hot code, ARM on the console: Thumb-1 has 8 registers for its masks and no shifted operands (a search
   cost about 2.5 times the instructions). The host driver builds it as it is. */
#if defined(__arm__) && defined(__thumb__)
#define SEARCH_HOT __attribute__((target("arm")))
#else
#define SEARCH_HOT
#endif
#define SEARCH_CALLED __attribute__((noinline))   /* inlined into a Thumb caller, ARM code would be Thumb again */

#define SEARCH_CHARS 28         /* the game's keyboard (FUN_002b5788 type 1): its longest text */
#define SEARCH_WORDS 8           /* the words a query keeps: 2 bits each in an answer */
#define SEARCH_UNITS 32          /* the folded query's units: one bit each in the masks */
#define SEARCH_NONE 3u           /* a word's part of an answer: not found */
#define SEARCH_MISSED 0xFFFFu    /* the answer of a text where no word was found */
#define SEARCH_ASCII 0x80

struct search_query {
    uint8_t words, units, others, pad;
    uint8_t start[SEARCH_WORDS], length[SEARCH_WORDS], typos[SEARCH_WORDS];
    uint16_t other_unit[SEARCH_UNITS];       /* the folded units of 0x80 and above, */
    uint32_t other_mask[SEARCH_UNITS];       /* with their masks */
    uint32_t ascii[SEARCH_ASCII];            /* the mask of each unit below 0x80 */
};

/* Half-width katakana U+FF66-U+FF9D as hiragana (U+FF70, the long sound mark, as U+30FC). */
static const uint16_t search_half_kana[0xFF9D - 0xFF66 + 1] = {
    0x3092, 0x3041, 0x3043, 0x3045, 0x3047, 0x3049, 0x3083, 0x3085, 0x3087, 0x3063, 0x30FC, 0x3042, 0x3044, 0x3046,
    0x3048, 0x304A, 0x304B, 0x304D, 0x304F, 0x3051, 0x3053, 0x3055, 0x3057, 0x3059, 0x305B, 0x305D, 0x305F, 0x3061,
    0x3064, 0x3066, 0x3068, 0x306A, 0x306B, 0x306C, 0x306D, 0x306E, 0x306F, 0x3072, 0x3075, 0x3078, 0x307B, 0x307E,
    0x307F, 0x3080, 0x3081, 0x3082, 0x3084, 0x3086, 0x3088, 0x3089, 0x308A, 0x308B, 0x308C, 0x308D, 0x308F, 0x3093,
};

/* Latin-1's letters U+00C0-U+00FF: their letter without its accent; 0 for the two signs (multiplication, division);
   the three that fold into two letters (Æ, ß, Þ and their small ones) are search_fold's. */
static const char search_latin[0x40 + 1] ="aaaaaaaceeeeiiiidnooooo\0ouuuuyts" "aaaaaaaceeeeiiiidnooooo\0ouuuuyty";

/* `c` folded into `out`: how many units, 0 for no letter or digit (spaces, signs, line ends, the icon glyphs). */
SEARCH_HOT static uint32_t search_fold(uint32_t c, uint16_t *out)
{
    if (c >= 'A' && c <= 'Z')
        c += 'a' - 'A';
    else if (c >= 0xFF10 && c <= 0xFF19)
        c = c - 0xFF10 + '0';
    else if (c >= 0xFF21 && c <= 0xFF3A)
        c = c - 0xFF21 + 'a';
    else if (c >= 0xFF41 && c <= 0xFF5A)
        c = c - 0xFF41 + 'a';
    if (c < SEARCH_ASCII) {
        if ((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9')) {
            out[0] = (uint16_t)c;
            return 1;
        }
        return 0;
    }
    if (c < 0xC0)
        return 0;
    if (c <= 0xFF) {
        if (c == 0xC6 || c == 0xE6 || c == 0xDF || c == 0xDE || c == 0xFE) {   /* æ, ß, þ: two letters */
            out[0] = c == 0xDF ? 's' : c == 0xDE || c == 0xFE ? 't' : 'a';
            out[1] = c == 0xDF ? 's' : c == 0xDE || c == 0xFE ? 'h' : 'e';
            return 2;
        }
        if (!search_latin[c - 0xC0])
            return 0;
        out[0] = (uint16_t)search_latin[c - 0xC0];
        return 1;
    }
    if (c == 0x152 || c == 0x153) {          /* œ */
        out[0] = 'o';
        out[1] = 'e';
        return 2;
    }
    if (c == 0x178) {
        out[0] = 'y';
        return 1;
    }
    if ((c >= 0x2000 && c <= 0x206F) || (c >= 0x3000 && c <= 0x303F) || c == 0x30FB || c == 0x309B || c == 0x309C
        || (c >= 0xE000 && c <= 0xF8FF) || (c >= 0xFF00 && c <= 0xFF65) || c >= 0xFF9E)
        return 0;                            /* punctuation, the ideographic space and marks, the icons, the rest of
                                                the full-width signs */
    if (c >= 0x30A1 && c <= 0x30F6)
        c -= 0x60;                           /* katakana as hiragana */
    else if (c >= 0xFF66 && c <= 0xFF9D)
        c = search_half_kana[c - 0xFF66];
    out[0] = (uint16_t)c;
    return 1;
}

static int search_space(uint32_t c)
{
    return c == ' ' || c == 0x3000 || c == '\n' || c == '\r' || c == '\t';
}

/* The mask of folded unit `unit` in the query. */
SEARCH_HOT static uint32_t search_mask(const struct search_query *q, uint32_t unit)
{
    if (unit < SEARCH_ASCII)
        return q->ascii[unit];
    for (uint32_t i = 0; i < q->others; i++)
        if (q->other_unit[i] == unit)
            return q->other_mask[i];
    return 0;
}

static void search_add(struct search_query *q, uint32_t unit, uint32_t bit)
{
    if (unit < SEARCH_ASCII) {
        q->ascii[unit] |= bit;
        return;
    }
    for (uint32_t i = 0; i < q->others; i++)
        if (q->other_unit[i] == unit) {
            q->other_mask[i] |= bit;
            return;
        }
    q->other_unit[q->others] = (uint16_t)unit;     /* a new unit: never more than the query's units */
    q->other_mask[q->others++] = bit;
}

/* `q` from the keyboard's `text` (`count` units at most; a 0 ends it). `typos`: SEARCH_UNITS + 1 bytes, the typos a
   word of each folded length may have (curated; at most 2, and fewer than the length). Returns the words kept: a word
   past SEARCH_WORDS, and a word's units past SEARCH_UNITS for the whole query, are left out. */
static uint32_t search_prepare(struct search_query *q, const uint16_t *text, uint32_t count, const uint8_t *typos)
{
    uint8_t *raw = (uint8_t *)q;
    for (uint32_t i = 0; i < sizeof *q; i++)
        raw[i] = 0;
    int open = 0;
    for (uint32_t i = 0; i < count && text[i]; i++) {
        uint16_t folded[2];
        if (search_space(text[i])) {
            if (open)
                q->words++;
            open = 0;
            continue;
        }
        uint32_t n = search_fold(text[i], folded);
        for (uint32_t k = 0; k < n && q->units < SEARCH_UNITS && q->words < SEARCH_WORDS; k++) {
            if (!open) {
                q->start[q->words] = q->units;
                open = 1;
            }
            search_add(q, folded[k], 1u << q->units);
            q->units++;
            q->length[q->words]++;
        }
    }
    if (open)
        q->words++;
    for (uint32_t w = 0; w < q->words; w++)
        q->typos[w] = typos[q->length[w]];
    for (uint32_t c = 'a'; c <= 'z'; c++)
        q->ascii[c - 'a' + 'A'] = q->ascii[c];   /* a capital's mask is its letter's: ASCII is read unfolded */
    return q->words;
}

/* The ASCII units search_fold keeps (digits and letters), a bit each. */
static const uint32_t search_alnum[SEARCH_ASCII / 32] = {0, 0x03FF0000u, 0x07FFFFFEu, 0x07FFFFFEu};

/* The masks of text unit `c`, folded (search_fold): how many (0 for a sign, a space, an icon). ASCII, most texts'
   every unit, needs no folding: a capital has its letter's mask, a sign none (search_alnum). */
SEARCH_HOT __attribute__((always_inline)) static inline uint32_t search_unit(const struct search_query *q, uint32_t c,
                                                                            uint32_t *masks)
{
    if (c < SEARCH_ASCII) {
        if (!(search_alnum[c >> 5] >> (c & 31) & 1))
            return 0;
        masks[0] = q->ascii[c];
        return 1;
    }
    uint16_t folded[2];
    uint32_t n = search_fold(c, folded);
    for (uint32_t k = 0; k < n; k++)
        masks[k] = search_mask(q, folded[k]);
    return n;
}

/* The bits set in `x`. */
SEARCH_HOT __attribute__((always_inline)) static inline uint32_t search_bits(uint32_t x)
{
    x = x - (x >> 1 & 0x55555555u);
    x = (x & 0x33333333u) + (x >> 2 & 0x33333333u);
    x = (x + (x >> 4)) & 0x0F0F0F0Fu;
    return x * 0x01010101u >> 24;
}

/* The answer of `text` (`count` units at most; a 0 ends it) to `q`.
   First the query's units the text has at all: a word found with t typos has at least its length less t of its units
   in the text (each unit not wrong or missing is one of the text's), so a text short of that for every word is not
   found, and most texts end there. Then every word runs in the same 32-bit vectors, each in its own bits as the
   query's masks hold them (Hyyrö's packing of several patterns): the addition keeps each word's carry inside it (`top`:
   each word's highest bit), and the shifts let nothing into a word's lowest bit (`low`), as Sellers' search form
   wants. A word's score moves with its highest bit; only the words whose score moved are visited (`watch`: those
   that may still find fewer typos). When every word left has no typo allowed, each only needs to be found as it is:
   shift-and, in the same packing, instead (`exact`: those not found yet). A text ends once no word is left to look
   for. */
SEARCH_HOT SEARCH_CALLED static uint32_t search_text(const struct search_query *q, const uint16_t *text,
                                                     uint32_t count)
{
    uint32_t score[SEARCH_WORDS], best[SEARCH_WORDS];
    uint8_t word_of[SEARCH_UNITS];               /* the word whose highest bit each bit is */
    uint32_t words = q->words, low = 0, top = 0, seen = 0, watch = 0, exact = 0;
    for (uint32_t i = 0; i < count && text[i]; i++) {
        uint32_t c = text[i], masks[2];
        if (c < SEARCH_ASCII) {
            seen |= q->ascii[c];                 /* a sign's is 0 */
            continue;
        }
        uint32_t n = search_unit(q, c, masks);
        for (uint32_t k = 0; k < n; k++)
            seen |= masks[k];
    }
    for (uint32_t w = 0; w < words; w++) {
        uint32_t m = q->length[w], word = (m >= 32 ? 0xFFFFFFFFu : (1u << m) - 1) << q->start[w];
        uint32_t at = q->start[w] + m - 1, has = search_bits(seen & word);
        score[w] = best[w] = m;
        if (m == 1)
            best[w] = 1 - has;                   /* a unit alone (no typo: fewer than its length) is there or not */
        else if (has + q->typos[w] >= m)
            *(q->typos[w] ? &watch : &exact) |= 1u << at;
        word_of[at] = (uint8_t)w;
        low |= 1u << q->start[w];
        top |= 1u << at;
    }
    if (watch) {                                 /* Myers runs anyway: the exact words ride in it for next to nothing */
        watch |= exact;
        exact = 0;
    }
    uint32_t hits = 0;
    for (uint32_t i = 0; exact && i < count && text[i]; i++) {
        uint32_t masks[2];
        uint32_t n = search_unit(q, text[i], masks);
        for (uint32_t k = 0; k < n; k++) {
            hits = (hits << 1 | low) & masks[k];      /* a word's bit i: its first i + 1 units end here */
            for (uint32_t found = hits & exact; found;) {
                uint32_t bit = 31 - (uint32_t)__builtin_clz(found);
                found &= ~(1u << bit);
                exact &= ~(1u << bit);
                best[word_of[bit]] = 0;
            }
        }
    }
    /* The bits above the query's units are left to fill as they will: nothing there comes down (shifts go up, and so
       do the addition's carries), and no word reads them. */
    uint32_t pv = 0xFFFFFFFFu, mv = 0, inside = ~top, starts = ~low;
    for (uint32_t i = 0; watch && i < count && text[i]; i++) {
        uint32_t masks[2];
        uint32_t n = search_unit(q, text[i], masks);
        for (uint32_t k = 0; k < n; k++) {
            uint32_t eq = masks[k];
            uint32_t xv = eq | mv, a = eq & pv;
            uint32_t sum = ((a & inside) + (pv & inside)) ^ ((a ^ pv) & top);
            uint32_t xh = (sum ^ pv) | eq;
            uint32_t ph = mv | ~(xh | pv);
            uint32_t mh = pv & xh;
            for (uint32_t moved = (ph | mh) & watch; moved;) {
                uint32_t bit = 31 - (uint32_t)__builtin_clz(moved), w = word_of[bit];
                moved &= ~(1u << bit);
                if (ph >> bit & 1) {
                    score[w]++;
                } else if (--score[w] < best[w]) {
                    best[w] = score[w];
                    if (!best[w])
                        watch &= ~(1u << bit);      /* found as it is: nothing to better */
                }
            }
            ph = ph << 1 & starts;
            mh = mh << 1 & starts;
            pv = mh | ~(xv | ph);
            mv = ph & xv;
        }
    }
    uint32_t answer = SEARCH_MISSED;
    for (uint32_t w = 0; w < words; w++)
        if (best[w] <= q->typos[w])
            answer &= ~(SEARCH_NONE << 2 * w) | best[w] << 2 * w;
    return answer;
}

/* A row's fields, from the most telling (its own name) to the least (a material): */
enum { SEARCH_NAME, SEARCH_WEAPONS, SEARCH_MONSTER, SEARCH_MATERIALS };

struct search_row {
    uint32_t best;               /* 2 bits a word: its fewest typos over the fields so far (an answer) */
    uint32_t field;              /* 2 bits a word: the first field it was found in with them */
};

static void search_row_start(struct search_row *row)
{
    row->best = SEARCH_MISSED;
    row->field = 0;
}

/* The answer of one of the row's fields; a field gives a word only by fewer typos than the fields before it. */
static void search_row_add(struct search_row *row, uint32_t answer, uint32_t field)
{
    uint32_t found = ~(answer & answer >> 1) & 0x5555u;     /* a word's low bit where it was found */
    for (uint32_t shift = 0; found >> shift; shift += 2) {  /* up to the last word found */
        uint32_t typos = answer >> shift & 3, best = row->best >> shift & 3;
        if (found >> shift & 1 && typos < best) {
            row->best = (row->best & ~(3u << shift)) | typos << shift;
            row->field = (row->field & ~(3u << shift)) | field << shift;
        }
    }
}

#define SEARCH_KEYS 256          /* a row's key is a byte */
#define SEARCH_NO_KEY 0xFF       /* the key of a row no word found (no key of a found row is it) */

/* The row's place among the results, least first: more words found, then fewer typos (up to 7), then the first field
   a word was found in; SEARCH_NO_KEY when none was. */
static uint32_t search_row_key(const struct search_row *row, uint32_t words)
{
    uint32_t found = 0, typos = 0, field = SEARCH_MATERIALS;
    for (uint32_t w = 0; w < words; w++) {
        uint32_t t = row->best >> 2 * w & 3;
        if (t == SEARCH_NONE)
            continue;
        found++;
        typos += t;
        if ((row->field >> 2 * w & 3) < field)
            field = row->field >> 2 * w & 3;
    }
    if (!found)
        return SEARCH_NO_KEY;
    return (SEARCH_WORDS - found) << 5 | (typos < 7 ? typos : 7) << 2 | field;
}

#endif
