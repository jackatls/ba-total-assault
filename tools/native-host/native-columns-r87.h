/* Prototype: materialize a short-lived set of columns for a pure transition.
 * Live managed objects remain authoritative on both sides of each block.
 * No call, pointer, or speculative write crosses a block boundary. */
#ifndef BA_MARKS86
#error BA_COLUMNS87 needs the R55 live mark test
#endif
enum { WIDTH87=4 };
typedef uint32_t U87 __attribute__((vector_size(16)));
typedef int32_t S87 __attribute__((vector_size(16)));
typedef struct {
    U87 count,limit,period;
    Byte *dst[WIDTH87],*remaining[WIDTH87];
#ifdef BA_STEP_TRACE
    Byte *entry[WIDTH87],*iter[WIDTH87],*value[WIDTH87];
    const Timer77 *plan[WIDTH87];
    uint32_t left[WIDTH87];
#endif
} Columns87;

#ifdef BA_STEP_TRACE
static uint64_t blocks87[4];
#define ADD87(k) (++blocks87[k])
__declspec(dllexport) int ba_blocks87(uint64_t *out,unsigned len) {
    if (!out || len!=4) return 0;
    memcpy(out,blocks87,sizeof blocks87);
    memset(blocks87,0,sizeof blocks87);
    return 1;
}
#else
#define ADD87(k) ((void)0)
#endif

/* All primitive reads affected by a prior write must be independent. For
 * valid managed objects, distinct instances never overlap. The two written
 * offsets are +24 and +144. Apart from the counter itself only +24 is read
 * (entry delay, iterator Current and delegate entry). Compare exact slots. */
static inline bool independent87(const Columns87 *c,unsigned j,Byte *dst,Byte *delay,
                                 Byte *current,Byte *invoke) {
    for (unsigned k=0;k<j;k++) {
        Byte *a=c->dst[k], *b=c->remaining[k];
        if (dst==a || dst==b || delay==a || delay==b ||
            current==a || current==b || invoke==a || invoke==b) return false;
    }
    return true;
}

static inline bool gather87(Columns87 *c,unsigned j,Byte *entry,Byte *phase,Byte *wait) {
    if (!entry) return false;
    Byte *iter=pointer_at(entry,16);
    if (!iter) return false;
    Byte *type=pointer_at(iter,0);
    if (!type) return false;
    const Timer77 *p=plan77(type);
    if (p->type!=type || p->phase!=phase || p->wait!=wait) return false;
    uint32_t left=word_at(entry,24);
    Byte *value=pointer_at(iter,24);
    if ((int32_t)left>0 || word_at(iter,16)!=2 || !value ||
        pointer_at(value,0)!=p->yield_type || pointer_at(iter,64)!=value) return false;
    Byte *del=pointer_at(iter,32), *owner=pointer_at(iter,40);
    if (!del || !owner || owner==iter || owner==entry || owner==del || owner==value ||
        pointer_at(del,64)!=owner || pointer_at(del,104) ||
        pointer_at(del,24)!=p->invoke || pointer_at(del,40)!=p->method ||
        !marked86(iter+24)) return false;
    Byte *dst=owner+p->offset;
    if (!independent87(c,j,dst,entry+24,iter+24,del+24)) {
        ADD87(1);
        return false;
    }
    c->dst[j]=dst;
    c->remaining[j]=entry+24;
    c->count[j]=word_at(dst,0);
    c->limit[j]=word_at(iter,48);
    c->period[j]=word_at(value,16);
#ifdef BA_STEP_TRACE
    c->entry[j]=entry; c->iter[j]=iter; c->value[j]=value;
    c->plan[j]=p; c->left[j]=left;
#endif
    return true;
}

/* A single terminal lane vetoes the whole dry run. uint32 additions wrap,
 * limits are signed, and no game state has been written at this point. */
static inline bool tick87(Columns87 *c) {
    U87 next=c->count+1u;
    S87 stop=(S87)next>=(S87)c->limit;
    if (stop[0]|stop[1]|stop[2]|stop[3]) return false;
    c->count=next;
    c->period-=1u;
    return true;
}

static inline bool block87(Byte *items,int32_t i,Byte *phase,Byte *wait) {
    Columns87 c;
    ADD87(0);
    for (unsigned j=0;j<WIDTH87;j++) {
        Byte *entry=pointer_at(items,32+8*((size_t)i-j));
        if (!gather87(&c,j,entry,phase,wait)) return false;
    }
    if (!tick87(&c)) { ADD87(2); return false; }
    ADD87(3);
    for (unsigned j=0;j<WIDTH87;j++) {
#ifdef BA_STEP_TRACE
        bool late=true;
        Byte *iter=c.iter[j], *value=c.value[j];
        const Timer77 *p=c.plan[j];
        if (method_pair(iter)!=p->methods || !instance(value,phase) || instance(value,wait) ||
            ((Current)pointer_at(p->methods,16))(iter,pointer_at(p->methods,24))!=value)
            INC77(DIFFER77);
        count_move(p->methods,true);
#ifdef BA_TIMER_SHADOW
        if (!advance77(c.entry[j],iter,value,p)) INC77(DIFFER77);
#else
        repeated86++;
        HASH77(c.count[j]);
        HASH77(p->offset);
        HASH77(c.period[j]+1u);
        INC77(p->offset==24?FIRST77:SECOND77);
        TICK69(ATTEMPT69);
        TICK69(p->offset==24?FIRST69:SECOND69);
        TICK69(CALLBACK69);
        if (value_of(iter,p->methods,true)!=value) INC77(DIFFER77);
#endif
        INC(READ); INC(CONFIRMED); INC(ADVANCED); INC(ASSIGNED);
        INC77(LATE77); INC77(CHECK77);
        HASH77(i-(int32_t)j); HASH77(late); HASH77(c.left[j]);
#endif
#ifndef BA_TIMER_SHADOW
        store_word(c.dst[j],0,c.count[j]);
        store_word(c.remaining[j],0,c.period[j]);
#endif
#ifdef BA_STEP_TRACE
        if (word_at(c.dst[j],0)!=c.count[j] || word_at(c.remaining[j],0)!=c.period[j] ||
            pointer_at(iter,24)!=value || word_at(iter,16)!=2) INC77(DIFFER77);
#endif
    }
    return true;
}
