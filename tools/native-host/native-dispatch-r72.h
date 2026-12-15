/* Standalone coroutine dispatch, after the native metadata preamble.
 * No cursor, list, iterator or handle is retained outside the current call.
 * R55 defers GC on this thread, R70 supplies the checked accessors. */
#if defined(BA_ROUTE_SHADOW) && !defined(BA_ROUTE_TRACE)
#error Shadow requires counters
#endif
typedef B (*New72)(B);
typedef void (*Ctor72)(B,B);
typedef void (*Delegate72)(B,B,B,B);
typedef int (*Find72)(B,B,B);
typedef B (*At72)(B,int,B);
typedef void (*Write72)(B,B);
enum { START72, STOP72, UPDATE72, LATE72, PASSES72 };
enum { CALL72, OUT72, INIT72, BAD72, FULL72, ACTIVE72, FLAG72, PENDING72,
       EMPTY72, ADDED72, HIT72, MISS72, READ72, SAVED72, CHECK72, WRONG72,
       ORDER72, NEST72, COUNT72 };
#ifdef BA_ROUTE_TRACE
static uint64_t tally72[PASSES72][COUNT72];
static uint64_t watched72[4];
static unsigned depth72;
#define SUM72(k,n) (tally72[lane][k]+=(n))
#define HASH72(v) (tally72[lane][ORDER72]=(tally72[lane][ORDER72]^(uint64_t)(v))*UINT64_C(1099511628211))
#define VERIFY72(v) do { SUM72(CHECK72,1); if (!(v)) SUM72(WRONG72,1); } while (0)
API int ba_route_counts72(uint64_t *out,unsigned n) {
    if (!out || n!=PASSES72*COUNT72+4 || depth72) return -1;
    memcpy(out,tally72,sizeof tally72);
    memcpy(out+PASSES72*COUNT72,watched72,sizeof watched72);
    memset(tally72,0,sizeof tally72);
    memset(watched72,0,sizeof watched72);
#ifdef BA_ROUTE_SHADOW
    return 1;
#else
    return 0;
#endif
}
/* The first MoveNext after registration. Preserve both the original virtual
 * target and its hidden method argument. Observe nesting without holding
 * onto coroutine objects when the call returns. */
API uint8_t ba_watch72(B methods,B iterator,B entry) {
    ++watched72[0];
    ++depth72;
    if (depth72>watched72[1]) watched72[1]=depth72;
    uint8_t prior=entry[28];
    uint8_t more=((uint8_t (*)(B,B))get(methods,0))(iterator,get(methods,8));
    if (prior!=entry[28]) ++watched72[2];
    if (!more) ++watched72[3];
    --depth72;
    return more;
}
#else
#define SUM72(k,n) ((void)0)
#define HASH72(v) ((void)0)
#endif

static inline void record72(unsigned lane,unsigned reason,uint32_t seen,uint32_t n) {
    (void)lane; (void)reason; (void)seen; (void)n;
    SUM72(CALL72,1);
    SUM72(reason,1);
    SUM72(READ72,seen);
    HASH72(((uint64_t)n<<32)|seen);
    HASH72(reason);
#ifdef BA_ROUTE_TRACE
    if (depth72) SUM72(NEST72,1);
#endif
}
static inline bool ready72(B klass,uint32_t size) {
    return klass && !((uintptr_t)klass&7) && (klass[0x132]&1) && word(klass,248)==size;
}
static inline bool code72(B method,size_t offset) {
    return method && !((uintptr_t)method&7) && get(method,8)==game+offset;
}
static inline bool can72(void) {
    return in71() && !(game[0xe1d5ca0]&0x80);
}
static inline B object72(B klass) {
    B result=((New72)(game+0x461fc0))(klass);
    if (result) ((Ctor72)(game+0x9eb0950))(result,NULL);
    return result;
}
static inline void assign72(B dest,B value) {
    memcpy(dest+16,&value,sizeof value);
    ((Write72)(game+0x461d50))(dest+16,value);
}
static inline B capture72(unsigned lane,B iterator) {
    B closure=object72(get(game,lane==START72?0xdd61dc0:0xdd61dc8));
    if (closure) assign72(closure,iterator);
    return closure;
}
static inline B predicate72(B receiver,B method) {
    B delegate=((New72)(game+0x461fc0))(get(game,0xdd48950));
    if (delegate) ((Delegate72)(game+0x792dce0))(delegate,receiver,method,NULL);
    return delegate;
}

static bool layout72(unsigned lane) {
    if (!ready72(get(game,0xdd48950),128) ||
        !ready72(get(game,lane==START72?0xdd61dc0:0xdd61dc8),24)) return false;
    B find=get(game,0xddd8da8);
    if (!code72(find,0x6dc95c0) || !code72(get(game,0xddd8dc0),0x6dc88f0)) return false;
    B table=context(find);
    if (!table || !code72(get(table,0xf0),0x6dc95f0) ||
        !code72(get(table,0xd8),0x792ddf0)) return false;
    if (lane==STOP72) return code72(get(game,0xde779b8),0x15ece80);
    return ready72(get(game,0xdd61dd0),32) && code72(get(game,0xddd8d88),0x6dc8bb0)
        && code72(get(game,0xde779a8),0x15ece40) && code72(get(game,0xde779b0),0x15ece60);
}

