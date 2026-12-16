/* 480345 standalone only. R54 checked the Current getter and R69 checked
 * the two incrementers before learning a type. Only immutable closed method
 * and class metadata survives this invocation. No gameplay pointers saved. */
#if !defined(BA_STEP_TIMERS) || defined(BA_STEP_HANDOFF)
#error R77 requires the R69 timer traversal without forced handoffs
#endif
typedef struct {
    Byte *type,*yield_type,*methods,*method,*invoke,*phase,*wait;
    unsigned offset;
} Timer77;
_Static_assert(sizeof(Timer77)==64,"table row");
enum { CAP77=256 };
static Timer77 cache77[CAP77];
static const volatile uintptr_t *window77;
static bool use77=true;
__declspec(dllexport) int ba_bind_chains77(const volatile uintptr_t *window) {
    if (!checked69 || image || window77 || !window || window[0] || window[1]) return 0;
    window77=window;
    return 1;
}
/* For the same-process counterbalanced comparison. Change only when idle. */
__declspec(dllexport) int ba_chain_mode77(int enabled) {
    if (!window77 || window77[0] || window77[1] || (unsigned)enabled>1) return -1;
    use77=enabled!=0;
    return use77;
}
static inline bool active77(void) {
    uintptr_t sp=(uintptr_t)&sp;
    return use77 && sp>=window77[0] && sp<window77[1] && !(image[0xe1d5ca0]&0x80);
}
enum { LEARN77,REG77,LATE77,WAIT77,FIRST77,SECOND77,END77,SCAN77,BEST77,CHECK77,
       DIFFER77,ORDER77,N77 };
#ifdef BA_STEP_TRACE
static uint64_t stats77[N77];
#define INC77(k) (++stats77[k])
#define HASH77(v) (stats77[ORDER77]=(stats77[ORDER77]^(uint64_t)(v))*UINT64_C(1099511628211))
__declspec(dllexport) int ba_counts77(uint64_t *out,unsigned n) {
    if (!out || n!=N77) return -1;
    memcpy(out,stats77,sizeof stats77);
    memset(stats77,0,sizeof stats77);
#ifdef BA_TIMER_SHADOW
    return 1;
#else
    return 0;
#endif
}
#else
#define INC77(k) ((void)0)
#define HASH77(v) ((void)0)
#endif

static inline Timer77 *plan77(Byte *type) {
    return cache77+(((uintptr_t)type>>6)&(CAP77-1));
}

/* Called only after a nonterminal R69 success. The two yield classes
 * were checked in the same traversal. Learn no counters or wait duration. */
static inline void learn77(Byte *iter,Byte *methods,Byte *value,Byte *phase,Byte *wait) {
    Byte *type=pointer_at(iter,0), *del=pointer_at(iter,32);
    if (!type || !del || !value) return;
    Byte *move=pointer_at(methods,0);
    if (move!=image+0x995ad60 && move!=image+0x995af60) return;
    Timer77 p={type,pointer_at(value,0),methods,pointer_at(del,40),pointer_at(del,24),
               phase,wait,move==image+0x995ad60?24u:144u};
    *plan77(type)=p;
    INC77(LEARN77);
}

#ifdef BA_MARKS86
#include "native-marks-r86.h"
#endif

