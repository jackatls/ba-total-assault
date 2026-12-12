/* Optional offline entity traversal. The cache contains integer indices only.
 * Every dispatch re-reads its entity and current method in native order.
 * Reusing a worker requires ba_reset_entity_batch at the start of each round. */
#define ba_live_entity_values ba_uncached_entity_values
#define ba_bind_entity_traversal ba_bind_uncached_entity_traversal
#include "native-entity-traversal.c"
#undef ba_bind_entity_traversal
#undef ba_live_entity_values
#include "native-passive-schedule.c"

#ifndef BA_BATCH_CAPACITY
#define BA_BATCH_CAPACITY 128
#endif
_Static_assert(BA_BATCH_CAPACITY > 0 && BA_BATCH_CAPACITY <= UINT8_MAX,
               "Batch capacity and the missing-child index must fit in a byte");
enum { PHASES = sizeof(phases) / sizeof(phases[0]), CAPACITY = BA_BATCH_CAPACITY };

typedef struct {
    uint8_t rank, left, right;
} Step;

typedef struct {
    int32_t version, count;
    bool busy;
    Step preorder[CAPACITY];
} Batch;

/* As with the worker's other helpers, only the engine thread enters this DLL. */
static Batch batches[PHASES];
static bool initialized;

#ifdef BA_BATCH_DIAGNOSTIC
/* Resets, uncached, builds, hits, entities, spawners, misses, invalidations,
 * empty collections and malformed layouts. Cumulative over this worker. */
static uint64_t counters[10];
#define COUNT(index, amount) (counters[index] += (amount))
__declspec(dllexport) void ba_entity_batch_counters(uint64_t *out) {
    memcpy(out, counters, sizeof(counters));
}
#else
#define COUNT(index, amount) ((void)0)
#endif

__declspec(dllexport) void ba_bind_entity_traversal(Bytes *base) {
    ba_bind_uncached_entity_traversal(base);
    spawn_skill_initialized = base + 0xe19e41c;
    initialized = false;
}

__declspec(dllexport) void ba_reset_entity_batch(void) {
    memset(batches, 0, sizeof(batches));
    initialized = true;
    COUNT(0, 1);
}

/* Record parent-before-child steps with in-order destination indices.
 * CAPACITY is a sink for absent children. No managed address survives
 * in the plan, including when multiple rounds reuse the same worker. */
static bool flatten(Batch *batch, Bytes *node, int32_t count, int32_t *seen,
                    int32_t *written, Bytes **nodes, uint8_t *rank) {
    if (!node) {
        *rank = CAPACITY;
        return true;
    }
    if (*seen >= count)
        return false;
    Step *step = &batch->preorder[(*seen)++];
    if (!flatten(batch, read_pointer(node, 0x20), count, seen, written, nodes, &step->left))
        return false;
    *rank = step->rank = (uint8_t)*written;
    nodes[(*written)++] = node;
    return flatten(batch, read_pointer(node, 0x28), count, seen, written, nodes, &step->right);
}

static bool materialize(const Batch *batch, Bytes *root, int32_t count, Bytes **nodes) {
    nodes[batch->preorder[0].rank] = root;
    for (int32_t i = 0; i < count; ++i) {
        Step step = batch->preorder[i];
        Bytes *node = nodes[step.rank];
        if (!node)
            return false;
        nodes[step.left] = read_pointer(node, 0x20);
        nodes[step.right] = read_pointer(node, 0x28);
    }
    /* Every planned node was reached. If a different valid tree has the
     * same count and version but a different shape, one planned edge must
     * be absent. Rebuild before invoking the first callback in that case. */
    return true;
}

/* PassiveSkillSpawner.Update at 0x1350d80 initializes at frame zero,
 * calls SpawnSkillEntity, increments the frame, then expires if the new
 * signed frame is negative or >= duration. Collapse only the interior
 * miss. Matching schedules, initialization and expiry run in the engine. */
static bool passive_miss(Bytes *entity) {
    int32_t frame = read_int(entity, 0x48);
    if (frame <= 0 || frame == INT32_MAX)
        return false;
    int32_t next = frame + 1;
    if (next >= read_int(entity, 0x4c) || !definitely_no_spawn(entity, frame))
        return false;
    memcpy((uint8_t *)entity + 0x48, &next, sizeof(next));
    COUNT(6, 1);
    return true;
}

__declspec(dllexport) Bytes *ba_live_entity_values(Bytes *dictionary, Bytes *method,
                                                  Bytes *battle, unsigned phase_index) {
    if (!initialized || phase_index >= PHASES || !dictionary ||
        !read_pointer(dictionary, 0x18) || batches[phase_index].busy) {
        COUNT(1, 1);
        return ba_uncached_entity_values(dictionary, method, battle, phase_index);
    }
    Batch *batch = &batches[phase_index];
    Bytes *tree = read_pointer(dictionary, 0x20);
    Bytes *root = tree ? read_pointer(tree, 0x10) : NULL;
    int32_t count = tree ? read_int(tree, 0x20) : 0;
    if (tree && !root && !count) {
        batch->count = 0;
        COUNT(8, 1);
        return NULL;
    }
    if (!tree || !root || count <= 0 || count > CAPACITY ||
        read_pointer(read_pointer(tree, 0), 0x298) != image + 0x8090210) {
        batch->count = 0;
        COUNT(1, 1);
        return ba_uncached_entity_values(dictionary, method, battle, phase_index);
    }
    int32_t version = read_int(tree, 0x24);
    Bytes *nodes[CAPACITY + 1];
    if (batch->version != version || batch->count != count ||
        !materialize(batch, root, count, nodes)) {
        int32_t seen = 0, written = 0;
        uint8_t rank;
        batch->count = 0;
        if (!flatten(batch, root, count, &seen, &written, nodes, &rank) || written != count) {
            COUNT(9, 1);
            return ba_entity_values(dictionary, method);
        }
        batch->count = count;
        batch->version = version;
        COUNT(2, 1);
    } else {
        COUNT(3, 1);
    }
    batch->busy = true;
    const EntityPhase phase = phases[phase_index];
    for (int32_t index = 0; index < count; ++index) {
        Bytes *entity = read_pointer(nodes[index], 0x18);
        if (!entity)
            continue;
        COUNT(4, 1);
        if (phase.direct_update) {
            ((Update)(image + phase.direct_update))(entity, battle, NULL);
        } else {
            Bytes *type = read_pointer(entity, 0);
            Bytes *target = read_pointer(type, phase.virtual_slot);
            if (target == image + 0x1350d80) {
                COUNT(5, 1);
                if (passive_miss(entity))
                    continue;
            }
            ((Update)target)(entity, battle, read_pointer(type, phase.virtual_slot + 8));
        }
        /* Check after every possible mutation, including the final callback.
         * A direct counter write and a null entity cannot mutate this tree. */
        if (read_int(tree, 0x24) != version) {
            COUNT(7, 1);
            batch->count = 0;
            batch->busy = false;
            VersionProbe mismatch = {tree, version};
            ((MoveNext)(image + 0x4d176c0))(&mismatch, NULL);
            return NULL;
        }
    }
    batch->busy = false;
    return NULL;
}
