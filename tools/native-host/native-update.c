/* Direct status query for the verified standalone native build. */
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

typedef bool (*has_status_fn)(const uint8_t *, int32_t, bool, const void *);
typedef bool (*contains_fn)(const uint8_t *, int32_t, const void *);
typedef void (*raise_fn)(void);

static has_status_fn original_has_status;
static contains_fn contains;
static const void *const *contains_method;
static raise_fn raise_null;
static raise_fn raise_bounds;
static const uint8_t *has_status_initialized;
static const uint8_t *matches_any_initialized;

static const uint8_t *read_pointer(const uint8_t *object, size_t offset) {
    const uint8_t *value;
    memcpy(&value, object + offset, sizeof(value));
    return value;
}

static int32_t read_int(const uint8_t *object, size_t offset) {
    int32_t value;
    memcpy(&value, object + offset, sizeof(value));
    return value;
}

__declspec(dllexport) bool ba_has_status(const uint8_t *processor, int32_t status,
                                         bool ignore_expired, const void *method) {
    if (!processor || !*has_status_initialized || !*matches_any_initialized || !contains)
        return original_has_status(processor, status, ignore_expired, method);
    if (status == 0)
        return false;

    const uint8_t *shortcut_set = read_pointer(processor, 0x28);
    if (!shortcut_set) {
        raise_null();
        return false;
    }
    if (read_int(shortcut_set, 0x18) != 0 && contains(shortcut_set, status, *contains_method))
        return true;

    // MatchesAny copies each StatusParams and invokes a predicate that
    // compares only its status field. Read that field and the holder's
    // expiration flag in the original list order.
    const uint8_t *holders = read_pointer(processor, 0x10);
    if (!holders) {
        raise_null();
        return false;
    }
    const int32_t count = read_int(holders, 0x18);
    if (count <= 0)
        return false;
    const uint8_t *items = read_pointer(holders, 0x10);
    if (!items) {
        raise_null();
        return false;
    }
    const uint32_t length = (uint32_t)read_int(items, 0x18);
    for (int32_t i = 0; i < count; ++i) {
        if ((uint32_t)i >= length) {
            raise_bounds();
            return false;
        }
        const uint8_t *holder = read_pointer(items, 0x20 + (size_t)i * sizeof(void *));
        if (!holder) {
            raise_null();
            return false;
        }
        if ((!ignore_expired || holder[0x98] == 0) && read_int(holder, 0x18) == status)
            return true;
    }
    return false;
}

__declspec(dllexport) void ba_bind_status_query(has_status_fn original, const uint8_t *initialized,
                                              const uint8_t *any_initialized) {
    original_has_status = original;
    has_status_initialized = initialized;
    matches_any_initialized = any_initialized;
}

__declspec(dllexport) void ba_bind_status_contains(contains_fn native_contains, const void *const *method,
                                                  raise_fn native_null, raise_fn native_bounds) {
    contains = native_contains;
    contains_method = method;
    raise_null = native_null;
    raise_bounds = native_bounds;
}
