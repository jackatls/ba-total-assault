/* Two passive call sites in the local 480345 worker. Compile as a second
 * translation unit of the R74 filters DLL. Reuse R68's structural checks,
 * original zero-argument accessors and signed integer comparison rules. */
#include "native-conditions-r68.c"
#if defined(BA_CONDITION_TRACE) && !defined(BA_PASSIVE_TRACE)
#error Shadow requires accounting
#endif
typedef P (*New75)(P);
typedef void (*Ctor75)(P,P);
typedef void (*Init75)(P);
typedef P (*Provider75)(P);
typedef uint8_t (*Convert75)(P,P,P);
enum { WATCH, KEEP, LOCAL, ATTEMPT, ORIGINAL, ONE, TWO, SKIP, READS, TRUE75,
       CHECKED, WRONG, ORDER, N75 };
#ifdef BA_PASSIVE_TRACE
static uint64_t count75[N75];
#define INC75(k) (++count75[k])
#define MIX75(v) (count75[ORDER]=(count75[ORDER]^(uint64_t)(v))*UINT64_C(1099511628211))
API int ba_counts75(uint64_t *buf,unsigned n) {
    if (!buf || n!=N75) return -1;
    memcpy(buf,count75,sizeof count75);
    memset(count75,0,sizeof count75);
#ifdef BA_CONDITION_TRACE
    return 1;
#else
    return 0;
#endif
}
#else
#define INC75(k) ((void)0)
#define MIX75(v) ((void)0)
#endif

/* No local state survives the call except metadata readiness. Normal builds
 * honor the runtime's allocation callbacks, including the R47 observer. */
static inline int live75(void) {
#ifdef BA_CENSUS75
    return active() && (base[0xe1d5ca0]&0x80);
#else
    return active() && !(base[0xe1d5ca0]&0x80);
#endif
}
#ifdef BA_CENSUS75
API int ba_only_census75(void) { return 1; }
#endif

static inline int watch_ready75(P type) {
    return type && type==ptr(base,0xdd5ccb0) && (type[0x132]&3)==3 &&
           !(type[0x133]&2) && word(type,0xe0) && word(type,0xf8)==40;
}
static unsigned first75;
API int ba_watch75(P type) {
    int here=live75();
    if (here) INC75(WATCH);
    int local=here && first75 && watch_ready75(type);
    if (local) {
        INC75(LOCAL);
#ifndef BA_CONDITION_TRACE
        return 1;
#endif
    } else if (here) INC75(KEEP);
    P object=((New75)(base+0x461fc0))(type);
    if (!object) return 0;
    ((Ctor75)(base+0xa606590))(object,NULL);
    if (here) first75=1;
#ifdef BA_CONDITION_TRACE
    if (local && ptr(object,0)!=type) INC75(WRONG);
#endif
    return 1;
}

static inline P provider75(void) {
    P klass=ptr(base,0xdd4f9e0);
    if (!word(klass,0xe0)) ((Init75)(base+0x44aac0))(klass);
    P provider=((Provider75)(base+0x9dbfe10))(NULL);
    klass=ptr(base,0xdd4f488);
    if (!word(klass,0xe0)) ((Init75)(base+0x44aac0))(klass);
    return provider;
}
static inline int native75(P expr,P method) {
    P value=((Evaluate)(base+0x122a7f0))(expr,method);
    return ((Convert75)(base+0x9d84380))(value,provider75(),NULL);
}
static inline int ready75(P method) {
    return warm && !method && base[0xe19cb71] && base[0xe1a2ac3] &&
        base[0xe19cb6e] && base[0xe19cb6d] && base[0xe1c3d06] &&
        ptr(base,0xdd4d0c0) && ptr(base,0xdd51590) && word(ptr(base,0xdd51590),0xe0) &&
        ptr(base,0xdd4f9e0) && word(ptr(base,0xdd4f9e0),0xe0) &&
        ptr(base,0xdd4f488) && word(ptr(base,0xdd4f488),0xe0);
}
static inline int eval75(const Plan *p) {
    INC75(READS);
    MIX75(p->left.key);
    int x=test(p,&p->left);
    if (p->logic<0) return x;
    if (x!=(p->logic==AND)) { INC75(SKIP); return x; }
    INC75(READS);
    MIX75(p->right.key);
    return test(p,&p->right);
}

/* The surrounding method only consumes the integer Boolean. Retain the
 * culture provider call (including the native publication barrier) even
 * when the visitor and final Boolean boxing are unnecessary. */
API int ba_predicate75(P expr,P method) {
    if (!live75()) return native75(expr,method);
    INC75(ATTEMPT);
    Plan p;
    if (!ready75(method) || !plan(expr,&p)) {
        INC75(ORIGINAL);
        int result=native75(expr,method);
        MIX75(8u+!!result);
        warm=1;
        return result;
    }
    if (p.logic<0) INC75(ONE); else INC75(TWO);
#ifdef BA_CONDITION_TRACE
    Audit a={.receiver=p.receiver,.method=p.method};
    Audit *outer=pending;
    pending=&a;
    P value=((Evaluate)(base+0x122a7f0))(expr,method);
    pending=outer;
    int native=((Convert75)(base+0x9d84380))(value,provider75(),NULL);
    pending=&a;
    int result=eval75(&p);
    pending=outer;
    INC75(CHECKED);
    if (totals.mismatches || a.used!=a.seen || !value || ptr(value,0)!=ptr(base,0xdd4d0c0)
        || !!value[16]!=result || native!=result) INC75(WRONG);
#else
    int result=eval75(&p);
    (void)provider75();
#endif
    if (result) INC75(TRUE75);
    MIX75(16u+result);
#ifdef BA_CONDITION_TRACE
    return native;
#else
    return result;
#endif
}
