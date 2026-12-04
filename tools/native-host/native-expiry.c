/* Handle empty removal results at native callers that already accept null. */
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

typedef const uint8_t Bytes;
typedef bool (*IsEmpty)(Bytes *, Bytes *);
typedef void (*RemoveDots)(Bytes *, Bytes *, Bytes *);
typedef Bytes *(*ApplyImmuneRemove)(Bytes *, Bytes *);
typedef Bytes *(*ApplyStatusRemove)(Bytes *, Bytes *, Bytes *);

static Bytes *image;

static Bytes *read_pointer(Bytes *base, size_t offset) {
    Bytes *value;
    memcpy(&value, base + offset, sizeof(value));
    return value;
}

static int32_t read_int(Bytes *base, size_t offset) {
    int32_t value;
    memcpy(&value, base + offset, sizeof(value));
    return value;
}

static bool empty_at(Bytes *processor, size_t offset, size_t method, size_t metadata) {
    Bytes *collection = read_pointer(processor, offset);
    return !collection || ((IsEmpty)(image + method))(collection, read_pointer(image, metadata));
}

static bool empty_list(Bytes *list) {
    return list && read_int(list, 0x18) == 0;
}

__declspec(dllexport) void ba_bind_expiry(Bytes *base) {
    image = base;
}

__declspec(dllexport) Bytes *ba_apply_immune_remove(Bytes *processor, Bytes *method) {
    // The verified caller treats a null removal result as an empty sequence.
    // Let the native method initialize its metadata and result type first.
    if (processor && image[0xe19e248] &&
        empty_at(processor, 0x20, 0x2cf4f60, 0xde45cf8) &&
        empty_at(processor, 0x28, 0x2cf4f60, 0xde45cf8))
        return NULL;
    return ((ApplyImmuneRemove)(image + 0x13062c0))(processor, method);
}

__declspec(dllexport) Bytes *ba_apply_status_remove(Bytes *processor, Bytes *battle, Bytes *method) {
    // This caller independently applies additions and computes its status
    // mask before consuming the optional removal sequence.
    if (processor && image[0xe19e2e8] &&
        empty_at(processor, 0x40, 0x2cf3560, 0xde45c90) &&
        empty_at(processor, 0x38, 0x2cf58a0, 0xde46078))
        return NULL;
    return ((ApplyStatusRemove)(image + 0x131a710))(processor, battle, method);
}

__declspec(dllexport) void ba_remove_expired_dots(Bytes *processor, Bytes *battle, Bytes *method) {
    if (processor && image[0xe19e1e3] &&
        empty_list(read_pointer(processor, 0x10)) && empty_list(read_pointer(processor, 0x18))) {
        // The original initializes two delegate fields even for empty lists.
        // Once initialized, both native RemoveAll operations return zero
        // without evaluating predicates or changing either list's version.
        Bytes *klass = read_pointer(image, 0xdd65818);
        if (klass && read_int(klass, 0xe0)) {
            Bytes *fields = read_pointer(klass, 0xb8);
            if (fields && read_pointer(fields, 8) && read_pointer(fields, 0x10))
                return;
        }
    }
    ((RemoveDots)(image + 0x12f25f0))(processor, battle, method);
}
