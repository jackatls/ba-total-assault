/* Fuse the middle predicates of EntityTargetFinder.IsMatch, standalone 480345.
 * The first two and last two predicates always stay in the original method.
 * Never save a target, filter, list, comparison or any per-battle data.
 */
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <stddef.h>

#define API __declspec(dllexport)
typedef const uint8_t *Ref;
typedef uint8_t (*Check)(Ref,Ref,uintptr_t);
typedef void (*Initialize)(Ref);
enum { PAIR, MODE_LIST, MODE_LIST_OPTION, LIST_MODE, DISABLED };
enum { N=11 };
typedef struct { uint32_t method, slot; uint8_t offset, size, kind; } Condition;
/* Offsets are relative to the value-type filter, not the candidate. */
static const Condition rules[N]={
    {0x1322cd0,0xdd5f9b0,0x30,8,PAIR},
    {0x1322e00,0xdd5b620,0x18,8,PAIR},
    {0x1322f30,0xdd59658,0x20,16,MODE_LIST},
    {0x1323060,0xdd5c998,0x38,8,PAIR},
    {0x1323180,0xdd4b868,0x40,24,MODE_LIST_OPTION},
    {0x1323290,0xdd4d320,0x58,8,PAIR},
    {0x13233c0,0xdd5d520,0x60,16,LIST_MODE},
    {0x1323580,0xdd5d638,0x70,16,MODE_LIST},
    {0x13236d0,0,0xb8,4,DISABLED},
    {0x1323760,0,0x80,8,DISABLED},
    {0x1323820,0xdd5d538,0x88,16,LIST_MODE}
};
static Ref image;
static Check calls[N];
static Ref const *classes[N];
static Ref const *finder;
static Initialize initialize;
static uint32_t ready;

static inline uint32_t u32(Ref p) {
    uint32_t n;
    memcpy(&n,p,sizeof(n));
    return n;
}
static inline uint64_t u64(Ref p) {
    uint64_t n;
    memcpy(&n,p,sizeof(n));
    return n;
}
static inline Ref ptr(Ref p) {
    Ref r;
    memcpy(&r,p,sizeof(r));
    return r;
}

/* Validate the same Count interface used by the original generic emptiness
 * helper. Only recognize an initialized getter whose complete body is
 * "return *(int32_t *)(this+24)" or the checked native array length
 * implementation on one-dimensional unbounded arrays. Cache only class
 * metadata. Re-read every length and array bounds pointer on each query. */
static Ref plain_count[N], vector_count[N];
#ifdef BA_FILTER_TRACE
enum { SEEN, FIRST, GUARD, ORIGINAL, REJECT, MISMATCH, NONNULL,
       NO_TYPE, NO_COUNT, KNOWN, NONEMPTY, LOOKUP, NCOLS };
static uint64_t counter[N][NCOLS];
#define INC(j,k) (++counter[j][k])
#else
#define INC(j,k) ((void)0)
#endif
static const uint32_t empty_method[N]={0,0,0xde45d18,0,0xde460f0,0,0xde460c8,0xde460e0,0,0,0xde460d0};

static bool identify(unsigned j,Ref klass) {
    Ref method=ptr(image+empty_method[j]);
#ifdef BA_FILTER_TRACE
    counter[j][LOOKUP]=1;
#endif
    if (!method || ((uintptr_t)method&7)) return false;
    Ref context=ptr(method+0x38);
    if (!context) return false;
    Ref type=ptr(context);
#ifdef BA_FILTER_TRACE
    counter[j][LOOKUP]=2;
#endif
    if (!type || !(type[0x132]&1)) return false;
    uint16_t count;
    memcpy(&count,klass+0x12a,sizeof(count));
    Ref pairs=ptr(klass+0xb0);
#ifdef BA_FILTER_TRACE
    counter[j][LOOKUP]=3;
#endif
    if (!pairs) return false;
    for (unsigned i=0;i<count;i++,pairs+=16) {
        if (ptr(pairs)!=type) continue;
        int32_t slot=(int32_t)u32(pairs+8);
        if (slot<0) return false;
        Ref fn=ptr(klass+0x138+16u*(size_t)slot);
        uintptr_t rva=(uintptr_t)fn-(uintptr_t)image;
#ifdef BA_FILTER_TRACE
        counter[j][LOOKUP]=(rva<0xb040000)?rva:4;
#endif
        if (rva==0x9e8f2c0 && klass[0x12e]==1) {
            vector_count[j]=klass;
            return true;
        }
        if (rva<0x4a9000 || rva>0x4a9000+0xab8f295-4 || u32(fn)!=0xc318418b) return false;
        plain_count[j]=klass;
        return true;
    }
    return false;
}

