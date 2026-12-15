/* Standalone Aura.ApplyAbility. Elide only a side-effect-free list walk
 * when the original predicate accepts every item. Never cache effects. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <string.h>
#include <stdbool.h>

#define API __declspec(dllexport)
typedef const uint8_t *Ref;
typedef void (*Apply)(Ref,Ref,Ref,Ref,Ref);
typedef uint8_t (*Query)(Ref,Ref,uint32_t,Ref);
typedef uint8_t (*Match)(Ref,Ref,uint32_t,Ref);
static DWORD owner;
static Apply original;
static Ref image;
static bool warmed;

#ifdef BA_AURA_SHADOW
typedef struct { uint64_t calls, cold, other, unsafe, fast, misses, removed_items,
                          checked, mismatches; } Counts;
typedef struct { uint32_t n, seen; bool all; } Check;
static Counts counts;
static Check *pending;
static Query scan;
#define COUNT(x) (++counts.x)
API void ba_aura_counts62(Counts *out) {
    *out=counts;
    memset(&counts,0,sizeof counts);
}
/* Observe the installed R40 call, including the first miss. Later items may
 * depend on mutations from that miss, so they have no prediction. */
API uint8_t ba_observe62(Ref target, Ref predicate, uint32_t mode, Ref method) {
    uint8_t result=scan(target,predicate,mode,method);
    if (GetCurrentThreadId()==owner && pending && pending->n) {
        uint32_t i=++pending->seen;
        if (i<=pending->n) {
            COUNT(checked);
            if (!!result!=(pending->all || i<pending->n)) COUNT(mismatches);
        }
    }
    return result;
}
#else
#define COUNT(x) ((void)0)
#endif

API int ba_bind_aura62(Ref base, Query r40) {
    if (!base || !r40 || image) return 0;
    owner=GetCurrentThreadId();
    image=base;
    original=(Apply)(base+0x1336570);
#ifdef BA_AURA_SHADOW
    scan=r40;
#endif
    return 1;
}
static inline Ref ptr(Ref p,size_t offset) {
    Ref v;
    memcpy(&v,p+offset,sizeof v);
    return v;
}
static inline uint32_t word(Ref p,size_t offset) {
    uint32_t v;
    memcpy(&v,p+offset,sizeof v);
    return v;
}

static bool list_dispatch(Ref list, Ref iface) {
    if (!list || !iface || !(iface[0x132]&1)) return false;
    Ref type=ptr(list,0);
    uint16_t n;
    memcpy(&n,type+0x12a,sizeof n);
    Ref table=ptr(type,0xb0);
    for (uint16_t i=0; i<n; ++i) {
        Ref pair=table+(size_t)i*16;
        if (ptr(pair,0)==iface) {
            int32_t slot=(int32_t)word(pair,8);
            return slot>=0 && ptr(type,0x138+(size_t)slot*16)==image+0x6dc9a10;
        }
    }
    return false;
}
static bool valid(Ref list) {
    Ref array=ptr(list,0x10);
    uint32_t n=word(list,0x18);
    return array && n<=INT32_MAX && n<=word(array,0x18);
}
static Ref at(Ref list,uint32_t i) {
    return ptr(ptr(list,0x10),0x20+(size_t)i*8);
}

/* Same four ordered collections as native-aura-effect-scan.c. The only
 * function called here is the original read-only closure body after its
 * null checks. Native matching includes the source-category mapping. */
static int present(Ref target,Ref item,uint32_t source) {
    static const size_t offsets[]={0xa0,0xf8,0x100,0x288};
    static const size_t slots[]={0xde39068,0xde39060,0xde39058,0xde39070};
    for (unsigned g=0;g<4;++g) {
        Ref holder=ptr(target,offsets[g]);
        Ref list=holder?ptr(holder,g?0x10:0x38):NULL;
        Ref method=ptr(image,slots[g]);
        Ref context=method?ptr(method,0x38):NULL;
        if (!context || !list_dispatch(list,ptr(context,0)) || !valid(list)) return -1;
        uint32_t version=word(list,0x1c),n=word(list,0x18);
        for (uint32_t i=0;i<n;++i) {
            Ref record=at(list,i);
            if (!record) return -1;
            Ref effect=ptr(record,g==3?0x30:0x10);
            if (g==2) {
                if (!effect) return -1;
                effect=ptr(effect,0x80);
            }
            if (!effect && g>=2) continue;
            if (!effect || !ptr(effect,0x18)) return -1;
            bool match=((Match)(image+0x1336e70))(effect,item,source,NULL);
            if (word(list,0x1c)!=version) return -1;
            if (match) return 1;
        }
    }
    return 0;
}

static int predict(Ref aura,Ref target,Ref ability,uint32_t *checked) {
    if (!warmed || !image[0xe19e38b] || !image[0xe19e38a] || !image[0xe19d895] ||
        !image[0xe1b5faf] || !image[0xe19e0ce] || !image[0xe19e0cf] ||
        !image[0xe19e0d0] || !image[0xe19e0d1]) return -3;
    if (!ability || !aura || !target) return -1;
    Ref klass=ptr(ability,0), composite=ptr(image,0xdd58f98);
    unsigned depth=composite[0x12c];
    if (!depth || klass[0x12c]<depth || ptr(ptr(klass,0xc8),(depth-1)*8)!=composite) return -2;
    Ref list=ptr(ability,0x18),source=ptr(aura,0x48),closure=ptr(image,0xde774f0);
    if (!source || !closure || ptr(closure,8)!=image+0x1338540 ||
        ptr(ptr(target,0),0x4a8)!=image+0x12a4c10 ||
        !list_dispatch(list,ptr(image,0xdd419c8)) || !valid(list)) return -1;
    uint32_t n=word(list,0x18),version=word(list,0x1c);
    if (!n) return -1;
    for (uint32_t i=0;i<n;++i) {
        Ref item=at(list,i);
        if (!item) return -1;
        int r=present(target,item,word(source,0x30));
        if (r<0 || word(list,0x1c)!=version) return -1;
        if (!r) { *checked=i+1; return 0; }
    }
    *checked=n;
    return 1;
}

API void ba_apply62(Ref aura,Ref battle,Ref target,Ref ability,Ref arg5) {
    if (GetCurrentThreadId()!=owner) {
        original(aura,battle,target,ability,arg5);
        return;
    }
    uint32_t n=0;
    int r=predict(aura,target,ability,&n);
#ifdef BA_AURA_SHADOW
    COUNT(calls);
    if (r==-3) COUNT(cold);
    else if (r==-2) COUNT(other);
    else if (r==-1) COUNT(unsafe);
    else if (!r) COUNT(misses);
    else { COUNT(fast); counts.removed_items+=n; }
    Check check={n,0,r==1}, *previous=pending;
    pending=&check;
#else
    if (r==1) return;
#endif
    original(aura,battle,target,ability,arg5);
    warmed=true;
#ifdef BA_AURA_SHADOW
    pending=previous;
    if (check.seen<n || (check.all && check.seen!=n)) COUNT(mismatches);
#endif
}
