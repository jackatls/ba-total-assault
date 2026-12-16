/* Offline ProcessRemove. Reuse the native value enumerator from the last
 * three queues for the first six, only for the exact same List<EntityId>.
 * Include the R83 worker in this build so its owner window and ABI are shared. */
#include "native-digest-r83.c"

typedef uint8_t *P84;
typedef struct { P84 list; int32_t index,version; uint32_t id,pad; } Cursor84;
_Static_assert(sizeof(Cursor84)==24 && offsetof(Cursor84,id)==16,"List cursor ABI");
typedef Cursor84 *(*Open84)(Cursor84 *,P84,P84);
typedef uint8_t (*Next84)(Cursor84 *,P84);
typedef void (*Dispose84)(Cursor84 *,P84);
typedef uint8_t (*Remove84)(P84,uint32_t,P84);
typedef void (*Clear84)(P84,P84);

static P84 image84;
static P84 list84;
#ifndef BA_ORIGINAL84
static const unsigned queues84[6]={0x278,0x298,0x2a8,0x2b8,0x2c8,0x288};
#endif
static const unsigned methods84[6]={0xdde8cd0,0xdde8d28,0xdde8cc0,0xdde8c88,0xdde8cf0,0xdde8cb0};
static inline P84 read84(P84 p,unsigned n) { P84 v; memcpy(&v,p+n,8); return v; }
static inline uint32_t number84(P84 p,unsigned n) { uint32_t v; memcpy(&v,p+n,4); return v; }
static inline int method84(P84 p,unsigned rva) {
    return p && !((uintptr_t)p&1u) && read84(p,0)==image84+rva;
}

#ifdef BA_AUDIT84
/* Keep a lossless, pointer-free transcript only in the two diagnostics. */
enum { LIMIT84=524288 };
typedef struct { uint32_t record,lane,value,extra; } Record84;
static Record84 log84[LIMIT84];
static unsigned used84,walked84;
static void record84(unsigned kind,unsigned lane,unsigned a,unsigned b) {
    if (used84<LIMIT84) log84[used84]=(Record84){kind,lane,a,b};
    if (used84<=LIMIT84) ++used84;
}
__declspec(dllexport) int ba_log84(const Record84 **ptr,unsigned *walked) {
    if (atomic_load(&owner) || used84>LIMIT84) return -1;
    *ptr=log84; *walked=walked84;
    int n=(int)used84;
    used84=walked84=0;
    return n;
}
#define RECORD84(k,i,a,b) record84(k,i,a,b)
#else
#define RECORD84(k,i,a,b) ((void)0)
#endif

__declspec(dllexport) int ba_bind84(P84 image) {
    if (!image || image84 || atomic_load(&owner)) return -1;
    image84=image;
#ifdef BA_ORIGINAL84
#ifndef BA_AUDIT84
#error "Original path is for transcript collection only"
#endif
    return 2;
#elif defined(BA_AUDIT84)
    return 1;
#else
    return 0;
#endif
}

static int ready84(P84 k) {
    P84 open=read84(image84,0xddce758);
    if (!method84(open,0x69ac7b0) || read84(open,32)!=k ||
        (k[0x132]&3)!=3 || number84(k,0xf8)!=40 ||
        !method84(read84(image84,0xddacbf0),0x4daf510) ||
        !method84(read84(image84,0xddacbe8),0x4daf500)) return 0;
    /* Require the two exact interface slots and the unmodified forwarding
     * methods on this initialized class. Never infer the class from a sample. */
    P84 map=read84(k,0xb0);
    uint16_t count;
    memcpy(&count,k+0x12a,2);
    if (!map || count!=8 ||
        read84(map,16)!=read84(image84,0xdd407b8) || number84(map,24)!=9 ||
        read84(map,32)!=read84(image84,0xdd41488) || number84(map,40)!=16 ||
        read84(k,0x138+12*16)!=image84+0x69abe40 ||
        read84(k,0x138+16*16)!=image84+0x69ac7f0) return 0;
    for (unsigned i=0;i<6;i++)
        if (!method84(read84(image84,methods84[i]),0x806f620)) return 0;
    list84=k;
    return 1;
}

static inline uint8_t remove84(P84 target,uint32_t id,P84 method,unsigned i) {
    (void)i;
    uint8_t removed=((Remove84)(image84+0x806f620))(target,id,method);
    RECORD84(1,i,id,removed);
    return removed;
}
static inline void clear84(P84 q,P84 method,Clear84 clear,unsigned i) {
    (void)i;
    clear(q,method);
    RECORD84(2,i,number84(q,24),number84(q,28));
}
#ifdef BA_AUDIT84
__declspec(dllexport) uint8_t ba_delete84(P84 obj,uint32_t id,P84 method,unsigned i) {
    if (atomic_load(&owner)!=GetCurrentThreadId()) return ((Remove84)(image84+0x806f620))(obj,id,method);
    return remove84(obj,id,method,i);
}
__declspec(dllexport) void ba_clear84(P84 q,P84 slot,unsigned i) {
    Clear84 fn=(Clear84)read84(slot,0);
    if (atomic_load(&owner)!=GetCurrentThreadId()) fn(q,read84(slot,8));
    else clear84(q,read84(slot,8),fn,i);
}
#endif

/* Return zero for the intact interface loop, one for its native Clear
 * continuation, or two when both enumeration and Clear have completed. */
__declspec(dllexport) int ba_queue84(P84 battle,P84 q,unsigned i) {
    if (i>=6 || atomic_load(&owner)!=GetCurrentThreadId()) return 0;
    uint32_t n=number84(q,24);
    RECORD84(0,i,n,number84(q,28));
    P84 k=read84(q,0);
    if (!list84) {
        if (k) (void)ready84(k);
        return 0;
    }
#ifdef BA_ORIGINAL84
    (void)battle;
    return 0;
#else
    if (k!=list84 || (int32_t)n<0 || read84(k,0x138+16*16)!=image84+0x69ac7f0 ||
        read84(k,0x138+12*16)!=image84+0x69abe40) return 0;
    unsigned at=queues84[i];
    if (n) {
        P84 a=read84(q,16),method=read84(image84,methods84[i]);
        if (!a || number84(a,24)<n || !read84(battle,at-8) ||
            !method84(method,0x806f620)) return 0;
        Cursor84 it={0};
        ((Open84)(image84+0x69ac7b0))(&it,q,read84(image84,0xddce758));
        while (((Next84)(image84+0x4daf510))(&it,read84(image84,0xddacbf0))) {
            P84 target=read84(battle,at-8);
            if (!target) ((void (*)(void))(image84+0x461ff0))();
            remove84(target,it.id,method,i);
        }
        ((Dispose84)(image84+0x4daf500))(&it,read84(image84,0xddacbe8));
    }
#ifdef BA_AUDIT84
    ++walked84;
#endif
    if (read84(battle,at)!=q) return 1;
    clear84(q,read84(k,0x140+12*16),(Clear84)(image84+0x69abe40),i);
    return 2;
#endif
}
