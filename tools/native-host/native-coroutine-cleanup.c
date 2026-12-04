#include <stdbool.h>
#include <stdint.h>
#include <string.h>

typedef uint8_t Byte;
typedef int32_t (*RemoveAll)(Byte *, Byte *, Byte *);
typedef void (*Clear)(Byte *, uint32_t, uint32_t, Byte *);
typedef void (*WriteBarrier)(Byte *, Byte *);
typedef Byte *(*DefaultComparer)(Byte *);

enum { MAX_PENDING = 32 };

static Byte *image;

static Byte *pointer_at(Byte *object, size_t offset) {
    Byte *value;
    memcpy(&value, object + offset, sizeof(value));
    return value;
}

static uint32_t word_at(Byte *object, size_t offset) {
    uint32_t value;
    memcpy(&value, object + offset, sizeof(value));
    return value;
}

static void store_word(Byte *object, size_t offset, uint32_t value) {
    memcpy(object + offset, &value, sizeof(value));
}

static int32_t original(Byte *list, Byte *predicate, Byte *method) {
    return ((RemoveAll)(image + 0x6dca6d0))(list, predicate, method);
}

static Byte *checked_items(Byte *list, uint32_t count) {
    Byte *items = pointer_at(list, 0x10);
    if (!items || count > word_at(items, 0x18))
        return NULL;
    return items;
}

static Byte *element_at(Byte *items, uint32_t index) {
    return pointer_at(items, 0x20 + (size_t)index * sizeof(Byte *));
}

static void move_element(Byte *items, uint32_t index, Byte *value) {
    Byte *slot = items + 0x20 + (size_t)index * sizeof(value);
    memcpy(slot, &value, sizeof(value));
    ((WriteBarrier)(image + 0x461d50))(slot, value);
}

static int32_t finish_compaction(Byte *list, Byte *items, uint32_t write, uint32_t count) {
    ((Clear)(image + 0x9e8b480))(items, write, count - write, NULL);
    store_word(list, 0x18, write);
    store_word(list, 0x1c, word_at(list, 0x1c) + 1);
    return (int32_t)(count - write);
}

static int32_t compact_flags(Byte *list, Byte *predicate, Byte *method, Byte *items, uint32_t count) {
    uint32_t first_removed = 0;
    for (; first_removed < count; ++first_removed) {
        Byte *entry = element_at(items, first_removed);
        if (!entry)
            return original(list, predicate, method);
        if (entry[0x1c])
            break;
    }
    if (first_removed == count)
        return 0;

    // Validation happens before any writes. The original path can therefore
    // reproduce its partial progress and exception order if a null appears.
    for (uint32_t read = first_removed + 1; read < count; ++read)
        if (!element_at(items, read))
            return original(list, predicate, method);

    uint32_t write = first_removed;
    for (uint32_t read = first_removed + 1; read < count; ++read) {
        Byte *entry = element_at(items, read);
        if (!entry[0x1c])
            move_element(items, write++, entry);
    }
    return finish_compaction(list, items, write, count);
}

static Byte *generic_slot(Byte *method, size_t offset) {
    Byte *owner = method ? pointer_at(method, 0x20) : NULL;
    Byte *context = owner ? pointer_at(owner, 0xc0) : NULL;
    return context ? pointer_at(context, offset) : NULL;
}

static Byte *method_context(Byte *method) {
    Byte *context = method ? pointer_at(method, 0x38) : NULL;
    return context ? pointer_at(context, 0) : NULL;
}

// Use the actual comparer selected by the original Array.IndexOf chain.
// ObjectEqualityComparer dispatches Equals on the pending-list element.
static bool uses_object_comparer(void) {
    Byte *index = generic_slot(pointer_at(image, 0xddd8d98), 0xa0);
    if (!index || pointer_at(index, 8) != image + 0x6dc9c10)
        return false;
    Byte *array_index = generic_slot(index, 0x128);
    if (!array_index || pointer_at(array_index, 8) != image + 0x31343a0)
        return false;
    Byte *inner = method_context(array_index);
    if (!inner || pointer_at(inner, 8) != image + 0x31ad7b0)
        return false;
    Byte *get_default = method_context(inner);
    if (!get_default || pointer_at(get_default, 8) != image + 0x53a6e00)
        return false;
    Byte *comparer = ((DefaultComparer)(image + 0x53a6e00))(get_default);
    return comparer && pointer_at(pointer_at(comparer, 0), 0x1d8) == image + 0x77d5450;
}

static bool contains(Byte *const *pending, uint32_t count, Byte *entry) {
    for (uint32_t index = 0; index < count; ++index)
        if (pending[index] == entry)
            return true;
    return false;
}

static int32_t compact_pending(Byte *list, Byte *predicate, Byte *method, Byte *items, uint32_t count,
                               Byte *pending, uint32_t pending_count) {
    Byte *pending_items = checked_items(pending, pending_count);
    if (!pending_items || pending_items == items || pending_count > MAX_PENDING)
        return original(list, predicate, method);

    Byte *keys[MAX_PENDING];
    for (uint32_t index = 0; index < pending_count; ++index) {
        Byte *entry = element_at(pending_items, index);
        if (entry && pointer_at(pointer_at(entry, 0), 0x138) != image + 0x9ebff80)
            return original(list, predicate, method);
        keys[index] = entry;
    }
    if (!uses_object_comparer())
        return original(list, predicate, method);

    uint32_t write = 0;
    for (uint32_t read = 0; read < count; ++read) {
        Byte *entry = element_at(items, read);
        if (contains(keys, pending_count, entry))
            continue;
        if (write != read)
            move_element(items, write, entry);
        ++write;
    }
    return write == count ? 0 : finish_compaction(list, items, write, count);
}

__declspec(dllexport) void ba_bind_coroutine_cleanup(Byte *base) {
    image = base;
}

__declspec(dllexport) int32_t ba_coroutine_cleanup(Byte *list, Byte *predicate, Byte *method) {
    if (!list || !predicate || !method || method != pointer_at(image, 0xddd8db0) ||
        pointer_at(predicate, 0x68))
        return original(list, predicate, method);
    Byte *invoke = generic_slot(method, 0xd8);
    if (!invoke || pointer_at(invoke, 8) != image + 0x792ddf0)
        return original(list, predicate, method);
    Byte *matcher = pointer_at(predicate, 0x18);
    const bool by_flag = matcher == image + 0x15ecdd0 || matcher == image + 0x15ecdf0;
    const bool by_pending = matcher == image + 0x15ec320 || matcher == image + 0x15ec2c0;
    if (!by_flag && !by_pending)
        return original(list, predicate, method);
    const uint32_t count = word_at(list, 0x18);
    if (!count)
        return 0;
    Byte *items = checked_items(list, count);
    if (!items || count > INT32_MAX)
        return original(list, predicate, method);
    if (by_flag)
        return compact_flags(list, predicate, method, items, count);

    const size_t initialized = matcher == image + 0x15ec320 ? 0xe1a2bd1 : 0xe1a2bd0;
    Byte *target = pointer_at(predicate, 0x40);
    Byte *pending = target ? pointer_at(target, 0x18) : NULL;
    if (!image[initialized] || !pending)
        return original(list, predicate, method);
    const uint32_t pending_count = word_at(pending, 0x18);
    return pending_count ? compact_pending(list, predicate, method, items, count, pending, pending_count) : 0;
}
