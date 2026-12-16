/* Offline x64, one verified event constructor. The native GetType and null check
 * run on every event. Keep only ASCII type names and their native 32-bit digests.
 * No addresses from the managed heap, metadata or battle state enter the table. */
#include "native-hash-r47.c"

enum { ROWS83=256, MAX83=96 };
typedef struct { char name[MAX83]; uint32_t digest; } Row83;
typedef const uint8_t *(*Name83)(const uint8_t *,const void *);
typedef uint32_t (*Digest83)(const uint8_t *,const void *);
static Row83 names83[ROWS83];
static Name83 getter83;
static Digest83 digest83;
enum { CALLS83, HITS83, FILLS83, BYPASS83, CHECKED83, BAD83, TRACE83, LEN83 };
static uint64_t counts83[LEN83];
static const void *ptr83(const uint8_t *p) {
    const void *value;
    memcpy(&value,p,sizeof(value));
    return value;
}
static int equal83(const char *name,const uint8_t *str,size_t *len) {
    if (!name || !str) return 0;
    uint32_t n;
    memcpy(&n,str+16,sizeof(n));
    if (!n || n>=MAX83) return 0;
    for (uint32_t i=0;i<n;i++) {
        unsigned c=(uint8_t)name[i];
        if (!c || c>127 || str[20+2*i]!=c || str[21+2*i]) return 0;
    }
    *len=n;
    return !name[n];
}

__declspec(dllexport) int ba_digest_bind83(Name83 getter,Digest83 digest) {
    if (atomic_load(&owner) || !getter || !digest || getter83) return -1;
    getter83=getter;
    digest83=digest;
#ifdef BA_DIGEST_SHADOW
    return 1;
#else
    return 0;
#endif
}
__declspec(dllexport) int ba_digest_begin83(void) {
    if (atomic_load(&owner) || !getter83) return 0;
    memset(names83,0,sizeof(names83));
    memset(counts83,0,sizeof(counts83));
    return 1;
}
__declspec(dllexport) int ba_digest_end83(uint64_t *out) {
    if (atomic_load(&owner)) return 0;
    memcpy(out,counts83,sizeof(counts83));
    return 1;
}
__declspec(dllexport) uint32_t ba_event_digest83(const uint8_t *type,const uint8_t *klass) {
    const uint8_t *v=ptr83(type);
    Name83 get=(Name83)ptr83(v+0x208);
    const void *method=ptr83(v+0x210);
    if (atomic_load(&owner)!=GetCurrentThreadId())
        return digest83(get(type,method),NULL);
    ++counts83[CALLS83];
    /* RuntimeType.get_Name for the value type descriptor embedded in this
     * Il2CppClass. Exclude byrefs, generic instances and foreign descriptors. */
    const char *name=NULL;
    Row83 *row=NULL;
    if (get==getter83 && klass && method && ptr83(type+16)==klass+0x20 &&
        klass[0x2a]==0x12 && !(klass[0x2b]&0x20)) {
        name=ptr83(klass+16);
        uintptr_t k=(uintptr_t)klass;
        row=&names83[((k>>5)^(k>>14))&(ROWS83-1)];
    }
    uint32_t result;
    if (name && row->name[0] && !strcmp(row->name,name)) {
        ++counts83[HITS83];
        result=row->digest;
#ifdef BA_DIGEST_SHADOW
        uint32_t actual=digest83(get(type,method),NULL);
        ++counts83[CHECKED83];
        if (actual!=result) ++counts83[BAD83];
        result=actual;
#endif
    } else {
        const uint8_t *str=get(type,method);
        size_t len;
        char key[MAX83];
        int ok=equal83(name,str,&len);
        if (ok) memcpy(key,name,len+1);
        result=digest83(str,NULL);
        if (ok) {
            memcpy(row->name,key,len+1);
            row->digest=result;
            ++counts83[FILLS83];
        } else ++counts83[BYPASS83];
    }
    counts83[TRACE83]=(counts83[TRACE83]^result)*UINT64_C(1099511628211);
    return result;
}
