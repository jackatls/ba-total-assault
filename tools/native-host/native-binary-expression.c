/* Invoke native AST operands directly for relational and logical operators. */
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

typedef uint8_t Bytes;
typedef void (*Visit)(Bytes *, Bytes *, Bytes *);
typedef int32_t (*Compare)(Bytes *, Bytes *);
typedef bool (*ConvertBoolean)(Bytes *, Bytes *);
typedef Bytes *(*Box)(Bytes *, const void *);
typedef void (*Barrier)(Bytes **, Bytes *);
typedef void (*RaiseNull)(void);

enum Operator {
    LOGICAL_AND, LOGICAL_OR, NOT_EQUAL, LESS_EQUAL,
    GREATER_EQUAL, LESS, GREATER, EQUAL,
};

static Bytes *image;
static Visit visit_original;
static Bytes *int32_class;
static Bytes *int64_class;

static Bytes *read_pointer(const Bytes *object, size_t offset) {
    Bytes *value;
    memcpy(&value, object + offset, sizeof(value));
    return value;
}

static int32_t read_int(const Bytes *object, size_t offset) {
    int32_t value;
    memcpy(&value, object + offset, sizeof(value));
    return value;
}

static bool class_initialized(size_t type_slot) {
    Bytes *klass = read_pointer(image, type_slot);
    return klass && read_int(klass, 0xe0);
}

static int64_t integral_value(const Bytes *boxed, const Bytes *klass) {
    if (klass == int32_class)
        return read_int(boxed, 0x10);
    int64_t value;
    memcpy(&value, boxed + 0x10, sizeof(value));
    return value;
}

static int32_t compare_operands(Bytes *left, Bytes *right) {
    // The original comparison chooses either operand's type. Two signed
    // integers compare identically in either width if both fit that width.
    // Keep the original conversion for mixed values that could overflow.
    if (left && right && int32_class &&
        image[0xe19cb6e] && image[0xe19cb6d] && image[0xe1c3d06]) {
        const Bytes *left_class = read_pointer(left, 0);
        const Bytes *right_class = read_pointer(right, 0);
        if ((left_class == int32_class || left_class == int64_class) &&
            (right_class == int32_class || right_class == int64_class)) {
            const int64_t a = integral_value(left, left_class);
            const int64_t b = integral_value(right, right_class);
            if (left_class == right_class ||
                (a >= INT32_MIN && a <= INT32_MAX && b >= INT32_MIN && b <= INT32_MAX))
                return (a > b) - (a < b);
        }
    }
    return ((Compare)(image + 0x1235600))(left, right);
}

static Bytes *evaluate(Bytes *visitor, Bytes *operand) {
    if (!operand) {
        ((RaiseNull)(image + 0x461ff0))();
        return NULL;
    }
    Bytes *klass = read_pointer(operand, 0);
    Visit accept = (Visit)read_pointer(klass, 0x178);
    accept(operand, visitor, read_pointer(klass, 0x180));
    return read_pointer(visitor, 0x18);
}

static bool compare_result(int32_t operation, int32_t comparison) {
    switch (operation) {
    case NOT_EQUAL:     return comparison != 0;
    case LESS_EQUAL:    return comparison <= 0;
    case GREATER_EQUAL: return comparison >= 0;
    case LESS:          return comparison < 0;
    case GREATER:       return comparison > 0;
    case EQUAL:         return comparison == 0;
    default:            return false;
    }
}

__declspec(dllexport) void ba_bind_binary_expression(Bytes *base, Visit original) {
    image = base;
    visit_original = original;
}

__declspec(dllexport) void ba_bind_integral_comparison(Bytes *int32_type, Bytes *int64_type) {
    int32_class = int32_type;
    int64_class = int64_type;
}

__declspec(dllexport) void ba_visit_binary_expression(Bytes *visitor, Bytes *expression, Bytes *method) {
    if (!visitor || !expression || !image[0xe19cb71]) {
        visit_original(visitor, expression, method);
        return;
    }
    const int32_t operation = read_int(expression, 0x20);
    const bool logical = operation == LOGICAL_AND || operation == LOGICAL_OR;
    const size_t type_slot = logical ? 0xdd4f488 : 0xdd51590;
    if ((uint32_t)operation > EQUAL || !class_initialized(type_slot)) {
        visit_original(visitor, expression, method);
        return;
    }

    bool result;
    // The native closure retains the left result across the right visit.
    // Keep it rooted in this stack frame while the native right visit runs.
    Bytes *volatile left = evaluate(visitor, read_pointer(expression, 0x10));
    if (logical) {
        ConvertBoolean convert = (ConvertBoolean)(image + 0x9d84280);
        result = convert(left, NULL);
        if (result == (operation == LOGICAL_AND))
            result = convert(evaluate(visitor, read_pointer(expression, 0x18)), NULL);
    } else {
        Bytes *right = evaluate(visitor, read_pointer(expression, 0x18));
        result = compare_result(operation, compare_operands(left, right));
    }

    Box box = (Box)(image + 0x44aa20);
    uint8_t value = result;
    Bytes **destination = (Bytes **)(visitor + 0x18);
    *destination = box(read_pointer(image, 0xdd4d0c0), &value);
    ((Barrier)(image + 0x461d50))(destination, *destination);
}
