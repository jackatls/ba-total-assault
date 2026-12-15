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

__declspec(dllexport) void ba_alloc_begin(SizeFn fn) {
    size_of=fn;
    worker=GetCurrentThreadId();
    memset(counts,0,sizeof(counts));
    overflow=0;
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
        r->bytes+=size_of(object);
        return;
    }
    ++overflow;
}
__declspec(dllexport) unsigned ba_alloc_read(Row *rows) {
    memcpy(rows,counts,sizeof(counts));
    return overflow;
}
