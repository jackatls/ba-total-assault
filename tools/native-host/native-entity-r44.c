/* R44: operate on the live iterator. No node materialization or round state.
 * Only built on request in the standalone 480345 host. */
#define BA_QUERY_ONLY
#include "native-passive-schedule.c"
#undef BA_QUERY_ONLY

/* Equivalent to the interior miss in native-entity-batch.c. There are no
 * callbacks on this path and the schedule is read from the live entity.
 * Leave first frame, trigger frames, last frame, overflow and unknown data
 * on the original dispatch path. */
static bool advance_schedule_miss(uint8_t *entity) {
    const int32_t frame = integer_at(entity, 0x48);
    if (frame <= 0 || frame == INT32_MAX)
        return false;
    const int32_t next = frame + 1;
    if (next >= integer_at(entity, 0x4c) || !spawn_skill_initialized ||
        !definitely_no_spawn(entity, frame))
        return false;
    memcpy(entity + 0x48, &next, sizeof(next));
    return true;
}

#define BA_ENTITY_SCHEDULE
#include "native-entity-traversal.c"
#undef BA_ENTITY_SCHEDULE

__declspec(dllexport) unsigned ba_live_schedule_revision(void) {
    return 44;
}
