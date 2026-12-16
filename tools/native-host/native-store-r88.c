/* Offline 480345. Materialize the nine ordered entity sets once per structural
 * epoch inside the owning R55 batch. Never carry references across GC. */
#define ba_live_entity_values live83
#include "native-entity-traversal.c"
#undef ba_live_entity_values
#include <stdbool.h>

enum { PHASES88=sizeof phases/sizeof phases[0], CAP88=192 };
enum { CALL88, EMPTY88, BUILD88, HIT88, ROW88, REPLACE88, CHANGE88, AGE88,
       RESYNC88, START88, FLAG88, PASSIVE88, ITEM88, CHARACTER88, AURA88,
       PROJECTILE88, OTHER88, SLOW88, INVALID88, ORDER88, WIDTH88 };
typedef struct {
    Bytes *tree,*root;
    int32_t version,count;
    bool busy;
    Bytes *node[CAP88],*object[CAP88];
    uint32_t age[CAP88];
} Store88;
static Store88 tables[PHASES88];
static const volatile uintptr_t *bounds88;
static int mode88=2;
static Update dot88;

#ifdef BA_TRACE88
static uint64_t stats[PHASES88+2][WIDTH88];
#define INC88(k) (++stats[phase][k])
#define MIX88(x) (stats[phase][ORDER88]=(stats[phase][ORDER88]^(uint64_t)(x))*UINT64_C(1099511628211))
__declspec(dllexport) int ba_trace88(uint64_t *out,unsigned n) {
    if (!bounds88 || bounds88[0] || bounds88[1] || n!=(PHASES88+2)*WIDTH88 || !out) return -1;
    memcpy(out,stats,sizeof stats);
    memset(stats,0,sizeof stats);
#ifdef BA_SHADOW88
    return 1;
#else
    return 0;
#endif
}
#else
#define INC88(k) ((void)0)
#define MIX88(x) ((void)0)
#endif

#ifdef BA_HISTORY88
#include "native-history-r88.h"
#endif

__declspec(dllexport) int ba_bind88(const volatile uintptr_t *bounds,Update dot) {
    if (!image || !bounds || bounds[0] || bounds[1] || bounds88 || !dot) return 0;
    dot88=dot;
    bounds88=bounds;
    return 1;
}
__declspec(dllexport) void ba_end88(void) {
    /* Erase even unused trailing rows from a previous, longer layout. */
    memset(tables,0,sizeof tables);
#ifdef BA_HISTORY88
    memset(history88,0,sizeof history88);
#endif
}
__declspec(dllexport) int ba_mode88(int value) {
    if (!bounds88 || bounds88[0] || bounds88[1] || (unsigned)value>2) return -1;
    ba_end88();
    return mode88=value;
}

static bool rebuild88(Store88 *s,Bytes *tree,Bytes *root,int32_t version,int32_t count) {
    Bytes *stack[64];
    unsigned d=0;
    int32_t n=0;
    Bytes *node=root;
    s->tree=NULL;
    while (node || d) {
        while (node) {
            if (d==64) return false;
            stack[d++]=node;
            node=read_pointer(node,0x20);
        }
        if (n>=count) return false;
        node=stack[--d];
        s->node[n]=node;
        s->object[n++]=NULL;
        node=read_pointer(node,0x28);
    }
    if (n!=count) return false;
    s->tree=tree; s->root=root; s->version=version; s->count=count;
    return true;
}

static inline void write88(Bytes *obj,size_t offset,uint32_t value) {
    memcpy((uint8_t *)obj+offset,&value,sizeof value);
}

typedef void (*One88)(Bytes *,Bytes *);
typedef void (*Fire88)(Bytes *,Bytes *,int32_t,Bytes *);
typedef uint8_t (*Test88)(Bytes *,uint32_t,Bytes *,Bytes *);

static inline Bytes *required88(Bytes *object,size_t offset) {
    Bytes *field=read_pointer(object,offset);
    if (!field) ((RaiseNull)(image+0x461ff0))();
    return field;
}

static inline void invoke88(Bytes *e,Bytes *battle,size_t slot) {
    Bytes *type=read_pointer(e,0);
    ((Update)read_pointer(type,slot))(e,battle,read_pointer(type,slot+8));
}

/* Character.Update and its component pass. Preserve each read after the
 * preceding mutable callback. No direct read of an unselected component. */
