/* Standalone 480345. Run only the reverse scan of Update/LateUpdate. The
 * native frame still owns additions, pending removal, waits and exceptions.
 * No mutable coroutine state, list, or selected result survives an iteration. */
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#if defined(BA_STEP_HANDOFF) && !defined(BA_STEP_TRACE)
#error Handoff testing is only available with instrumentation
#endif

#ifdef BA_STEP_TRACE
#define ba_coroutine_cleanup cleanup54
#include "native-coroutine-cleanup.c"
#undef ba_coroutine_cleanup
#else
typedef uint8_t Byte;
static Byte *image;
static inline Byte *pointer_at(Byte *p, size_t pos) {
    Byte *v;
    memcpy(&v,p+pos,sizeof v);
    return v;
}
static inline uint32_t word_at(Byte *p, size_t pos) {
    uint32_t v;
    memcpy(&v,p+pos,sizeof v);
    return v;
}
static inline void store_word(Byte *p, size_t pos, uint32_t v) {
    memcpy(p+pos,&v,sizeof v);
}
#endif

typedef uint8_t (*Move)(Byte *,Byte *);
typedef Byte *(*Current)(Byte *,Byte *);
typedef Byte *(*Item)(Byte *,int32_t,Byte *);
typedef struct { Byte *type, *methods; } Binding;
typedef struct { int32_t index; Byte *resume; } Result;
_Static_assert(sizeof(Result)==16 && offsetof(Result,resume)==8,"x64 result");

enum { IFACE=0xdd54280, WAIT=0xdd5f8e8, LATE=0xdd5f900, FRAMES=0xdd5f908 };
enum { READ, UNHANDLED, NOT_PHASE, DELAY, ADVANCED, COMPLETE, POST_NATIVE, ASSIGNED,
       CONFIRMED, WRONG, FIELDS };
static Binding bindings[128]; /* immutable dispatch slots by class, not managed objects */
static Byte *text_lo, *text_hi;

#ifdef BA_STEP_TRACE
static uint64_t counters[2][FIELDS];
enum { MAX_MOVES=128 };
static uint64_t moves[MAX_MOVES][3];
static unsigned num_moves;
static void count_move(Byte *methods,bool late) {
    uint64_t key=(uintptr_t)pointer_at(methods,0)-(uintptr_t)image;
    unsigned i=0;
    while (i<num_moves && i<MAX_MOVES && moves[i][0]!=key) ++i;
    if (i==num_moves) ++num_moves;
    if (i<MAX_MOVES) {
        moves[i][0]=key;
        moves[i][late?2:1]++;
    }
}
__declspec(dllexport) unsigned ba_moves54(uint64_t *out,unsigned limit) {
    unsigned n=num_moves;
    if (n<=limit && n<=MAX_MOVES) memcpy(out,moves,n*sizeof(*moves));
    num_moves=0;
    memset(moves,0,sizeof(moves));
    return n;
}
#define INC(f) (++counters[late][f])
#else
#define INC(f) ((void)0)
#endif

static inline uint16_t half_at(Byte *p, size_t pos) {
    uint16_t v;
    memcpy(&v,p+pos,sizeof v);
    return v;
}

static Byte *resolve(Byte *type) {
    Byte *iface=pointer_at(image,IFACE);
    Byte *pair=pointer_at(type,0xb0);
    if (!iface || !pair) return NULL;
    uint16_t count=half_at(type,0x12a);
    for (unsigned i=0;i<count;++i,pair+=16) {
        if (pointer_at(pair,0)!=iface) continue;
        int32_t index=(int32_t)word_at(pair,8);
        if (index<0 || index>65534) return NULL;
        Byte *m=type+0x138+(size_t)index*16;
        Byte *current=pointer_at(m,16);
        /* mov rax,[rcx+0x18]; ret. No virtual work or other side effects. */
        if ((uintptr_t)current<(uintptr_t)text_lo || (uintptr_t)current>(uintptr_t)text_hi-5 ||
            memcmp(current,"\x48\x8b\x41\x18\xc3",5)!=0 || !pointer_at(m,0))
            return NULL;
        return m;
    }
    return NULL;
}

