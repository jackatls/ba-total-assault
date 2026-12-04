#include <stdbool.h>
#include <stdint.h>
#include <string.h>

typedef uint8_t Byte;
typedef Byte *(*KeyFactory)(Byte *, Byte *);
typedef Byte *(*Lookup)(Byte *, uint32_t, Byte *, Byte *);
typedef void (*Raise)(void);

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

/* A missing slot rules out the whole tuple. Re-read live entries on each call.
   A possible hit, custom comparer or unfamiliar layout takes the original path. */
static bool no_slot(Byte *repository, uint32_t slot) {
    if (!repository || !image[0xe19e161])
        return false;
    Byte *dictionary = pointer_at(repository, 0x20);
    if (!dictionary || pointer_at(dictionary, 0x30))
        return false;
    Byte *buckets = pointer_at(dictionary, 0x10);
    if (!buckets)
        return true;
    Byte *entries = pointer_at(dictionary, 0x18);
    if (!word_at(buckets, 0x18) || !entries)
        return false;
    const uint32_t capacity = word_at(entries, 0x18);
    if (!capacity || capacity > 16 || word_at(dictionary, 0x20) > capacity)
        return false;
    for (uint32_t index = 0; index < capacity; ++index) {
        if (word_at(entries, 0x28 + (size_t)index * 0x20) == slot)
            return false;
    }
    return true;
}

__declspec(dllexport) void ba_bind_skill_miss(Byte *base) {
    image = base;
}

__declspec(dllexport) Byte *ba_character_skill_query(Byte *actor, uint32_t slot, Byte *repository) {
    Byte *klass = pointer_at(actor, 0);
    KeyFactory factory = (KeyFactory)pointer_at(klass, 0xf28);
    if (factory == (KeyFactory)(image + 0x12a6dd0) && image[0xe19d89d]
            && pointer_at(actor, 0x3c8) && no_slot(repository, slot))
        return NULL;
    Byte *key = factory(actor, pointer_at(klass, 0xf30));
    if (!repository)
        ((Raise)(image + 0x461ff0))();
    return ((Lookup)(image + 0x12e9930))(repository, slot, key, NULL);
}

__declspec(dllexport) Byte *ba_support_skill_key(Byte *actor, uint32_t index, Byte *repository) {
    Byte *klass = pointer_at(actor, 0);
    KeyFactory factory = (KeyFactory)pointer_at(klass, 0x978);
    if (factory == (KeyFactory)(image + 0x12e1d20) && image[0xe19e139]
            && pointer_at(actor, 0x1a0) && no_slot(repository, index + 0x48))
        return (Byte *)UINTPTR_MAX;
    return factory(actor, pointer_at(klass, 0x980));
}
