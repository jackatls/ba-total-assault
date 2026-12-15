/* A battle-local table of pure, deterministic XXHashService results.
 * Never key on object identity. Never retain pointers into the managed heap.
 * Index collisions are misses unless length, overload and all bytes match. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <string.h>
#include <stdatomic.h>
#include <stdbool.h>

enum { SLOTS=512, LIMIT=256 };
typedef uint64_t (*Hash)(const uint8_t *, const void *);
typedef struct { uint64_t value; unsigned length,bytes; uint8_t key[LIMIT]; } Entry;
static Entry table[SLOTS];
static Hash original[2];
static uint64_t stats[8];
static _Atomic(DWORD) owner;
static int shadow;
static uint32_t slot(const uint8_t *data,uint32_t n,int bytes) {
    uint32_t mixed=(n<<1)+(uint32_t)bytes;
    for (unsigned i=0;i<n;i++) mixed=(mixed^data[i])*16777619u;
    return (mixed^(mixed>>16))&(SLOTS-1);
}
static uint64_t compute(const uint8_t *obj,const void *method,int bytes) {
    if (!obj || atomic_load(&owner)!=GetCurrentThreadId()) return original[bytes](obj,method);
    uint32_t length;
    memcpy(&length,obj+(bytes?24:16),4);
    if (!length || length>LIMIT/(bytes?1:2)) {
        stats[4+bytes]++;
        return original[bytes](obj,method);
    }
    unsigned n=length*(bytes?1:2);
    const uint8_t *data=obj+(bytes?32:20);
    Entry *e=&table[slot(data,n,bytes)];
    if (e->length==n && e->bytes==(unsigned)bytes && !memcmp(e->key,data,n)) {
        ++stats[bytes];
        uint64_t cached=e->value;
        if (!shadow) return cached;
        uint64_t actual=original[bytes](obj,method);
        ++stats[6];
        if(actual!=cached) ++stats[7];
        return actual;
    }
    ++stats[2+bytes];
    /* Copy before the native call. No heap pointers survive a miss. */
    uint8_t buf[LIMIT];
    memcpy(buf,data,n);
    uint64_t value=original[bytes](obj,method);
    if (!bytes || !memcmp(buf,data,n)) {
        memcpy(e->key,buf,n);
        e->value=value;
        e->bytes=(unsigned)bytes;
        e->length=n;
    }
    return value;
}
__declspec(dllexport) void ba_hash_bind47(Hash text,Hash bytes) {
    original[0]=text;
    original[1]=bytes;
}
__declspec(dllexport) int ba_hash_begin47(int check) {
    if(atomic_load(&owner)!=0) return 0;
    shadow=check;
    memset(stats,0,sizeof(stats));
    memset(table,0,sizeof(table));
    atomic_store(&owner,GetCurrentThreadId());
    return 1;
}
__declspec(dllexport) void ba_hash_end47(uint64_t *output) {
    atomic_store(&owner,0);
    memcpy(output,stats,sizeof(stats));
}
__declspec(dllexport) uint64_t ba_hash_text47(const uint8_t *obj,const void *method) {
    return compute(obj,method,0);
}
__declspec(dllexport) uint64_t ba_hash_bytes47(const uint8_t *obj,const void *method) {
    return compute(obj,method,1);
}

#ifdef TEST_R47
#undef NDEBUG
#include <assert.h>
#ifdef NDEBUG
#error "Tests require active assertions"
#endif
static uint64_t counter;
static uint64_t test_original(const uint8_t *o,const void *m){
    ++counter;
    if(!o)return 42;
    return o[(uintptr_t)m];
}
int main(void) {
    uint8_t a[512]={0}, b[512]={0};
    uint64_t out[8];
    ba_hash_bind47(test_original,test_original);
    a[16]=2; a[20]=7; a[23]=1; memcpy(b,a,sizeof(a));
    a[24]=4; a[32]=7; a[35]=1;
    const void *text=(void *)20, *data=(void *)32;
    assert(ba_hash_begin47(0));
    assert(!ba_hash_begin47(0));
    assert(ba_hash_text47(a,text)==7 && ba_hash_text47(b,text)==7 && counter==1);
    assert(ba_hash_bytes47(a,data)==7 && counter==2);
    assert(ba_hash_bytes47(a,data)==7 && counter==2);
    a[32]=9; assert(ba_hash_bytes47(a,data)==9 && counter==3);
    a[23]=2; assert(ba_hash_text47(a,text)==7 && counter==4);
    a[16]=129; assert(ba_hash_text47(a,text)==7 && counter==5);
    a[16]=0; assert(ba_hash_text47(a,text)==7 && counter==6);
    assert(ba_hash_text47(NULL,text)==42);
    ba_hash_end47(out);
    assert(out[0]==1 && out[1]==1 && out[4]==2 && out[7]==0);
    assert(ba_hash_begin47(1));
    counter=0;
    assert(ba_hash_text47(b,text)==7 && ba_hash_text47(b,text)==7 && counter==2);
    ba_hash_end47(out); assert(out[6]==1 && out[7]==0);
    assert(ba_hash_begin47(0));
    uint32_t base=slot(b+20,4,0);
    for (uint32_t i=8;i<200000;i++) {
        memcpy(a+20,&i,4);
        if(slot(a+20,4,0)==base && a[20]!=7)break;
    }
    a[16]=2;
    assert(a[20]!=7 && slot(a+20,4,0)==base);
    assert(ba_hash_text47(b,text)==7 && ba_hash_text47(a,text)==a[20]);
    ba_hash_end47(out); assert(out[0]==0 && out[2]==2);
    return 0;
}
#endif
