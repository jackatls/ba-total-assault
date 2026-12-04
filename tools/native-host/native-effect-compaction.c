#include <stdbool.h>
#include <stdint.h>
#include <string.h>

typedef uint8_t Byte;
typedef int32_t (*RemoveAll)(Byte *, Byte *, Byte *);
typedef void (*Clear)(Byte *, uint32_t, uint32_t, Byte *);
typedef void (*Barrier)(Byte *, Byte *);
typedef void (*Raise)(void);
typedef Byte *(*Allocate)(Byte *);
typedef uint32_t (*Condition)(Byte *, Byte *);
typedef void (*OptionalCondition)(uint16_t *, uint32_t, Byte *);
typedef void (*MarkExpired)(Byte *, uint32_t, Byte *);
typedef void (*ObjectCall)(Byte *, Byte *, Byte *);
typedef void (*AuxiliaryEvent)(Byte *, Byte *, uint8_t, uint32_t, Byte *);

enum { MAX_ENTRIES = 64 };
typedef enum { FLAG, DEADLINE, GROUP } Predicate;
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

static Byte *element_at(Byte *items, uint32_t index) {
    return pointer_at(items, 0x20 + (size_t)index * sizeof(Byte *));
}

static int32_t original(Byte *list, Byte *predicate, Byte *method) {
    return ((RemoveAll)(image + 0x6dca6d0))(list, predicate, method);
}

static bool uses_native_predicate(Byte *method, Byte *predicate) {
    Byte *owner = method ? pointer_at(method, 0x20) : NULL;
    Byte *context = owner ? pointer_at(owner, 0xc0) : NULL;
    Byte *invoke = context ? pointer_at(context, 0xd8) : NULL;
    return predicate && !pointer_at(predicate, 0x68) &&
        invoke && pointer_at(invoke, 8) == image + 0x792ddf0;
}

static int selected(Byte *entry, Predicate kind) {
    if (!entry)
        return -1;
    if (kind == FLAG)
        return entry[0x20] != 0;
    if (kind == GROUP)
        return word_at(entry, 0x40) == 8 && word_at(entry, 0xb8) == 0;
    Byte *specification = pointer_at(entry, 0x58);
    return specification ? (int32_t)word_at(entry, 0x4c) >= (int32_t)word_at(specification, 0x164) : -1;
}

static int32_t compact(Byte *list, Byte *predicate, Byte *method, Predicate kind) {
    const uint32_t count = word_at(list, 0x18);
    if (!count)
        return 0;
    Byte *items = pointer_at(list, 0x10);
    if (!items || count > MAX_ENTRIES || count > word_at(items, 0x18))
        return original(list, predicate, method);

    // Evaluate the current array once. When a getter would throw, leave the
    // original operation to reproduce its partial progress before the error.
    uint64_t removed = 0;
    for (uint32_t index = 0; index < count; ++index) {
        const int match = selected(element_at(items, index), kind);
        if (match < 0)
            return original(list, predicate, method);
        removed |= (uint64_t)match << index;
    }
    if (!removed)
        return 0;

    uint32_t write = (uint32_t)__builtin_ctzll(removed);
    for (uint32_t read = write + 1; read < count; ++read) {
        if (removed & (UINT64_C(1) << read))
            continue;
        Byte *entry = element_at(items, read);
        Byte *slot = items + 0x20 + (size_t)write++ * sizeof(entry);
        memcpy(slot, &entry, sizeof(entry));
        ((Barrier)(image + 0x461d50))(slot, entry);
    }
    ((Clear)(image + 0x9e8b480))(items, write, count - write, NULL);
    store_word(list, 0x18, write);
    store_word(list, 0x1c, word_at(list, 0x1c) + 1);
    return (int32_t)(count - write);
}

__declspec(dllexport) void ba_bind_effect_compaction(Byte *base) {
    image = base;
}

