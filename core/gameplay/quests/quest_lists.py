"""The quest lists of the update's executable that new quests extend, as facts with no
code: blocks.py sizes its blocks from them, gameplay/quests/new_quests.py patches them."""

# The Caravan's load list (set 0, quest00.arc): u16 ids ending with 0, right before the Hall's (gameplay/caravan_hall/
# adds its quests to the Hall's load)
CARAVAN_LIST = 0xEFCE2C
CARAVAN_LIST_LENGTH = 207
# The Gathering Hall's load list (set 1, quest01.arc): u16 ids ending with 0, and the literal words that point to it
# (FUN_0069af48 loads the set; FUN_006b2280 caches its titles at boot)
HALL_LIST = 0xEFCFCC
HALL_LIST_LENGTH = 301
HALL_LIST_WORDS = (0x69B210, 0x6B26CC)

# The save's quest list: a quest's "cleared" bit is its position in it (u16 ids ending with 0xFFFF; the bits at save
# data + 0xDBF4, 512 of them). Its readers: FUN_00c1bca8 (index), FUN_00c1f170 (set), FUN_00c21e24 (count),
# FUN_00c21fe0 (read)
SAVE_LIST = 0xFCF8D6
SAVE_LIST_LENGTH = 488
SAVE_LIST_WORDS = (0xC1BCE8, 0xC1F1F0, 0xC21ED4, 0xC22068)
RETAIL_BITS = 512
# Positions 512-543 keep their bits in one more word of the save data (core/save/layout.py QUEST_BITS_HIGH), which the
# hooks of gameplay/quests/quest_bits.s address; a position past them would write past that word
HIGH_BITS = 32
SAVE_BITS = RETAIL_BITS + HIGH_BITS

NEW_QUEST_ROOM = SAVE_BITS - SAVE_LIST_LENGTH  # the save's free bits (56): new quests the blocks have room for
