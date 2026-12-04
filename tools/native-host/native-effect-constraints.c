#include <stddef.h>
#include <stdint.h>
#include <string.h>

typedef uint8_t Byte;
typedef uint8_t (*Check)(Byte *, Byte *, Byte *);
typedef uint8_t (*Contains)(Byte *, uint32_t, Byte *);
typedef void (*Raise)(void);
typedef void (*RaiseVersion)(void *);

static Byte *image;
static Check originals[6];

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

/* These paths query the same signed minimum, optional maximum and match mode. */
static uint8_t matches(Byte *constraint, int32_t count) {
    const uint32_t mode = word_at(constraint, 0x20);
    if (mode != 1 && mode != 2)
        return 1;
    const int32_t maximum = (int32_t)word_at(constraint, 0x1c);
    const uint8_t in_range = count >= (int32_t)word_at(constraint, 0x18)
                          && (maximum < 0 || count <= maximum);
    return mode == 1 ? in_range : !in_range;
}

static uint8_t matches_empty(Byte *constraint) {
    const uint32_t mode = word_at(constraint, 0x20);
    const uint8_t positive_minimum = (int32_t)word_at(constraint, 0x18) > 0;
    if (mode == 2)
        return positive_minimum;
    return mode != 1 || !positive_minimum;
}

static int32_t matching_effects(Byte *effects, Byte *kinds, Byte *method) {
    const uint32_t version = word_at(effects, 0x1c);
    uint32_t count = 0;
    for (uint32_t index = 0;; ++index) {
        if (word_at(effects, 0x1c) != version)
            ((RaiseVersion)(image + 0x9e89180))(NULL);
        if ((int32_t)index >= (int32_t)word_at(effects, 0x18))
            return (int32_t)count;
        Byte *items = pointer_at(effects, 0x10);
        if (!items)
            ((Raise)(image + 0x461ff0))();
        if (index >= word_at(items, 0x18))
            ((Raise)(image + 0x462000))();
        Byte *effect = pointer_at(items, 0x20 + (size_t)index * sizeof(Byte *));
        if (!effect)
            ((Raise)(image + 0x461ff0))();
        if (((Contains)(image + 0x6b792f0))(kinds, word_at(effect, 0x40), method))
            ++count;
    }
}

__declspec(dllexport) void ba_bind_effect_constraints(Byte *base, const Check *fallbacks) {
    image = base;
    memcpy(originals, fallbacks, sizeof(originals));
}

__declspec(dllexport) uint8_t ba_check_effect_constraint(Byte *constraint, Byte *effects, Byte *method,
                                                        unsigned index) {
    static const size_t field_offsets[] = {0x38, 0x40, 0x58, 0x60, 0x68, 0x70};
    if (!constraint || !image[0xe19ed5c + index])
        return originals[index](constraint, effects, method);
    Byte *filter = pointer_at(constraint, field_offsets[index]);
    if (!filter)
        return constraint[0x88] & 1;
    if (index != 5)
        return originals[index](constraint, effects, method);
    if (!effects || !word_at(effects, 0x18))
        return matches_empty(constraint);
    Byte *kinds = pointer_at(filter, 0x10);
    if (!kinds)
        return matches_empty(constraint);
    if ((int32_t)word_at(kinds, 0x18) <= 0)
        return matches(constraint, 0);
    if (!image[0xe19ed6f])
        return originals[index](constraint, effects, method);
    Byte *contains_method = pointer_at(image, 0xddd5490);
    return matches(constraint, matching_effects(effects, kinds, contains_method));
}
