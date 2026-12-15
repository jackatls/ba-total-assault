/* Separate diagnostic only. Measure complete R54 ranges in the actual
 * R76/R77 libraries. Never read a coroutine object or modify a result. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <string.h>
#include <stddef.h>
typedef struct { int32_t index; unsigned char *resume; } Result;
_Static_assert(sizeof(Result)==16 && offsetof(Result,resume)==8,"x64 result");
typedef void *(*Step)(Result *,void *,int32_t);
static Step functions[2];
static uintptr_t image;
enum { CALLS, RANGE, DONE, RESUME, TICKS, BAD, ORDER, WIDTH };
static uint64_t record[2][WIDTH];
static uint64_t sequence;

__declspec(dllexport) int init_clock77(uintptr_t base,Step regular,Step late) {
    if (!base || image || !regular || !late) return 0;
    image=base;
    functions[0]=regular;
    functions[1]=late;
    return 1;
}
static void mix(uint64_t x) {
    sequence=(sequence^x)*UINT64_C(1099511628211);
}
static void *measure(unsigned lane,Result *r,void *manager,int32_t index) {
    LARGE_INTEGER start,end;
    int ok=QueryPerformanceCounter(&start);
    void *entry=functions[lane](r,manager,index);
    int finish=QueryPerformanceCounter(&end);
    uint64_t *row=record[lane];
    uintptr_t dest=(uintptr_t)r->resume-image;
    if (!ok || !finish || end.QuadPart<start.QuadPart || r->index>index || r->index< -1 ||
        dest<(lane?0x15ec420:0x15eb930) || dest>=(lane?0x15ecb92:0x15ec1e2)) {
        row[BAD]++;
        return entry;
    }
    row[CALLS]++;
    row[TICKS]+=(uint64_t)(end.QuadPart-start.QuadPart);
    row[RANGE]+=(uint32_t)(index-r->index);
    row[r->index<0?DONE:RESUME]++;
    mix(lane);
    mix((uint32_t)index);
    mix((uint32_t)r->index);
    mix(dest);
    mix(entry!=NULL);
    row[ORDER]=sequence;
    return entry;
}
__declspec(dllexport) void *regular77(Result *r,void *manager,int32_t index) { return measure(0,r,manager,index); }
__declspec(dllexport) void *late77(Result *r,void *manager,int32_t index) { return measure(1,r,manager,index); }
__declspec(dllexport) int read_clock77(uint64_t *out,unsigned n) {
    if (!out || n!=2*WIDTH) return 0;
    memcpy(out,record,sizeof record);
    memset(record,0,sizeof record);
    sequence=0;
    return 1;
}
