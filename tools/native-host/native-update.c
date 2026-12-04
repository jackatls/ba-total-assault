/* Experimental fast path for two empty collections in StatusProcessor.HasStatus.
 * The loader verifies the exact assembly and method bytes before enabling it. */
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

typedef bool (*has_status_fn)(const void *, int32_t, bool, const void *);

static has_status_fn original_has_status;
static const uint8_t *has_status_initialized;
static const uint8_t *matches_any_initialized;

static const void *read_pointer(const void *object, size_t offset) {
    const void *value;
    memcpy(&value, (const uint8_t *)object + offset, sizeof(value));
    return value;
}

static bool collection_empty(const void *collection) {
    int32_t size;
    memcpy(&size, (const uint8_t *)collection + 0x18, sizeof(size));
    return size == 0;
}

__declspec(dllexport) bool ba_has_status(const void *processor, int32_t status,
                                         bool ignore_expired, const void *method) {
    if (processor && *has_status_initialized && *matches_any_initialized) {
        if (status == 0)
            return false;

        /* First the native shortcut set, then the native list of holders.
         * Keep the original search whenever either could supply a match. */
        const void *holders = read_pointer(processor, 0x10);
        const void *shortcut_set = read_pointer(processor, 0x28);
        if (holders && shortcut_set && collection_empty(shortcut_set) && collection_empty(holders))
            return false;
    }
    return original_has_status(processor, status, ignore_expired, method);
}

__declspec(dllexport) void ba_bind_status_query(has_status_fn original, const uint8_t *initialized,
                                              const uint8_t *any_initialized) {
    original_has_status = original;
    has_status_initialized = initialized;
    matches_any_initialized = any_initialized;
}
