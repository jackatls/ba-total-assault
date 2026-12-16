/* Optional in-process profiler for the standalone x64 worker. Read only the
 * current worker's call chain. No symbol lookup, logging, heap allocation or
 * loader calls while the observer holds the worker. Only report function
 * identities from GameAssembly. Pre-index immutable unwind metadata once. */
#include <psapi.h>

enum { FRAMES50=56, SAMPLES50=4096 };
typedef struct { uint32_t frames[FRAMES50]; } cpu_path50;
static cpu_path50 traces50[SAMPLES50];
typedef struct {
    DWORD64 lo,hi;
    PRUNTIME_FUNCTION table;
    size_t count;
} code_image50;
static const wchar_t *const modules50[] = {
    L"GameAssembly.dll", L"ntdll.dll", L"kernelbase.dll", L"kernel32.dll",
    L"baselib.dll", L"ucrtbase.dll", L"vcruntime140.dll", L"msvcp140.dll",
    L"passive2.dll", L"ba-binary-expression.dll", L"ba-position-center.dll",
    L"ba-aura-effect-scan.dll", L"ba-late-expiry.dll", L"ba-effect-constraints.dll",
    L"ba-entity-traversal.dll", L"ba-skill-miss.dll", L"ba-expiry.dll",
    L"ba-passive-schedule.dll", L"ba-coroutine-cleanup.dll", L"ba-status-query.dll",
    L"query51.dll", L"templates52.dll", L"steps54.dll", L"reserve57.dll", L"filters58.dll", L"pools59.dll",
    /* R90: the combined worker also uses these fixed offline helpers. */
    L"sets79.dll", L"fast83.dll", L"fast.dll", L"aura62.dll", L"ba-loop.dll", L"fast89.dll"
};
static code_image50 images50[sizeof(modules50)/sizeof(*modules50)];
static size_t count50;
static ULONG_PTR lower50,upper50;

static BOOL init50(void) {
    GetCurrentThreadStackLimits(&lower50,&upper50);
    count50=0;
    for (size_t i=0;i<sizeof(images50)/sizeof(*images50);i++) {
        HMODULE m=GetModuleHandleW(modules50[i]);
        if (!m) {if(!i) return FALSE; continue;}
        MODULEINFO info;
        if(!GetModuleInformation(GetCurrentProcess(),m,&info,sizeof(info))) return FALSE;
        const uint8_t *base=(const uint8_t *)m;
        const IMAGE_DOS_HEADER *dos=(const IMAGE_DOS_HEADER *)base;
        const IMAGE_NT_HEADERS64 *nt=(const IMAGE_NT_HEADERS64 *)(base+dos->e_lfanew);
        if(nt->FileHeader.Machine!=IMAGE_FILE_MACHINE_AMD64) return FALSE;
        const IMAGE_DATA_DIRECTORY *dir=&nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXCEPTION];
        if(dir->VirtualAddress>=info.SizeOfImage || dir->Size>info.SizeOfImage-dir->VirtualAddress) return FALSE;
        code_image50 *img=&images50[count50++];
        img->lo=(uintptr_t)m;
        img->hi=img->lo+info.SizeOfImage;
        img->table=(PRUNTIME_FUNCTION)(base+dir->VirtualAddress);
        img->count=dir->Size/sizeof(RUNTIME_FUNCTION);
    }
    return count50 && lower50<upper50;
}

static void path50(CONTEXT c, DWORD index) {
    cpu_path50 *row=&traces50[index];
    unsigned n=0;
    for(unsigned i=0;i<FRAMES50 && c.Rip && c.Rsp>=lower50 && c.Rsp<=upper50-8;i++) {
        DWORD64 pc=c.Rip-(i!=0);
        size_t which=0;
        while(which<count50 && !(images50[which].lo<=pc && pc<images50[which].hi)) ++which;
        if(which==count50) break;
        const code_image50 *im=&images50[which];
        const DWORD off=(DWORD)(pc-im->lo);
        size_t lo=0,hi=im->count;
        PRUNTIME_FUNCTION hit=NULL;
        while(lo<hi) {
            size_t mid=lo+(hi-lo)/2;
            PRUNTIME_FUNCTION fn=im->table+mid;
            if (off<fn->BeginAddress) hi=mid;
            else if (off>=fn->EndAddress) lo=mid+1;
            else {hit=fn;break;}
        }
        DWORD64 before=c.Rsp;
        if(hit) {
            if(!which) {
                row->frames[n++]=hit->BeginAddress;
                if(hit->BeginAddress==0x1400270) break; /* Battle.Update */
            }
            PVOID handler=NULL;
            DWORD64 establisher=0;
            RtlVirtualUnwind(UNW_FLAG_NHANDLER,im->lo,pc,hit,&c,&handler,&establisher,NULL);
        } else {
            /* Leaf functions have no unwind metadata on x64. */
            c.Rip=*(const DWORD64 *)(uintptr_t)c.Rsp;
            c.Rsp+=sizeof(DWORD64);
        }
        if(c.Rsp<=before) break;
    }
    if(n<FRAMES50) row->frames[n]=0;
}

__declspec(dllexport) const cpu_path50 *ba_paths_read50(void) {
    return traces50;
}
