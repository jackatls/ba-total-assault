/* Unit tests for the helper's field-level contracts. No game is loaded.
 * Full offline traces and latency measurements are separate tests. */
#define BA_R41_DIAGNOSTIC
#include "native-passive-r41.c"
#include <stdio.h>
#include <stdlib.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "line %d: %s\n", __LINE__, #x); exit(1); } } while (0)

static void store_ptr(Bytes *obj, size_t offset, Bytes *value) {
    memcpy(obj + offset, &value, sizeof(value));
}
static void store32(Bytes *obj, size_t offset, uint32_t value) {
    memcpy(obj + offset, &value, sizeof(value));
}
static void store_pair(Bytes *obj, size_t offset, float x, float y) {
    float both[] = {x, y};
    memcpy(obj + offset, both, sizeof(both));
}
static __m128 xy(float x, float y) {
    return _mm_set_ps(0, 0, y, x);
}
static bool same(__m128 a, __m128 b) {
    return _mm_movemask_ps(_mm_cmpeq_ps(a, b)) == 15;
}

static bool still(Bytes *handler, __m128 center, __m128 delta, float threshold) {
    Movement s = {.center = center, .delta = delta, .threshold = threshold};
    return advance_interior(handler, &s, false);
}

static void boundaries(void) {
    Bytes handler[0x80] = {0}, before[0x80], skill[0x180] = {0};
    store_ptr(handler, 0x38, skill);
    store32(handler, 0x50, 1);
    store_pair(handler, 0x68, 2, 4);
    /* Equality with the distance threshold is stationary. */
    CHECK(still(handler, xy(6, 3), xy(1, -1), 9));
    CHECK(word_at(handler, 0x54) == 1 && same(pair_at(handler, 0x68), xy(3, 3)));
    memcpy(before, handler, sizeof(handler));
    CHECK(!still(handler, xy(4, 4), xy(1, 1), 0));
    CHECK(memcmp(before, handler, sizeof(handler)) == 0);
    store32(skill, 0x178, 7);
    CHECK(still(handler, xy(4, 4), xy(1, 1), 0));
    CHECK(memcmp(before, handler, sizeof(handler)) == 0);
    handler[0x58] = 1;
    memcpy(before, handler, sizeof(handler));
    CHECK(!still(handler, xy(8, 8), xy(0, 0), 0));
    CHECK(memcmp(before, handler, sizeof(handler)) == 0);
    store32(skill, 0x178, 0);
    store32(handler, 0x54, UINT32_MAX);
    memcpy(before, handler, sizeof(handler));
    CHECK(!still(handler, xy(3, 3), xy(0, 0), 0));
    CHECK(memcmp(before, handler, sizeof(handler)) == 0);
    handler[0x58] = 0;
    CHECK(still(handler, xy(8, 8), xy(0, 0), 0));
    CHECK(!word_at(handler, 0x54) && same(pair_at(handler, 0x68), xy(8, 8)));
    store32(handler, 0x68, 0x7fc00000);
    CHECK(!still(handler, xy(8, 8), xy(0, 0), 0));
}

static Movement *active_sample;
static int calls;
static void unknown(Bytes *handler, Bytes *battle, const void *method) {
    CHECK(!active_sample->owner && handler && battle && method == handler);
    ++calls;
}

