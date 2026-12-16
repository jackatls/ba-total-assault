/* Live StatType -> Int64 lookup for the standalone battle worker.
 * No entry, bucket, value or battle object survives a call. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <string.h>
#include <stdbool.h>
#include <emmintrin.h>

#define API __declspec(dllexport)
typedef const uint8_t *Ref;
typedef unsigned char (*Lookup)(Ref,uint32_t,uint64_t *,Ref);
typedef struct { uint64_t calls, cold, custom, layout, direct, hits, misses,
                          links, sign_collisions, mismatches; } Counts;
#ifdef BA_STATS_SHADOW
static Counts counts;
#define COUNT(x) (++counts.x)
API void ba_stat_counts61(Counts *out) {
    *out=counts;
    memset(&counts,0,sizeof(counts));
}
#else
#define COUNT(x) ((void)0)
#endif
static DWORD owner;
static Lookup original;
static Ref image;
static Ref method61, comparer_type, static_fields;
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
static inline Ref context(Ref method) {
    if (!method) return NULL;
    Ref c=ptr(method,32);
    return c && (c[0x132]&1) ? ptr(c,0xc0):NULL;
}

/* Called only after a native hit. All generic initialization stays native.
 * Check the concrete 32-bit identity cast and comparer reached by this
 * closed TryGetValue. The two static call sites share a method slot. */
static bool ready(Ref method) {
    if (!method || method!=ptr(image,0xdda2240) || ptr(method,8)!=image+0x45febf0) return false;
    Ref outer=context(method);
    Ref find=outer?ptr(outer,0xb0):NULL;
    if (!find || ptr(find,8)!=image+0x45fd920) return false;
    Ref map=context(find);
    Ref get=map?ptr(map,16):NULL;
    if (!get || ptr(get,8)!=image+0x5327970) return false;
    Ref eq=context(get);
    Ref klass=eq?ptr(eq,0):NULL;
    if (!klass || !(klass[0x132]&1)) return false;
    Ref fields=ptr(klass,0xb8);
    Ref singleton=fields?ptr(fields,0):NULL;
    Ref type=singleton?ptr(singleton,0):NULL;
    if (!type || ptr(type,0x1b8)!=image+0x4c05b20) return false;
    Ref inner=context(ptr(type,0x1c0));
    Ref cast=inner?ptr(inner,0):NULL;
    if (!cast || ptr(cast,8)!=image+0x2d2d830) return false;
    Ref ctx=ptr(cast,0x38);
    Ref leaf=ctx?ptr(ctx,0):NULL;
    if (!leaf || ptr(leaf,8)!=image+0x3994740) return false;
    comparer_type=type;
    static_fields=fields;
    method61=method;
    return true;
}

/* Caller owns a live Dictionary<FlatData.StatType,System.Int64>.
 * The default hash reads all four key bytes then masks bit 31, while
 * EnumEqualityComparer still compares all 32 bits. No result memoization. */
static __attribute__((always_inline)) inline int find_stat(Ref map,uint32_t key,uint64_t *out,bool stack) {
    if (ptr(map,0x30)) { COUNT(custom); return -1; }
    Ref buckets=ptr(map,0x10);
    if (!buckets) { *out=0; return 0; }
    Ref entries=ptr(map,0x18);
    const uint32_t n=word(buckets,0x18);
    if (!entries || !n || n>INT32_MAX || word(entries,0x18)!=n) return -1;
    const uint32_t hash=key&0x7fffffffu;
    uint32_t index=word(buckets,32+4ull*(hash%n))-1u;
    for (uint32_t depth=0;index!=UINT32_MAX;++depth) {
        if (index>=n || depth>=n) return -1;
        Ref row=entries+32+24ull*index;
        if (word(row,0)==hash) {
            /* Preserve the original default comparer publication fence. */
            Ref comparer=ptr(static_fields,0);
#ifdef BA_STATS_R82
            if (stack) {
                /* The same ordinary-memory ordering as the R81 static load.
                 * Keep the operand invocation-local. No shared lock word. */
                uint32_t scratch=0;
                __asm__ volatile("lock orl $0,%0":"+m"(scratch)::"cc","memory");
            } else
#else
            (void)stack;
#endif
            _mm_mfence();
            if (!comparer || ptr(comparer,0)!=comparer_type) return -1;
            if (word(row,8)==key) {
                memcpy(out,row+16,8);
                return 1;
            }
            COUNT(sign_collisions);
        }
        COUNT(links);
        index=word(row,4);
    }
    *out=0;
    return 0;
}

#if defined(BA_STATS_R82) && defined(BA_STATS_SHADOW)
typedef struct { uint64_t site,reads,hits,order; } Site82;
static Site82 sites82[16];
API void ba_counts82(Site82 *out) {
    memcpy(out,sites82,sizeof(sites82));
    memset(sites82,0,sizeof(sites82));
}
static void count82(uintptr_t site,uint32_t key,int hit,uint64_t value) {
    for (size_t i=0;i<16;++i) {
        Site82 *s=sites82+i;
        if (!s->site) s->site=site;
        if (s->site!=site) continue;
        ++s->reads;
        s->hits+=hit;
        s->order=(s->order^key)*UINT64_C(1099511628211);
        s->order=(s->order^hit)*UINT64_C(1099511628211);
        s->order=(s->order^value)*UINT64_C(1099511628211);
        return;
    }
    COUNT(mismatches);
}
#endif

API int ba_bind_stats61(Ref base) {
    if (!base || owner) return 0;
    image=base;
    owner=GetCurrentThreadId();
    original=(Lookup)(base+0x45febf0);
    return 1;
}

static __attribute__((always_inline)) inline unsigned char query(Ref map,uint32_t key,uint64_t *out,
                                                                 Ref method,bool stack) {
    if (owner!=GetCurrentThreadId()) return original(map,key,out,method);
    COUNT(calls);
    if (!method61 || method61!=method || !map || !out) {
        COUNT(cold);
        unsigned char hit=original(map,key,out,method);
        if (hit && !method61) ready(method);
        return hit;
    }
    uint64_t value;
    int hit=find_stat(map,key,&value,stack);
    if (hit<0) {
#ifdef BA_STATS_SHADOW
        if (!ptr(map,0x30)) COUNT(layout);
#endif
        return original(map,key,out,method);
    }
    COUNT(direct);
    if (hit) COUNT(hits); else COUNT(misses);
#ifdef BA_STATS_SHADOW
    unsigned char ref=original(map,key,out,method);
    if (hit!=ref || *out!=value) COUNT(mismatches);
#ifdef BA_STATS_R82
    count82((uintptr_t)__builtin_return_address(0)-(uintptr_t)image-5,key,hit,value);
#endif
    return ref;
#else
    *out=value;
    return (unsigned char)hit;
#endif
}

API unsigned char ba_lookup61(Ref map,uint32_t key,uint64_t *out,Ref method) {
    return query(map,key,out,method,false);
}
#ifdef BA_STATS_R82
API unsigned char ba_lookup82(Ref map,uint32_t key,uint64_t *out,Ref method) {
    return query(map,key,out,method,true);
}
#endif
