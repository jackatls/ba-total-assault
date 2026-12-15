/* Standalone 480345, two synchronous foreach loops with private cursors.
 * Include in the R58 helper with BA_ROSTERS. Only cache initialized class
 * bindings. Every list, version, element and decision is read live. */
#if defined(BA_ROSTER_SHADOW) && !defined(BA_ROSTER_TRACE)
#error Shadow mode needs counters.
#endif
typedef unsigned char *B;
static B game;
static inline B get(B p,size_t offset) {
    B r;
    memcpy(&r,p+offset,sizeof r);
    return r;
}
static inline uint32_t word(B p,size_t offset) {
    uint32_t x;
    memcpy(&x,p+offset,sizeof x);
    return x;
}
static inline B slot(B type,B iface) {
    if (!type || !iface) return NULL;
    B pairs=get(type,0xb0);
    uint16_t n;
    memcpy(&n,type+0x12a,2);
    if (!pairs) return NULL;
    for (unsigned i=0;i<n;i++,pairs+=16) {
        if (get(pairs,0)!=iface) continue;
        unsigned j=word(pairs,8);
        return j<65535 ? type+0x138+16*j : NULL;
    }
    return NULL;
}
static inline B context(B method) {
    B klass=method?get(method,0x20):NULL;
    return klass?get(klass,0xc0):NULL;
}
static inline B source_slot(B source,int every) {
    return slot(get(source,0),get(game,every?0xdd40e08:0xdd41be0));
}

static const volatile uintptr_t *bounds70;
API int ba_bind_rosters70(B base,const volatile uintptr_t *bounds) {
    if (!base || game || !bounds || image!=base) return 0;
    game=base;
    bounds70=bounds;
    return 1;
}
typedef struct { B source; uint32_t index,version; B current; } Cursor70;
_Static_assert(sizeof(Cursor70)==24,"x64");
typedef struct { B type,open,boxed,move,current,dispose; } Layout70;
typedef struct {
    Cursor70 cursor;
    const Layout70 *layout;
#ifdef BA_ROSTER_SHADOW
    B box;
#endif
} Scan70;
typedef uint8_t (*Next70)(Cursor70 *,B);
typedef B (*Get70)(B,B);
typedef uint8_t (*SetAdd70)(B,B,B);
typedef uint8_t (*Match70)(B,B,B,B,uint32_t);
typedef void (*Append70)(B,B,B);
typedef B (*Select70)(B,B,B,uint32_t);
typedef uint8_t (*Condition70)(B,B,B,B,B,B);
enum { CALLS70, OPEN70, FALL70, SEEN70, END70, BREAK70, SKIP70, TEST70, PASS70,
       MUTATION70, CHECK70, DIFF70, ORDER70, SIZE70 };
#ifdef BA_ROSTER_TRACE
static uint64_t totals70[2][SIZE70];
#define RINC(l,k) (++totals70[l][k])
#define MIX(l,x) (totals70[l][ORDER70]=(totals70[l][ORDER70]^(uint64_t)(x))*UINT64_C(1099511628211))
#define VERIFY(l,x) do { RINC(l,CHECK70); if (!(x)) RINC(l,DIFF70); } while (0)
API int ba_roster_counts70(uint64_t *dest,unsigned n) {
    if (!dest || n!=2*SIZE70) return -1;
    memcpy(dest,totals70,sizeof totals70);
    memset(totals70,0,sizeof totals70);
#ifdef BA_ROSTER_SHADOW
    return 1;
#else
    return 0;
#endif
}
#else
#define RINC(l,k) ((void)0)
#define MIX(l,x) ((void)0)
#endif

static Layout70 bindings70[2];
static inline B open70(Scan70 *scan,B src,int lane,bool allowed) {
    RINC(lane,CALLS70);
    uintptr_t sp=(uintptr_t)&sp;
    B type=get(src,0);
    Layout70 *cached=&bindings70[lane];
    B open=type && type==cached->type ? cached->open : source_slot(src,lane);
    if (!allowed || !open || sp<bounds70[0] || sp>=bounds70[1]) goto fallback;
    if (type!=cached->type) {
        /* A nested callback must never replace an outer loop binding. */
        if (cached->type) goto fallback;
        if (get(open,0)!=game+0x6dc9a10) goto fallback;
        B table=context(get(open,8));
        B klass=table?get(table,0x110):NULL;
        if (!klass || !(klass[0x132]&1) || word(klass,0xf8)!=40 || !get(table,0x118)) goto fallback;
        B move=slot(klass,get(game,0xdd54280));
        B cur=slot(klass,get(game,lane?0xdd424e0:0xdd43338));
        B dispose=slot(klass,get(game,0xdd54178));
        if (!move || !cur || !dispose || get(move,0)!=game+0xfa650 ||
            get(cur,0)!=game+0x3ea0 || get(dispose,0)!=game+0x1150 ||
            !get(move,8) || get(get(move,8),32)!=klass) goto fallback;
        *cached=(Layout70){type,open,klass,move,cur,dispose};
    }
    scan->layout=cached;
    scan->cursor=(Cursor70){src,0,word(src,28),NULL};
#ifdef BA_ROSTER_SHADOW
    scan->box=((Get70)get(open,0))(src,get(open,8));
    VERIFY(lane,scan->box && get(scan->box,0)==cached->boxed &&
                 !memcmp(scan->box+16,&scan->cursor,sizeof(Cursor70)));
#endif
    MIX(lane,UINT64_C(0x400000000)+word(src,24));
    RINC(lane,OPEN70);
    return NULL;
fallback:
    RINC(lane,FALL70);
    /* Zero selects the original interface resolver. */
    return open;
}