static void support_tests(void) {
    Bytes types[3][0x220] = {{0}}, ancestors[3][8] = {{0}};
    Bytes interface[0x140] = {0}, list_type[0x160] = {0}, interfaces[16] = {0};
    Bytes members[7][0x350] = {{0}}, bodies[7][0x40] = {{0}}, array[0x60] = {0};
    Bytes list[0x20] = {0};
    size_t slots[] = {0xdd5d048, 0xdd59e30, 0xdd58b58};
    store_ptr(image, 0xdd40f80, interface);
    interface[0x132] = 1;
    store_ptr(list, 0, list_type);
    store_ptr(list_type, 0xb0, interfaces);
    store_ptr(interfaces, 0, interface);
    store_ptr(list_type, 0x138, image + 0x6dc9a10);
    list_type[0x12a] = 1;
    store_ptr(list, 0x10, array);
    store32(list, 0x18, 7);
    store32(array, 0x18, 7);
    for (int i = 0; i < 3; ++i) {
        store_ptr(image, slots[i], types[i]);
        store_ptr(types[i], 0xc8, ancestors[i]);
        store_ptr(ancestors[i], 0, types[i]);
        types[i][0x12c] = 1;
        store_ptr(types[i], 0x208, image + 0x12c6680);
    }
    for (int i = 0; i < 7; ++i) {
        store_ptr(array, 0x20 + i * 8, members[i]);
        store_ptr(members[i], 0, types[i < 2 ? i : 2]);
        store_ptr(members[i], 0x60, bodies[i]);
        store_pair(bodies[i], 0x18, 12, 15);
    }
    members[2][0x20f] = 1;
    store32(members[3], 0x348, 1);
    /* Float32 left fold of 2^24, 1, -2^24 must round to zero. */
    store_pair(bodies[4], 0x18, 16777216.f, 1);
    store_pair(bodies[5], 0x18, 1, 2);
    store_pair(bodies[6], 0x18, -16777216.f, 3);
    __m128 center;
    CHECK(center_of(list, xy(0, 0), &center) && same(center, xy(0, 2)));
    store32(list, 0x18, 4);
    CHECK(!center_of(list, xy(0, 0), &center));
    store32(list, 0x18, 8);
    CHECK(!center_of(list, xy(0, 0), &center));
    store32(list, 0x18, 7);
    store_ptr(types[2], 0x208, image + 1);
    CHECK(!center_of(list, xy(0, 0), &center));
    store_ptr(types[2], 0x208, image + 0x12c6680);
    store_ptr(list_type, 0x138, image + 2);
    CHECK(!center_of(list, xy(0, 0), &center));
    store_ptr(list_type, 0x138, image + 0x6dc9a10);

    Bytes battle[0x350] = {0}, bt[0x1b0] = {0}, group[0x58] = {0}, first[0x20] = {0};
    Bytes owner[0x140] = {0}, type[0x210] = {0}, body[0x90] = {0}, delegate[0x48] = {0};
    Bytes time[0x38] = {0}, vt[0xc0] = {0}, zero[8] = {0}, lt[0xc0] = {0}, limit[4] = {0};
    Bytes handler[0x70] = {0}, klass[0x1b0] = {0}, skill[0x180] = {0};
    image[0xe1a2ab4] = image[0xe1a2ab5] = image[0xe191435] = 1;
    image[0xe1a2746] = image[0xe19d4de] = image[0xe1a2ad1] = 1;
    store_ptr(image, 0xdd5f538, vt);
    store_ptr(vt, 0xb8, zero);
    store_ptr(image, 0xdd56808, lt);
    store_ptr(lt, 0xb8, limit);
    store_ptr(battle, 0, bt);
    store_ptr(bt, 0x188, image + 0x13fb6b0);
    store_ptr(bt, 0x1a8, image + 0x1445a00);
    store_ptr(battle, 0x1a0, time);
    store_ptr(battle, 0x240, first);
    store_ptr(battle, 0x340, group);
    store32(first, 0x18, 2);
    store_ptr(group, 0x38, list);
    store_ptr(group, 0x40, list);
    group[0x50] = 1;
    store_ptr(owner, 0, type);
    store_ptr(type, 0x208, image + 0x12e1b30);
    store_ptr(type, 0x1e8, image + 0x12e1ac0);
    store_ptr(owner, 0x108, battle);
    store_ptr(owner, 0x60, body);
    store_ptr(body, 0x30, delegate);
    store_ptr(delegate, 0x18, image + 0x12e8650);
    store_ptr(delegate, 0x40, owner);
    store_ptr(handler, 0, klass);
    store_ptr(handler, 0x20, owner);
    store_ptr(handler, 0x38, skill);
    store32(handler, 0x50, 5);
    store_pair(handler, 0x68, 0, 2);
    Movement sample = {0};
    active_sample = &sample;
    store_ptr(klass, 0x198, image + 0x15c4e40);
    dispatch(&sample, handler, battle);
    dispatch(&sample, handler, battle);
    CHECK(counts[BUILDS] == 1 && counts[REUSE] == 1 && counts[ADVANCED] == 2);
    CHECK(word_at(handler, 0x54) == 2 && sample.owner == owner);
    store_ptr(klass, 0x198, image + 0x15bd1f0);
    dispatch(&sample, handler, battle);
    store_ptr(klass, 0x198, image + 0x15c8330);
    store_ptr(klass, 0x1a8, image + 0x15c8400);
    dispatch(&sample, handler, battle);
    CHECK(sample.owner == owner && counts[EMPTY] == 1 && counts[DISARMED] == 1);
    store_ptr(klass, 0x198, (Bytes *)unknown);
    store_ptr(klass, 0x1a0, handler);
    dispatch(&sample, handler, battle);
    CHECK(!sample.owner && calls == 1 && counts[FALLBACK] == 1);
    store_pair(bodies[4], 0x18, 16777216.f, 7);
    store_ptr(klass, 0x198, image + 0x15c4e40);
    dispatch(&sample, handler, battle);
    CHECK(counts[BUILDS] == 2 && same(pair_at(handler, 0x68), xy(0, 4)));
    CHECK(routes[SUPPORT_STILL] == 3);
    image[0xe1a2ab2] = image[0xe1a2ab3] = 1;
    store_ptr(klass, 0x198, image + 0x15c4b60);
    store_pair(handler, 0x68, 0, 1);
    dispatch(&sample, handler, battle);
    CHECK(routes[SUPPORT_MOTION] == 1 && counts[REUSE] == 2);
    CHECK(word_at(handler, 0x54) == 1 && same(pair_at(handler, 0x68), xy(0, 4)));
    CHECK(counts[HANDLERS] == counts[EMPTY] + counts[DISARMED] + counts[ADVANCED] + counts[FALLBACK]);
}

