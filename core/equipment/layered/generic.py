"""The generic materials of Layered Gear (curated/layered_prices.json `generic`): what a look of no monster asks. A look
of no monster never asks a monster's material; it asks materials that
fit it, a metal look ores, a bone look bones, from several of each kind and rank so that looks of one kind ask
different ones.

* `kinds`: kind -> its items of low, high and G rank (English names, each an item a player holds at that rank).
* A look's kind: the first kind among the items its own recipe asks (`kinds`, and `rank_up.items` of the same file),
  else the first of `words` (an English word -> its kind) in the names of its pieces, else `default`.
* A look asks the item its recipe already asks when it is of its kind and rank; else one of its kind's items of its
  rank picked by its key (a stable hash), so the choice never changes between builds. A second material is its kind's
  `partner` kind's, `units` of each when the look asks no material of its own (a relic, a recipe of tickets only).
"""

from __future__ import annotations

import re
import zlib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

RANKS = 3


class GenericError(ValueError):
    pass


@dataclass(frozen=True)
class Generic:
    kinds: Mapping[str, tuple[tuple[int, ...], ...]]   # kind -> (low, high, G) item ids
    item_kind: Mapping[int, str]                       # item -> its kind (`kinds` and rank_up's items)
    words: tuple[tuple[str, str], ...]                 # (lower-case word, kind), in the curated order
    partner: Mapping[str, str]                         # kind -> the kind of a second material
    default: str                                       # the kind of a look nothing else names
    units: tuple[int, int]                             # the units of a made-up first and second material

    def name_kind(self, names: Iterable[str]) -> str | None:
        """The kind the first word of `words` found in `names` (whole words, any case) gives, or None."""
        found = [set(re.findall(r"[a-z]+", name.lower())) for name in names if name]
        return next((kind for word, kind in self.words if any(word in words for words in found)), None)

    def look_kind(self, materials: Iterable[Sequence], names: Iterable[str] = ()) -> str:
        """A look's kind: its recipe's first item of a kind, else its names' word, else the default."""
        for item, *_ in materials:
            if isinstance(item, int) and item in self.item_kind:
                return self.item_kind[item]
        return self.name_kind(names) or self.default

    def pick(self, kind: str, rank: int, key: str, avoid: Iterable[int] = ()) -> int | None:
        """An item of `kind` at `rank` (1-3) for the look `key`, none of `avoid`: picked by the key's hash."""
        avoid = set(avoid)
        items = [item for item in self.kinds.get(kind, ((),) * RANKS)[rank - 1] if item not in avoid]
        return items[zlib.crc32(f"{kind}:{key}".encode()) % len(items)] if items else None

    def made(self, kind: str, rank: int, key: str) -> list[list[int]]:
        """The two materials a look of `kind` at `rank` that asks none of its own asks: its kind's and its partner's."""
        first = self.pick(kind, rank, key)
        out = [] if first is None else [[first, self.units[0]]]
        second = self.pick(self.partner.get(kind, self.default), rank, key, [first] if first is not None else [])
        if second is not None:
            out.append([second, self.units[1]])
        return out


def parse_generic(raw: Mapping, items: Mapping[str, int], rank_up_items: Mapping[str, str] | None = None) -> Generic:
    """The curated `generic` with its names resolved (`items`: lower-case English name -> id of the items a player
    holds, xx_prices.mh4u_items; `rank_up_items`: rank_up.items, name -> kind). GenericError on a name that is no such
    item, a kind without three ranks or an empty rank, or a partner, word or default of no kind."""
    def item(name: str, where: str) -> int:
        if name.lower() not in items:
            raise GenericError(f"generic {where}: {name!r} is no item a player can hold")
        return items[name.lower()]

    kinds: dict[str, tuple[tuple[int, ...], ...]] = {}
    for kind, ranks in raw["kinds"].items():
        if not isinstance(ranks, list) or len(ranks) != RANKS or not all(ranks):
            raise GenericError(f"generic kinds.{kind}: three ranks, each with one item or more")
        kinds[kind] = tuple(tuple(item(name, f"kinds.{kind}") for name in names) for names in ranks)
    item_kind = {item(name, "rank_up.items"): kind for name, kind in (rank_up_items or {}).items() if kind in kinds}
    item_kind.update({i: kind for kind, ranks in kinds.items() for names in ranks for i in names})
    named = [*raw["partner"].items(), *raw["words"].items(), ("default", raw["default"])]
    for name, kind in named:
        if kind not in kinds or (name in raw["partner"] and name not in kinds):
            raise GenericError(f"generic: {name!r} -> {kind!r}, a kind of `kinds`")
    units = tuple(raw["units"])
    if len(units) != 2 or not all(isinstance(u, int) and u > 0 for u in units):
        raise GenericError("generic units: two counts above 0")
    return Generic(kinds, item_kind, tuple((word.lower(), kind) for word, kind in raw["words"].items()),
                   dict(raw["partner"]), raw["default"], units)       # type: ignore[arg-type]