static inline __attribute__((unused)) void character88(Bytes *e,Bytes *battle) {
    ((Update)(image+0x12aeb50))(e,battle,NULL);
    Bytes *type=read_pointer(e,0);
    if (!((Test88)read_pointer(type,0x468))(e,0x44c,NULL,read_pointer(type,0x470))) {
        ((One88)(image+0x1316700))(required88(e,0x288),NULL);
        ((Update)(image+0x12ee3b0))(required88(e,0x100),battle,NULL);
        ((One88)(image+0x12fe4a0))(required88(e,0xb8),NULL);
    }
    ((Update)(image+0x1302c30))(required88(e,0xa0),battle,NULL);
    ((One88)(image+0x12ea000))(required88(e,0x278),NULL);
    ((Update)(image+0x13167e0))(required88(e,0x288),battle,NULL);
    dot88(required88(e,0x100),battle,NULL);
    ((One88)(image+0x12d5c90))(required88(e,0x430),NULL);
    ((One88)(image+0x13060a0))(required88(e,0xf8),NULL);
    Bytes *tail=read_pointer(e,0x440);
    if (tail) {
        type=read_pointer(tail,0);
        ((One88)read_pointer(type,0x178))(tail,read_pointer(type,0x180));
    }
}

static inline __attribute__((unused)) void spawner88(Bytes *e,Bytes *battle,uint32_t *age) {
    if (!*age) {
        ((Update)(image+0x134ff10))(e,battle,NULL);
        ((Update)(image+0x13506b0))(e,battle,NULL);
        ((Update)(image+0x134f440))(e,battle,NULL);
        *age=(uint32_t)read_int(e,0x48);
    }
    ((Fire88)(image+0x134fa70))(e,battle,(int32_t)*age,NULL);
    *age=(uint32_t)read_int(e,0x48)+1u;
    write88(e,0x48,*age);
    if ((int32_t)*age<0 || (int32_t)*age>=read_int(e,0x4c)) {
        ((Update)(image+0x13732f0))(e,NULL,NULL);
        *age=(uint32_t)read_int(e,0x48);
    }
}

static inline __attribute__((unused)) void item88(Bytes *e,Bytes *battle,uint32_t *age) {
    if (!e[0x14]) {
        if ((int32_t)*age<read_int(required88(e,0x138),0x19c)) goto tick;
        invoke88(e,battle,0x7d8);
    }
    invoke88(e,battle,0x7a8);
    invoke88(e,battle,0x7e8);
    *age=(uint32_t)read_int(e,0x17c);
    if ((int32_t)*age<0 || (int32_t)*age>=read_int(required88(e,0x138),0x16c)) {
        invoke88(e,battle,0x7c8);
        *age=(uint32_t)read_int(e,0x17c);
    }
tick:
    *age+=1u;
    write88(e,0x17c,*age);
}

static inline void tick88(Bytes *obj,Bytes *battle,unsigned phase,uintptr_t pc,Bytes *meta,
                          uint32_t *age,bool same) {
    (void)phase;
    size_t off=pc==0x1350d80?0x48:pc==0x12cca20?0x17c:0;
#ifdef BA_HISTORY88
    uint32_t before=0;
#endif
    if (off) {
        uint32_t current=(uint32_t)read_int(obj,off);
#ifdef BA_HISTORY88
        before=current;
#endif
        if (same) {
            INC88(AGE88);
            if (*age!=current) INC88(RESYNC88);
        }
        if (!same || *age!=current) *age=current;
        MIX88(*age);
        if (!current) INC88(START88);
    }
    INC88(ROW88);
    MIX88(pc); MIX88((uint32_t)read_int(obj,0x10));
    INC88(pc==0x1350d80?PASSIVE88:pc==0x12cca20?ITEM88:pc==0x12aea40?CHARACTER88:
          pc==0x1334a70?AURA88:pc==0x137bcd0?PROJECTILE88:OTHER88);
#ifndef BA_SHADOW88
    if (mode88==2 && pc==0x1350d80) spawner88(obj,battle,age);
    else if (mode88==2 && pc==0x12cca20) item88(obj,battle,age);
    else if (mode88==2 && pc==0x12aea40 && battle) character88(obj,battle);
    else
#endif
        ((Update)((uintptr_t)image+pc))(obj,battle,meta);
    if (off) {
        uint32_t result=(uint32_t)read_int(obj,off);
#if !defined(BA_SHADOW88) && defined(BA_TRACE88)
        if (mode88==2 && result!=*age) INC88(INVALID88);
#endif
#ifdef BA_HISTORY88
        observe88(phase,obj,off,same,before,result);
#endif
        *age=result;
        MIX88(result);
        if (obj[0x14]) INC88(FLAG88);
    }
}

