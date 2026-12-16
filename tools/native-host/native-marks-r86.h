/* Include only in the checked R77 traversal. R55 validates this image's
 * mark routine before installing its in-place bitmap test. No page history
 * is retained. Fall back to the existing barrier on every first write. */
static bool use86=true;
__declspec(dllexport) int ba_mode86(int enabled) {
    if (!window77 || window77[0] || window77[1] || (unsigned)enabled>1) return -1;
    use86=enabled!=0;
    return use86;
}
#ifdef BA_STEP_TRACE
static uint64_t repeated86;
__declspec(dllexport) uint64_t ba_repeated86(void) {
    uint64_t n=repeated86;
    repeated86=0;
    return n;
}
#endif
static inline bool marked86(const Byte *slot) {
    if (!use86) return false;
    const uintptr_t page=(uintptr_t)slot>>12;
    const volatile uint64_t *map=(const volatile uint64_t *)(image+0xe21d5b0);
    return (map[(page>>6)&32767] & (UINT64_C(1)<<(page&63)))!=0;
}