/* A live callback in the middle of a list changes the same owner's body.
 * The second handler must not see the old center. */
static void reposition(Bytes *handler, Bytes *battle, const void *method) {
    CHECK(handler && battle && method);
    store_pair((Bytes *)method, 0x18, 9, 7);
}

static void direct_tests(void) {
    Bytes battle[0x1a8] = {0}, time[0x38] = {0};
    Bytes owner[0x2a0] = {0}, type[0x210] = {0}, body[0x90] = {0}, delegate[0x48] = {0};
    Bytes vt[0xc0] = {0}, zero[8] = {0}, lt[0xc0] = {0}, limit[4] = {0};
    Bytes handler[0x70] = {0}, klass[0x1b0] = {0}, skill[0x180] = {0};
    store_ptr(image, 0xdd5f538, vt);
    store_ptr(vt, 0xb8, zero);
    store_ptr(image, 0xdd56808, lt);
    store_ptr(lt, 0xb8, limit);
    image[0xe1a2ab2] = image[0xe1a2ab3] = image[0xe1a2ab4] = image[0xe1a2ab5] = 1;
    image[0xe191435] = 1;
    image[0xe1a2746] = image[0xe19d4de] = 0;
    store_ptr(battle, 0x1a0, time);
    store_ptr(owner, 0, type);
    store_ptr(type, 0x208, image + 0x12c6680);
    store_ptr(owner, 0x298, battle);
    store_ptr(owner, 0x60, body);
    store_ptr(body, 0x30, delegate);
    store_ptr(delegate, 0x18, image + 0x12c5660);
    store_ptr(delegate, 0x40, owner);
    store_ptr(handler, 0, klass);
    store_ptr(handler, 0x20, owner);
    store_ptr(handler, 0x38, skill);
    store32(handler, 0x50, 5);
    store_pair(handler, 0x68, 2, 4);
    store32(time, 0x30, 77);
    store32(body, 0x84, 77);
    store_pair(body, 0x18, 3, 3);
    store_pair(body, 0x7c, 1, -1);
    Movement sample = {0};
    store_ptr(klass, 0x198, image + 0x15c4e40);
    dispatch(&sample, handler, battle);
    CHECK(sample.owner == owner && sample.direct && routes[DIRECT_STILL] == 1);
    CHECK(word_at(handler, 0x54) == 1 && same(pair_at(handler, 0x68), xy(3, 3)));
    store_ptr(klass, 0x198, image + 0x15c4b60);
    dispatch(&sample, handler, battle);
    CHECK(routes[DIRECT_MOTION] == 1 && counts[REUSE] == 3);
    CHECK(word_at(handler, 0x54) == 2 && same(pair_at(handler, 0x68), xy(3, 3)));
    image[0xe1a2ab2] = 0;
    CHECK(!movement(&sample, handler, battle, true));
    CHECK(movement(&sample, handler, battle, false));
    image[0xe1a2ab2] = 1;
    store32(time, 0x30, 78);
    CHECK(read_movement(&sample, owner, battle) && same(sample.delta, xy(0, 0)));
    store_ptr(delegate, 0x40, NULL);
    CHECK(!read_movement(&sample, owner, battle));
    store_ptr(delegate, 0x40, owner);
    store_ptr(delegate, 0x18, image + 0x12e8650);
    CHECK(!read_movement(&sample, owner, battle));
    store_ptr(delegate, 0x18, image + 0x12c5660);
    store_ptr(owner, 0x298, NULL);
    CHECK(!read_movement(&sample, owner, battle));
    store_ptr(owner, 0x298, battle);
    store_ptr(type, 0x208, image + 1);
    CHECK(!read_movement(&sample, owner, battle));
    store_ptr(type, 0x208, image + 0x12c6680);
    store32(body, 0x18, 0x7f800000);
    CHECK(!read_movement(&sample, owner, battle));
    store_pair(body, 0x18, 3, 3);
    store32(body, 0x84, 78);
    store32(body, 0x7c, 0x7fc00000);
    CHECK(!read_movement(&sample, owner, battle));
    store_pair(body, 0x7c, 0, 0);

    Bytes processor[0x20] = {0}, dict[0x30] = {0}, entries[0x38] = {0};
    Bytes list[0x20] = {0}, array[0x38] = {0};
    Bytes callback[0x20] = {0}, callback_type[0x1a8] = {0};
    CHECK(!ba_passive_scan(processor, battle));
    store_ptr(processor, 0x18, dict);
    store_ptr(dict, 0x18, entries);
    store32(dict, 0x20, 1);
    store32(entries, 0x18, 1);
    store_ptr(entries, 0x28, skill);
    store_ptr(entries, 0x30, list);
    store_ptr(list, 0x10, array);
    store32(list, 0x18, 3);
    store32(array, 0x18, 3);
    store_ptr(array, 0x20, handler);
    store_ptr(array, 0x28, callback);
    store_ptr(array, 0x30, handler);
    store_ptr(callback, 0, callback_type);
    store_ptr(callback_type, 0x198, (Bytes *)reposition);
    store_ptr(callback_type, 0x1a0, body);
    uint64_t builds = counts[BUILDS];
    CHECK(ba_passive_scan(processor, battle));
    CHECK(counts[BUILDS] == builds + 2 && routes[DIRECT_MOTION] == 3);
    CHECK(same(pair_at(handler, 0x68), xy(9, 7)) && word_at(handler, 0x54) == 1);
    CHECK(word_at(skill, 0x84) == 1 && word_at(skill, 0x178) == UINT32_MAX);
    CHECK(counts[HANDLERS] == counts[EMPTY] + counts[DISARMED] + counts[ADVANCED] + counts[FALLBACK]);
}

