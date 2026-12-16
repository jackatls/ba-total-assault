/* Diagnostic-only caller histogram. Called from the checked read site,
 * before the native null test. Keep the same full barrier. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <string.h>
#include <emmintrin.h>
#include <intrin.h>

#define API __declspec(dllexport)
enum { CAP=2048 };
typedef struct { uint64_t site,caller,hits; } Row;
static Row table[CAP];
static uintptr_t image;
static const uintptr_t *window;
static DWORD owner;
static uint64_t lost;

API int bind81(uintptr_t base,const uintptr_t *bounds) {
    if (!base || !bounds || owner) return 0;
    image=base;
    window=bounds;
    owner=GetCurrentThreadId();
    return 1;
}

/* Capture the unmodified entry stack pointer before the compiler adds a
 * frame. The leaf tail transfer leaves the original return slot intact. */
API __attribute__((naked)) void count81(void) {
    __asm__("mfence\n\tmovq %rsp,%rcx\n\tjmp observe81");
}
__attribute__((used,noinline)) void observe81(uintptr_t slot) {
    if (GetCurrentThreadId()!=owner) return;
    if (slot<window[0] || slot>=window[1]) return;
    /* Checked 480345 getter prologue: two pushes and 40 bytes of locals.
     * Return to the getter at [slot], to its caller at [slot+8+16+40]. */
    if (window[1]-slot<72) { ++lost; return; }
    uintptr_t site=(uintptr_t)__builtin_return_address(0),caller,observed;
    memcpy(&observed,(const void *)slot,sizeof(observed));
    if (observed!=site) { ++lost; return; }
    site-=image;
    memcpy(&caller,(const void *)(slot+64),sizeof(caller));
    caller-=image;
    if (caller<0x1000 || caller>=184779413) caller=0;
    unsigned bucket=(unsigned)(site ^ (caller*2654435761u)) & (CAP-1);
    for (unsigned i=0;i<CAP;++i) {
        Row *row=table+((bucket+i)&(CAP-1));
        if (!row->hits) { row->site=site; row->caller=caller; }
        if (row->site==site && row->caller==caller) { ++row->hits; return; }
    }
    ++lost;
}

API int finish81(Row *out,unsigned n) {
    if (!owner || GetCurrentThreadId()!=owner || !out || n!=CAP ||
        window[0] || window[1] || lost) return 0;
    memcpy(out,table,sizeof(table));
    memset(table,0,sizeof(table));
    return 1;
}
