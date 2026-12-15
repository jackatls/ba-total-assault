/* In-process comparison only. Select a pre-bound scan between battles.
 * QPC is optional and never used in the paired timing workers. */
#include <stdbool.h>
#include <stdint.h>
#ifdef BA_CLOCK78
#include <windows.h>
static int64_t ticks;
static uint64_t calls;
__declspec(dllexport) double ba_total78(uint64_t *count) {
    LARGE_INTEGER hz;
    QueryPerformanceFrequency(&hz);
    *count = calls;
    return 1000.0 * (double)ticks / hz.QuadPart;
}
#endif
typedef bool (*Scan)(void *, void *);
static Scan current;
static unsigned depth;
__declspec(dllexport) void ba_bind_passive_scan(void *image) { (void)image; }
__declspec(dllexport) int ba_select78(Scan next) {
    if (depth || !next) return 0;
    current = next;
#ifdef BA_CLOCK78
    ticks = calls = 0;
#endif
    return 1;
}
__declspec(dllexport) bool ba_passive_scan(void *processor, void *battle) {
    if (!current) return false;
    ++depth;
#ifdef BA_CLOCK78
    LARGE_INTEGER t0, t1;
    QueryPerformanceCounter(&t0);
#endif
    bool ok = current(processor, battle);
#ifdef BA_CLOCK78
    QueryPerformanceCounter(&t1);
    ticks += t1.QuadPart - t0.QuadPart;
    ++calls;
#endif
    --depth;
    return ok;
}
