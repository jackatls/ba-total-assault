/* Elide enumeration of live empty native entity collections. */
#include <stdint.h>
#include <string.h>

typedef const uint8_t Bytes;
typedef Bytes *(*GetValues)(Bytes *, Bytes *);
typedef void (*RaiseNull)(void);

static Bytes *image;

static Bytes *read_pointer(Bytes *object, size_t offset) {
    Bytes *value;
    memcpy(&value, object + offset, sizeof(value));
    return value;
}

static int32_t read_count(Bytes *set) {
    int32_t value;
    memcpy(&value, set + 0x20, sizeof(value));
    return value;
}

__declspec(dllexport) void ba_bind_entity_traversal(Bytes *base) {
    image = base;
}

__declspec(dllexport) Bytes *ba_entity_values(Bytes *dictionary, Bytes *method) {
    // EntityCollection inherits SortedDictionary. If the value collection
    // has not been constructed, leave its lazy initialization to the engine.
    if (dictionary && read_pointer(dictionary, 0x18)) {
        Bytes *set = read_pointer(dictionary, 0x20);
        if (set && !read_count(set) && !read_pointer(set, 0x10))
            return NULL;
    }

    // Only a proven empty collection yields the new null sentinel.
    // The verified callers originally raise on a null GetValues result.
    Bytes *values = ((GetValues)(image + 0x806f120))(dictionary, method);
    if (!values)
        ((RaiseNull)(image + 0x461ff0))();
    return values;
}
