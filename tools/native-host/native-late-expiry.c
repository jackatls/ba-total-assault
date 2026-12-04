#include <stdint.h>
#include <string.h>

typedef uint8_t Byte;
typedef Byte *(*Allocate)(Byte *);
typedef void (*Barrier)(Byte *, Byte *);
typedef void (*ConstructDelegate)(Byte *, Byte *, Byte *, void *);

static Byte *image;

static Byte *type_at(size_t offset) {
    Byte *type;
    memcpy(&type, image + offset, sizeof(type));
    return type;
}

__declspec(dllexport) void ba_bind_late_handler(Byte *base) {
    image = base;
}

__declspec(dllexport) Byte *ba_create_late_handler(Byte *captured) {
    Allocate allocate = (Allocate)(image + 0x461fc0);
    Byte *closure = allocate(type_at(0xdd6e720));
    if (!closure)
        return NULL;
    memcpy(closure + 0x10, &captured, sizeof(captured));
    ((Barrier)(image + 0x461d50))(closure + 0x10, captured);
    Byte *action = allocate(type_at(0xdd34a00));
    if (action)
        ((ConstructDelegate)(image + 0x6031bc0))(action, closure, type_at(0xde83b50), NULL);
    return action;
}
