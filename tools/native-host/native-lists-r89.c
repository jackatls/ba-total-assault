/* Reference lists shared by the offline 480345 worker. The public layout
 * is the source of truth, including between two nested callbacks. No
 * membership, target, method context or pointer survives a call in fast mode. */
#include <stdbool.h>
#include "native-digest-r83.c"

#define OUT89 __declspec(dllexport)
typedef unsigned char *B89;
typedef struct { B89 src; uint32_t index,version; B89 value; } Cursor89;
_Static_assert(sizeof(Cursor89)==24 && sizeof(B89)==8,"x64");
enum { OPEN, MOVE, ITEM, ADD, INIT, BOX, GROW, DROP, FIND, EVERY, APPLY, REMOVE, SET, OPS89 };
static B89 base89,orig89[OPS89];
static const volatile uintptr_t *bounds89;
static inline B89 ref89(B89 p,size_t n) {
    B89 v; memcpy(&v,p+n,8); return v;
}
static inline uint32_t get89(B89 p,size_t n) {
    uint32_t v; memcpy(&v,p+n,4); return v;
}
static inline void put89(B89 p,size_t n,uint32_t v) {
    memcpy(p+n,&v,4);
}
static inline B89 context89(B89 m) { return ref89(ref89(m,32),0xc0); }
static inline bool owner89(void) {
    uintptr_t sp=(uintptr_t)&sp;
    return sp>=bounds89[0] && sp<bounds89[1];
}
static inline void mark89(B89 slot,B89 value) {
    /* Same live page bit and enable check as R55. Never defer a first mark. */
    if (!*(volatile uint32_t *)(base89+0xe4795f8)) return;
    const volatile uint64_t *map=(const volatile uint64_t *)(base89+0xe21d5b0);
    uintptr_t page=(uintptr_t)slot>>12;
    if (!(map[(page>>6)&32767] & (UINT64_C(1)<<(page&63))))
        ((void(*)(B89,B89))(base89+0x461d50))(slot,value);
}
static inline void store89(B89 slot,B89 p) {
    memcpy(slot,&p,8);
    mark89(slot,p);
}
static inline B89 cell89(B89 a,uint32_t i) { return a+32+8ull*i; }

#ifdef BA_ORACLE89
#ifndef BA_TRACE89
#error Original path requires diagnostics
#endif
#define REFERENCE89 true
#else
#define REFERENCE89 false
#endif

#ifdef BA_TRACE89
/* Per-GC-window ordinal identities, assigned in encounter order, never used
 * to choose the execution path. Include both a per-op and a global stream. */
enum { CAP89=131072, COUNT89=5 };
static struct { uintptr_t key; uint32_t id; } ids89[CAP89];
static uint32_t used89;
static uint64_t audit89[OPS89][COUNT89],stream89,errors89,windows89;
static uint32_t identity89(B89 p) {
    if (!p) return 0;
    uintptr_t addr=(uintptr_t)p;
    uint32_t i=(uint32_t)(((addr>>3)*UINT64_C(11400714819323198485))>>47);
    for (unsigned j=0;j<CAP89;j++,i=(i+1)&(CAP89-1)) {
        if (ids89[i].key==addr) return ids89[i].id;
        if (!ids89[i].key) {
            ids89[i].key=addr;
            return ids89[i].id=++used89;
        }
    }
    errors89++;
    return 0;
}
static void mix89(unsigned op,uint64_t v) {
    uint64_t *r=audit89[op];
    r[4]=(r[4]^v)*UINT64_C(1099511628211);
    stream89=(stream89^(v+op))*UINT64_C(1099511628211);
}
static void record89(unsigned op,B89 l,uint32_t arg,B89 obj,bool post) {
    uint64_t *r=audit89[op];
    B89 a=ref89(l,16);
    r[post]++;
    if (!post) r[2]+=get89(l,24);
    if (post && obj) r[3]++;
    mix89(op,post);
    mix89(op,identity89(l));
    mix89(op,identity89(a));
    mix89(op,get89(l,24));
    mix89(op,get89(l,28));
    mix89(op,a?get89(a,24):0);
    mix89(op,arg);
    mix89(op,identity89(obj));
}
#ifdef BA_SOURCES89
#include "native-list-sources-r89.h"
#endif
OUT89 int ba_flush89(void) {
    if (bounds89[0] || bounds89[1]) return 0;
    stream89=(stream89^used89)*UINT64_C(1099511628211);
    windows89++;
#ifdef BA_SOURCES89
    memset(prior89,0,used89*sizeof(Prior89));
#endif
    used89=0;
    memset(ids89,0,sizeof(ids89));
    return 1;
}
OUT89 int ba_audit89(uint64_t *out,size_t count) {
    if (count!=OPS89*COUNT89+2 || errors89 || used89 || !out || bounds89[1]) return -1;
    memcpy(out,audit89,sizeof(audit89));
    out[OPS89*COUNT89]=stream89;
    out[OPS89*COUNT89+1]=windows89;
    memset(audit89,0,sizeof(audit89));
    stream89=windows89=0;
    return REFERENCE89;
}
#else
#define record89(op,l,i,v,post) ((void)0)
#endif