static inline bool advance77(Byte *entry,Byte *iter,Byte *current,const Timer77 *p) {
    if (word_at(iter,16)!=2 || current!=pointer_at(iter,64)) return false;
    Byte *del=pointer_at(iter,32), *owner=pointer_at(iter,40);
    if (!del || !owner || owner==iter || owner==entry || owner==del || owner==current ||
        pointer_at(del,64)!=owner || pointer_at(del,104) ||
        pointer_at(del,24)!=p->invoke || pointer_at(del,40)!=p->method) return false;
    uint32_t next=word_at(owner,p->offset)+1u;
    if ((int32_t)next>=(int32_t)word_at(iter,48)) {
        INC77(END77);
        return false;
    }
    HASH77(next);
    HASH77(p->offset);
    HASH77(word_at(current,16));
    INC77(p->offset==24?FIRST77:SECOND77);
#ifdef BA_MARKS86
    bool repeated=marked86(iter+24);
#ifdef BA_STEP_TRACE
    repeated86+=repeated;
#endif
#endif
#ifdef BA_TIMER_SHADOW
    /* Recompute the full R69 proof. Its shadow calls the real MoveNext
     * exactly once, including the native barrier and state transition. */
    if (!timer69(entry,iter,p->methods,current) || word_at(owner,p->offset)!=next ||
        word_at(entry,24)!=word_at(current,16)-1u) INC77(DIFFER77);
#else
#ifdef BA_MARKS86
    /* No callback or GC in this prefix. Current already equals the value to
     * publish, the counter cannot alias it, and state leaves and returns to
     * 2 without observation. Only the owner and entry counters change. */
    if (repeated) {
        store_word(owner,p->offset,next);
    } else
#endif
    {
        store_word(iter,16,UINT32_MAX);
        store_word(owner,p->offset,next);
        memcpy(iter+24,&current,sizeof current);
        ((Barrier69)(image+0x461d50))(iter+24,current);
        store_word(iter,16,2);
    }
    store_word(entry,24,word_at(current,16)-1u);
#ifdef BA_STEP_TRACE
    TICK69(ATTEMPT69);
    TICK69(p->offset==24?FIRST69:SECOND69);
    TICK69(CALLBACK69);
    if (value_of(iter,p->methods,true)!=current) INC77(DIFFER77);
#endif
#endif
    return true;
}

#ifdef BA_COLUMNS87
#include "native-columns-r87.h"
#endif

/* The uninterrupted prefix has no calls into gameplay. The only call
 * allowed on a nonterminal increment is the existing runtime write barrier.
 * Stop before any callback, unfamiliar wait, invalid bound or atypical
 * state. R54 will re-read the manager at exactly this index. */
static inline int32_t chain77(Byte *manager,int32_t start,bool late,Byte *phase,Byte *wait) {
    Byte *list=pointer_at(manager,16);
    if (!list || (uint32_t)start>=word_at(list,24)) return start;
    Byte *items=pointer_at(list,16);
    if (!items || (uint32_t)start>=word_at(items,24)) return start;
    int32_t i=start;
    for (;i>=0;--i) {
#ifdef BA_COLUMNS87
        if (late && use86 && i>=WIDTH87-1 && block87(items,i,phase,wait)) {
            i-=WIDTH87-1;
            continue;
        }
#endif
        Byte *entry=pointer_at(items,32+8*(size_t)i);
        if (!entry) break;
        Byte *iter=pointer_at(entry,16);
        if (!iter) break;
        Byte *type=pointer_at(iter,0);
        if (!type) break;
        const Timer77 *p=plan77(type);
        if (p->type!=type || p->phase!=phase || p->wait!=wait) break;
        Byte *value=pointer_at(iter,24);
        if (!value || pointer_at(value,0)!=p->yield_type) break;
        uint32_t left=word_at(entry,24);
#ifdef BA_STEP_TRACE
        /* Read the actual Current before a potential transition. Don't
         * increment R54 accounting on a miss or it would be counted twice. */
        Byte *real=method_pair(iter);
        if (!real || real!=p->methods || pointer_at(manager,16)!=list ||
            pointer_at(list,16)!=items || (uint32_t)i>=word_at(list,24) ||
            (uint32_t)i>=word_at(items,24) || !instance(value,phase) || instance(value,wait) ||
            ((Current)pointer_at(real,16))(iter,pointer_at(real,24))!=value) INC77(DIFFER77);
#endif
        if (!late) {
            INC(NOT_PHASE);
            INC77(REG77);
        } else if ((int32_t)left>0) {
            store_word(entry,24,left-1u);
            INC(DELAY);
            INC77(WAIT77);
        } else {
            if (!advance77(entry,iter,value,p)) break;
#ifdef BA_STEP_TRACE
            count_move(p->methods,true);
#endif
            INC(ADVANCED);
            INC(ASSIGNED);
            INC77(LATE77);
        }
        INC(READ);
        INC(CONFIRMED);
        INC77(CHECK77);
        HASH77(i);
        HASH77(late);
        HASH77(left);
    }
#ifdef BA_STEP_TRACE
    if (i<start) {
        INC77(SCAN77);
        uint64_t count=(uint32_t)(start-i);
        if (stats77[BEST77]<count) stats77[BEST77]=count;
    }
#endif
    return i;
}
