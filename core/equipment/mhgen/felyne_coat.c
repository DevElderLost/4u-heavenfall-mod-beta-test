/* The cat's own coat and fur colour on the skin patch of an MH XX piece, as MH XX gives them
 * (core/equipment/mhgen/felyne_pack.py,
 * patch_coats).
 *
 * MH XX draws the skin patch of a Felyne piece (its one material of group 2) with a placeholder, the first coat's
 * texture `otomo\mod\common\o_skin000_BM`; once a piece's model is set up, that material takes the albedo texture of
 * the cat's coat (MH XX's FUN_00261940) and the cat's first colour (FUN_0026045c). A converted piece that keeps its
 * patch carries the six coats' textures and its material list names them (felyne_face.carry_coats): MH4U's coat
 * byte n is MH XX's skin n, `otomo\mod\common\o_skin00<n>_BM`.
 *
 * felyne_coat(model, coat, colour): each group-2 material of the model instance whose albedo texture is one of the
 * coats' takes coat `coat`'s, through the game's own setter (FUN_00636a5c: the references and the GPU word), and the
 * model drops its cached display lists (FUN_001a64c0) when one changed; then its group-2 materials take `colour`
 * (FUN_00b05ae4, the game's colouring of a model's group, as it colours the base cat's group 2 with the same colour).
 * A model whose material list lacks one of the six (MH4U's own pieces, a piece whose patch is hidden) is left alone.
 * Each cat's model instance has materials of its own (uModel::setModel clones the resource's), so two cats wearing one
 * piece each show their own coat.
 *
 * Where (the hooks, felyne_pack.COAT_*):
 * - a lobby cat (the village, the Gathering Hall, the previews, the select screens): every call of FUN_006973d0(manager,
 *   actor, part, colour), the game's colouring of a lobby cat, every frame. felyne_coat_lobby makes the call, then
 *   dresses the body and the helm of the actor's pieces with no load pending (no model asked for: the loader
 *   FUN_00698968 clears the request once it has attached the model, and a new one waits until then).
 * - a quest cat: both calls of FUN_00972e78(cat), its colouring (at its setup and every frame). felyne_coat_quest
 *   makes the call, then dresses its body and helm.
 * - a cutscene cat: FUN_001a0ab8's `mov r3, r5` before the FUN_006997c4 of its helm and of its body (felyne_coat.s),
 *   r5 the cat's record, the helm's model in r6, the body's in r1: felyne_coat_record.
 */
typedef unsigned int u32;
typedef unsigned char u8;

#define MODEL_RESOURCE 0xF0         /* uModel: its rModel */
#define MODEL_MATERIALS 0xF4        /* its own materials (the resource's, cloned) */
#define MODEL_MATERIAL_COUNT 0xF8
#define RESOURCE_MATERIALS 0x208    /* rModel: its rMaterial, the piece's own material list */
#define MATERIALS_IMAGE 0x64        /* rMaterial: the MRL as loaded */
#define IMAGE_TEXTURE_COUNT 0x0C
#define IMAGE_TEXTURES 0x14         /* the texture records */
#define TEXTURE_RECORD 0x4C         /* +0 the type, +4 the rTexture (null until loaded), +0x0c the path */
#define RECORD_TEXTURE 0x04
#define RECORD_PATH 0x0C
#define TEXTURE_TYPE 0x241F5DEBu    /* rTexture */
#define TEXTURE_OBJECT 0xD0         /* rTexture: its texture object (a block of its own), a material's texture */
#define MATERIAL_INFO 0x18          /* bits 22-29 the material's group */
#define GROUP_SHIFT 22
#define GROUP_MASK 0xFFu
#define GROUP_FUR 2                 /* the skin patch's group, the base cat's fur */
#define ALBEDO_MAP 0xCD06F1A0u      /* tAlbedoMap: its name's hash and its record (416) in the shader package */
#define COATS 6                     /* MH4U's coat bytes 0-5 */
#define LOBBY_STATUS 0xE2C          /* a lobby cat: its status, whose +0x160 are its pieces */
#define STATUS_PIECES 0x160
#define PIECES_MODELS 0xE8          /* the pieces: + 4 part the model of part 0 (body) and 1 (head) */
#define PIECES_ASKED 0x13C          /* + 4 part: the model asked for, NONE once the loader has attached it */
#define NONE 0xFFFFFFFFu
#define PIECE_PARTS 2               /* the body and the helm: parts 0 and 1 */
#define CAT_PARTS 0xE28             /* a quest cat: its parts */
#define PARTS_MODEL 0x340           /* part i's model (embedded): + PARTS_STRIDE i, body then head */
#define PARTS_STRIDE 0xE28
#define PARTS_COLOUR 0x2DDC         /* the cat's first colour (the fur) */
#define PARTS_COAT 0x2DE4
#define RECORD_COLOUR 0x20          /* a cat's record (the pieces' copy of it too) */
#define RECORD_COAT 0x28

#define AT(base, offset, type) (*(type *)((base) + (offset)))

static const char coat_path[] = "otomo\\mod\\common\\o_skin00";   /* then the coat's digit and coat_end */
static const char coat_end[] = "_BM";