/* A zero result from open70 can also denote interface lookup failure.
 * The caller checks scan.layout. Never restart a partially executed loop. */
static inline bool next70(Scan70 *scan,int lane) {
    (void)lane;
    Cursor70 *it=&scan->cursor;
    B list=it->source;
    uint32_t i=it->index,n=word(list,24);
    B items=get(list,16);
    bool more;
    if (word(list,28)!=it->version || (i<n && (!items || i>=word(items,24)))) {
        RINC(lane,MUTATION70);
        /* Let native MoveNext propagate concurrent change and bounds errors. */
        B move=scan->layout->move;
        more=((Next70)(game+0x4dfd8c0))(it,get(move,8))!=0;
    } else if (i<n) {
        it->current=get(items,32+8*(size_t)i);
        it->index=i+1;
        more=true;
    } else {
        it->index=n+1;
        it->current=NULL;
        more=false;
    }
#ifdef BA_ROSTER_SHADOW
    B meth=scan->layout->move;
    bool advanced=((uint8_t (*)(B,B))get(meth,0))(scan->box,get(meth,8))!=0;
    VERIFY(lane,advanced==more && !memcmp(scan->box+16,it,sizeof(*it)));
    if (advanced) {
        meth=scan->layout->current;
        B actual=((Get70)get(meth,0))(scan->box,get(meth,8));
        VERIFY(lane,actual==it->current);
        it->current=actual;
    }
    more=advanced;
#endif
    RINC(lane,more?SEEN70:END70);
    MIX(lane,((uint64_t)i<<8)+more);
    return more;
}

static inline void finish70(Scan70 *scan) {
#ifdef BA_ROSTER_SHADOW
    B d=scan->layout->dispose;
    ((void (*)(B,B))get(d,0))(scan->box,get(d,8));
#else
    (void)scan;
#endif
}

/* From FindCharacterTSSCandidates after native source selection. The
 * deduplication set is observable by subsequent sources. Always call Add
 * before IsMatch, including when IsMatch is about to reject the element. */
API uintptr_t ba_collect70(B finder70,B battle,B filter,B src,B frame) {
    B set=get(frame,0x118),dst=get(frame,0x120);
    Scan70 scan={0};
    B fallback=open70(&scan,src,0,set && dst && filter && get(game,0xddbda60) && get(game,0xddcbe00));
    if (!scan.layout) return (uintptr_t)fallback;
    while (next70(&scan,0)) {
        B value=scan.cursor.current;
        if (!((SetAdd70)(game+0x5aaf2f0))(set,value,get(game,0xddbda60))) {
            RINC(0,SKIP70);
            MIX(0,3);
            continue;
        }
        RINC(0,TEST70);
        /* IsMatch only reads this private 192-byte filter and passes
         * sub-values by copy. Shadow keeps the original per-item copy. */
        B arg=filter;
#ifdef BA_ROSTER_SHADOW
        _Alignas(16) unsigned char copy[192];
        memcpy(copy,filter,sizeof copy);
        arg=copy;
#endif
        bool hit=((Match70)(game+0x1321660))(finder70,battle,value,arg,word(frame,0x110))!=0;
#ifdef BA_ROSTER_SHADOW
        VERIFY(0,!memcmp(copy,filter,sizeof copy));
#endif
        MIX(0,4+hit);
        if (!hit) continue;
        RINC(0,PASS70);
        ((Append70)(game+0x6dc8bb0))(dst,value,get(game,0xddcbe00));
    }
    finish70(&scan);
    return 1;
}

/* The condition path must skip nulls and unrelated types, invoke the
 * original argument selector before loading the virtual target, and stop
 * immediately at the first false condition. */
API uintptr_t ba_every70(B host,B one,B two,B src) {
    B tag=get(game,0xdd4ede0);
    Scan70 scan={0};
    B fallback=open70(&scan,src,1,tag && tag[0x12c]);
    if (!scan.layout) return (uintptr_t)fallback;
    while (next70(&scan,1)) {
        B value=scan.cursor.current;
        B type=value?get(value,0):NULL;
        unsigned depth=tag[0x12c];
        if (!type || type[0x12c]<depth || get(get(type,0xc8),8*(depth-1))!=tag) {
            RINC(1,SKIP70);
            MIX(1,3);
            continue;
        }
        RINC(1,TEST70);
        B arg=((Select70)(game+0x1274110))(host,one,two,word(value,16));
        type=get(value,0);
        bool hit=((Condition70)get(type,0x178))(value,host,one,two,arg,get(type,0x180))!=0;
        MIX(1,4+hit);
        if (!hit) {
            RINC(1,BREAK70);
            finish70(&scan);
            return 2;
        }
        RINC(1,PASS70);
    }
    finish70(&scan);
    return 1;
}
