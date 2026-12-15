/* Offline diagnostic only. Samples just the calling worker thread's PC.
 * The observer never opens another process, walks stacks or writes context.
 * Resolve function boundaries only AFTER the caller has resumed. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <string.h>

#define CAP 65536
typedef struct { uint32_t area, rva; char name[64]; } location;
static location points[CAP];
static HANDLE caller, observer, done, timer;
static volatile LONG area;
static DWORD used, errors;
static DWORD WINAPI collect(void *unused) {
    (void)unused;
    HANDLE events[2] = {done,timer};
    uint32_t rnd = 0x63cbf59;
    for (;;) {
        LARGE_INTEGER interval;
        rnd = rnd*1664525u + 1013904223u;
        interval.QuadPart = -((LONGLONG)2600 + (rnd >> 19));
        if (!SetWaitableTimer(timer, &interval, 0, NULL, NULL, FALSE)) { ++errors; break; }
        DWORD result = WaitForMultipleObjects(2, events, FALSE, INFINITE);
        if (result == WAIT_OBJECT_0) break;
        if (result != WAIT_OBJECT_0+1 || used == CAP) { ++errors; break; }
        CONTEXT ctx;
        ctx.ContextFlags = CONTEXT_CONTROL;
        if (SuspendThread(caller) == (DWORD)-1) { ++errors; break; }
        BOOL ok = GetThreadContext(caller, &ctx);
        LONG region = area;
        if (ResumeThread(caller)==(DWORD)-1) ExitProcess(91);
        if (!ok) { ++errors; continue; }
        if (!region) continue;
        location *p = &points[used++];
        p->area = (uint32_t)region;
        p->rva = 0; p->name[0]=0;
        HMODULE mod;
        if (GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS |
                               GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                               (LPCSTR)(uintptr_t)ctx.Rip, &mod)) {
            char buffer[MAX_PATH+1] = {0};
            GetModuleFileNameA(mod,buffer,MAX_PATH);
            const char *sep = strrchr(buffer,'\\');
            const char *base = sep ? sep+1 : buffer;
            size_t n = strlen(base);
            if (n < sizeof(p->name)) memcpy(p->name,base,n+1);
            DWORD64 image=0;
            PRUNTIME_FUNCTION fn=RtlLookupFunctionEntry(ctx.Rip,&image,NULL);
            if (fn && image == (DWORD64)(uintptr_t)mod)
                p->rva = fn->BeginAddress;
            else p->rva = (uint32_t)(ctx.Rip-(uintptr_t)mod) & ~63u;
        }
    }
    return 0;
}
__declspec(dllexport) int ba_sample_begin(void) {
    if (observer || !GetModuleHandleW(L"GameAssembly.dll") ||
        GetModuleHandleW(L"BlueArchive.exe") || GetModuleHandleW(L"UnityPlayer.dll"))
        return 0;
    if (!DuplicateHandle(GetCurrentProcess(), GetCurrentThread(), GetCurrentProcess(),
                         &caller, THREAD_SUSPEND_RESUME|THREAD_GET_CONTEXT, FALSE, 0)) return 0;
    done=CreateEventW(NULL,TRUE,FALSE,NULL);
    timer=CreateWaitableTimerExW(NULL,NULL,2,TIMER_ALL_ACCESS);
    if (!done || !timer) return 0;
    area=0; used=errors=0;
    observer=CreateThread(NULL,0,collect,NULL,0,NULL);
    return observer!=NULL;
}
__declspec(dllexport) void ba_sample_area(int region) { area=region; }
__declspec(dllexport) int ba_sample_end(location **ptr) {
    area=0;
    if (!observer || !SetEvent(done) || WaitForSingleObject(observer,5000)!=WAIT_OBJECT_0)
        return -1;
    CloseHandle(observer); CloseHandle(timer); CloseHandle(done); CloseHandle(caller);
    observer=NULL; *ptr=points;
    return errors ? -1 : (int)used;
}