static inline bool empty(unsigned j,Ref list) {
    if (!list) return true;
    Ref klass=ptr(list);
    if (!klass || (klass!=plain_count[j] && klass!=vector_count[j] && !identify(j,klass)) ||
        (klass==vector_count[j] && ptr(list+0x10))) {
        INC(j,NO_COUNT);
        return false;
    }
    INC(j,KNOWN);
    if (u32(list+0x18)) {
        INC(j,NONEMPTY);
        return false;
    }
    return true;
}

/* Only skip a compound test with equivalent scalars and two empty
 * collections. Unknown implementations and nonempty values run natively. */
static inline bool neutral(unsigned j,Ref arg) {
    unsigned kind=rules[j].kind;
    if (kind==DISABLED) return u32(arg)==0;
    Ref klass=*classes[j];
    if (!klass || !u32(klass+0xe0)) { INC(j,NO_TYPE); return false; }
    Ref def=ptr(klass+0xb8);
    if (!def) return false;
    if (kind==PAIR) return u64(arg)==u64(def);
    if (kind==LIST_MODE)
        return u32(arg+8)==u32(def+8) && empty(j,ptr(arg)) && empty(j,ptr(def));
    return u32(arg)==u32(def) && (kind!=MODE_LIST_OPTION || u32(arg+16)==u32(def+16)) &&
           empty(j,ptr(arg+8)) && empty(j,ptr(def+8));
}

#ifdef BA_FILTER_TRACE
API void ba_trace58(uint64_t *out) {
    memcpy(out,counter,sizeof(counter));
    memset(counter,0,sizeof(counter));
}
#endif

static inline uint8_t original(unsigned j,Ref entity,Ref arg) {
    _Alignas(16) uint8_t value[24];
    uintptr_t param;
    unsigned size=rules[j].size;
    if (size==4) param=u32(arg);
    else if (size==8) param=u64(arg);
    else {
        memcpy(value,arg,size);
        param=(uintptr_t)value;
    }
    Ref host=*finder;
    if (!u32(host+0xe0)) initialize(host);
    uint8_t result=calls[j](host,entity,param);
    ready|=1u<<j;
    return result;
}

static inline bool accept(unsigned j,Ref entity,Ref filter) {
    Ref arg=filter+rules[j].offset;
    const bool warm=(ready&(1u<<j))!=0;
    const bool pass=warm && neutral(j,arg);
    INC(j,SEEN);
#ifdef BA_FILTER_TRACE
    if (!warm) INC(j,FIRST);
    if (pass) INC(j,GUARD);
    else INC(j,ORIGINAL);
    if ((rules[j].kind==LIST_MODE && ptr(arg)) ||
        ((rules[j].kind==MODE_LIST || rules[j].kind==MODE_LIST_OPTION) && ptr(arg+8))) INC(j,NONNULL);
    uint8_t result=original(j,entity,arg);
    if (pass && result!=1) INC(j,MISMATCH);
    if (!result) INC(j,REJECT);
    return result!=0;
#else
    return pass || original(j,entity,arg)!=0;
#endif
}

API uint8_t ba_filters58(Ref entity,Ref filter) {
    return accept(0,entity,filter) && accept(1,entity,filter) && accept(2,entity,filter)
        && accept(3,entity,filter) && accept(4,entity,filter) && accept(5,entity,filter)
        && accept(6,entity,filter) && accept(7,entity,filter) && accept(8,entity,filter)
        && accept(9,entity,filter) && accept(10,entity,filter);
}

API int ba_bind_filters58(Ref base) {
    if (image || !base || sizeof(uintptr_t)!=8) return 0;
    image=base;
    initialize=(Initialize)(base+0x44aac0);
    finder=(Ref const *)(base+0xdd5d688);
    for (unsigned i=0;i<N;i++) {
        calls[i]=(Check)(base+rules[i].method);
        if (rules[i].slot) classes[i]=(Ref const *)(base+rules[i].slot);
    }
    return 1;
}

#ifdef BA_ROSTERS
#include "native-rosters-r70.h"
#ifdef BA_DUE71
#include "native-due-r71.h"
#ifdef BA_ROUTE72
#include "native-dispatch-r72.h"
#ifdef BA_IFACE73
#include "native-interface-r73.h"
#ifdef BA_TARGET76
#include "native-target-r76.h"
#endif
#endif
#endif
#endif
#endif
