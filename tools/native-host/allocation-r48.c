/* Profiling-only sampled allocation paths for this worker. No thread suspension,
 * target addresses, managed objects or stacks are exported as release data. */
#define ba_alloc_event ba_alloc_record
#include "allocation-r47.c"
#undef ba_alloc_event

enum { MAX_PATHS=16384, DEPTH=48 };
typedef struct { const void *klass; uint32_t frames[DEPTH]; } Sample;
static Sample samples[MAX_PATHS];
static uint32_t n, state;
static uintptr_t base;
__declspec(dllexport) void ba_paths_begin(uint32_t seed,void *module){
    n=0; state=seed; base=(uintptr_t)module;
}
__declspec(dllexport) void ba_alloc_event(void *context,const void *object,const void *klass){
    ba_alloc_record(context,object,klass);
    if (!enabled || GetCurrentThreadId()!=worker || !object || !klass) return;
    state ^= state<<13; state ^= state>>17; state ^= state<<5;
    if(state>>24) return; /* one allocation event in 256 on average */
    if(n==MAX_PATHS){ ++overflow; return; }
    Sample *s=&samples[n++];
    s->klass=klass;
    void *addresses[DEPTH];
    USHORT depth=CaptureStackBackTrace(1,DEPTH,addresses,NULL);
    unsigned count=0;
    for(USHORT i=0;i<depth;i++){
        DWORD64 image=0;
        PRUNTIME_FUNCTION fn=RtlLookupFunctionEntry((DWORD64)(uintptr_t)addresses[i]-1,&image,NULL);
        if (fn && image==base) s->frames[count++]=fn->BeginAddress;
    }
    if(count<DEPTH)s->frames[count]=0;
}
__declspec(dllexport) uint32_t ba_paths_read(const Sample **ptr){
    *ptr=samples;
    return n;
}