__declspec(dllexport) int32_t ba_effect_compaction(Byte *list, Byte *predicate, Byte *method) {
    if (!list || !uses_native_predicate(method, predicate))
        return original(list, predicate, method);
    Byte *matcher = pointer_at(predicate, 0x18);
    if ((matcher == image + 0x13055f0 && image[0xe19e23e]) ||
        (matcher == image + 0x12fc930 && image[0xe19e1f6]))
        return compact(list, predicate, method, FLAG);
    if (matcher == image + 0x12fc970)
        return compact(list, predicate, method, DEADLINE);
    if (matcher == image + 0x155e8c0)
        return compact(list, predicate, method, GROUP);
    return original(list, predicate, method);
}

static void notify_expiration(Byte *battle, Byte *entry) {
    Byte *record = pointer_at(entry, 0x10);
    Byte *event = ((Allocate)(image + 0x461fc0))(pointer_at(image, 0xdd509d8));
    if (!event)
        ((Raise)(image + 0x461ff0))();
    ((ObjectCall)(image + 0x1419070))(event, record, NULL);
    ((ObjectCall)(image + 0x13f9720))(battle, event, NULL);

    record = pointer_at(entry, 0x10);
    if (!record)
        ((Raise)(image + 0x461ff0))();
    Byte *effect = pointer_at(record, 0x80);
    if (effect) {
        uint8_t flag = entry[0x22];
        uint32_t parameter = word_at(entry, 0x24);
        Byte *aux = ((Allocate)(image + 0x461fc0))(pointer_at(image, 0xdd56450));
        if (!aux)
            ((Raise)(image + 0x461ff0))();
        ((AuxiliaryEvent)(image + 0x1418ab0))(aux, effect, flag, parameter, NULL);
        ((ObjectCall)(image + 0x13f9890))(battle, aux, NULL);
    }
}

static void update_support_effect(Byte *battle, Byte *entry) {
    if (!entry)
        ((Raise)(image + 0x461ff0))();
    if (!entry[0x20]) {
        Byte *record = pointer_at(entry, 0x10);
        if (!record)
            ((Raise)(image + 0x461ff0))();
        Byte *effect = pointer_at(record, 0x80);
        Byte *condition = effect ? pointer_at(effect, 0x40) : NULL;
        if (!condition)
            return;
        uint32_t result = ((Condition)pointer_at(condition, 0x18))(pointer_at(condition, 0x40),
                                                                   pointer_at(condition, 0x28));
        uint16_t optional = 0;
        ((OptionalCondition)(image + 0x74e27f0))(&optional, result, pointer_at(image, 0xdddf350));
        if (!(optional & 0x100))
            return;
        ((MarkExpired)(image + 0x56bfa30))(entry, 0, pointer_at(image, 0xddb41b8));
    }
    notify_expiration(battle, entry);
}

__declspec(dllexport) Byte *ba_support_effect_snapshot(Byte *source, Byte *list_type, Byte *battle) {
    Allocate allocate = (Allocate)(image + 0x461fc0);
    if (!source || !battle || pointer_at(source, 0) != list_type || !(list_type[0x132] & 1))
        return allocate(list_type);
    const uint32_t count = word_at(source, 0x18);
    Byte *items = pointer_at(source, 0x10);
    Byte *static_owner = pointer_at(image, 0xdd65818);
    Byte *statics = static_owner && word_at(static_owner, 0xe0) ? pointer_at(static_owner, 0xb8) : NULL;
    Byte *predicate = statics ? pointer_at(statics, 8) : NULL;
    Byte *method = pointer_at(image, 0xddc9bc0);
    if (!items || !count || count > MAX_ENTRIES || count > word_at(items, 0x18) ||
        !image[0xe19e1f6] || !uses_native_predicate(method, predicate) ||
        pointer_at(predicate, 0x18) != image + 0x12fc930)
        return allocate(list_type);

    // The original List constructor snapshots before RemoveAll. Keep those
    // same references live until the expiration callbacks have finished.
    Byte *snapshot[MAX_ENTRIES];
    memcpy(snapshot, items + 0x20, count * sizeof(*snapshot));
    compact(source, predicate, method, FLAG);
    for (uint32_t index = 0; index < count; ++index)
        update_support_effect(battle, snapshot[index]);
    return (Byte *)1;
}
