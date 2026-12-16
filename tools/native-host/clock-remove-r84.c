/* CPU-local ProcessRemove diagnostic. Never used by the timed native worker. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
typedef void (*Original)(void *,void *);
static Original target;
static uint64_t calls,ticks;
static unsigned depth;
__declspec(dllexport) int begin84(Original method) {
    if(!method || depth) return 0;
    target=method;
    ticks=calls=0;
    return 1;
}
__declspec(dllexport) void measure84(void *battle,void *method) {
    LARGE_INTEGER a,b;
    ++depth;
    QueryPerformanceCounter(&a);
    target(battle,method);
    QueryPerformanceCounter(&b);
    ticks+=(uint64_t)(b.QuadPart-a.QuadPart);
    ++calls;
    --depth;
}
__declspec(dllexport) int64_t end84(uint64_t *out) {
    LARGE_INTEGER hz;
    if(!out || depth || !QueryPerformanceFrequency(&hz)) return 0;
    out[0]=calls;
    out[1]=ticks;
    return hz.QuadPart;
}