/* Native FindIndex tests iterator identity, including null. Stop at the
 * first match. Invalid entries and all duplicate starts use native control. */
static int lookup72(B list,B iterator,uint32_t *seen,unsigned lane,int *match) {
    if (!list || !iterator) return BAD72;
    B items=get(list,16);
    uint32_t n=word(list,24);
    if (!items || n>INT32_MAX || n>word(items,24)) return BAD72;
    if (lane==START72 && n==word(items,24)) return FULL72;
    for (uint32_t i=0;i<n;++i) {
        B entry=get(items,32+8*(size_t)i);
        ++*seen;
        if (!entry) return BAD72;
        if (get(entry,16)!=iterator) continue;
        *match=(int)i;
        if (lane==STOP72) return HIT72;
        return entry[28]==1 ? FLAG72 : ACTIVE72;
    }
    *match=-1;
    return lane==START72?ADDED72:MISS72;
}

#ifdef BA_ROUTE_SHADOW
static void compare72(unsigned lane,B list,B closure,size_t which,int match) {
    B pred=predicate72(closure,get(game,which));
    VERIFY72(pred && ((Find72)(game+0x6dc95c0))(list,pred,get(game,0xddd8da8))==match);
}
#endif

static inline B route72(B manager,B iterator,uint8_t *done,unsigned lane) {
    *done=0;
    B list=manager?get(manager,16):NULL;
    uint32_t seen=0,n=list?word(list,24):0;
    int match=-1;
    int why=!can72()?OUT72:!layout72(lane)?INIT72:lookup72(list,iterator,&seen,lane,&match);
    record72(lane,(unsigned)why,seen,n);
    if (why!=ADDED72 && why!=HIT72 && why!=MISS72)
        return capture72(lane,iterator);
#ifdef BA_ROUTE_SHADOW
    B control=capture72(lane,iterator);
    uint32_t ver=word(list,28);
    compare72(lane,list,control,lane==START72?0xde779a8:0xde779b8,match);
#endif
    *done=1;
    if (lane==STOP72) {
        if (match>=0) {
            B item=get(get(list,16),32+8*(size_t)match);
#ifdef BA_ROUTE_SHADOW
            VERIFY72(item==((At72)(game+0x6dc88f0))(list,match,get(game,0xddd8dc0)));
#endif
            item[28]=1;
        }
#ifdef BA_ROUTE_SHADOW
        VERIFY72(n==word(list,24) && ver==word(list,28));
#endif
        return NULL;
    }
    /* The mutation-free interval ends at registration. Keep the real list
     * append (including both barriers and the version bump). Do not retain
     * n, entry or any lookup beyond the native first MoveNext. */
    B info=object72(get(game,0xdd61dd0));
    if (!info) return NULL;
    assign72(info,iterator);
    memset(info+24,0,5);
    ((Append70)(game+0x6dc8bb0))(list,info,get(game,0xddd8d88));
#ifdef BA_ROUTE_SHADOW
    compare72(lane,list,control,0xde779b0,(int)n);
    VERIFY72(word(list,24)==n+1 && word(list,28)==ver+1 && get(manager,16)==list);
    VERIFY72(((At72)(game+0x6dc88f0))(list,(int)n,get(game,0xddd8dc0))==info);
#endif
    SUM72(SAVED72,n+1);
    return info;
}
API B ba_start72(B manager,B iterator,uint8_t *done) {
    return route72(manager,iterator,done,START72);
}
API B ba_stop72(B manager,B iterator,uint8_t *done) {
    return route72(manager,iterator,done,STOP72);
}
static int pending72(B manager,unsigned late,B method) {
    if (!can72()) return OUT72;
    if (!manager || !get(manager,16) || !get(manager,24)) return BAD72;
    if (word(get(manager,24),24)) return PENDING72;
    if (!game[late?0xe1a2bd0:0xe1a2bd1] || !ready72(get(game,0xdd48950),128) ||
        !code72(method,late?0x15ec2c0:0x15ec320)) return INIT72;
    B remove=get(game,0xddd8db0);
    if (!code72(remove,0x6dca6d0) || !context(remove) ||
        !code72(get(context(remove),0xd8),0x792ddf0)) return INIT72;
    return EMPTY72;
}
/* Leave the original List.Clear in place even on empty pending lists. */
API B ba_empty72(B manager,unsigned late,uint8_t *done) {
    unsigned lane=late?LATE72:UPDATE72;
    B method=get(game,late?0xde2cf58:0xde2cf60);
    int why=pending72(manager,late,method);
    uint32_t count=manager && get(manager,24)?word(get(manager,24),24):0;
    record72(lane,(unsigned)why,0,count);
    *done=why==EMPTY72;
    if (!*done) return predicate72(manager,method);
#ifdef BA_ROUTE_SHADOW
    B list=get(manager,16),items=get(list,16);
    uint32_t n=word(list,24);
    VERIFY72(items && n<=word(items,24) && count==0);
    for (uint32_t i=0;i<n;++i) {
        B entry=get(items,32+8*(size_t)i);
        VERIFY72(!((uint8_t (*)(B,B,B))get(method,8))(manager,entry,method));
    }
#endif
    return NULL;
}
