/* R71: read both expiration lists in their owning Update. The only fast
 * case is a complete proof of no expiration and no callback in this pass.
 * The slow path starts at the original entry, before any writes or calls. */
#if defined(BA_DUE_SHADOW) && !defined(BA_DUE_TRACE)
#error Require BA_DUE_TRACE
#endif
enum { CALL71, FAST71, INIT71, SCOPE71, BAD71, ACTIVE71, CALLBACK71, SECOND71,
       ITEMS71, READ71, EMPTY71, CHECK71, DIFF71, HASH71, WIDTH71 };
#ifdef BA_DUE_TRACE
static uint64_t counts71[2][WIDTH71];
#define INC71(k) ++counts71[lane][k]
#define MIX71(v) (counts71[lane][HASH71]=(counts71[lane][HASH71]^(uint64_t)(v))*UINT64_C(1099511628211))
#define VERIFY71(v) do { INC71(CHECK71); if (!(v)) INC71(DIFF71); } while (0)
API int ba_due_counts71(uint64_t *out,unsigned n) {
    if (!out || n!=2*WIDTH71) return -1;
    memcpy(out,counts71,sizeof counts71);
    memset(counts71,0,sizeof counts71);
#ifdef BA_DUE_SHADOW
    return 1;
#else
    return 0;
#endif
}
#else
#define INC71(k) ((void)0)
#define MIX71(v) ((void)0)
#endif
static inline bool in71(void) {
    uintptr_t sp=(uintptr_t)&sp;
    return sp>=bounds70[0] && sp<bounds70[1];
}
static inline int scan71(B list,unsigned lane) {
    if (!list) return BAD71;
    uint32_t n=word(list,24);
    MIX71(n);
    if (!n) return EMPTY71;
    B items=get(list,16);
    if (!items || n>INT32_MAX || n>word(items,24)) return BAD71;
    for (uint32_t i=0;i<n;i++) {
        B holder=get(items,32+(size_t)i*8);
        INC71(READ71);
        if (!holder) return BAD71;
        if (holder[32]) return ACTIVE71;
        B effect=get(holder,16);
        if (!effect) return BAD71;
        B callback=get(effect,lane?64:128);
        if (callback && (lane || get(callback,64))) return CALLBACK71;
    }
    return ITEMS71;
}
static inline int reason71(B proc,unsigned lane) {
    if (!in71()) return SCOPE71;
    if (!proc) return BAD71;
    if (lane) return scan71(get(proc,56),lane);
    if (!game[0xe19e1e3]) return INIT71;
    B other=get(proc,24);
    if (!other || word(other,24)) return SECOND71;
    B klass=get(game,0xdd65818);
    if (!klass || !word(klass,224)) return INIT71;
    B fields=get(klass,184);
    if (!fields || !get(fields,8) || !get(fields,16)) return INIT71;
    B list=get(proc,16);
    if (list && !word(list,24)) return EMPTY71;
    /* Never suppress lazy metadata setup. Only the original, unchained
     * cached holder predicate may stand in for holder[32] in RemoveAll. */
    B predicate=get(fields,8);
    if (!game[0xe19e1f6] || get(predicate,16)!=game+0x12fc930 ||
        get(predicate,24)!=game+0x12fc930 || word(get(predicate,0),0xf8)!=128 ||
        predicate[0x70] || get(predicate,0x78)) return INIT71;
    return scan71(list,0);
}
static inline bool quiet71(B proc,unsigned lane) {
    int reason=reason71(proc,lane);
    INC71(CALL71);
    INC71(reason);
    MIX71(reason+UINT64_C(0x100000000));
    if (reason!=ITEMS71 && reason!=EMPTY71) return false;
    INC71(FAST71);
#ifdef BA_DUE_SHADOW
    /* Independently ask the native enumerator and cached predicate about
     * every proposed omission. Run the original pass once, never twice. */
    B list=get(proc,lane?56:16);
    Cursor70 cursor={0};
    B open=get(game,lane?0xddc9c68:0xddc9bb0);
    B move=get(game,lane?0xddab080:0xddab020);
    if (word(list,24) && open && move) {
        ((void (*)(Cursor70 *,B,B))(game+0x6dc99d0))(&cursor,list,open);
        uint32_t visited=0;
        while (((Next70)(game+0x4dfd8c0))(&cursor,move)) {
            B it=cursor.current;
            VERIFY71(it && it==get(get(list,16),32+8*(size_t)visited));
            if (!it) break;
            if (!lane) {
                B pred=get(get(get(game,0xdd65818),184),8);
                VERIFY71(!((uint8_t (*)(B,B,B))get(pred,24))(get(pred,64),it,get(pred,40)));
            }
            B v=get(it,16);
            B action=v?get(v,lane?64:128):NULL;
            VERIFY71(!it[32] && v && (!action || (!lane && !get(action,64))));
            ++visited;
        }
        VERIFY71(visited==word(list,24));
    } else VERIFY71(word(list,24)==0);
    return false;
#else
    return true;
#endif
}
API void ba_dots71(B proc,B battle,B method) {
    if (!quiet71(proc,0)) ((void (*)(B,B,B))(game+0x12f25f0))(proc,battle,method);
}
API int ba_first71(B proc) { return quiet71(proc,1); }