typedef B89 (*Open89)(Cursor89 *,B89,B89);
typedef uint8_t (*Move89)(Cursor89 *,B89);
typedef B89 (*Item89)(B89,uint32_t,B89);
typedef void (*Set89)(B89,uint32_t,B89,B89);
typedef void (*Add89)(B89,B89,B89);
typedef void (*Init89)(B89,B89);
typedef B89 (*Box89)(B89,B89);
typedef void (*Drop89)(B89,uint32_t,B89);
typedef B89 (*Find89)(B89,B89,B89);
typedef uint8_t (*Every89)(B89,B89,B89);
typedef uint32_t (*Remove89)(B89,B89,B89);

OUT89 B89 ba_open89(Cursor89 *it,B89 l,B89 m) {
    Open89 fn=(Open89)orig89[OPEN];
    if (!owner89() || !it || !l || !m) return fn(it,l,m);
    record89(OPEN,l,0,NULL,false);
    B89 result=(B89)it;
    if (REFERENCE89) result=fn(it,l,m);
    else {
        *it=(Cursor89){l,0,0,NULL};
        mark89((B89)it,l);
        it->version=get89(l,28);
    }
    record89(OPEN,l,it->version,it->src,true);
    return result;
}

OUT89 uint8_t ba_move89(Cursor89 *it,B89 m) {
    Move89 fn=(Move89)orig89[MOVE];
    if (!owner89() || !it || !it->src) return fn(it,m);
    B89 l=it->src;
    uint32_t i=it->index,n=get89(l,24);
    record89(MOVE,l,i,it->value,false);
    uint8_t result;
    B89 a=ref89(l,16);
    if (REFERENCE89 || get89(l,28)!=it->version) result=fn(it,m);
    else if (i<n) {
        if (!a || i>=get89(a,24) || (int32_t)i<0) result=fn(it,m);
        else {
            it->value=ref89(cell89(a,i),0);
            mark89((B89)&it->value,it->value);
            it->index++;
            result=1;
        }
    } else if (m && ref89(m,32) && (ref89(m,32)[0x132]&1)) {
        it->index=n+1;
        it->value=NULL;
        result=0;
    } else result=fn(it,m);
    record89(MOVE,l,(it->index<<1)|result,it->value,true);
    return result;
}

static inline bool valid89(B89 l,uint32_t i) {
    if (!l || i>=get89(l,24) || (int32_t)i<0) return false;
    B89 a=ref89(l,16);
    return a && i<get89(a,24);
}
OUT89 B89 ba_item89(B89 l,uint32_t i,B89 m) {
    Item89 fn=(Item89)orig89[ITEM];
    if (!owner89() || !valid89(l,i)) return fn(l,i,m);
    record89(ITEM,l,i,NULL,false);
    B89 result=REFERENCE89?fn(l,i,m):ref89(cell89(ref89(l,16),i),0);
    record89(ITEM,l,i,result,true);
    return result;
}
OUT89 void ba_set89(B89 l,uint32_t i,B89 v,B89 m) {
    Set89 fn=(Set89)orig89[SET];
    if (!owner89() || !valid89(l,i)) { fn(l,i,v,m); return; }
    record89(SET,l,i,v,false);
    if (REFERENCE89) fn(l,i,v,m);
    else {
        store89(cell89(ref89(l,16),i),v);
        put89(l,28,get89(l,28)+1);
    }
    record89(SET,l,i,ref89(cell89(ref89(l,16),i),0),true);
}

