/* QPC sample pairs only in the diagnostic process, no ID copies. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#define record_target76 record_lists76
#include "record-target-r76.c"
#undef record_target76

__declspec(dllexport) void record_target76(Ptr list,Ptr spec,Ptr source,Ptr pos,Ptr rng,uint8_t flag,Ptr hidden) {
    LARGE_INTEGER a,b;
    uint32_t n=0;
    if (list) memcpy(&n,list+24,4);
    int ok=QueryPerformanceCounter(&a);
    next(list,spec,source,pos,rng,flag,hidden);
    int end=QueryPerformanceCounter(&b);
    if (!ok || !end || b.QuadPart<a.QuadPart || b.QuadPart-a.QuadPart>UINT32_MAX ||
        log76[0]+2ull>limit || !list) { log76[1]=1; return; }
    uint32_t *dst=log76+2+log76[0];
    dst[0]=n;
    dst[1]=(uint32_t)(b.QuadPart-a.QuadPart);
    log76[0]+=2;
}
