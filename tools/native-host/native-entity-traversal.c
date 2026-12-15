/* Traverse the live native entity trees and retain original entity updates. */
#include <stdint.h>
#include <string.h>

typedef const uint8_t Bytes;
typedef Bytes *(*GetValues)(Bytes *, Bytes *);
typedef void (*RaiseNull)(void);
typedef void (*Update)(Bytes *, Bytes *, Bytes *);

typedef struct {
    Bytes *tree;
    int32_t version;
} VersionProbe;

typedef uint8_t (*MoveNext)(VersionProbe *, Bytes *);

typedef struct {
    size_t virtual_slot;
    size_t direct_update;
} EntityPhase;

static const EntityPhase phases[] = {
    {0x1d8, 0},
    {0x2c8, 0},
    {0, 0x1339f30},
    {0x288, 0},
    {0, 0x134dc20},
    {0x428, 0},
    {0x268, 0},
    {0x428, 0},
    {0x428, 0},
};

static Bytes *image;

static Bytes *read_pointer(Bytes *object, size_t offset) {
    Bytes *value;
    memcpy(&value, object + offset, sizeof(value));
    return value;
}

static int32_t read_int(Bytes *object, size_t offset) {
    int32_t value;
    memcpy(&value, object + offset, sizeof(value));
    return value;
}

__declspec(dllexport) void ba_bind_entity_traversal(Bytes *base) {
    image = base;
#ifdef BA_ENTITY_SCHEDULE
    spawn_skill_initialized = base + 0xe19e41c;
#endif
}

__declspec(dllexport) Bytes *ba_entity_values(Bytes *dictionary, Bytes *method) {
    // EntityCollection inherits SortedDictionary. If the value collection
    // has not been constructed, leave its lazy initialization to the engine.
    if (dictionary && read_pointer(dictionary, 0x18)) {
        Bytes *set = read_pointer(dictionary, 0x20);
        if (set && !read_int(set, 0x20) && !read_pointer(set, 0x10))
            return NULL;
    }

    // Only a proven empty collection yields the new null sentinel.
    // The verified callers originally raise on a null GetValues result.
    Bytes *values = ((GetValues)(image + 0x806f120))(dictionary, method);
    if (!values)
        ((RaiseNull)(image + 0x461ff0))();
    return values;
}

__declspec(dllexport) Bytes *ba_live_entity_values(Bytes *dictionary, Bytes *method, Bytes *battle,
                                                  unsigned phase_index) {
    if (!dictionary || !read_pointer(dictionary, 0x18) ||
        phase_index >= sizeof(phases) / sizeof(phases[0]))
        return ba_entity_values(dictionary, method);
    Bytes *tree = read_pointer(dictionary, 0x20);
    if (!tree)
        return ba_entity_values(dictionary, method);
    Bytes *root = read_pointer(tree, 0x10);
    const int32_t count = read_int(tree, 0x20);
    if (!root && count == 0)
        return NULL;
    const Bytes *klass = read_pointer(tree, 0);
    if (!root || count <= 0 || read_pointer(klass, 0x298) != image + 0x8090210)
        return ba_entity_values(dictionary, method);

    // The recognized TreeSet VersionCheck is a native ret. Preserve the
    // original version comparison before each MoveNext, including the one
    // after the last callback. The live red-black tree has an Int32 count,
    // so its maximum height is below the 64 entries reserved here.
    const EntityPhase phase = phases[phase_index];
    const int32_t version = read_int(tree, 0x24);
    Bytes *pending[64];
    size_t depth = 0;
    do {
        pending[depth++] = root;
        root = read_pointer(root, 0x20);
    } while (root);
    for (;;) {
        if (read_int(tree, 0x24) != version) {
            // Native MoveNext raises from these two fields before using
            // its generic metadata or its boxed iterator's backing stack.
            VersionProbe mismatch = {tree, version};
            ((MoveNext)(image + 0x4d176c0))(&mismatch, NULL);
            return NULL;
        }
        if (!depth)
            return NULL;
        Bytes *node = pending[--depth];
        Bytes *next = read_pointer(node, 0x28);
        // Native MoveNext prepares the successor's left spine before
        // Current is read and the entity callback can mutate the tree.
        while (next) {
            pending[depth++] = next;
            next = read_pointer(next, 0x20);
        }
        Bytes *entity = read_pointer(node, 0x18);
        if (entity) {
            if (phase.direct_update) {
                ((Update)(image + phase.direct_update))(entity, battle, NULL);
            } else {
                const Bytes *type = read_pointer(entity, 0);
                Update update = (Update)read_pointer(type, phase.virtual_slot);
#ifdef BA_ENTITY_SCHEDULE
                if ((Bytes *)update == image + 0x1350d80 && advance_schedule_miss((uint8_t *)entity))
                    continue; // The next iteration checks the tree version before MoveNext.
#endif
                update(entity, battle, read_pointer(type, phase.virtual_slot + 8));
            }
        }
    }
}
