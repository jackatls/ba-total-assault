/* Compare an uninterrupted owner run with a fresh geometric evaluation
 * for each item. Include cache misses, signed zero, differing cooldowns
 * and callbacks that invalidate all shared owner data. */
#define BA_R78_INTERIOR
#define main run_r41_tests
#include "test-native-passive-r41.c"
#undef main

static void compare_motion(void) {
    Movement shared = {.center=xy(6, 3), .delta=xy(1, -1), .threshold=0.25f};
    uint64_t before = hits78[0];
    for (unsigned i = 0; i < 512; ++i) {
        Bytes skill[0x180] = {0}, live[0x70] = {0}, fresh[0x70];
        store_ptr(live, 0x38, skill);
        store32(skill, 0x178, (i >> 1) & 1);
        store32(live, 0x50, (i >> 2) & 7);
        store32(live, 0x54, (i >> 3) & 3);
        live[0x58] = (i >> 4) & 1;
        store_pair(live, 0x68, (i & 32) ? 5 : 6, 4);
        memcpy(fresh, live, sizeof(live));
        Movement reset = shared;
        reset.valid = false;
        bool a = advance_interior(live, &shared, (i & 1) != 0);
        bool b = advance_interior(fresh, &reset, (i & 1) != 0);
        CHECK(a == b && !memcmp(live, fresh, sizeof(live)));
    }
    CHECK(hits78[0] - before == 496);
    Bytes handler[0x70] = {0};
    store_pair(handler, 0x68, 0, 0);
    CHECK(geometry78(handler, &shared));
    before = hits78[1];
    store32(handler, 0x68, 0x80000000);
    CHECK(geometry78(handler, &shared) && hits78[1] == before + 1);
    store32(handler, 0x68, 0x7fc00000);
    CHECK(!geometry78(handler, &shared));
}

int main(void) {
    CHECK(!run_r41_tests());
    compare_motion();
    puts("R78 exact previous bits and independent handlers passed");
    return 0;
}