OUT89 void ba_init89(B89 l,B89 m) {
    Init89 fn=(Init89)orig89[INIT];
    if (!owner89() || !l || !m) { fn(l,m); return; }
    /* Existing storage is not cleared by the native constructor either. */
    B89 type=ref89(context89(m),0);
    if (!type || !(type[0x132]&1) || !get89(type,0xe0) || !ref89(type,0xb8)) { fn(l,m); return; }
    record89(INIT,l,0,NULL,false);
    if (REFERENCE89) fn(l,m);
    else store89(l+16,ref89(ref89(type,0xb8),0));
    record89(INIT,l,0,ref89(l,16),true);
}

OUT89 B89 ba_box89(B89 l,B89 m) {
    Box89 fn=(Box89)orig89[BOX];
    if (!owner89() || !l || !m) return fn(l,m);
    B89 type=ref89(context89(m),0x110);
    if (!type || !(type[0x132]&1) || get89(type,0xf8)!=40) return fn(l,m);
    record89(BOX,l,0,NULL,false);
    B89 result;
    if (REFERENCE89) result=fn(l,m);
    else {
        Cursor89 it={l,0,0,NULL};
        mark89((B89)&it,l);
        it.version=get89(l,28);
        result=((B89(*)(B89,Cursor89 *))(base89+0x44aa20))(type,&it);
    }
    record89(BOX,l,get89(result,28),ref89(result,16),true);
    return result;
}

OUT89 void ba_add89(B89 l,B89 v,B89 m) {
    Add89 fn=(Add89)orig89[ADD];
    if (!owner89() || !l || !m || !ref89(l,16) || (int32_t)get89(l,24)<0) { fn(l,v,m); return; }
    uint32_t i=get89(l,24);
    B89 a=ref89(l,16);
    record89(ADD,l,i,v,false);
    if (REFERENCE89) fn(l,v,m);
    else {
        put89(l,28,get89(l,28)+1);
        if (i<get89(a,24)) {
            put89(l,24,i+1);
            store89(cell89(a,i),v);
        } else {
            B89 grow=ref89(context89(m),0x58);
            ((Add89)ref89(grow,8))(l,v,grow);
        }
    }
    record89(ADD,l,i,ref89(cell89(ref89(l,16),i),0),true);
}

/* Preserve the original EnsureCapacity call. It owns allocation, copy,
 * any callbacks and replacement of the backing array. Don't restart Add. */
OUT89 void ba_grow89(B89 l,B89 v,B89 m) {
    Add89 fn=(Add89)orig89[GROW];
    if (!owner89() || !l || !m || get89(l,24)>=INT32_MAX) { fn(l,v,m); return; }
    uint32_t i=get89(l,24);
    record89(GROW,l,i,v,false);
    if (REFERENCE89) fn(l,v,m);
    else {
        B89 ensure=ref89(context89(m),0x60);
        ((Drop89)ref89(ensure,8))(l,i+1,ensure);
        put89(l,24,i+1);
        B89 a=ref89(l,16);
        if (!a) { ((void(*)(void))(base89+0x461ff0))(); return; }
        if (i>=get89(a,24)) { ((void(*)(void))(base89+0x462000))(); return; }
        store89(cell89(a,i),v);
    }
    record89(GROW,l,i,ref89(cell89(ref89(l,16),i),0),true);
}

static inline B89 checked89(B89 l,uint32_t i) {
    B89 a=ref89(l,16);
    if (!a) ((void(*)(void))(base89+0x461ff0))();
    if (i>=get89(a,24)) ((void(*)(void))(base89+0x462000))();
    return cell89(a,i);
}
OUT89 void ba_drop89(B89 l,uint32_t i,B89 m) {
    Drop89 fn=(Drop89)orig89[DROP];
    if (!owner89() || !valid89(l,i)) { fn(l,i,m); return; }
    record89(DROP,l,i,ref89(checked89(l,i),0),false);
    if (REFERENCE89) fn(l,i,m);
    else {
        uint32_t last=get89(l,24)-1;
        put89(l,24,last);
        if (i<last) {
            B89 a=ref89(l,16);
            ((void(*)(B89,uint32_t,B89,uint32_t,uint32_t,B89))(base89+0x9e8b840))(a,i+1,a,i,last-i,NULL);
        }
        store89(checked89(l,get89(l,24)),NULL);
        put89(l,28,get89(l,28)+1);
    }
    record89(DROP,l,i,ref89(checked89(l,i),0),true);
}

