"""The marked quests (curated/key_quests.json): the key quests, which the rank's urgent
quest needs (a red star), and the quests whose clearing opens other quests (a green star).

Quest ids are the game's and the randomizer never changes them, so these lists serve the Caravan and the Gathering
Hall of every run. The quest list marks the ones not yet cleared (interface/key_quests/layout/key_quests.py,
interface/key_quests/executable/key_quests.py).
"""

import json
from dataclasses import dataclass

from core.game.data.paths import CURATED_DIR

KEY_QUESTS_FILE = CURATED_DIR / "key_quests.json"
HUBS = ("caravan", "hall")
SOURCES = ("wiki", "game", "story")


@dataclass(frozen=True)
class KeyQuest:
    quest_id: int
    title: str
    hub: str            # "caravan" or "hall"
    rank: int           # the quest's rank field (Hall: 8-10 are G1-G3)
    sources: tuple[str, ...]


@dataclass(frozen=True)
class Unlocker:
    quest_id: int
    title: str
    hub: str
    rank: int
    opens: tuple[int, ...]      # the quests its clearing opens


def _read() -> dict:
    return json.loads(KEY_QUESTS_FILE.read_text(encoding="utf-8"))


def load_key_quests() -> dict[int, KeyQuest]:
    """Quest id -> key quest (a red star), in id order."""
    records = _read()["quests"]
    return {int(key): KeyQuest(int(key), r["title"], r["hub"], r["rank"], tuple(r["sources"]))
            for key, r in sorted(records.items(), key=lambda item: int(item[0]))}


def load_unlockers() -> dict[int, Unlocker]:
    """Quest id -> a quest that opens others and the urgent quest does not need (a green star), in id order."""
    records = _read()["unlockers"]
    return {int(key): Unlocker(int(key), r["title"], r["hub"], r["rank"], tuple(r["opens"]))
            for key, r in sorted(records.items(), key=lambda item: int(item[0]))}


def key_quest_ids() -> tuple[int, ...]:
    return tuple(load_key_quests())


def mark_kinds() -> dict[int, str]:
    """Quest id -> the star it gets: "key" (red) or "unlock" (green)."""
    return {**{quest: "unlock" for quest in load_unlockers()}, **{quest: "key" for quest in load_key_quests()}}
