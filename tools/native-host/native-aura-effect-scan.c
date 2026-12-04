#include <stdbool.h>
#include <stdint.h>
#include <string.h>

typedef uint8_t Byte;
typedef uint8_t (*EffectQuery)(Byte *, Byte *, uint32_t, Byte *);
typedef uint8_t (*Predicate)(Byte *, Byte *, Byte *);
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

static bool uses_list_enumerator(Byte *list, size_t any_method_slot) {
    if (!list)
        return false;
    Byte *method = pointer_at(image, any_method_slot);
    Byte *enumerable = pointer_at(pointer_at(method, 0x38), 0);
    if (!(enumerable[0x132] & 1))
        return false;
    Byte *klass = pointer_at(list, 0);
    uint16_t interface_count;
    memcpy(&interface_count, klass + 0x12a, sizeof(interface_count));
    Byte *interfaces = pointer_at(klass, 0xb0);
    for (uint16_t index = 0; index < interface_count; ++index) {
        Byte *pair = interfaces + (size_t)index * 16;
        if (pointer_at(pair, 0) == enumerable) {
            const int32_t slot = (int32_t)word_at(pair, 8);
            return slot >= 0 && pointer_at(klass, 0x138 + (size_t)slot * 16) == image + 0x6dc9a10;
        }
    }
    return false;
}

static uint8_t accepts(Byte *record, unsigned group, Byte *predicate) {
    if (!record)
        ((Raise)(image + 0x461ff0))();
    Byte *effect = pointer_at(record, group == 3 ? 0x30 : 0x10);
    if (group == 2) {
        if (!effect)
            ((Raise)(image + 0x461ff0))();
        effect = pointer_at(effect, 0x80);
    }
    if (group >= 2 && !effect)
        return 0;
    return ((Predicate)pointer_at(predicate, 0x18))(pointer_at(predicate, 0x40), effect,
                                                    pointer_at(predicate, 0x28));
}

static bool scan(Byte *list, unsigned group, Byte *predicate) {
    const uint32_t version = word_at(list, 0x1c);
    for (uint32_t index = 0; ; ++index) {
        if (word_at(list, 0x1c) != version)
            ((RaiseVersion)(image + 0x9e89180))(NULL);
        if (index >= word_at(list, 0x18))
            return false;
        Byte *items = pointer_at(list, 0x10);
        if (!items)
            ((Raise)(image + 0x461ff0))();
        if (index >= word_at(items, 0x18))
            ((Raise)(image + 0x462000))();
        if (accepts(pointer_at(items, 0x20 + (size_t)index * sizeof(Byte *)), group, predicate))
            return true;
    }
}

__declspec(dllexport) void ba_bind_aura_effect_scan(Byte *base) {
    image = base;
}

__declspec(dllexport) uint8_t ba_aura_effect_scan(Byte *entity, Byte *predicate, uint32_t mode,
                                                 Byte *method) {
    static const size_t holder_offsets[] = {0xa0, 0xf8, 0x100, 0x288};
    static const size_t collection_offsets[] = {0x38, 0x10, 0x10, 0x10};
    static const size_t any_method_slots[] = {0xde39068, 0xde39060, 0xde39058, 0xde39070};
    EffectQuery original = (EffectQuery)pointer_at(pointer_at(entity, 0), 0x4a8);
    if ((Byte *)original != image + 0x12a4c10 || mode || !predicate || !image[0xe19d895] ||
        !image[0xe1b5faf] || !image[0xe19e0ce] || !image[0xe19e0cf] ||
        !image[0xe19e0d0] || !image[0xe19e0d1])
        return original(entity, predicate, mode, method);
    Byte *lists[4];
    for (unsigned group = 0; group < 4; ++group) {
        Byte *holder = pointer_at(entity, holder_offsets[group]);
        lists[group] = holder ? pointer_at(holder, collection_offsets[group]) : NULL;
        if (!uses_list_enumerator(lists[group], any_method_slots[group]))
            return original(entity, predicate, mode, method);
    }
    for (unsigned group = 0; group < 4; ++group)
        if (scan(lists[group], group, predicate))
            return 1;
    return 0;
}
