/* Only metadata from the private standalone runtime lives across calls.
 * The receiver, list, iterator, target, position and even the function pointer
 * are not retained. Native code still reads the live pair and invokes it. */
#if defined(BA_IFACE_SHADOW) && !defined(BA_IFACE_TRACE)
#error Shadow mode needs counters
#endif
#ifdef BA_CENTER74
/* The four CalcPositionCenter sites are monomorphic in the recorded
 * workloads. A new receiver type still takes the original lookup. */
enum { SITES73=4, WAYS73=1 };
#else
enum { SITES73=29, WAYS73=8 };
#endif
typedef B (*Slow73)(B,B,uint16_t);
typedef struct { B type,iface,table,pair; } Entry73;
static Entry73 records73[SITES73][WAYS73];
API void ba_reset73(void) { memset(records73,0,sizeof records73); }
enum { CALL73, OUT73, DIRECT73, VARIANT73, WARM73, FILL73, REPLACE73, CHECK73,
       WRONG73, ORDER73, ALT73, NF73 };
#ifdef BA_IFACE_TRACE
static uint64_t counters73[SITES73][NF73];
#define ADD73(k) (++counters73[lane][k])
#define MIX73(x) (counters73[lane][ORDER73]=(counters73[lane][ORDER73]^(uint64_t)(x))*UINT64_C(1099511628211))
API int ba_counts73(uint64_t *out,unsigned n) {
    if (!out || n!=SITES73*NF73) return -1;
    memcpy(out,counters73,sizeof counters73);
    memset(counters73,0,sizeof counters73);
#ifdef BA_IFACE_SHADOW
    return 1;
#else
    return 0;
#endif
}
#else
#define ADD73(k) ((void)0)
#define MIX73(x) ((void)0)
#endif

static inline uint16_t half73(B a,size_t offset) {
    uint16_t r;
    memcpy(&r,a+offset,2);
    return r;
}
/* A miss uses the exact interface-offset traversal before IL2CPP variance
 * resolution. No entry is saved for interop dispatch or lazy metadata. */
static inline B original73(B receiver,B type,B iface,unsigned lane,int record) {
    (void)lane;
    B pair=slot(type,iface);
    if (record) {
        if (pair) ADD73(DIRECT73);
        else ADD73(VARIANT73);
    }
    return pair ? pair : ((Slow73)(game+0x41ca90))(receiver,iface,0);
}
static inline int stable73(B type,B iface,B pair) {
    uintptr_t off=(uintptr_t)pair-(uintptr_t)type-0x138;
    return type && iface && pair && (type[0x132]&1) && (iface[0x132]&1)
        && !(type[0x133]&0x10) && get(type,0xb0) && half73(type,0x12a)
        && off%16==0 && off/16<half73(type,0x126) && get(pair,0) && get(pair,8);
}
static inline B lookup73(B receiver,B iface,unsigned lane,int active) {
    B type=get(receiver,0);
    ADD73(CALL73);
    if (!active) {
        ADD73(OUT73);
        return original73(receiver,type,iface,lane,0);
    }
    Entry73 *row=records73[lane];
    B pair=NULL;
    unsigned ways=lane==SITES73-1?WAYS73:1;
    unsigned i=0;
    for (;i<ways;++i) {
        Entry73 *e=row+i;
        if (!e->type) break;
        if (e->type==type && e->iface==iface && e->table==get(type,0xb0)) {
            pair=e->pair;
            ADD73(WARM73);
            if (i) ADD73(ALT73);
            break;
        }
    }
    MIX73(i+1);
    if (!pair) {
        pair=original73(receiver,type,iface,lane,1);
        if (stable73(type,iface,pair)) {
            if (i==ways) {
                ADD73(REPLACE73);
                i=ways-1;
            }
            row[i]=(Entry73){type,iface,get(type,0xb0),pair};
            ADD73(FILL73);
        } else i=0;
    }
    if (i) {
        Entry73 tmp=row[i];
        for (;i;--i) row[i]=row[i-1];
        row[0]=tmp;
    }
    /* The same relative vtable slot is comparable across independent processes. */
    MIX73(stable73(type,iface,pair)?(uintptr_t)pair-(uintptr_t)type:0);
#ifdef BA_IFACE_SHADOW
    if (stable73(type,iface,pair)) {
        B ref=original73(receiver,type,iface,lane,0);
        ADD73(CHECK73);
        if (ref!=pair || get(ref,0)!=get(pair,0) || get(ref,8)!=get(pair,8))
            ADD73(WRONG73);
        return ref;
    }
#endif
    return pair;
}
#ifdef BA_CENTER74
/* A distinct symbol prevents older 29-site workers from using this table. */
API B ba_center74(B receiver,B iface,unsigned lane) {
#else
API B ba_interface73(B receiver,B iface,unsigned lane) {
#endif
    return lookup73(receiver,iface,lane,in71());
}
