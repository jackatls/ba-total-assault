/* R79, included in native-keys-r66.c. Two closed primitive HashSet.Contains
 * implementations in the exact standalone image. Never retain a set, key,
 * comparer instance, bucket, search result or value from a previous call. */
#if defined(BA_SET_SHADOW) && !defined(BA_SET_TRACE)
#error BA_SET_SHADOW requires BA_SET_TRACE
#endif
typedef uint8_t (*Set64)(Ref,uint64_t,Ref);
typedef uint8_t (*Set32)(Ref,uint32_t,Ref);
typedef struct { Ref method, type, comparer; } Meta79;
#ifdef BA_SET_SECOND
static Meta79 plans79[3];
#else
static Meta79 plans79[2];
#endif
enum { TOTAL79, OUT79, FIRST79, OTHER79, FAST79, YES79, VISITED79, COLLISION79,
       CHECK79, DIFF79, ORDER79, WIDTH79 };
#ifdef BA_SET_TRACE
static uint64_t trace79[2][WIDTH79];
#define ADD79(k,f) (++trace79[k][f])
#define MIX79(k,v) (trace79[k][ORDER79]=(trace79[k][ORDER79]^(uint64_t)(v))*UINT64_C(1099511628211))
API int ba_counts79(uint64_t *dest,unsigned n) {
    if (!dest || n!=2*WIDTH79) return -1;
    memcpy(dest,trace79,sizeof trace79);
    memset(trace79,0,sizeof trace79);
#ifdef BA_SET_SHADOW
    return 1;
#else
    return 0;
#endif
}
#else
#define ADD79(k,f) ((void)0)
#define MIX79(k,v) ((void)0)
#endif
API int ba_begin79(void) {
    if (!image || !window || window[0] || window[1]) return 0;
    memset(plans79,0,sizeof plans79);
    return 1;
}
static inline uint32_t u32_79(Ref p,size_t offset) {
    uint32_t x;
    memcpy(&x,p+offset,4);
    return x;
}
static inline Ref context79(Ref method) {
    Ref type=method?ptr(method,32):NULL;
    return type && (type[0x132]&1) ? ptr(type,192):NULL;
}
/* The 32-bit equality and hash methods both convert through a generic
 * wrapper. Accept only the unmodified identity conversion. */
static int identity79(Ref method) {
    Ref ctx=context79(method);
    Ref convert=ctx?ptr(ctx,0):NULL;
    if (!convert || ptr(convert,8)!=image+0x2d2d830) return 0;
    Ref generic=ptr(convert,56);
    Ref operation=generic?ptr(generic,0):NULL;
    return operation && ptr(operation,8)==image+0x3994740;
}
/* Read only initialized class metadata. Interface offsets in the closed
 * build are immutable after class initialization. Never invoke a resolver. */
static int allow79(unsigned wide,Ref method,Ref klass) {
    Ref context=context79(method);
    if (!context || !klass || !(klass[0x132]&1) || (klass[0x133]&16)) return 0;
    Ref hash=ptr(context,0x88),iface=ptr(context,0x90),pairs=ptr(klass,0xb0);
    if (!pairs || !iface || !(iface[0x132]&1) || !hash ||
        ptr(hash,8)!=image+(wide?0x5a96420:0x5aa21f0)) return 0;
    uint16_t n;
    memcpy(&n,klass+0x12a,sizeof n);
    for (unsigned i=0;i<n;i++,pairs+=16) {
        if (ptr(pairs,0)!=iface) continue;
        unsigned slot=u32_79(pairs,8);
        if (slot>=65535) return 0;
        Ref pair=klass+0x138+16*slot;
        if (!wide)
            return ptr(pair,0)==image+0x4c05b20 && ptr(pair,16)==image+0x4c05b70 &&
                   identity79(ptr(pair,8)) && identity79(ptr(pair,24));
        if (ptr(pair,0)!=image+0x59babd0 || ptr(pair,16)!=image+0x59bac40 ||
            !image[0xe1b9a02] || !image[0xe1b9a03]) return 0;
        Ref common=ptr(image,0xdd535e8);
        Ref equal=context79(ptr(pair,8)),hashcode=context79(ptr(pair,24));
        return common && u32_79(common,0xe0) && equal && hashcode &&
               ptr(equal,16) && ptr(hashcode,24);
    }
    return 0;
}

