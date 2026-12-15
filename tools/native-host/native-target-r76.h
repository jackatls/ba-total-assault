/* R76. One synchronous call to TargetingService, isolated 480345 worker.
 * Keep the original Sort, comparison, swaps, notifications and version bump.
 * Only substitute two non-escaping temporaries after observing their exact
 * layout at the original constructor. No list, target or key is retained. */
#if defined(BA_TARGET_SHADOW) && !defined(BA_TARGET_TRACE)
#error Shadow requires tracing
#endif
typedef void (*Original76)(B,B,B,B,B,uint8_t,B);
typedef void (*Bind76)(B,B,B,B);
typedef void (*Sort76)(B,B,B);
typedef struct { B type,callback,method,entry; } Binding76;
static Binding76 known76[2];

enum { CALL76, OUT76, OTHER76, COLD76, ONE76, MANY76, CHECK76, DIFF76, ORDER76, ITEMS76, NF76 };
#ifdef BA_TARGET_TRACE
static uint64_t stats76[NF76];
#define INC76(k) (++stats76[k])
#define MIX76(v) (stats76[ORDER76]=(stats76[ORDER76]^(uint64_t)(v))*UINT64_C(1099511628211))
static void digest76(B list,unsigned n) {
    MIX76(n);
    MIX76(word(list,28));
    B items=get(list,16);
    for (unsigned j=0;j<n;j++) {
        B entity=get(items,32+8*j);
        MIX76(entity?word(entity,16):UINT32_MAX);
    }
}
API int ba_counts76(uint64_t *out,unsigned n) {
    if (!out || n!=NF76) return -1;
    memcpy(out,stats76,sizeof stats76);
    memset(stats76,0,sizeof stats76);
#ifdef BA_TARGET_SHADOW
    return 1;
#else
    return 0;
#endif
}
#else
#define INC76(k) ((void)0)
#define MIX76(v) ((void)0)
#endif

#ifdef BA_CENSUS76
API void ba_only_census76(void) {}
#endif
static inline bool active76(void) {
#ifdef BA_CENSUS76
    return in71() && (game[0xe1d5ca0]&0x80);
#else
    return in71() && !(game[0xe1d5ca0]&0x80);
#endif
}

static inline void capture76(B dst,B type,B spec,B source,B position,uint8_t flag) {
    memcpy(dst,&type,8);
    dst[16]=flag;
    memcpy(dst+24,&source,8);
    memcpy(dst+32,position,12);
    memcpy(dst+48,spec,40);
}
static inline void delegate76(B dst,Binding76 k,B target) {
    B thunk=game+0xe35e0;
    memcpy(dst,&k.callback,8);
    memcpy(dst+16,&k.entry,8);
    memcpy(dst+24,&k.entry,8);
    memcpy(dst+32,&target,8);
    memcpy(dst+40,&k.method,8);
    memcpy(dst+56,&thunk,8);
    memcpy(dst+64,&target,8);
}

#ifdef BA_TARGET_SHADOW
/* Synchronous shadow only. The original constructor always runs before
 * Sort can call any comparison. Disarm before returning to the sorter. */
static B expected76;
#endif

API void ba_bound76(B self,B target,B method,B hidden) {
    ((Bind76)(game+0x43a7b60))(self,target,method,hidden);
    if (!active76() || !self || !target || !method || hidden) return;
    unsigned lane=method==get(game,0xde87800);
    if (!lane && method!=get(game,0xde877f8)) return;
    Binding76 k={get(target,0),get(self,0),method,get(method,0)};
    if (k.type!=get(game,0xdd725c8) || k.callback!=get(game,0xdd38630)
        || (k.entry!=game+0x1391460 && k.entry!=game+0x13916a0)
        || word(k.type,0xf8)!=88 || word(k.callback,0xf8)!=128) return;
    uint8_t copy[128]={0};
    delegate76(copy,k,target);
    bool same=memcmp(copy,self,sizeof copy)==0;
#ifdef BA_TARGET_SHADOW
    if (expected76) {
        INC76(CHECK76);
        if (!same || memcmp(expected76,target,88)) INC76(DIFF76);
        expected76=NULL;
    }
#endif
    known76[lane]=same?k:(Binding76){0};
}

static inline bool permits76(B list,B spec,B source,B pos,uint8_t flag,B hidden) {
    if (!list || !spec || !pos || !source || flag || hidden || !game[0xe19e540]) return false;
    unsigned n=word(list,24),order=word(spec,16);
    if (!n || n>16 || order==3 || order==4 || word(spec,0)==10) return false;
    B items=get(list,16);
    return items && word(items,24)>=n;
}

API void ba_target76(B list,B spec,B source,B pos,B rng,uint8_t flag,B hidden) {
    Original76 original=(Original76)(game+0x137b9e0);
    INC76(CALL76);
    if (!active76()) { INC76(OUT76); goto slow; }
    if (!permits76(list,spec,source,pos,flag,hidden)) { INC76(OTHER76); goto slow; }
    unsigned lane=word(spec,16)==1;
    Binding76 k=known76[lane];
    B sort=get(game,0xddcbe78);
    if (!k.method || k.method!=get(game,lane?0xde87800:0xde877f8) || k.entry!=get(k.method,0)
        || k.type!=get(game,0xdd725c8) || k.callback!=get(game,0xdd38630) || !sort || ((uintptr_t)sort&1)) {
        INC76(COLD76);
        goto slow;
    }
#ifdef BA_TARGET_TRACE
    unsigned n=word(list,24);
    INC76(n==1?ONE76:MANY76);
    stats76[ITEMS76]+=n;
    MIX76(lane);
    digest76(list,n);
#endif
    _Alignas(16) uint8_t target[88]={0};
    capture76(target,k.type,spec,source,pos,flag);
#ifdef BA_TARGET_SHADOW
    expected76=target;
    original(list,spec,source,pos,rng,flag,hidden);
    if (expected76) { INC76(DIFF76); expected76=NULL; }
#else
    _Alignas(16) uint8_t comparison[128]={0};
    delegate76(comparison,k,target);
    ((Sort76)(game+0x6dcac30))(list,comparison,sort);
#endif
#ifdef BA_TARGET_TRACE
    digest76(list,n);
#endif
    return;
slow:
    original(list,spec,source,pos,rng,flag,hidden);
}
