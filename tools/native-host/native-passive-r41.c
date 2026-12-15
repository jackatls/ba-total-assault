/* R41 fork of native-passive-r40.c to keep the R40 control build intact.
 * Experimental replacement for --experimental-passive-scan, exact offline
 * image only. The existing loader checks the assembly and metadata hashes.
 * This translation unit also builds the original traversal for comparison. */
#define ba_passive_scan ba_reference_passive_scan
#include "native-passive-scan.c"
#undef ba_passive_scan
#include <immintrin.h>

#ifdef __FAST_MATH__
#error "Do not compile the native movement checks with fast math"
#endif
#pragma STDC FP_CONTRACT OFF

enum { HANDLERS, EMPTY, DISARMED, SUPPORT, BUILDS, REUSE, ADVANCED, FALLBACK,
       SKILLS, SKILL_CALLBACKS, NCOUNTS };
enum { DIRECT, DIRECT_STILL, DIRECT_MOTION, SUPPORT_STILL, SUPPORT_MOTION, NROUTES };
#if defined(BA_R40_DIAGNOSTIC) || defined(BA_R41_DIAGNOSTIC)
static uint64_t routes[NROUTES];
#define ROUTE(index) (++routes[index])
__declspec(dllexport) void ba_passive_r41_counts(uint64_t *output) {
    memcpy(output, routes, sizeof(routes));
}
static uint64_t counts[NCOUNTS];
#define RECORD(route) (++counts[route])
__declspec(dllexport) void ba_passive_r40_counts(uint64_t *output) {
    memcpy(output, counts, sizeof(counts));
}
#else
#define RECORD(route) ((void)0)
#define ROUTE(index) ((void)0)
#endif

typedef struct {
    /* Valid only until a handler or skill can execute native code. */
    Bytes *owner;
    __m128 center, delta;
    float threshold;
    bool direct;
#ifdef BA_R78_INTERIOR
    /* Scalar values only, with the same lifetime as owner. */
    uint64_t prior_bits, result_bits;
    bool valid, displaced;
#endif
} Movement;

static __m128 pair_at(const Bytes *p, size_t offset) {
    return _mm_castsi128_ps(_mm_loadl_epi64((const __m128i *)(p + offset)));
}

static bool finite_pair(__m128 v) {
    __m128i exponent = _mm_set1_epi32(0x7f800000);
    __m128i mask = _mm_cmpeq_epi32(_mm_and_si128(_mm_castps_si128(v), exponent), exponent);
    return !_mm_movemask_epi8(mask);
}

/* CalcPositionCenter (0x126fbd0) reads through IEnumerable<T>. Reject a
 * custom enumerator even when the object looks like a List<T>. */
static bool plain_list(Bytes *list) {
    Bytes *klass = pointer_at(list, 0);
    Bytes *interface = pointer_at(image, 0xdd40f80);
    if (!klass || !interface || !(interface[0x132] & 1))
        return false;
    uint16_t length;
    memcpy(&length, klass + 0x12a, sizeof(length));
    Bytes *pairs = pointer_at(klass, 0xb0);
    if (!pairs)
        return false;
    for (uint16_t i = 0; i < length; ++i) {
        Bytes *pair = pairs + (size_t)i * 16;
        if (pointer_at(pair, 0) == interface) {
            int32_t slot = (int32_t)word_at(pair, 8);
            return slot >= 0 && pointer_at(klass, 0x138 + (size_t)slot * 16) == image + 0x6dc9a10;
        }
    }
    /* IEnumerable<derived> can be consumed covariantly. Resolve the
     * class slot via the first, type-only step of the engine's 0x41ca90
     * lookup. Do not call the object-specific fallback or an enumerator. */
    if (!(klass[0x132] & 1) || (klass[0x133] & 0x10))
        return false;
    typedef Bytes *(*ClassSlot)(Bytes *, Bytes *, uint32_t);
    Bytes *slot = ((ClassSlot)(image + 0x41c7f0))(klass, interface, 0);
    return slot && pointer_at(slot, 0) == image + 0x6dc9a10;
}

