/* Inspect the current native spawn schedule. Leave matching work to IL2CPP. */
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

typedef void (*spawn_skill_fn)(void *, void *, int32_t, const void *);

#ifndef BA_QUERY_ONLY
static spawn_skill_fn spawn_skill;
#endif
static const uint8_t *spawn_skill_initialized;

static const uint8_t *reference_at(const uint8_t *object, size_t offset) {
    const uint8_t *value;
    memcpy(&value, object + offset, sizeof(value));
    return value;
}

static int32_t integer_at(const uint8_t *object, size_t offset) {
    int32_t value;
    memcpy(&value, object + offset, sizeof(value));
    return value;
}

static bool definitely_no_spawn(const uint8_t *spawner, int32_t frame) {
    if (!spawner || !*spawn_skill_initialized)
        return false;

    const uint8_t *spawn_data = reference_at(spawner, 0x88);
    if (!spawn_data)
        return false;
    const uint8_t *schedule = reference_at(spawn_data, 0x188);
    if (!schedule)
        return false;
    const int32_t count = integer_at(schedule, 0x18);
    if (count == 0)
        return true;

    const uint8_t *items = reference_at(schedule, 0x10);
    if (count < 0 || !items || count > integer_at(items, 0x18))
        return false;

    // The native getter copies a 16-byte entry. The first four bytes are the
    // trigger frame. SpawnSkillEntity only consumes the rest after a match.
    for (int32_t i = 0; i < count; ++i) {
        if (integer_at(items, 0x20 + (size_t)i * 0x10) == frame)
            return false;
    }
    return true;
}

#ifndef BA_QUERY_ONLY
__declspec(dllexport) void ba_passive_schedule(void *spawner, void *battle, int32_t frame,
                                              const void *method) {
    if (!definitely_no_spawn(spawner, frame))
        spawn_skill(spawner, battle, frame, method);
}

__declspec(dllexport) void ba_bind_passive_schedule(spawn_skill_fn original, const uint8_t *initialized) {
    spawn_skill = original;
    spawn_skill_initialized = initialized;
}
#endif