u32 material_texture(const u8 *material, u32 name);                 /* FUN_00cfb540 */
u32 material_set_texture(u8 *material, u32 name, u32 texture);      /* FUN_00636a5c */
void model_materials_changed(u8 *model);                            /* FUN_001a64c0: drops the display lists */
void model_colour(u8 *model, const u32 *rgba, u32 group);           /* FUN_00b05ae4 */
void felyne_lobby_colour(u32 manager, u8 *actor, u32 part, u32 colour);   /* FUN_006973d0 */
void felyne_quest_colour(u8 *cat);                                  /* FUN_00972e78 */

/* The coat a texture record's path names (`coat_path`, a digit below COATS, `coat_end`), or -1. */
static int coat_of(const char *path)
{
    u32 i, n;

    for (i = 0; i < sizeof coat_path - 1; i++)
        if (path[i] != coat_path[i])
            return -1;
    if (path[i] < '0' || path[i] >= '0' + COATS)
        return -1;
    for (n = 0; n < sizeof coat_end; n++)            /* the terminating zero too */
        if (path[i + 1 + n] != coat_end[n])
            return -1;
    return path[i] - '0';
}

/* The texture object of each coat in the material list of model `model`'s resource; 1 if it names all of them. */
static int coat_textures(const u8 *model, u32 *coats)
{
    const u8 *resource = AT(model, MODEL_RESOURCE, const u8 *), *list, *image, *records;
    u32 count, i, found = 0;

    if (!resource || !(list = AT(resource, RESOURCE_MATERIALS, const u8 *))
            || !(image = AT(list, MATERIALS_IMAGE, const u8 *)) || !(records = AT(image, IMAGE_TEXTURES, const u8 *)))
        return 0;
    count = AT(image, IMAGE_TEXTURE_COUNT, u32);
    for (i = 0; i < count; i++) {
        const u8 *record = records + i * TEXTURE_RECORD;
        const u8 *texture = AT(record, RECORD_TEXTURE, const u8 *);
        int coat;

        if (AT(record, 0, u32) != TEXTURE_TYPE || !texture || !AT(texture, TEXTURE_OBJECT, u32))
            continue;
        coat = coat_of((const char *)record + RECORD_PATH);
        if (coat >= 0) {
            coats[coat] = AT(texture, TEXTURE_OBJECT, u32);
            found |= 1u << coat;
        }
    }
    return found == (1u << COATS) - 1;
}

static int is_coat(u32 texture, const u32 *coats)
{
    u32 i;

    for (i = 0; i < COATS; i++)
        if (texture == coats[i])
            return 1;
    return 0;
}

/* Model instance `model` shows coat `coat` and colour `colour` on its skin patch. */
void felyne_coat(u8 *model, u32 coat, u32 colour)
{
    u32 coats[COATS], count, i, changed = 0;
    u8 **materials;

    if (!model || coat >= COATS || !(materials = AT(model, MODEL_MATERIALS, u8 **))
            || !(count = AT(model, MODEL_MATERIAL_COUNT, u32)) || !coat_textures(model, coats))
        return;
    for (i = 0; i < count; i++) {
        u8 *material = materials[i];
        u32 texture;

        if (!material || (AT(material, MATERIAL_INFO, u32) >> GROUP_SHIFT & GROUP_MASK) != GROUP_FUR)
            continue;
        texture = material_texture(material, ALBEDO_MAP);
        if (texture != coats[coat] && is_coat(texture, coats))
            changed |= material_set_texture(material, ALBEDO_MAP, coats[coat]);
    }
    if (changed)
        model_materials_changed(model);
    model_colour(model, &colour, GROUP_FUR);
}

/* A cat's record (a cutscene's) dresses model `model`. */
void felyne_coat_record(u8 *model, const u8 *record)
{
    if (record)
        felyne_coat(model, record[RECORD_COAT], AT(record, RECORD_COLOUR, u32));
}

/* FUN_006973d0(manager, actor, part, colour), a lobby cat's colouring: the game's, then its pieces' patches. */
void felyne_coat_lobby(u32 manager, u8 *actor, u32 part, u32 colour)
{
    const u8 *status, *pieces;
    u32 i;

    felyne_lobby_colour(manager, actor, part, colour);
    if (!actor || !(status = AT(actor, LOBBY_STATUS, const u8 *)) || !(pieces = AT(status, STATUS_PIECES, const u8 *)))
        return;
    for (i = 0; i < PIECE_PARTS; i++)
        if (AT(pieces, PIECES_ASKED + 4 * i, u32) == NONE)
            felyne_coat_record(AT(pieces, PIECES_MODELS + 4 * i, u8 *), pieces);
}

/* FUN_00972e78(cat), a quest cat's colouring: the game's, then its pieces' patches. */
void felyne_coat_quest(u8 *cat)
{
    u8 *parts;
    u32 i;

    felyne_quest_colour(cat);
    if (!cat || !(parts = AT(cat, CAT_PARTS, u8 *)))
        return;
    for (i = 0; i < PIECE_PARTS; i++)
        felyne_coat(parts + PARTS_MODEL + PARTS_STRIDE * i, parts[PARTS_COAT], AT(parts, PARTS_COLOUR, u32));
}
