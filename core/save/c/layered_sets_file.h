/* Layered Sets and Combined Sets' file: one pair
 * of alternating files per hunter slot, hfsetNa / hfsetNb (N = 1-3), HFLS_FILE_SIZE bytes each, in the extdata the game
 * plays on. The game writes one at each card save and reads the pair at each card load; the PC program and the 3DS
 * launcher read the same format (core/save/layered_sets_file.py).
 *
 * Little endian, every field at a fixed place; a later build adds fields only in the spare room and keeps the version.
 * Freestanding: types and constants only. */

#ifndef HEAVENFALL_LAYERED_SETS_FILE_H
#define HEAVENFALL_LAYERED_SETS_FILE_H

#include <stdint.h>

#define HFLS_MAGIC          0x534C4648u     /* "HFLS" */
#define HFLS_VERSION        1
#define HFLS_FILE_SIZE      0x2000
#define HFLS_HEADER_SIZE    0x40
#define HFLS_SETS           40              /* layered sets, and combined sets */
#define HFLS_NAME_UNITS     14              /* UTF-16 units: an equipment set's name field (0x1C bytes) */
#define HFLS_IDENTITY_SIZE  8
#define HFLS_LAYERED_AT     0x40
#define HFLS_LAYERED_SIZE   0x40
#define HFLS_COMBINED_AT    0xA40
#define HFLS_COMBINED_SIZE  0x20
#define HFLS_SPARE_AT       0xF40
#define HFLS_REGISTERED     1               /* flags bit 0 */
#define HFLS_NO_SET         0xFF            /* a combined set's index of none */

struct hfls_header {
    uint32_t magic;                 /* +0x00 HFLS_MAGIC */
    uint16_t version;               /* +0x04 HFLS_VERSION */
    uint16_t header_size;           /* +0x06 HFLS_HEADER_SIZE */
    uint32_t generation;            /* +0x08 the newer of the pair is the higher */
    uint32_t crc;                   /* +0x0C CRC32 of bytes [HFLS_HEADER_SIZE, HFLS_FILE_SIZE) */
    uint8_t identity[HFLS_IDENTITY_SIZE];   /* +0x10 the hunter's identity (the card's +0x10) */
    uint8_t slot;                   /* +0x18 1-3 */
    uint8_t zero19;
    uint8_t layered_count;          /* +0x1A HFLS_SETS */
    uint8_t combined_count;         /* +0x1B HFLS_SETS */
    uint16_t layered_size;          /* +0x1C HFLS_LAYERED_SIZE */
    uint16_t combined_size;         /* +0x1E HFLS_COMBINED_SIZE */
    uint32_t tag;                   /* +0x20 CRC32 of the card's 40 equipment set records when this file was written */
    uint16_t layered_at;            /* +0x24 HFLS_LAYERED_AT */
    uint16_t combined_at;           /* +0x26 HFLS_COMBINED_AT */
    uint8_t reserved[0x18];         /* +0x28 zero */
};

/* A Layered Set: what the hunter wore when it was registered (layered_state's fields, docs/equipment/
 * layered_equipment.md, "layered_state"). All zero: not registered. */
struct hfls_layered {
    uint8_t flags;                  /* +0x00 HFLS_REGISTERED */
    uint8_t weapon_class;           /* +0x01 the worn weapon's equipment type (7-20); 0 none */
    uint16_t armor[5][2];           /* +0x02 layered_state.armor: [part type - 1][0 male, 1 female]; 0 no look */
    uint16_t weapon_look;           /* +0x16 that class's look (layered_state.weapon[class - 7]); 0 no look */
    uint16_t dye[5];                /* +0x18 layered_state.dye: 0 own colour, else RGB565 (1 black) */
    uint16_t name[HFLS_NAME_UNITS]; /* +0x22 UTF-16 */
    uint16_t zero3e;
};

/* A Combined Set: one equipment set (the game's index, 0-39) and one layered set (0-39). All zero: not registered. */
struct hfls_combined {
    uint8_t flags;                  /* +0x00 HFLS_REGISTERED */
    uint8_t equipment;              /* +0x01 the equipment set's index; HFLS_NO_SET none */
    uint8_t layered;                /* +0x02 the layered set's index; HFLS_NO_SET none */
    uint8_t zero03;
    uint16_t name[HFLS_NAME_UNITS]; /* +0x04 UTF-16 */
};

struct hfls_image {
    struct hfls_header header;
    struct hfls_layered layered[HFLS_SETS];
    struct hfls_combined combined[HFLS_SETS];
    uint8_t spare[HFLS_FILE_SIZE - HFLS_SPARE_AT];
};

_Static_assert(sizeof(struct hfls_header) == HFLS_HEADER_SIZE, "hfls_header");
_Static_assert(sizeof(struct hfls_layered) == HFLS_LAYERED_SIZE, "hfls_layered");
_Static_assert(sizeof(struct hfls_combined) == HFLS_COMBINED_SIZE, "hfls_combined");
_Static_assert(sizeof(struct hfls_image) == HFLS_FILE_SIZE, "hfls_image");
_Static_assert(HFLS_LAYERED_AT + HFLS_SETS * HFLS_LAYERED_SIZE == HFLS_COMBINED_AT, "layered sets' end");
_Static_assert(HFLS_COMBINED_AT + HFLS_SETS * HFLS_COMBINED_SIZE == HFLS_SPARE_AT, "combined sets' end");

#endif