static bool derives(Bytes *klass, Bytes *parent) {
    unsigned depth = parent[0x12c];
    return depth != 0 && klass[0x12c] >= depth &&
           pointer_at(pointer_at(klass, 0xc8), (depth - 1) * 8) == parent;
}

/* The supported branch of 0x1572b30 uses the living-character list. The
 * three ancestry tests are in the order used by 0x126fe72..0x126ff13.
 * Keep each axis in float32, add members in list order, divide once. No
 * horizontal reduction or reciprocal approximation. For a filtered-empty
 * group the original engine has a second policy; leave that path intact. */
static bool center_of(Bytes *list, __m128 zero, __m128 *center) {
    if (!list || !plain_list(list))
        return false;
    uint32_t n = word_at(list, 0x18);
    Bytes *array = pointer_at(list, 0x10);
    if (!n || n > INT32_MAX || !array || n > word_at(array, 0x18))
        return false;
    Bytes *skip_a = pointer_at(image, 0xdd5d048);
    Bytes *skip_b = pointer_at(image, 0xdd59e30);
    Bytes *characters = pointer_at(image, 0xdd58b58);
    if (!skip_a || !skip_b || !characters ||
        !skip_a[0x12c] || !skip_b[0x12c] || !characters[0x12c])
        return false;
    __m128 sum = zero;
    int32_t used = 0;
    for (uint32_t i = 0; i < n; ++i) {
        Bytes *member = pointer_at(array, 0x20 + (size_t)i * 8);
        Bytes *klass = member ? pointer_at(member, 0) : NULL;
        if (!klass || !pointer_at(klass, 0xc8))
            return false;
        if (derives(klass, skip_a) || derives(klass, skip_b))
            continue;
        if (derives(klass, characters) && (member[0x20f] || word_at(member, 0x348)))
            continue;
        if (pointer_at(klass, 0x208) != image + 0x12c6680)
            return false;
        Bytes *body = pointer_at(member, 0x60);
        if (!body)
            return false;
        __m128 position = pair_at(body, 0x18);
        if (!finite_pair(position))
            return false;
        sum = _mm_add_ps(position, sum);
        ++used;
    }
    if (!used)
        return false;
    *center = _mm_div_ps(sum, _mm_set1_ps((float)used));
    return finite_pair(*center);
}

static bool support_position(Bytes *owner, Bytes *battle, __m128 zero, __m128 *center) {
    Bytes *type = pointer_at(owner, 0);
    if (!type || pointer_at(type, 0x208) != image + 0x12e1b30 ||
        pointer_at(type, 0x1e8) != image + 0x12e1ac0 || !battle ||
        pointer_at(owner, 0x108) != battle)
        return false;
    Bytes *battle_type = pointer_at(battle, 0);
    if (!battle_type || pointer_at(battle_type, 0x188) != image + 0x13fb6b0)
        return false;
    Bytes *group = pointer_at(battle, 0x240);
    if (!group)
        return false;
    uint32_t team = word_at(owner, 0x138);
    if (word_at(group, 0x18) != team) {
        if (pointer_at(battle_type, 0x1a8) != image + 0x1445a00)
            return false;
        group = pointer_at(battle, 0x340);
        if (!group || word_at(group, 0x18) != team)
            return false;
    }
    Bytes *all = pointer_at(group, 0x38);
    if (!all || !word_at(all, 0x18) || !group[0x50])
        return false;
    return center_of(pointer_at(group, 0x40), zero, center);
}

/* Stationary (0x15c4e40) and moving (0x15c4b60) use the same two
 * float32 differences in the same order. Their counter, position and
 * activation rules differ. A trigger or cancellation is left to the
 * original method, before any fields have been written. */
