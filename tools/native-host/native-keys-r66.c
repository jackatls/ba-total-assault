/* The four standalone 480345 key queries immediately tail-call a synchronous
 * scan. Its only reads of argument 3 are entry, method and context. Keep
 * those fields invocation-local and use the unchanged native scan and callback.
 * No pointer to either record is retained or passed to a managed constructor. */
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#define API __declspec(dllexport)
typedef const unsigned char *Ref;
typedef uint8_t (*Match)(const void *,Ref,Ref);
typedef struct { uint64_t unused[2],key; } Capture;
typedef struct {
    uint64_t unused[3];
    Match match;
    uint64_t gap;
    Ref method;
    uint64_t spare[2];
    const void *context;
} Args;
_Static_assert(offsetof(Args,match)==24 && offsetof(Args,method)==40 &&
               offsetof(Args,context)==64 && offsetof(Capture,key)==16,"Win64 only");
typedef uint8_t (*Scan)(Ref,uint32_t,const Args *);
typedef uint8_t (*Original)(Ref,uint64_t,uint32_t,Ref);
typedef struct { unsigned producer,scan,callback,slot,producer_init,scan_init; } Kind;
enum { STAT, DOT, STATUS, IMMUNE, KINDS };
static const Kind types[KINDS]={
    {0x13040e0,0x1303c80,0x13057d0,0xde83b68,0xe19e229,0xe19e230},
    {0x12f5010,0x12fc070,0x12fc990,0xde7b328,0xe19e1e4,0xe19e1ee},
    {0x1315b30,0x1314c50,0x131bd60,0xde86e88,0xe19e2d1,0xe19e2d8},
    {0x1306ba0,0x1306c60,0x13078f0,0xde7ec20,0xe19e24a,0xe19e254}
};
static Ref image;
static const volatile uintptr_t *window;
static unsigned ready;

static inline int active(void) {
    uintptr_t p=(uintptr_t)&p;
    return p>=window[0] && p<window[1];
}
static inline Ref ptr(const void *p,size_t off) {
    Ref r;
    memcpy(&r,(Ref)p+off,sizeof r);
    return r;
}
#ifdef BA_KEYS_SHADOW
static inline uint64_t key_at(const void *p,size_t off) {
    uint64_t v;
    memcpy(&v,(Ref)p+off,sizeof v);
    return v;
}

#endif
API int ba_bind_keys66(Ref base,const volatile uintptr_t *scope) {
    if (image || !base || !scope) return 0;
    image=base;
    window=scope;
    return 1;
}

#ifdef BA_KEYS_SHADOW
typedef struct {
    uint64_t calls,cold,guard,fast,empty,visited,expired,callbacks,hits,
             checked,shortcuts,mismatches;
} Counts;
static Counts counts[KINDS];
static inline uint32_t word(Ref p,size_t off) {
    uint32_t v;
    memcpy(&v,p+off,sizeof v);
    return v;
}
typedef struct {
    unsigned kind;
    Ref host;
    uint64_t key;
    uint32_t mode;
    const Args *expected;
    const Args *actual;
    Ref list;
    uint32_t size,version,cursor;
    int entered,accepted;
} Check;
static Check *pending;
API void ba_keys_counts66(Counts *out) {
    memcpy(out,counts,sizeof counts);
    memset(counts,0,sizeof counts);
}
static Ref next_item(Check *c) {
    Counts *z=&counts[c->kind];
    Ref list=ptr(c->host,c->kind==STAT?0x38:0x10);
    if (!list || list!=c->list || word(list,24)!=c->size || word(list,28)!=c->version) {
        ++z->mismatches;
        return NULL;
    }
    Ref a=ptr(list,16);
    while (c->cursor<c->size) {
        if (!a || c->cursor>=word(a,24)) { ++z->mismatches; return NULL; }
        Ref entry=ptr(a,32+(size_t)c->cursor++*8);
        if (!entry) { ++z->mismatches; return NULL; }
        ++z->visited;
        if ((uint8_t)c->mode && entry[c->kind==STATUS?0x98:0x20]) {
            ++z->expired;
            continue;
        }
        return entry;
    }
    return NULL;
}