/* Native 1-based buckets, signed collision chain, 31-bit masked hash.
 * Invalid bounds and cycles go back to the original exception path. */
static inline int find79(unsigned wide,Ref buckets,Ref slots,uint64_t value) {
    if (!buckets || !slots) return -1;
    unsigned n=u32_79(buckets,24),cap=u32_79(slots,24);
    if (!n || n>INT32_MAX || !cap || cap>INT32_MAX) return -1;
    unsigned hash=((uint32_t)value ^ (wide?(uint32_t)(value>>32):0)) & INT32_MAX;
    uint32_t j=u32_79(buckets,32+4ull*(hash%n))-1;
    for (unsigned seen=0;(int32_t)j>=0;seen++) {
        if (j>=cap || seen>=cap) return -1;
        Ref entry=slots+32+(wide?16ull:12ull)*j;
        ADD79(wide,VISITED79);
        if (u32_79(entry,0)==hash) {
            uint64_t key;
            if (wide) memcpy(&key,entry+8,sizeof key);
            else key=u32_79(entry,8);
            if (value==key) return 1;
        }
        ADD79(wide,COLLISION79);
        j=u32_79(entry,4);
    }
    return 0;
}
static inline uint8_t original79(unsigned wide,Ref set,uint64_t value,Ref method) {
    if (wide) return ((Set64)(image+0x5a92e80))(set,value,method);
    return ((Set32)(image+0x5a9ec50))(set,(uint32_t)value,method);
}
static inline uint8_t contains79(unsigned wide,Ref set,uint64_t value,Ref method) {
    ADD79(wide,TOTAL79);
    if (!active()) {
        ADD79(wide,OUT79);
        return original79(wide,set,value,method);
    }
    if (!set || !method) goto other;
#ifdef BA_SET_SECOND
    /* The native routine tests buckets before consulting the comparer. */
    int result=0;
    if (!ptr(set,16)) goto complete;
#endif
    Ref comparer=ptr(set,48);
    if (!comparer) goto other;
    Ref type=ptr(set,0),klass=ptr(comparer,0);
    Meta79 *plan=plans79+wide;
#ifdef BA_SET_SECOND
    /* The two narrow sites can alternate different closed classes. */
    if (!wide && plan->method && (method!=plan->method || type!=plan->type || klass!=plan->comparer))
        plan=plans79+2;
#endif
    if (method!=plan->method || type!=plan->type || klass!=plan->comparer) {
        if (!type || !allow79(wide,method,klass)) goto other;
        *plan=(Meta79){method,type,klass};
        ADD79(wide,FIRST79);
        return original79(wide,set,value,method);
    }
#ifdef BA_SET_SECOND
    result=find79(wide,ptr(set,16),ptr(set,24),value);
complete:
#else
    int result=find79(wide,ptr(set,16),ptr(set,24),value);
#endif
    if (result<0) goto other;
    ADD79(wide,FAST79);
    if (result) ADD79(wide,YES79);
    MIX79(wide,value);
    MIX79(wide,result);
#ifdef BA_SET_SHADOW
    uint8_t reference=original79(wide,set,value,method);
    ADD79(wide,CHECK79);
    if (result!=reference) ADD79(wide,DIFF79);
    return reference;
#else
    return (uint8_t)result;
#endif
other:
    ADD79(wide,OTHER79);
    return original79(wide,set,value,method);
}
API uint8_t ba_contains32(Ref set,uint32_t value,Ref method) {return contains79(0,set,value,method);}
API uint8_t ba_contains64(Ref set,uint64_t value,Ref method) {return contains79(1,set,value,method);}
