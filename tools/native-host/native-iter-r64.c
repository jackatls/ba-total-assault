/* R64, standalone 480345 reference-list reads. Eligibility is per access.
 * Original barriers, version checks, platform faults and uncommon paths stay live.
 * The diagnostic DLL always runs the old method and compares predictions. */
#include <stdint.h>
#include <stdbool.h>
#include <string.h>

#define API __declspec(dllexport)
typedef const uint8_t *Ref;
typedef struct { Ref list; uint32_t index, version; Ref current; } Cursor;
_Static_assert(sizeof(Cursor)==24 && sizeof(void*)==8, "Win64 only");
typedef Ref (*Read)(Ref,uint32_t,Ref);
typedef Cursor *(*Begin)(Cursor*,Ref,Ref);
typedef uint8_t (*Next)(Cursor*,Ref);
typedef void (*Barrier)(void*,Ref);
static Read item;
static Begin begin;
static Next advance;
static Barrier mark;
static const volatile uintptr_t *window;
static inline bool active(void) {
    uintptr_t p=(uintptr_t)&p;
    return p>=window[0] && p<window[1];
}
static inline Ref ptr(Ref p,size_t off) {
    Ref value;
    memcpy(&value,p+off,sizeof value);
    return value;
}
static inline uint32_t word(Ref p,unsigned off) {
    uint32_t value;
    memcpy(&value,p+off,sizeof value);
    return value;
}

#ifdef BA_ITER_SHADOW
typedef struct { uint64_t reads, starts, moves, ends, fallback, checked, mismatches; } Counts;
static Counts count;
#define ADD(x) (++count.x)
#define CHECK(cond) do { ++count.checked; if (!(cond)) ++count.mismatches; } while (0)
API void ba_iter_counts64(Counts *out) {
    *out=count;
    memset(&count,0,sizeof count);
}
#else
#define ADD(x) ((void)0)
#endif

API int ba_bind_iter64(Read r, Begin b, Next n, Barrier m, const volatile uintptr_t *bounds) {
    if (window || !r || !b || !n || !m || !bounds) return 0;
    item=r; begin=b; advance=n; mark=m; window=bounds;
    return 1;
}

/* rcx=list, edx=index. Only nonnegative valid array offsets use this path. */
static inline bool readable(Ref a,uint32_t i) {
    return a && i<=INT32_MAX && i<word(a,24);
}
API Ref ba_item64(Ref list,uint32_t i,Ref method) {
    if (!active()) return item(list,i,method);
    if (list && i<word(list,24)) {
        Ref a=ptr(list,16);
        if (readable(a,i)) {
            Ref value=ptr(a,32+(size_t)i*8);
            ADD(reads);
#ifdef BA_ITER_SHADOW
            Ref old=item(list,i,method);
            CHECK(old==value);
            return old;
#else
            return value;
#endif
        }
    }
    ADD(fallback);
    return item(list,i,method);
}

/* GetEnumerator with a by-value result (hidden return buffer). The constructor
 * ignores its last argument. Do not combine a boxed or interface enumerator. */
API Cursor *ba_begin64(Cursor *dst,Ref list,Ref method) {
    if (!active()) return begin(dst,list,method);
    Ref klass,ctx;
    if (dst && list && method && (klass=ptr(method,32)) && (ctx=ptr(klass,192))
            && ptr(ctx,280)) {
        ADD(starts);
#ifdef BA_ITER_SHADOW
        uint32_t version=word(list,28);
        Cursor *old=begin(dst,list,method);
        CHECK(old==dst && dst->list==list && dst->index==0 &&
              dst->version==version && !dst->current);
        return old;
#else
        *dst=(Cursor){list,0,0,NULL};
        mark(&dst->list,list);
        dst->version=word(list,28);
        return dst;
#endif
    }
    ADD(fallback);
    return begin(dst,list,method);
}

API uint8_t ba_next64(Cursor *it,Ref method) {
    if (!active()) return advance(it,method);
    Ref list=it ? it->list : NULL;
    if (list && it->version==word(list,28)) {
        uint32_t i=it->index,n=word(list,24);
        if (i<n) {
            Ref a=ptr(list,16);
            if (readable(a,i)) {
                Ref value=ptr(a,32+(size_t)i*8);
                ADD(moves);
#ifdef BA_ITER_SHADOW
                uint32_t version=it->version;
                uint8_t old=advance(it,method);
                CHECK(old==1 && it->current==value && it->index==i+1 &&
                      it->version==version && it->list==list);
                return old;
#else
                it->current=value;
                mark(&it->current,value);
                ++it->index;
                return 1;
#endif
            }
        } else if (method) {
            Ref klass=ptr(method,32);
            if (klass && (klass[0x132]&1)) {
                ADD(ends);
#ifdef BA_ITER_SHADOW
                uint32_t version=it->version;
                uint8_t old=advance(it,method);
                CHECK(old==0 && !it->current && it->index==n+1 &&
                      it->version==version && it->list==list);
                return old;
#else
                it->index=n+1;
                it->current=NULL;
                return 0;
#endif
            }
        }
    }
    ADD(fallback);
    return advance(it,method);
}