static inline Byte *method_pair(Byte *iterator) {
    Byte *type=pointer_at(iterator,0);
    if (!type) return NULL;
    size_t idx=((uintptr_t)type>>6)&127;
    if (bindings[idx].type==type) return bindings[idx].methods;
    Byte *methods=resolve(type);
    if (methods) bindings[idx]=(Binding){type,methods};
    return methods;
}

static inline Byte *value_of(Byte *iterator,Byte *methods,bool late) {
    Byte *value=pointer_at(iterator,0x18);
#ifdef BA_STEP_TRACE
    Byte *ref=((Current)pointer_at(methods,16))(iterator,pointer_at(methods,24));
    INC(CONFIRMED);
    if (ref!=value) INC(WRONG);
#else
    (void)methods; (void)late;
#endif
    return value;
}

static inline bool instance(Byte *value,Byte *klass) {
    if (!value) return false;
    Byte *type=pointer_at(value,0);
    unsigned depth=klass[0x12c];
    return type[0x12c]>=depth && pointer_at(pointer_at(type,0xc8),(depth-1)*8)==klass;
}

static inline Byte *resume(Result *result,int32_t i, Byte *entry,size_t next) {
    *result=(Result){i,image+next};
    return entry;  /* Both RAX and RBX carry this on native resumption. */
}

#ifdef BA_STEP_TIMERS
#include "native-timers-r69.h"
#ifdef BA_CHAINS77
#include "native-chains-r77.h"
#endif
#endif
static inline Byte *step(Result *result,Byte *manager,int32_t i,bool late) {
    Byte *phase=pointer_at(image,LATE);
    Byte *wait=pointer_at(image,WAIT);
    Byte *frames=pointer_at(image,FRAMES);
#ifdef BA_CHAINS77
    bool enabled=active77() && phase && wait && frames && phase[0x12c] && wait[0x12c] && frames[0x12c];
#endif
    for (;i>=0;--i) {
#ifdef BA_CHAINS77
        if (enabled) {
            i=chain77(manager,i,late,phase,wait);
            if (i<0) break;
        }
#endif
        Byte *list=pointer_at(manager,0x10);
        Byte *entry=NULL;
        if (list) {
            Byte *items=pointer_at(list,0x10);
            if (items && (uint32_t)i<word_at(list,0x18) && (uint32_t)i<word_at(items,0x18))
                entry=pointer_at(items,32+(size_t)i*8);
            else
                entry=((Item)(image+0x6dc88f0))(list,i,pointer_at(image,0xddd8dc0));
        }
        if (!entry) return resume(result,i,NULL,late?0x15ecb87:0x15ec1d7);
        INC(READ);
#ifdef BA_STEP_HANDOFF
        /* Exercise native pre-step handling without changing a yield object. */
        if (counters[late][READ]%7==0) goto fallback;
#endif
        Byte *iter=pointer_at(entry,16);
        Byte *methods=iter?method_pair(iter):NULL;
        if (!methods || !phase || !wait || !frames || !phase[0x12c] || !wait[0x12c] || !frames[0x12c])
            goto fallback;
        Byte *value=value_of(iter,methods,late);
        /* Update runs its dependency search before checking the phase. */
        if (!late && instance(value,wait)) goto fallback;
        if (instance(value,phase)!=late) {
            INC(NOT_PHASE);
            continue;
        }
        int32_t left=(int32_t)word_at(entry,0x18);
        if (left>0) {
            store_word(entry,0x18,(uint32_t)left-1);
            INC(DELAY);
            continue;
        }
        if (late && !value) goto fallback;
        INC(ADVANCED);
#ifdef BA_STEP_TRACE
        count_move(methods,late);
#endif
#ifdef BA_STEP_TIMERS
        if (late && timer69(entry,iter,methods,value)) {
#ifdef BA_CHAINS77
            if (enabled && !instance(value,wait)) learn77(iter,methods,value,phase,wait);
#endif
            INC(ASSIGNED);
            continue;
        }
#endif
        if (!((Move)pointer_at(methods,0))(iter,pointer_at(methods,8))) {
            INC(COMPLETE);
            return resume(result,i,entry,late?0x15ec835:0x15ebe85);
        }
        /* An iterator can mutate the manager, its list or its own entry.
         * Continue after MoveNext on unusual yields. Never advance twice. */
#ifdef BA_STEP_HANDOFF
        if (counters[late][ADVANCED]%5==0) goto after;
#endif
        if (iter!=pointer_at(entry,16)) goto after;
        value=value_of(iter,methods,late);
        if (instance(value,wait)) goto after;
        if (instance(value,frames) || instance(value,phase)) {
            store_word(entry,0x18,word_at(value,0x10)-1u);
            INC(ASSIGNED);
        }
        continue;
    after:
        INC(POST_NATIVE);
        return resume(result,i,entry,late?0x15ec7b9:0x15ebe09);
    fallback:
        INC(UNHANDLED);
        return resume(result,i,entry,late?0x15ec62f:0x15ebb79);
    }
    return resume(result,-1,NULL,late?0x15ecafa:0x15ec14a);
}

