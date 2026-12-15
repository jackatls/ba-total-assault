/* Thread-local observations using the offline runtime's allocation profiler.
 * The callback never retains a managed object. Only native class metadata
 * pointers survive long enough to resolve the names after the batch. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <string.h>

typedef struct { const void *klass; uint64_t objects, bytes; } Row;
typedef uint32_t (*SizeFn)(const void *);
#define TABLE 8192
static Row counts[TABLE];
static SizeFn size_of;
static DWORD worker;
static LONG enabled;
static unsigned overflow;

#ifdef BA_FRAME_COUNTS56
/* Diagnostic-only table. Entries never contain a managed object or address. */
typedef struct { uint16_t frame, slot; uint32_t bytes; } Event56;
static Event56 events56[4*1024*1024];
static unsigned frame56, used56;
__declspec(dllexport) void ba_frame56(unsigned next) {
    if (!next || next>UINT16_MAX || next!=frame56+1) ++overflow;
    frame56=next;
}
__declspec(dllexport) unsigned ba_read56(const Event56 **out) {
    *out=events56;
    return used56;
}
#endif

__declspec(dllexport) void ba_alloc_begin(SizeFn fn) {
    size_of=fn;
    worker=GetCurrentThreadId();
    memset(counts,0,sizeof(counts));
    overflow=0;
#ifdef BA_FRAME_COUNTS56
    frame56=used56=0;
#endif
}
__declspec(dllexport) void ba_alloc_shutdown(void *context) { (void)context; }
__declspec(dllexport) void ba_alloc_watch(int on) { InterlockedExchange(&enabled,on); }
__declspec(dllexport) void ba_alloc_event(void *context,const void *object,const void *klass) {
    (void)context;
    if (!enabled || GetCurrentThreadId()!=worker) return;
    if (!klass || !object) { ++overflow; return; }
    unsigned h=(unsigned)((uintptr_t)klass>>4);
    h^=h>>13;
    for(unsigned j=0;j<TABLE;j++){
        Row *r=counts+((h+j)&(TABLE-1));
        if (r->klass && r->klass!=klass) continue;
        r->klass=klass;
        ++r->objects;
        uint32_t bytes=size_of(object);
        r->bytes+=bytes;
#ifdef BA_FRAME_COUNTS56
        if (!frame56 || used56>=sizeof(events56)/sizeof(events56[0])) { ++overflow; return; }
        events56[used56++]=(Event56){(uint16_t)frame56,(uint16_t)(r-counts),bytes};
#endif
        return;
    }
    ++overflow;
}
__declspec(dllexport) unsigned ba_alloc_read(Row *rows) {
    memcpy(rows,counts,sizeof(counts));
    return overflow;
}
