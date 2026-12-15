/* R69. Include inside the R54 reverse scan for standalone 480345 only.
 * All guarded fields are re-read in this iteration. Keep the real write
 * barrier and return to MoveNext before any mutation for terminal callbacks. */
#if defined(BA_TIMER_SHADOW) && !defined(BA_STEP_TRACE)
#error The shadow check needs the R54 diagnostic library.
#endif

typedef void (*Barrier69)(Byte *,Byte *);
static Byte *checked69;
__declspec(dllexport) int ba_bind_timers69(Byte *base) {
    if (!base || checked69 || image) return 0;
    checked69=base;
    return 1;
}
#ifdef BA_STEP_TRACE
enum { ATTEMPT69,FIRST69,SECOND69,CALLBACK69,END69,MISSING69,DIFF69,NUM69 };
static uint64_t timer_counts[NUM69];
#define TICK69(n) (++timer_counts[n])
__declspec(dllexport) int ba_read_timers69(uint64_t *out,unsigned limit) {
    if (!out || limit!=NUM69) return -1;
    memcpy(out,timer_counts,sizeof timer_counts);
    memset(timer_counts,0,sizeof timer_counts);
#ifdef BA_TIMER_SHADOW
    return 1;
#else
    return 0;
#endif
}
#else
#define TICK69(n) ((void)0)
#endif

/* The two generic implementations use the same code shape with two field
 * offsets. Check the actual hidden class context and every indirect call.
 * No managed reference or shared generic dictionary is cached. */
static inline Byte *table69(Byte *info) {
    Byte *klass=info?pointer_at(info,0x20):NULL;
    return klass?pointer_at(klass,0xc0):NULL;
}
static inline bool slot69(Byte *table,size_t off,Byte *expected) {
    Byte *m=pointer_at(table,off);
    return m && pointer_at(m,8)==expected;
}

static inline bool timer69(Byte *entry,Byte *iter,Byte *methods,Byte *current) {
    TICK69(ATTEMPT69);
    Byte *move=pointer_at(methods,0);
    bool first=move==image+0x995ad60;
    if ((!first && move!=image+0x995af60) || word_at(iter,16)!=2 ||
        !image[first?0xe1c1cd4:0xe1c1cd5] || pointer_at(iter,64)!=current) goto missing;
    Byte *del=pointer_at(iter,32),*owner=pointer_at(iter,40);
    if (!del || !owner || owner==iter || owner==entry || owner==del || owner==current ||
        pointer_at(del,64)!=owner || pointer_at(del,104) ||
        pointer_at(del,24)!=image+(first?0x56c07a0:0x56c3620)) goto missing;
    Byte *counter=table69(pointer_at(del,40));
    Byte *getter=image+(first?0x56be1e0:0x56c0830);
    if (!counter || !slot69(counter,16,getter) || !slot69(counter,48,getter+16)) goto missing;
    Byte *limit=table69(pointer_at(methods,8));
    if (!limit || !slot69(limit,0,getter)) goto missing;

    unsigned off=first?0x18:0x90;
    uint32_t next=word_at(owner,off)+1u;
    if ((int32_t)next>=(int32_t)word_at(iter,48)) {
        TICK69(END69);
        return false;
    }
#ifdef BA_STEP_TRACE
    TICK69(first?FIRST69:SECOND69);
#endif
#ifdef BA_TIMER_SHADOW
    /* Exactly one transition, via the unmodified implementation. */
    uint8_t live=((Move)move)(iter,pointer_at(methods,8));
    if (!live || word_at(owner,off)!=next || word_at(iter,16)!=2 ||
        pointer_at(iter,24)!=current || pointer_at(iter,64)!=current ||
        pointer_at(entry,16)!=iter) TICK69(DIFF69);
#else
    /* State 2 first enters -1. Increment follows the same wrapping UInt32
     * addition as LEA. Use the real barrier even for identical references. */
    store_word(iter,16,UINT32_MAX);
    store_word(owner,off,next);
    memcpy(iter+24,&current,sizeof current);
    ((Barrier69)(image+0x461d50))(iter+24,current);
    store_word(iter,16,2);
#endif
#ifdef BA_STEP_TRACE
    if (value_of(iter,methods,true)!=current) TICK69(DIFF69);
#endif
    store_word(entry,24,word_at(current,16)-1u);
    TICK69(CALLBACK69);
    return true;
missing:
    TICK69(MISSING69);
    return false;
}
