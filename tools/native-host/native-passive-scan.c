/* Walk the original passive dictionary and handler lists without iterator copies. */
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

typedef uint8_t Bytes;
typedef void (*HandlerUpdate)(Bytes *, Bytes *, const void *);
typedef void (*SkillUpdate)(Bytes *, const void *);
typedef void (*Throw)(void);
typedef void (*ThrowVersion)(const void *);

static Bytes *image;

static Bytes *pointer_at(const Bytes *object, size_t offset) {
    Bytes *value;
    memcpy(&value, object + offset, sizeof(value));
    return value;
}

static uint32_t word_at(const Bytes *object, size_t offset) {
    uint32_t value;
    memcpy(&value, object + offset, sizeof(value));
    return value;
}

static bool check_version(const Bytes *object, size_t offset, uint32_t version) {
    if (word_at(object, offset) == version)
        return true;
    ((ThrowVersion)(image + 0x9e89180))(NULL);
    return false;
}

static bool check_array(const Bytes *array, uint32_t index) {
    if (!array) {
        ((Throw)(image + 0x461ff0))();
        return false;
    }
    if (index >= word_at(array, 0x18)) {
        ((Throw)(image + 0x462000))();
        return false;
    }
    return true;
}

static void update_handlers(Bytes *handlers, Bytes *battle) {
    if (!handlers) {
        ((Throw)(image + 0x461ff0))();
        return;
    }
    const uint32_t version = word_at(handlers, 0x1c);
    for (uint32_t index = 0; check_version(handlers, 0x1c, version) && index < word_at(handlers, 0x18); ++index) {
        Bytes *items = pointer_at(handlers, 0x10);
        if (!check_array(items, index))
            return;
        Bytes *handler = pointer_at(items, 0x20 + (size_t)index * 8);
        if (!handler) {
            ((Throw)(image + 0x461ff0))();
            return;
        }
        Bytes *klass = pointer_at(handler, 0);
        ((HandlerUpdate)pointer_at(klass, 0x198))(handler, battle, pointer_at(klass, 0x1a0));
    }
}

static void tick_skill(Bytes *skill) {
    if (!skill) {
        ((Throw)(image + 0x461ff0))();
        return;
    }
    if (skill[0x88] == 1) {
        ((SkillUpdate)(image + 0x15c9870))(skill, NULL);
        return;
    }
    uint32_t frame = word_at(skill, 0x84) + 1;
    uint64_t cooldown;
    memcpy(&cooldown, skill + 0x178, sizeof(cooldown));
    --cooldown;
    memcpy(skill + 0x84, &frame, sizeof(frame));
    memcpy(skill + 0x178, &cooldown, sizeof(cooldown));
}

__declspec(dllexport) void ba_bind_passive_scan(Bytes *base) {
    image = base;
}

__declspec(dllexport) bool ba_passive_scan(Bytes *processor, Bytes *battle) {
    Bytes *dictionary = pointer_at(processor, 0x18);
    if (!dictionary)
        return false;
    const uint32_t version = word_at(dictionary, 0x2c);
    uint32_t index = 0;
    while (check_version(dictionary, 0x2c, version)) {
        Bytes *entry;
        do {
            if (index >= word_at(dictionary, 0x20))
                return true;
            Bytes *entries = pointer_at(dictionary, 0x18);
            if (!check_array(entries, index))
                return true;
            entry = entries + 0x20 + (size_t)index++ * 0x18;
        } while (word_at(entry, 0) & 0x80000000u);
        // Native MoveNext captures the pair before any handler can edit it.
        Bytes *volatile skill = pointer_at(entry, 8);
        update_handlers(pointer_at(entry, 0x10), battle);
        tick_skill(skill);
    }
    return true;
}