__declspec(dllexport) Byte *ba_update54(Result *result,Byte *manager,int32_t index) {
    return step(result,manager,index,false);
}
__declspec(dllexport) Byte *ba_late54(Result *result,Byte *manager,int32_t index) {
    return step(result,manager,index,true);
}
__declspec(dllexport) int ba_bind_steps54_v2(Byte *base,Byte *lo,Byte *hi) {
    if (!base || !lo || (uintptr_t)hi<=(uintptr_t)lo+5 || text_lo) return 0;
#ifdef BA_STEP_TIMERS
    if (checked69!=base) return 0;
#endif
    image=base;
    text_lo=lo;
    text_hi=hi;
    return 1;
}

#ifdef BA_STEP_TRACE
/* Diagnostic builds run the standard four cleanup calls unchanged and retain
 * a round-local digest per boundary. Object addresses never enter a log. */
static uint64_t events[4*7200+16];
static unsigned used;
static uint64_t mix(uint64_t h,uint64_t value) {
    return (h^value)*UINT64_C(1099511628211);
}
static uint64_t inspect(uint64_t h,Byte *list) {
    if (!list) return mix(h,0);
    unsigned count=word_at(list,24);
    Byte *items=pointer_at(list,16);
    h=mix(mix(h,count),word_at(list,28));
    for (unsigned i=0;i<count;++i) {
        Byte *entry=element_at(items,i);
        if (!entry) {h=mix(h,0); continue;}
        h=mix(mix(h,word_at(entry,24)),entry[28]);
        Byte *iter=pointer_at(entry,16);
        if (!iter) {h=mix(h,0); continue;}
        Byte *methods=method_pair(iter);
        if (!methods) {h=mix(h,1); continue;}
        h=mix(h,(uintptr_t)pointer_at(methods,0)-(uintptr_t)image);
        Byte *current=pointer_at(iter,24);
        if (!current) {h=mix(h,0); continue;}
        Byte *type=pointer_at(current,0);
        const Byte *name=pointer_at(type,0x10);
        if (name) while (*name) h=mix(h,*name++);
    }
    return h;
}

__declspec(dllexport) int32_t ba_coroutine_cleanup(Byte *list,Byte *pred,Byte *method) {
    /* The control arm loads only the cleanup helper. Use the same checked
     * IL2CPP text extent for identifying trivial getters as the fused arm. */
    if (!text_lo) {
        text_lo=image+0x4a9000;
        text_hi=text_lo+0xab8f295;
    }
    Byte *match=pred?pointer_at(pred,24):NULL;
    Byte *manager=(match==image+0x15ec320 || match==image+0x15ec2c0)?pointer_at(pred,64):NULL;
    Byte *pending=manager?pointer_at(manager,24):NULL;
    uint64_t h=inspect(inspect(mix(2166136261,(uintptr_t)match-(uintptr_t)image),list),pending);
    int32_t removed=cleanup54(list,pred,method);
    if (used<sizeof(events)/sizeof(*events))
        events[used]=inspect(mix(h,(uint32_t)removed),list);
    ++used;
    return removed;
}
__declspec(dllexport) unsigned ba_trace54(uint64_t *stats,uint64_t *dest,unsigned limit) {
    unsigned n=used;
    memcpy(stats,counters,sizeof(counters));
    if (n<=limit && n<=sizeof(events)/sizeof(*events)) memcpy(dest,events,n*sizeof(*dest));
    memset(counters,0,sizeof(counters));
    used=0;
    return n;
}
#endif
