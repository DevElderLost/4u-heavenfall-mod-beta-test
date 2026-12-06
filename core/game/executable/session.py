"""What the patchers of one run write that depends on where the game's code and data sit.

The patchers write into a canonical image: the player's executable laid out as the EUR update's. To map the
result back onto the player's own executable, every word that holds a position must be translated, not copied:
a branch (its offset depends on where it and its target sit) and a pointer to the game's code or data. Our
prelinked blocks carry their relocations in code_space.json; anything else a patcher builds is noted here while a
`recording()` is active. Outside one (tools, most tests) the notes are dropped. The run's pack images live here too
(`Session.packs`): a block of a pack can be placed only inside a recording.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field


@dataclass
class Session:
    """Canonical addresses: `branches` maps a B/BL/BLX written by a patcher to its target; `pointers` are words a
    patcher wrote that hold a canonical address of the game's code or data; `placed` are the blocks written, by name
    and address (their own relocations are in the layout); `version_words` are words in a hole of the player's
    version that the patcher knows the version's own place of: canonical address -> {version key: (the version's
    address, its original word there, the word written)}; `version_data` are words of our own data blocks that
    some versions hold otherwise: canonical address -> {version key: the word}; `version_only` are words of code that
    one version alone has (no canonical place): version key -> {its address: (its original word, the word written)};
    `packs` are the run's pack images, by
    pack name: the blocks of a pack go there, not into the executable (code_space.Layout.place), and the rebase carries
    them as it carries the executable."""
    branches: dict[int, int] = field(default_factory=dict)
    pointers: set[int] = field(default_factory=set)
    placed: dict[str, int] = field(default_factory=dict)
    version_words: dict[int, dict[str, tuple[int, int, int]]] = field(default_factory=dict)
    version_data: dict[int, dict[str, int]] = field(default_factory=dict)
    version_copies: dict[int, int] = field(default_factory=dict)
    version_only: dict[str, dict[int, tuple[int, int]]] = field(default_factory=dict)
    packs: dict[str, bytearray] = field(default_factory=dict)


_current: ContextVar[Session | None] = ContextVar("exefs_session", default=None)


def current() -> Session | None:
    return _current.get()


@contextmanager
def recording(into: Session | None = None) -> Iterator[Session]:
    """Note what the patchers write until the block ends, in `into` (several blocks of one run add to one session)
    or a new session; nested recordings each get their own session."""
    session = Session() if into is None else into
    token = _current.set(session)
    try:
        yield session
    finally:
        _current.reset(token)


def note_branch(at: int, target: int) -> None:
    session = _current.get()
    if session is not None:
        session.branches[at] = target


def note_pointer(at: int) -> None:
    session = _current.get()
    if session is not None:
        session.pointers.add(at)


def note_version_word(at: int, words: dict[str, tuple[int, int, int]]) -> None:
    """The word at canonical `at` lies in a hole of some versions: `words` {version key: (its address there, its
    original word there, the word to write)}; the rebase checks and writes the player's version's."""
    session = _current.get()
    if session is not None:
        session.version_words[at] = dict(words)


def note_version_only(version: str, at: int, old: int, new: int) -> None:
    """The word at `at` of version `version`'s own executable, in code that version alone has (no map pairs it with
    the canonical image: MH4G's own scenes), holds `old`: the rebase of that version checks it and writes `new`; the
    rebase of any other version leaves the note alone."""
    session = _current.get()
    if session is not None:
        session.version_only.setdefault(version, {})[at] = (old, new)


def note_version_data(at: int, words: dict[str, int]) -> None:
    """The word at canonical `at`, in one of our own data blocks, holds `words[version key]` in those versions instead
    of the word the patcher wrote (a layout of the game's data that another version has otherwise, e.g. where the
    save object's data starts: 0x5C in MH4U, 0x58 in MH4G); the rebase writes it at the version's place of `at`."""
    session = _current.get()
    if session is not None:
        session.version_data.setdefault(at, {}).update(words)


def note_version_copy(at: int, source: int) -> None:
    """The word at canonical `at`, in one of our own data blocks, is a copy of the game's word at canonical `source`
    (a table of the game moved into a block, e.g. the Felynes' sound paths: pointers into a version's `.rodata` that
    no map pairs, MH4G's strings sitting at another alignment); the rebase writes the version's own word, as its
    executable holds it at its place of `source`."""
    session = _current.get()
    if session is not None:
        session.version_copies[at] = source


def note_place(name: str, at: int) -> None:
    session = _current.get()
    if session is not None:
        session.placed[name] = at
