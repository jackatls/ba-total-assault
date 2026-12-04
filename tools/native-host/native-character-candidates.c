#include <stdbool.h>
#include <stdint.h>
#include <string.h>

typedef uint8_t Byte;
typedef Byte *(*GetEnumerator)(Byte *, Byte *);
typedef uint8_t (*AddSeen)(Byte *, Byte *, Byte *);
typedef uint8_t (*Match)(Byte *, Byte *, Byte *, Byte *, uint32_t);
typedef void (*ResizeAndAdd)(Byte *, Byte *, Byte *);
typedef void (*WriteBarrier)(Byte *, Byte *);
typedef void (*Raise)(void);
typedef void (*RaiseVersion)(void *);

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

static Byte *generic_slot(Byte *method, size_t offset) {
    Byte *owner = method ? pointer_at(method, 0x20) : NULL;
    Byte *context = owner ? pointer_at(owner, 0xc0) : NULL;
    return context ? pointer_at(context, offset) : NULL;
}

static Byte *interface_slot(Byte *klass, Byte *interface) {
    if (!interface)
        return NULL;
    uint16_t count;
    memcpy(&count, klass + 0x12a, sizeof(count));
    Byte *pairs = pointer_at(klass, 0xb0);
    for (uint16_t index = 0; pairs && index < count; ++index) {
        Byte *pair = pairs + (size_t)index * 16;
        if (pointer_at(pair, 0) == interface) {
            const int32_t offset = (int32_t)word_at(pair, 8);
            return offset < 0 ? NULL : klass + 0x138 + (size_t)offset * 16;
        }
    }
    return NULL;
}

static bool recognized_iterator(Byte *list, Byte *slot) {
    if (pointer_at(slot, 0) != image + 0x6dc9a10)
        return false;
    Byte *method = pointer_at(slot, 8);
    Byte *klass = pointer_at(list, 0);
    if (!method || pointer_at(method, 0x20) != klass || !(klass[0x132] & 1))
        return false;
    Byte *enumerator = generic_slot(method, 0x110);
    if (!enumerator || !(enumerator[0x132] & 1))
        return false;
    Byte *move = interface_slot(enumerator, pointer_at(image, 0xdd54280));
    Byte *current = interface_slot(enumerator, pointer_at(image, 0xdd43338));
    Byte *dispose = interface_slot(enumerator, pointer_at(image, 0xdd54178));
    if (!move || !current || !dispose || pointer_at(move, 0) != image + 0xfa650 ||
        pointer_at(current, 0) != image + 0x3ea0 || pointer_at(dispose, 0) != image + 0x1150)
        return false;
    Byte *move_method = pointer_at(move, 8);
    Byte *move_owner = move_method ? pointer_at(move_method, 0x20) : NULL;
    return move_owner && (move_owner[0x132] & 1);
}

static void append(Byte *output, Byte *candidate, Byte *resize) {
    store_word(output, 0x1c, word_at(output, 0x1c) + 1);
    Byte *items = pointer_at(output, 0x10);
    if (!items)
        ((Raise)(image + 0x461ff0))();
    const uint32_t index = word_at(output, 0x18);
    if (index >= word_at(items, 0x18)) {
        ((ResizeAndAdd)pointer_at(resize, 8))(output, candidate, resize);
        return;
    }
    store_word(output, 0x18, index + 1);
    Byte *address = items + 0x20 + (size_t)index * sizeof(candidate);
    memcpy(address, &candidate, sizeof(candidate));
    ((WriteBarrier)(image + 0x461d50))(address, candidate);
}

__declspec(dllexport) void ba_bind_character_candidates(Byte *base) {
    image = base;
}

__declspec(dllexport) Byte *ba_character_candidates(Byte *list, Byte *slot, Byte *finder, Byte *battle,
                                                     Byte *rule, Byte *seen, Byte *output,
                                                     uint32_t side) {
    Byte *seen_method = pointer_at(image, 0xddbda60);
    Byte *resize = generic_slot(pointer_at(image, 0xddcbe00), 0x58);
    if (!seen || !output || !seen_method || !resize || !recognized_iterator(list, slot))
        return ((GetEnumerator)pointer_at(slot, 0))(list, pointer_at(slot, 8));

    const uint32_t version = word_at(list, 0x1c);
    for (uint32_t index = 0; ; ++index) {
        if (word_at(list, 0x1c) != version)
            ((RaiseVersion)(image + 0x9e89180))(NULL);
        if (index >= word_at(list, 0x18))
            return (Byte *)1;
        Byte *items = pointer_at(list, 0x10);
        if (!items)
            ((Raise)(image + 0x461ff0))();
        if (index >= word_at(items, 0x18))
            ((Raise)(image + 0x462000))();
        Byte *candidate = pointer_at(items, 0x20 + (size_t)index * sizeof(candidate));
        if (!((AddSeen)(image + 0x5aaf2f0))(seen, candidate, seen_method))
            continue;
        _Alignas(16) Byte local_rule[0xc0];
        memcpy(local_rule, rule, sizeof(local_rule));
        if (((Match)(image + 0x1321660))(finder, battle, candidate, local_rule, side))
            append(output, candidate, resize);
    }
}
