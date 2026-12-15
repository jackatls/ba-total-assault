/* Standalone diagnostics only. Record inclusive TSC intervals around each
 * live entity pass without retaining native object addresses. */
#include <x86intrin.h>
#define ba_live_entity_values ba_inner_values
#ifdef PROFILE_STREAM
#include "native-entity-r44.c"
#else
#include "native-entity-traversal.c"
#endif
#undef ba_live_entity_values

enum { PHASE_COUNT = sizeof(phases)/sizeof(*phases) };
_Static_assert(PHASE_COUNT == 9, "Update diagnostic reader");
static uint64_t rows[PHASE_COUNT][2];

__declspec(dllexport) void ba_read_phase_ticks(uint64_t *result) {
    memcpy(result, rows, sizeof(rows));
}

__declspec(dllexport) Bytes *ba_live_entity_values(Bytes *dictionary, Bytes *method,
                                                  Bytes *battle, unsigned phase) {
    if (phase >= PHASE_COUNT)
        return ba_inner_values(dictionary, method, battle, phase);
    _mm_lfence();
    uint64_t begin = __rdtsc();
    Bytes *result = ba_inner_values(dictionary, method, battle, phase);
    _mm_lfence();
    uint64_t end = __rdtsc();
    rows[phase][0]++;
    rows[phase][1] += end - begin;
    return result;
}
