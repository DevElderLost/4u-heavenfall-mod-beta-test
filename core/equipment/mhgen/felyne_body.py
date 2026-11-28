"""The base Felyne's own body under a converted body piece.

MH XX draws a cat's bare arms, legs and torso with the body piece's own skin patch, textured with the placeholder
`common\\o_skin000_BM` (XX's first coat, cream with brown paws), which XX swaps for the cat's coat while it runs. MH4U
swaps nothing: its own bodies show the base Felyne's body groups under the armor (the body mask's bits), drawn in the
cat's coat. So a converted body whose patch the base body covers shows those groups (felyne_pack.body_mask) and hides
its patch (show_base, felyne_face.hide_meshes); its surfaces that hug the base body are lifted off it
(felyne_face.lift_off). A helm that hides the eyes does the same with the base head's skin (HEAD_GROUPS); one that
shows them always shows the base head (felyne_face.fit_head).

Which base groups a piece shows is measured once (felyne_body_measure, tools/build/build_felyne_body_skin.py) into
generated/felyne_body_skin.json, which a run reads (load_groups).
"""

import json
import struct
from collections.abc import Collection, Sequence

from core.game.data.paths import GENERATED_DIR
from core.game.data.tuning import tuning
from core.game.files.arc import Arc, parse_arc
from core.equipment.mhgen import convert
from core.equipment.mhgen.felyne_face import (MESH_SIZE, MOD_BONES, MOD_COUNTS, MOD_MESHES, MOD_VERTICES, Sample, Vec,
                                             WorldMesh, hide_meshes, lift_off, material_list, skin_patch_meshes,
                                             triangle_samples, world_meshes)
from core.equipment.mhgen.felyne_skin import BONE_SIZE, MATRICES, ID_TABLE, ROOT, SET_SIZE, SLOTS

GENERATED_PATH = GENERATED_DIR / "felyne_body_skin.json"
# The base model's body groups (data/otomo001..006): bit g of a body mask shows group g (felyne_pack: the head's are
# bits 0, 4, 5 and 8, the ears 11, the tail 12, the eyes 13).
BODY_GROUPS = (1, 2, 3, 6, 7, 9, 10)
HEAD_GROUPS = (0, 4, 5)           # the base head's skin and whiskers (felyne_pack.HEAD_FACE), under a helm
BASE_COATS = range(1, 7)
BONE_PLACE = 0x0C                 # a bone record's rest translation under its parent (three floats)
BODY_LIFTS = tuning("felyne_face", "body_lifts")


# ----- the skeleton the game poses a cat on -------------------------------------------------------------------------


def _bones(mod: bytes) -> tuple[list[int], list[int], list[Vec]]:
    """Per bone of MOD `mod`: its joint id, its parent bone (ROOT: none) and its rest place under the parent."""
    count = struct.unpack_from("<H", mod, MOD_COUNTS)[0]
    at = struct.unpack_from("<I", mod, MOD_BONES)[0]
    records = [at + BONE_SIZE * b for b in range(count)]
    return ([mod[r] for r in records], [mod[r + 1] for r in records],
            [struct.unpack_from("<3f", mod, r + BONE_PLACE) for r in records])


def _world(parents: Sequence[int], places: Sequence[Vec]) -> list[Vec]:
    """Each bone's rest position in the model (the rest rotations are identity: the places add up)."""
    out: list[Vec | None] = [None] * len(parents)

    def of(bone: int) -> Vec:
        if out[bone] is None:
            parent = parents[bone]
            base = (0.0, 0.0, 0.0) if parent == ROOT else of(parent)
            out[bone] = tuple(b + p for b, p in zip(base, places[bone]))
        return out[bone]
    return [of(b) for b in range(len(parents))]


def joint_shifts(base: bytes, body: bytes | None) -> dict[int, Vec]:
    """Per joint id of base model `base`: how far its joint is from where the cat's body piece `body` puts it. The
    game gives the actor every joint of the body but the root (felyne_joints.c) and skins both models with the actor's
    joints, so a base vertex lies in the body's own space moved by its joints' shift: the body's rest position of the
    joint less the base's; a joint the body lacks keeps its parent's shift. `body` None: every shift is zero."""
    ids, parents, places = _bones(base)
    if body is None:
        return {i: (0.0, 0.0, 0.0) for i in ids}
    body_ids, body_parents, body_places = _bones(body)
    base_world, body_world = _world(parents, places), _world(body_parents, body_places)
    where = {joint: bone for bone, joint in enumerate(body_ids)}
    shift: dict[int, Vec] = {}

    def of(bone: int) -> Vec:
        joint = ids[bone]
        if joint not in shift:
            if joint in where:
                shift[joint] = tuple(b - a for a, b in zip(base_world[bone], body_world[where[joint]]))
            else:
                shift[joint] = (0.0, 0.0, 0.0) if parents[bone] == ROOT else of(parents[bone])
        return shift[joint]
    for bone in range(len(ids)):
        of(bone)
    return shift


