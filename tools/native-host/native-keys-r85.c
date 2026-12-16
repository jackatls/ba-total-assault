/* Five closed, read-only skill lookups in the offline x64 worker. No object
 * pooling or saved entries. Read the actor, hash seed and dictionary each time. */
#include "native-digest-r83.c"

typedef uint8_t *P85;
typedef uint32_t (*Combine85)(uint32_t,uint32_t,P85);
typedef struct { uint32_t slot,pad; P85 key; } Tuple85;
typedef P85 (*Key85)(P85,P85);
typedef uint8_t (*Try85)(P85,Tuple85 *,P85 *,P85);
static P85 image85;
static struct { P85 klass,method; } types85[2]; /* immutable runtime metadata only */
static inline P85 ptr85(P85 p,int off) { P85 v; memcpy(&v,p+off,8); return v; }
static inline uint32_t u85(P85 p,int off) { uint32_t v; memcpy(&v,p+off,4); return v; }
static inline int ready85(P85 v) { return v && !((uintptr_t)v&7); }

enum { ACTION85,PACK85,MATCH85,MISS85,CHANGED85,OTHER85,FALLBACK85,CHECK85,BAD85,N85 };
#ifdef BA_SHADOW85
static uint64_t result85[N85];
#define COUNT85(k) (++result85[k])
__declspec(dllexport) int ba_report85(uint64_t *out) {
    if (atomic_load(&owner)) return 0;
    memcpy(out,result85,sizeof(result85));
    memset(result85,0,sizeof(result85));
    return 1;
}
#else
#define COUNT85(k) ((void)0)
#endif
__declspec(dllexport) int ba_bind85(P85 base) {
    image85=base;
    memset(types85,0,sizeof(types85));
#ifdef BA_SHADOW85
    return 1;
#else
    return 0;
#endif
}

/* Verify the actual interface implementation or closed metadata slot. The
 * first encounter always runs the original query, including lazy setup. */
static void resolve85(P85 cls,unsigned pack) {
    P85 m=NULL;
    if (pack) {
        m=ptr85(image85,0xdd99d38);
    } else {
        P85 iface=ptr85(image85,0xdd40ac0);
        P85 table=ptr85(cls,0xb0);
        unsigned n=u85(cls,0x12a)&65535;
        if (!ready85(iface) || !table) return;
        for (unsigned i=0;i<n;++i) {
            P85 item=table+16*i;
            if (ptr85(item,0)!=iface) continue;
            unsigned slot=u85(item,8)+7;
            if (slot>=256 || ptr85(cls,0x138+16*slot)!=image85+0x449aba0) return;
            m=ptr85(cls,0x140+16*slot);
            break;
        }
    }
    if (!ready85(m) || ptr85(m,0)!=image85+0x449aba0 || ptr85(m,32)!=cls) return;
    P85 ctx=ptr85(cls,0xc0);
    if (!ctx) return;
    P85 find=ptr85(ctx,0xb0);
    if (!ready85(find) || ptr85(find,8)!=image85+0x4499750) return;
    types85[pack].klass=cls;
    types85[pack].method=m;
}

/* Same bucket, link order, masked hash and two equality fields as the
 * default ValueTuple<enum,CharacterSkillListKey> comparer. No synthetic
 * managed key or address is ever passed to the runtime in the fast path. */
static int lookup85(P85 actor,uint32_t slot,P85 dict,unsigned pack,P85 *value) {
    if (!dict || atomic_load(&owner)!=GetCurrentThreadId()) return -1;
    P85 b=image85;
    if (ptr85(ptr85(actor,0),0xf28)!=b+0x12a6dd0 || !b[0xe19d89d] ||
        !b[0xe1a39cc] || !b[0xe1c432c] || (pack && !b[0xe19e166])) return -1;
    P85 cls=ptr85(dict,0);
    if (cls!=types85[pack].klass) {
        if (!types85[pack].klass) resolve85(cls,pack);
        COUNT85(CHANGED85);
        return -1;
    }
    if (ptr85(dict,0x30)) return -1;
    P85 state=ptr85(actor,0x3c8), buckets=ptr85(dict,0x10), entries=ptr85(dict,0x18);
    if (!state || !buckets || !entries) return -1;
    uint32_t cap=u85(buckets,0x18);
    if (!cap || cap>65536 || cap!=u85(entries,0x18) || u85(dict,0x20)>cap) return -1;
    uint32_t form=u85(state,0x40);
    uint32_t hash=((Combine85)(b+0x9e85e20))(slot,397u*form,NULL)&0x7fffffff;
    uint32_t i=u85(buckets,0x20+4*(hash%cap))-1;
    for (unsigned left=cap;i!=UINT32_MAX;--left) {
        if (i>=cap || !left) return -1;
        P85 e=entries+0x20+32*i;
        if (u85(e,0)==hash && u85(e,8)==slot) {
            P85 k=ptr85(e,16);
            if (k) {
                if (ptr85(k,0)!=ptr85(b,0xdd4e4f0)) { COUNT85(OTHER85); return -1; }
                if (u85(k,16)==form && !ptr85(k,24)) {
                    *value=ptr85(e,24);
                    return 1;
                }
            }
        }
        i=u85(e,4);
    }
    *value=NULL;
    return 0;
}

static inline int query85(P85 actor,uint32_t slot,P85 dict,unsigned pack,P85 *value) {
    int ok=lookup85(actor,slot,dict,pack,value);
#ifdef BA_SHADOW85
    if (atomic_load(&owner)==GetCurrentThreadId()) {
        if (ok<0) { COUNT85(FALLBACK85); return ok; }
        COUNT85(pack?PACK85:ACTION85);
        COUNT85(ok?MATCH85:MISS85);
        P85 b=image85,actual=NULL;
        Tuple85 tuple={slot,0,((Key85)(b+0x12a6dd0))(actor,ptr85(ptr85(actor,0),0xf30))};
        int found=((Try85)(b+0x449aba0))(dict,&tuple,&actual,types85[pack].method);
        COUNT85(CHECK85);
        if (ok!=found || *value!=actual) COUNT85(BAD85);
        *value=actual;
        return found;
    }
#endif
    return ok;
}

/* Return 0/1 or the original actor to resume the untouched slow path. */
__declspec(dllexport) uintptr_t ba_action85(P85 actor,uint32_t slot,P85 dict,P85 *out) {
    P85 value=NULL;
    int ok=query85(actor,slot,dict,0,&value);
    if (ok<0) return (uintptr_t)actor;
    *out=value;
    return (uintptr_t)ok;
}
__declspec(dllexport) uintptr_t ba_pack85(P85 actor,uint32_t slot,P85 repository) {
    P85 value=NULL;
    if (!repository) return UINTPTR_MAX;
    int ok=query85(actor,slot,ptr85(repository,0x10),1,&value);
    if (ok<0 || (ok && !value)) return UINTPTR_MAX;
    return ok?(uintptr_t)ptr85(value,0x10):0;
}