#ifdef BA_R78_INTERIOR
#include "native-geometry-r78.h"
static bool advance_interior(Bytes *handler, Movement *sample, bool moving) {
    if (!geometry78(handler, sample))
        return false;
    bool displaced = sample->displaced;
#else
static bool advance_interior(Bytes *handler, const Movement *sample, bool moving) {
    __m128 previous = pair_at(handler, 0x68);
    if (!finite_pair(previous))
        return false;
    __m128 diff = _mm_sub_ps(_mm_sub_ps(sample->center, sample->delta), previous);
    __m128 squares = _mm_mul_ps(diff, diff);
    __m128 distance = _mm_add_ss(squares, _mm_shuffle_ps(squares, squares, 0x55));
    bool displaced = _mm_ucomigt_ss(distance, _mm_set_ss(sample->threshold)) != 0;
#endif
    uint32_t frames = word_at(handler, 0x54);
    bool write_position = true;
    if (displaced != moving) {
        frames = 0;
    } else {
        Bytes *skill = pointer_at(handler, 0x38);
        if (!skill)
            return false;
        int64_t cooldown;
        memcpy(&cooldown, skill + 0x178, sizeof(cooldown));
        if (cooldown <= 0)
            ++frames;
        else
            write_position = false;
    }
    int32_t limit = (int32_t)word_at(handler, 0x50);
    if (moving) {
        /* 0x15c4c72..0x15c4d41: non-positive counts can cancel an
         * active spawner. Positive counts above the limit can trigger. */
        if ((int32_t)frames <= 0 ? handler[0x58] == 1 : (int32_t)frames > limit)
            return false;
    } else if (handler[0x58] ? frames == 0 : (int32_t)frames > limit) {
        return false;
    }
    if (write_position) {
#ifdef BA_R78_INTERIOR
        memcpy(handler + 0x54, &frames, sizeof(frames));
        memcpy(handler + 0x68, &sample->result_bits, sizeof(sample->result_bits));
#else
        __m128 position = displaced ? sample->center : _mm_add_ps(sample->delta, previous);
        memcpy(handler + 0x54, &frames, sizeof(frames));
        _mm_storel_epi64((__m128i *)(handler + 0x68), _mm_castps_si128(position));
#endif
    }
    return true;
}

/* Verify both virtual targets before reading owner-specific fields. The
 * original displacement query 0x11ccd40 invokes the frame delegate even
 * when it returns the default vector. Only the two read-only delegates
 * forwarding to 0x13fb060 are eligible for reuse. */
static bool read_movement(Movement *sample, Bytes *owner, Bytes *battle) {
    Bytes *body = pointer_at(owner, 0x60);
    Bytes *delegate = body ? pointer_at(body, 0x30) : NULL;
    Bytes *type = pointer_at(owner, 0);
    if (!battle || !type || !delegate || pointer_at(delegate, 0x40) != owner ||
        !image[0xe191435])
        return false;
    Bytes *position = pointer_at(type, 0x208);
    Bytes *clock = pointer_at(delegate, 0x18);
    bool direct = position == image + 0x12c6680;
    if (direct) {
        if (clock != image + 0x12c5660 || pointer_at(owner, 0x298) != battle)
            return false;
    } else if (position != image + 0x12e1b30 || clock != image + 0x12e8650 ||
               !image[0xe1a2746] || !image[0xe19d4de]) {
        return false;
    }
    Bytes *time = pointer_at(battle, 0x1a0);
    Bytes *vector_type = pointer_at(image, 0xdd5f538);
    Bytes *limit_type = pointer_at(image, 0xdd56808);
    Bytes *constants = vector_type ? pointer_at(vector_type, 0xb8) : NULL;
    Bytes *limits = limit_type ? pointer_at(limit_type, 0xb8) : NULL;
    if (!time || !constants || !limits)
        return false;
    __m128 zero = pair_at(constants, 0);
    __m128 delta = word_at(body, 0x84) == word_at(time, 0x30) ? pair_at(body, 0x7c) : zero;
    if (!finite_pair(delta))
        return false;
    __m128 center;
    if (direct) {
        center = pair_at(body, 0x18);
        if (!finite_pair(center))
            return false;
    } else if (!support_position(owner, battle, zero, &center)) {
        return false;
    }
    sample->center = center;
    sample->delta = delta;
    memcpy(&sample->threshold, limits, sizeof(sample->threshold));
    sample->direct = direct;
#ifdef BA_R78_INTERIOR
    sample->valid = false;
#endif
    sample->owner = owner;
    return true;
}

static bool movement(Movement *sample, Bytes *handler, Bytes *battle, bool moving) {
    Bytes *owner = pointer_at(handler, 0x20);
    /* The two handlers have separate metadata initialization sites. */
    size_t first = moving ? 0xe1a2ab2 : 0xe1a2ab4;
    if (!owner || !image[first] || !image[first + 1])
        return false;
    if (sample->owner != owner) {
        if (!read_movement(sample, owner, battle))
            return false;
        RECORD(BUILDS);
    } else {
        RECORD(REUSE);
    }
    if (sample->direct) {
        ROUTE(DIRECT);
    } else {
        RECORD(SUPPORT);
    }
    if (!advance_interior(handler, sample, moving))
        return false;
    ROUTE(sample->direct ? (moving ? DIRECT_MOTION : DIRECT_STILL)
                         : (moving ? SUPPORT_MOTION : SUPPORT_STILL));
    return true;
}

static void dispatch(Movement *sample, Bytes *handler, Bytes *battle) {
    Bytes *klass = pointer_at(handler, 0);
    Bytes *target = pointer_at(klass, 0x198);
    RECORD(HANDLERS);
    if (target == image + 0x15bd1f0) { /* ret */
        RECORD(EMPTY);
        return;
    }
    if (target == image + 0x15c8330 && image[0xe1a2ad1] && handler[0x40] != 1 &&
        pointer_at(klass, 0x1a8) == image + 0x15c8400) {
        /* 0x15c8400 calls 0x15c8430, which returns false before any other
         * work for an unarmed handler. The caller then clears the flag. */
        handler[0x40] = 0;
        RECORD(DISARMED);
        return;
    }
    bool moving = target == image + 0x15c4b60;
    if ((moving || target == image + 0x15c4e40) && movement(sample, handler, battle, moving)) {
        RECORD(ADVANCED);
        return;
    }
    sample->owner = NULL;
    RECORD(FALLBACK);
    ((HandlerUpdate)target)(handler, battle, pointer_at(klass, 0x1a0));
}

/* Same live enumerator checks as native-passive-scan.c. The sample never
 * crosses an unknown callback, processor boundary or frame boundary. */
static void walk_handlers(Movement *sample, Bytes *handlers, Bytes *battle) {
    if (!handlers) {
        ((Throw)(image + 0x461ff0))();
        return;
    }
    uint32_t version = word_at(handlers, 0x1c);
    for (uint32_t i = 0; check_version(handlers, 0x1c, version) && i < word_at(handlers, 0x18); ++i) {
        Bytes *items = pointer_at(handlers, 0x10);
        if (!check_array(items, i))
            return;
        Bytes *handler = pointer_at(items, 0x20 + (size_t)i * 8);
        if (!handler) {
            ((Throw)(image + 0x461ff0))();
            return;
        }
        dispatch(sample, handler, battle);
    }
}

__declspec(dllexport) bool ba_passive_scan(Bytes *processor, Bytes *battle) {
    Movement sample = {0};
    Bytes *dict = pointer_at(processor, 0x18);
    if (!dict)
        return false;
    uint32_t version = word_at(dict, 0x2c);
    uint32_t i = 0;
    while (check_version(dict, 0x2c, version)) {
        Bytes *entry;
        do {
            if (i >= word_at(dict, 0x20))
                return true;
            Bytes *entries = pointer_at(dict, 0x18);
            if (!check_array(entries, i))
                return true;
            entry = entries + 0x20 + (size_t)i++ * 0x18;
        } while (word_at(entry, 0) & 0x80000000u);
        Bytes *volatile skill = pointer_at(entry, 8);
        walk_handlers(&sample, pointer_at(entry, 0x10), battle);
        RECORD(SKILLS);
        if (!skill || skill[0x88] == 1) {
            sample.owner = NULL;
            RECORD(SKILL_CALLBACKS);
        }
        tick_skill(skill);
    }
    return true;
}