/* Scalar branch oracle for integer boundaries, independent of the production
 * helper. The known coordinates give squared distance exactly 9. */
static void movement_matrix(void) {
    const uint32_t frames[] = {0, 1, 2, INT32_MAX, 0x80000000u, UINT32_MAX};
    const int32_t limits[] = {-1, 0, 1, INT32_MAX};
    const int64_t cooldowns[] = {INT64_MIN, 0, 1, INT64_C(4294967296)};
    const float thresholds[] = {8, 9, 10};
    Bytes handler[0x70] = {0}, skill[0x180] = {0}, expected[0x70];
    store_ptr(handler, 0x38, skill);
    unsigned tested = 0;
    for (unsigned moving = 0; moving < 2; ++moving)
    for (unsigned active = 0; active < 3; ++active)
    for (unsigned i = 0; i < sizeof(frames)/sizeof(*frames); ++i)
    for (unsigned j = 0; j < sizeof(limits)/sizeof(*limits); ++j)
    for (unsigned k = 0; k < sizeof(cooldowns)/sizeof(*cooldowns); ++k)
    for (unsigned t = 0; t < sizeof(thresholds)/sizeof(*thresholds); ++t) {
        Movement sample = {.center = xy(6, 3), .delta = xy(1, -1), .threshold = thresholds[t]};
        store32(handler, 0x50, (uint32_t)limits[j]);
        store32(handler, 0x54, frames[i]);
        store_pair(handler, 0x68, 2, 4);
        handler[0x58] = (uint8_t)active;
        memcpy(skill + 0x178, &cooldowns[k], 8);
        memcpy(expected, handler, sizeof(expected));
        uint32_t next = frames[i];
        bool triggered;
        if (moving) {
            if (thresholds[t] >= 9) {
                next = 0;
                store_pair(expected, 0x68, 3, 3);
            } else if (cooldowns[k] <= 0) {
                ++next;
                store_pair(expected, 0x68, 6, 3);
            }
            if ((int32_t)next > 0)
                triggered = (int32_t)next > limits[j];
            else
                triggered = active == 1;
        } else {
            if (thresholds[t] < 9) {
                next = 0;
                store_pair(expected, 0x68, 6, 3);
            } else if (cooldowns[k] <= 0) {
                ++next;
                store_pair(expected, 0x68, 3, 3);
            }
            triggered = active ? next == 0 : (int32_t)next > limits[j];
        }
        store32(expected, 0x54, next);
        if (triggered)
            memcpy(expected, handler, sizeof(expected));
        CHECK(advance_interior(handler, &sample, moving != 0) == !triggered);
        CHECK(!memcmp(handler, expected, sizeof(expected)));
        ++tested;
    }
    CHECK(tested == 1728);
    printf("%u motion boundary cases passed\n", tested);
}

int main(void) {
    boundaries();
    /* Synthetic address space for the exact-image field and dispatch tests. */
    Bytes *base = calloc(1, 0xe1a2ad2);
    CHECK(base);
    ba_bind_passive_scan(base);
    support_tests();
    direct_tests();
    movement_matrix();
    free(base);
    puts("R41 passive helper unit tests passed");
    return 0;
}
