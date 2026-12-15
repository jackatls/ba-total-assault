/* Build with zig cc -O3 -Wall -Wextra -Werror test-native-entity-batch.c -o test-batch.exe
 * These are local layout and branch tests. No engine is loaded or simulated. */
#include <stdio.h>
#include <stdlib.h>
#ifdef TEST_LIVE_R44
#include "native-entity-r44.c"
#define passive_miss advance_schedule_miss
#else
#include "native-entity-batch.c"

_Static_assert(sizeof(void *) == 8, "Requires the worker's 64-bit layouts");
_Static_assert(CAPACITY <= UINT8_MAX, "Absent child index must fit in a Step");
#endif

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "line %d failed: %s\n", __LINE__, #expr); exit(EXIT_FAILURE); \
} } while (0)

static void put_ref(uint8_t *obj, size_t offset, Bytes *value) {
    memcpy(obj + offset, &value, sizeof(value));
}

static void put_i32(uint8_t *obj, size_t offset, int32_t value) {
    memcpy(obj + offset, &value, sizeof(value));
}

#ifndef TEST_LIVE_R44
typedef uint8_t Node[0x30];

/* Consecutive array positions are the independent in-order oracle. */
static Bytes *link_tree(Node *pool, int lo, int hi, int use_lower_middle) {
    if (lo == hi)
        return NULL;
    int mid = lo + (hi - lo - use_lower_middle) / 2;
    put_ref(pool[mid], 0x20, link_tree(pool, lo, mid, use_lower_middle));
    put_ref(pool[mid], 0x28, link_tree(pool, mid + 1, hi, use_lower_middle));
    return pool[mid];
}

static void test_plans(void) {
    Node a[CAPACITY], b[CAPACITY];
    Bytes *nodes[CAPACITY + 1];
    Batch *batch = &batches[0];
    for (int n = 1; n <= CAPACITY; ++n) {
        int32_t seen = 0, written = 0;
        uint8_t rank;
        Bytes *root = link_tree(a, 0, n, 0);
        CHECK(flatten(batch, root, n, &seen, &written, nodes, &rank));
        CHECK(seen == n && written == n && rank == n / 2);
        for (int j = 0; j < n; ++j)
            CHECK(nodes[j] == a[j]);
        /* New objects with identical topology must replace all old addresses. */
        CHECK(materialize(batch, link_tree(b, 0, n, 0), n, nodes));
        for (int j = 0; j < n; ++j)
            CHECK(nodes[j] == b[j]);
        /* Even with matching count and version, a different root split must miss. */
        if (!(n & 1))
            CHECK(!materialize(batch, link_tree(b, 0, n, 1), n, nodes));
        seen = written = 0;
        CHECK(!flatten(batch, root, n - 1, &seen, &written, nodes, &rank));
    }
    for (size_t i = 0; i < PHASES; ++i) {
        batches[i].count = CAPACITY;
        batches[i].version = INT32_MAX;
        batches[i].busy = true;
    }
    ba_reset_entity_batch();
    CHECK(initialized);
    for (size_t i = 0; i < PHASES; ++i)
        CHECK(!batches[i].count && !batches[i].version && !batches[i].busy);
}

#endif

static void check_frame(uint8_t *entity, int32_t frame, int32_t duration, bool skip) {
    uint8_t expected[0x90];
    put_i32(entity, 0x48, frame);
    put_i32(entity, 0x4c, duration);
    memcpy(expected, entity, sizeof(expected));
    if (skip)
        put_i32(expected, 0x48, frame + 1);
    CHECK(passive_miss(entity) == skip);
    CHECK(!memcmp(expected, entity, sizeof(expected)));
}

static void test_schedule(void) {
    uint8_t entity[0x90] = {0}, data[0x190] = {0}, list[0x20] = {0}, items[0x40] = {0};
    static uint8_t ready;
    spawn_skill_initialized = &ready;
    check_frame(entity, 4, 9, false);
    put_ref(entity, 0x88, data);
    put_ref(data, 0x188, list);
    check_frame(entity, 4, 9, false);  /* Metadata not initialized. */
    ready = 1;
    check_frame(entity, INT32_MIN, 9, false);
    check_frame(entity, -1, 9, false);
    check_frame(entity, 0, 9, false);
    check_frame(entity, 1, 9, true);   /* Empty schedule. */
    check_frame(entity, 8, 9, false);  /* Expiry on increment. */
    check_frame(entity, 9, 9, false);
    check_frame(entity, 1, INT32_MIN, false);
    check_frame(entity, INT32_MAX - 2, INT32_MAX, true);
    check_frame(entity, INT32_MAX - 1, INT32_MAX, false);
    check_frame(entity, INT32_MAX, INT32_MAX, false);

    put_i32(list, 0x18, 2);
    check_frame(entity, 4, 9, false);  /* Missing storage. */
    put_ref(list, 0x10, items);
    put_i32(items, 0x18, 1);
    check_frame(entity, 4, 9, false);  /* Short storage. */
    put_i32(items, 0x18, 2);
    put_i32(items, 0x20, 3);
    put_i32(items, 0x30, 5);
    check_frame(entity, 4, 9, true);   /* Next-frame match must not fire early. */
    CHECK(!passive_miss(entity) && read_int(entity, 0x48) == 5);
    put_i32(items, 0x20, 5);
    check_frame(entity, 5, 9, false);  /* Both matching entries remain native. */
    put_i32(list, 0x18, -1);
    check_frame(entity, 4, 9, false);
    put_ref(data, 0x188, NULL);
    check_frame(entity, 4, 9, false);
    put_ref(entity, 0x88, NULL);
    check_frame(entity, 4, 9, false);
}

int main(void) {
#ifdef TEST_LIVE_R44
    CHECK(ba_live_schedule_revision() == 44);
    test_schedule();
    puts("PASS live schedule boundary checks");
#else
    test_plans();
    test_schedule();
    printf("PASS entity plans 1..%d, round reset, passive boundaries\n", CAPACITY);
#endif
    return 0;
}
