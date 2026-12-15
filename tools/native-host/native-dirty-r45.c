/* Offline collector experiment. Only the owner of a bounded collection-free
 * interval may reuse a dirty mark. Do not cache pointers or bits between calls. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdatomic.h>

typedef bool (*gc_state)(void);
static const volatile int32_t *enabled;
static _Atomic(uint64_t) *pages;
static gc_state deferred;
static _Atomic(DWORD) owner;

__declspec(dllexport) void ba_dirty_bind(const volatile int32_t *flag, void *table, gc_state get) {
    enabled=flag; pages=table; deferred=get;
}
__declspec(dllexport) int ba_dirty_enter(void) {
    DWORD expected=0;
    return deferred() && atomic_compare_exchange_strong(&owner, &expected, GetCurrentThreadId());
}
__declspec(dllexport) void ba_dirty_leave(void) {
    atomic_store(&owner,0);
}
__declspec(dllexport) void ba_dirty_mark_r45(const void *slot) {
    if (!*enabled) return;
    const uintptr_t page=(uintptr_t)slot >> 12;
    const uint64_t bit=UINT64_C(1) << (page & 63);
    _Atomic(uint64_t) *word=pages + ((page & 0x1fffc0) >> 6);
    uint64_t value=atomic_load_explicit(word,memory_order_acquire);
    if ((value & bit) && atomic_load_explicit(&owner,memory_order_relaxed)==GetCurrentThreadId())
        return;
    while (!atomic_compare_exchange_weak(word,&value,value|bit)) {}
}

#ifdef BA_TEST_DIRTY
#undef NDEBUG
#include <assert.h>
#ifdef NDEBUG
#error "Tests require active assertions"
#endif
static _Atomic(uint64_t) test_pages[32768];
static uint64_t expected_pages[32768];
static bool disabled;
static bool read_state(void) {return disabled;}
int main(void) {
    int32_t on=1;
    ba_dirty_bind(&on,test_pages,read_state);
    assert(!ba_dirty_enter());
    uintptr_t address=17;
    for(int j=0;j<3;j++) {
        disabled=j!=0;
        if (disabled) { assert(ba_dirty_enter()); assert(!ba_dirty_enter()); }
        for(int i=0;i<500000;i++) {
            address=address*UINT64_C(6364136223846793005)+1;
            const uint32_t page=(uint32_t)((address/4096)%2097152);
            const uint32_t idx=page/64;
            if (i%31==0) test_pages[idx]=expected_pages[idx]=0;
            on=i%7!=0;
            ba_dirty_mark_r45((void *)address);
            if(on) expected_pages[idx]|=UINT64_C(1)<<(page%64);
            assert(test_pages[idx]==expected_pages[idx]);
            ba_dirty_mark_r45((void *)(address^UINT64_C(0x200000000)));
            assert(test_pages[idx]==expected_pages[idx]);
        }
        ba_dirty_leave();
        for(int i=0;i<32768;i++) assert(test_pages[i]==expected_pages[i]);
    }
    return 0;
}
#endif