def _vertex_joints(mod: bytes, mesh: int) -> list[list[tuple[int, int]]]:
    """Per vertex of mesh `mesh` of MOD `mod`: its (joint id, weight) pairs; none for a format without weights."""
    bone_count, _ = struct.unpack_from("<HH", mod, MOD_COUNTS)
    bones, table, vertices = (struct.unpack_from("<I", mod, at)[0] for at in (MOD_BONES, MOD_MESHES, MOD_VERTICES))
    at = table + MESH_SIZE * mesh
    count, stride = struct.unpack_from("<H", mod, at + 2)[0], mod[at + 0x0A]
    base, buffer = struct.unpack_from("<II", mod, at + 0x0C)
    if stride not in SLOTS:
        return [[] for _ in range(count)]
    entry = bones + (BONE_SIZE + MATRICES) * bone_count + ID_TABLE + SET_SIZE * mod[at + 0x25]
    palette = mod[entry + 4:entry + 4 + struct.unpack_from("<I", mod, entry)[0]]
    ids = [mod[bones + BONE_SIZE * b] for b in range(bone_count)]
    out = []
    for k in range(count):
        v = vertices + buffer + stride * (base + k)
        out.append([(ids[palette[mod[v + i]]], mod[v + w]) for i, w in SLOTS[stride] if mod[v + w]])
    return out


def posed_base(base: bytes, body: bytes | None, groups: Collection[int] = BODY_GROUPS) -> list[WorldMesh]:
    """The meshes of base model `base` in `groups`, in the space of body piece `body` (joint_shifts); the others come
    back empty."""
    shift = joint_shifts(base, body)
    meshes = world_meshes(base)
    out = []
    for mesh, (group, points, triangles) in enumerate(meshes):
        if group not in groups:
            out.append((group, [], []))
            continue
        moved = []
        for point, joints in zip(points, _vertex_joints(base, mesh)):
            total = sum(w for _, w in joints)
            if total:
                point = tuple(p + sum(w * shift[j][k] for j, w in joints) / total for k, p in enumerate(point))
            moved.append(point)
        out.append((group, moved, triangles))
    return out


def base_models(m4) -> list[bytes]:
    """The base Felyne's model of each coat MH4U has (`m4`, a RomFS of the game)."""
    paths = [f"data/otomo{coat:03d}.arc" for coat in BASE_COATS]
    return [next(e.data for e in parse_arc(m4.read(path)).entries if e.type_hash == convert.MOD)
            for path in paths if m4.exists(path)]


def body_samples(bases: Sequence[bytes], body: bytes, groups: Collection[int]) -> list[Sample]:
    """Points on the surface of the base body's `groups` of every coat in `bases`, posed in body `body`'s space, each
    with its triangle's unit normal (felyne_face.triangle_samples)."""
    out: list[Sample] = []
    seen: set = set()
    for base in bases:
        for group, points, triangles in posed_base(base, body, groups):
            if group in groups:
                triangle_samples(points, triangles, seen, out)
    return out


# ----- the converted body ---------------------------------------------------------------------------------------------


def show_base(arc: Arc, records: dict[int, str], bases: Sequence[bytes], groups: Collection[int],
              keep: Sequence[Sample] = ()) -> tuple[int, ...]:
    """The converted piece in `arc` (a body, or a helm that hides the eyes) made fit for the base `groups` showing
    under it (`records`: MH4U's shader package's): its skin patch hidden (hide_meshes) and its surfaces that hug those
    groups of every coat in `bases` lifted off them (lift_off; none without `bases`), never onto `keep` (the ears a
    helm shows). Returns the groups the piece shows: `groups`, or none when it has no patch (nothing of the base to
    show then) or `groups` is empty."""
    shown: tuple[int, ...] = ()
    for entry in arc.entries if groups else ():
        mrl = material_list(arc, entry) if entry.type_hash == convert.MOD else None
        patches = skin_patch_meshes(entry.data, mrl.data, records) if mrl is not None else []
        if not patches:
            continue
        entry.data = hide_meshes(entry.data, patches)
        if bases:
            entry.data = lift_off(entry.data, [*body_samples(bases, entry.data, groups), *keep], patches, BODY_LIFTS)
        shown = tuple(sorted(groups))
    return shown


# ----- the generated file --------------------------------------------------------------------------------------------


PARTS = ("bodies", "helms")      # the file's sections


def load_groups(part: str = "bodies", path=GENERATED_PATH) -> dict[int, tuple[int, ...]]:
    """MH XX model folder -> the base groups its body (`part` "bodies") or its helm that hides the eyes ("helms")
    shows (empty: it keeps its patch); {} without the file."""
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {int(folder): tuple(groups) for folder, groups in raw[part].items()}