static inline void run88(Store88 *s,int32_t i,unsigned phase,Bytes *battle) {
    Bytes *obj=read_pointer(s->node[i],0x18);
    bool same=obj==s->object[i];
    if (!same) {
        if (s->object[i]) INC88(REPLACE88);
        s->object[i]=obj;
    }
    MIX88((uint32_t)i);
    if (!obj) return;
    EntityPhase spec=phases[phase];
    Bytes *type=read_pointer(obj,0);
    uintptr_t pc=spec.direct_update ? spec.direct_update :
        (uintptr_t)read_pointer(type,spec.virtual_slot)-(uintptr_t)image;
    Bytes *meta=spec.direct_update ? NULL : read_pointer(type,spec.virtual_slot+8);
    tick88(obj,battle,phase,pc,meta,s->age+i,same);
}

/* The two list dispatches are outside the dictionary loops. Keep the
 * caller's actual cursor, finalizer, reentrant callbacks and method value.
 * There is no retained row for either list. */
static inline void list88(Bytes *e,Bytes *battle,Bytes *meta,unsigned phase,size_t slot) {
    uintptr_t sp=(uintptr_t)&sp;
    Bytes *fn=read_pointer(read_pointer(e,0),slot);
    if (!mode88 || !bounds88 || sp<bounds88[0] || sp>=bounds88[1]) {
        ((Update)fn)(e,battle,meta);
        return;
    }
    INC88(CALL88);
    uint32_t age=0;
    tick88(e,battle,phase,(uintptr_t)fn-(uintptr_t)image,meta,&age,false);
}
__declspec(dllexport) void ba_party88(Bytes *e,Bytes *battle,Bytes *meta) {
    list88(e,battle,meta,PHASES88,0x428);
}
__declspec(dllexport) void ba_pending88(Bytes *e,Bytes *battle,Bytes *meta) {
    list88(e,battle,meta,PHASES88+1,0x268);
}

__declspec(dllexport) Bytes *ba_live_entity_values(Bytes *dictionary,Bytes *method,
                                                  Bytes *battle,unsigned phase) {
    uintptr_t sp=(uintptr_t)&sp;
    if (!mode88 || !bounds88 || sp<bounds88[0] || sp>=bounds88[1] || phase>=PHASES88)
        return live83(dictionary,method,battle,phase);
    Store88 *s=tables+phase;
    INC88(CALL88);
    if (s->busy || !dictionary || !read_pointer(dictionary,0x18)) goto slow;
    Bytes *tree=read_pointer(dictionary,0x20);
    if (!tree) goto slow;
    Bytes *root=read_pointer(tree,0x10);
    int32_t count=read_int(tree,0x20);
    if (!root && !count) {
        s->tree=NULL;
        INC88(EMPTY88);
        return NULL;
    }
    if (!root || count<=0 || count>CAP88 || read_pointer(read_pointer(tree,0),0x298)!=image+0x8090210)
        goto slow;
    int32_t version=read_int(tree,0x24);
    if (s->tree!=tree || s->root!=root || s->version!=version || s->count!=count) {
        if (!rebuild88(s,tree,root,version,count)) goto slow;
        INC88(BUILD88);
    } else INC88(HIT88);
#ifdef BA_TRACE88
    /* Walk the live links independently even on every hit. */
    Store88 proof;
    if (!rebuild88(&proof,tree,root,version,count) ||
        memcmp(proof.node,s->node,(size_t)count*sizeof(Bytes *))) {
        INC88(INVALID88);
        goto slow;
    }
#endif
    MIX88((uint32_t)count); MIX88((uint32_t)version);
    s->busy=true;
    for (int32_t i=0;i<count;++i) {
        run88(s,i,phase,battle);
        if (read_int(tree,0x24)!=version) {
            s->busy=false; s->tree=NULL;
            INC88(CHANGE88);
            VersionProbe mismatch={tree,version};
            ((MoveNext)(image+0x4d176c0))(&mismatch,NULL);
            return NULL;
        }
    }
    s->busy=false;
    return NULL;
slow:
    if (!s->busy) s->tree=NULL;
    INC88(SLOW88);
    return live83(dictionary,method,battle,phase);
}