static inline bool test89(B89 l,B89 pred,B89 m,uint32_t i) {
    B89 v=ref89(checked89(l,i),0);
    B89 f=ref89(context89(m),0xd8);
    return ((Every89)ref89(f,8))(pred,v,f)!=0;
}
/* A predicate may change the list. Find reloads even the matching
 * element. TrueForAll has no enumerator version constraint. */
OUT89 B89 ba_find89(B89 l,B89 pred,B89 m) {
    Find89 fn=(Find89)orig89[FIND];
    if (!owner89() || !l || !pred || !m) return fn(l,pred,m);
    record89(FIND,l,0,pred,false);
    B89 result=NULL;
    if (REFERENCE89) result=fn(l,pred,m);
    else for (int32_t i=0;i<(int32_t)get89(l,24);++i) {
        if (test89(l,pred,m,i)) { result=ref89(checked89(l,i),0); break; }
    }
    record89(FIND,l,0,result,true);
    return result;
}
OUT89 uint8_t ba_every89(B89 l,B89 pred,B89 m) {
    Every89 fn=(Every89)orig89[EVERY];
    if (!owner89() || !l || !pred || !m) return fn(l,pred,m);
    record89(EVERY,l,0,pred,false);
    uint8_t result=1;
    if (REFERENCE89) result=fn(l,pred,m);
    else for (int32_t i=0;i<(int32_t)get89(l,24);++i) {
        if (!test89(l,pred,m,i)) { result=0; break; }
    }
    record89(EVERY,l,result,NULL,true);
    return result;
}
OUT89 void ba_apply89(B89 l,B89 act,B89 m) {
    Add89 fn=(Add89)orig89[APPLY];
    if (!owner89() || !l || !act || !m) { fn(l,act,m); return; }
    record89(APPLY,l,0,act,false);
    uint32_t version=get89(l,28);
    if (REFERENCE89) fn(l,act,m);
    else {
        for (int32_t i=0;i<(int32_t)get89(l,24) && get89(l,28)==version;++i) {
            B89 v=ref89(checked89(l,i),0);
            B89 f=ref89(context89(m),0x108);
            ((Add89)ref89(f,8))(act,v,f);
        }
        if (get89(l,28)!=version) ((void(*)(B89))(base89+0x9e89180))(NULL);
    }
    record89(APPLY,l,0,NULL,true);
}
OUT89 uint32_t ba_remove89(B89 l,B89 pred,B89 m) {
    Remove89 fn=(Remove89)orig89[REMOVE];
    if (!owner89() || !l || !pred || !m) return fn(l,pred,m);
    record89(REMOVE,l,0,pred,false);
    uint32_t result=0;
    if (REFERENCE89) result=fn(l,pred,m);
    else {
        int32_t keep=0;
        while (keep<(int32_t)get89(l,24) && !test89(l,pred,m,keep)) ++keep;
        if (keep<(int32_t)get89(l,24)) {
            int32_t j=keep+1;
            while (j<(int32_t)get89(l,24)) {
                while (j<(int32_t)get89(l,24) && test89(l,pred,m,j)) ++j;
                if (j<(int32_t)get89(l,24)) {
                    B89 v=ref89(checked89(l,j++),0);
                    store89(checked89(l,keep++),v);
                }
            }
            ((void(*)(B89,uint32_t,uint32_t,B89))(base89+0x9e8b480))(
                ref89(l,16),keep,get89(l,24)-keep,NULL);
            result=get89(l,24)-keep;
            put89(l,24,keep);
            put89(l,28,get89(l,28)+1);
        }
    }
    record89(REMOVE,l,result,NULL,true);
    return result;
}
OUT89 int ba_bind89(B89 base,const volatile uintptr_t *bounds,B89 *originals,size_t count) {
    if (!base || base89 || !bounds || bounds[0] || bounds[1] || !originals || count!=OPS89) return 0;
    for (unsigned i=0;i<OPS89;i++) if (!originals[i]) return 0;
    memcpy(orig89,originals,sizeof(orig89));
    base89=base;
    bounds89=bounds;
    return 1;
}