/* Observe actual invocations, including the 128-byte by-value status argument.
 * Forward the original function, closure, native item and MethodInfo once.
 * In particular never evaluate the DotAbility set membership twice. */
static uint8_t watch(const void *context,Ref item,Ref method) {
    Check *c=(Check *)context;
    Counts *z=&counts[c->kind];
    Ref entry=next_item(c);
    ++z->callbacks;
    if (!entry || method!=c->expected->method || c->accepted ||
        (c->kind==STATUS ? (!item || memcmp(item,entry+16,128)!=0) : item!=ptr(entry,16)))
        ++z->mismatches;
    uint8_t result=c->actual->match(c->actual->context,item,method);
    if (c->kind!=DOT && item && (key_at(item,c->kind==STATUS?0x40:0x78)==c->key)!=!!result)
        ++z->mismatches;
    c->accepted=!!result;
    return result;
}

static inline uint8_t observe(unsigned g,Ref host,uint32_t mode,const Args *args) {
    Scan scan=(Scan)(image+types[g].scan);
    if (!active() || !pending || pending->kind!=g || pending->entered)
        return scan(host,mode,args);
    Check *c=pending;
    Counts *z=&counts[g];
    c->entered=1;
    if (host!=c->host || mode!=c->mode || !args || !args->context ||
        args->match!=c->expected->match || args->method!=c->expected->method ||
        key_at(args->context,16)!=c->key) {
        ++z->mismatches;
        return scan(host,mode,args);
    }
    c->actual=args;
    c->list=ptr(host,g==STAT?0x38:0x10);
    if (!c->list) { ++z->mismatches; return scan(host,mode,args); }
    c->size=word(c->list,24);
    c->version=word(c->list,28);
    if (!c->size) ++z->empty;
    const Args tap={.match=watch,.method=args->method,.context=c};
    uint8_t result=scan(host,mode,&tap);
    if (!!result!=c->accepted || (!result && next_item(c))) ++z->mismatches;
    if (result) { ++z->hits; z->shortcuts+=c->size-c->cursor; }
    ++z->checked;
    return result;
}
#define TRACE(name,kind) API uint8_t ba_seen_##name(Ref p,uint32_t m,const Args *a) { return observe(kind,p,m,a); }
TRACE(stat,STAT)
TRACE(dot,DOT)
TRACE(status,STATUS)
TRACE(immune,IMMUNE)
#define ADD(g,f) (++counts[g].f)
#else
#define ADD(g,f) ((void)0)
#endif

/* Only three live parameters at all seven calls. The original producers
 * do not consume a MethodInfo and one caller leaves R9 unspecified. */
static inline uint8_t query(unsigned g,Ref host,uint64_t key,uint32_t mode) {
    const Kind t=types[g];
    Original native=(Original)(image+t.producer);
    if (!active()) return native(host,key,mode,NULL);
    ADD(g,calls);
    if (!(ready&(1u<<g))) {
        ADD(g,cold);
        uint8_t result=native(host,key,mode,NULL);
        ready|=1u<<g;
        return result;
    }
    Ref method;
    if (!host || !image[t.producer_init] || !image[t.scan_init] ||
        !(method=ptr(image,t.slot)) || ((uintptr_t)method&7) ||
        ptr(method,8)!=image+t.callback || ptr(method,0)!=image+t.callback) {
        ADD(g,guard);
        return native(host,key,mode,NULL);
    }
    const Capture local={.key=key};
    const Args args={.match=(Match)(image+t.callback),.method=method,.context=&local};
    ADD(g,fast);
#ifdef BA_KEYS_SHADOW
    Check c={.kind=g,.host=host,.key=key,.mode=mode,.expected=&args};
    Check *outer=pending;
    pending=&c;
    uint8_t result=native(host,key,mode,NULL);
    pending=outer;
    if (!c.entered) ADD(g,mismatches);
    return result;
#else
    return ((Scan)(image+t.scan))(host,mode,&args);
#endif
}
#define QUERY(name,kind) API uint8_t ba_keys_##name(Ref h,uint64_t k,uint32_t m) { return query(kind,h,k,m); }
QUERY(stat,STAT)
QUERY(dot,DOT)
QUERY(status,STATUS)
QUERY(immune,IMMUNE)

#ifdef BA_SETS79
#include "native-sets-r79.h"
#endif
