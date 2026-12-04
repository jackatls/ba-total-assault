/* Exact-build List<T>.Enumerator storage for the CalcPositionCenter caller. */
#include <stdint.h>
#include <string.h>

typedef void *(*get_enumerator_fn)(void *, const void *);
typedef void (*initialize_enumerator_fn)(void *, void *, const void *);

typedef struct {
    const void *type;
    void *monitor;
    unsigned char payload[24];
} stack_enumerator;

static get_enumerator_fn list_get_enumerator;
static initialize_enumerator_fn initialize_enumerator;

static const void *pointer_at(const void *address, size_t offset) {
    const void *value;
    memcpy(&value, (const unsigned char *)address + offset, sizeof(value));
    return value;
}

__declspec(dllexport) void ba_bind_position_enumerator(get_enumerator_fn list_get,
                                                      initialize_enumerator_fn initialize) {
    list_get_enumerator = list_get;
    initialize_enumerator = initialize;
}

__declspec(dllexport) void *ba_position_enumerator(void *list, const void *method,
                                                   get_enumerator_fn original, stack_enumerator *storage) {
    if (list && original == list_get_enumerator) {
        const void *generic_context = pointer_at(pointer_at(method, 0x20), 0xc0);
        const unsigned char *type = pointer_at(generic_context, 0x110);
        uint32_t object_size;
        memcpy(&object_size, type + 0xf8, sizeof(object_size));
        if ((type[0x132] & 1) && object_size == sizeof(*storage)) {
            storage->type = type;
            storage->monitor = NULL;
            initialize_enumerator(storage->payload, list, pointer_at(generic_context, 0x118));
            return storage;
        }
    }
    return original(list, method);
}
