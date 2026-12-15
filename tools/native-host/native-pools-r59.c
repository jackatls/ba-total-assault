/* Batch-local exchange of native free lists in a standalone worker.
 * Transfer a whole list under its lock, then pop each node only once.
 * Close (including exceptional exits) before allowing GC again.
 * Objects keep their original allocator, lifetime and callback order. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <string.h>

#define API __declspec(dllexport)
enum { ATOMIC, SCANNED, TYPED, KINDS, NCLASS=32, MAX_SIZE=256 };
typedef struct Block { struct Block *next; } Block;
typedef struct {
    CRITICAL_SECTION *lock;
    volatile LONG *threaded;
    volatile uintptr_t *granules;
    Block ***typed;
    Block ***atomic;
    uint64_t *allocated;
    LONG64 *objects;
    volatile unsigned char *events;
    void *(*slow)(void *);
    void (*mark)(void *);
    void (*notify)(void *,void *);
    Block ***scanned;
    void *(*plain)(size_t,int);
} Heap;
static Heap heap;
static Block ***tables[KINDS];
static Block *heads[KINDS][NCLASS];
static Block **saved[KINDS][NCLASS];
static uint32_t touched[KINDS];
static uint64_t pending;
static volatile DWORD owner;
static DWORD worker;

#ifdef BA_POOL_TRACE
typedef struct {
    uint64_t windows, loads, empty, flushes, taken, billed, bytes, typed, atomic, excluded,
             plain, scanned, skipped, marks, notifications, restored, joined;
} Stats;
static Stats stats;
#define ADD(k,n) (stats.k+=(n))
API void ba_trace59(Stats *out) { *out=stats; memset(&stats,0,sizeof(stats)); }
#else
#define ADD(k,n) ((void)0)
#endif

API int ba_bind_pools59(const Heap *h) {
    if (worker || !h || !h->lock || !h->threaded || !*h->threaded || !h->granules ||
        !h->typed || !h->atomic || !h->scanned || !*h->typed || !*h->atomic || !*h->scanned ||
        *h->typed==*h->atomic || *h->scanned==*h->atomic || *h->scanned==*h->typed ||
        !h->allocated || !h->objects || !h->events || !h->slow || !h->mark ||
        !h->notify || !h->plain) return 0;
    heap=*h;
    tables[TYPED]=h->typed;
    tables[ATOMIC]=h->atomic;
    tables[SCANNED]=h->scanned;
    worker=GetCurrentThreadId();
    return 1;
}

API int ba_open59(void) {
    if (owner || worker!=GetCurrentThreadId() || pending || !*heap.threaded ||
        touched[ATOMIC] || touched[SCANNED] || touched[TYPED]) return 0;
    owner=worker;
    ADD(windows,1);
    return 1;
}

/* Only under heap.lock. Allocation bytes are batched, never prepaid for
 * unused blocks. Publish before a refill, a public slow path or a GC exit. */
static inline void publish(void) {
    if (pending) {
        *heap.allocated+=pending;
        ADD(billed,pending);
        ADD(flushes,1);
        pending=0;
    }
}
static __declspec(noinline) void drain(void) {
    if (!pending) return;
    EnterCriticalSection(heap.lock);
    publish();
    LeaveCriticalSection(heap.lock);
}

static __declspec(noinline) Block *exchange(unsigned kind,unsigned units) {
    EnterCriticalSection(heap.lock);
    publish();
    Block **origin=*tables[kind]+units;
    Block *head=*origin;
    if (head) {
        *origin=NULL;
        touched[kind]|=1u<<units;
        saved[kind][units]=origin;
        ADD(loads,1);
    } else ADD(empty,1);
    LeaveCriticalSection(heap.lock);
    return head;
}

static inline Block *take(unsigned kind,unsigned units) {
    Block *p=heads[kind][units];
    if (!p && !(p=exchange(kind,units))) return NULL;
    heads[kind][units]=p->next;
#ifdef BA_PREFETCH_R65
    /* Hint for the next pop of this already detached chain. The head, size,
     * accounting, native marks and allocation callbacks are unchanged. */
    if (heads[kind][units]) __builtin_prefetch(heads[kind][units],0,3);
#endif
    pending+=units<<4;
    ADD(taken,1);
    ADD(bytes,units<<4);
    return p;
}

API int ba_close59(void) {
    if (!worker || owner!=worker || GetCurrentThreadId()!=worker) return 0;
    owner=0;
    EnterCriticalSection(heap.lock);
    publish();
    int ok=*heap.threaded!=0;
    for (unsigned k=0;k<KINDS;k++) {
        uint32_t mask=touched[k];
        while (mask) {
            unsigned u=(unsigned)__builtin_ctz(mask);
            mask&=mask-1;
            Block **origin=saved[k][u];
            if (origin!=*tables[k]+u) { ok=0; continue; }
            Block *h=heads[k][u];
            if (h) {
                /* Another allocating thread may have refilled the public
                 * list. Restore our older prefix without dropping its tail. */
                if (*origin) {
                    Block *last=h;
                    while (last->next) last=last->next;
                    last->next=*origin;
                    ADD(joined,1);
                }
                *origin=h;
                ADD(restored,1);
            }
            heads[k][u]=NULL;
            saved[k][u]=NULL;
        }
        touched[k]=0;
    }
    LeaveCriticalSection(heap.lock);
    return ok;
}

static inline unsigned bucket(size_t size) {
    if (size<16 || size>MAX_SIZE) return 0;
    uintptr_t u=heap.granules[size];
    return u<NCLASS && u*16>=size ? (unsigned)u : 0;
}

/* The native class/array constructors still initialize the header, count,
 * zero data, and notify the profiler as usual at the two raw entries. */
static inline void *plain(size_t size,int kind) {
    if (owner==GetCurrentThreadId()) {
        unsigned u=bucket(size);
        if (u) {
            Block *p=take((unsigned)kind,u);
            if (p) {
                if (kind==SCANNED) { p->next=NULL; ADD(scanned,1); }
                else ADD(plain,1);
                return p;
            }
        } else drain();
        ADD(skipped,1);
    }
    return heap.plain(size,kind);
}
API void *ba_atomic59(size_t n) { return plain(n,ATOMIC); }
API void *ba_scanned59(size_t n) { return plain(n,SCANNED); }

API void *ba_object59(void *klass) {
    if (owner!=GetCurrentThreadId()) return heap.slow(klass);
    const unsigned char *k=(const unsigned char *)klass;
    unsigned flags=k[0x132];
    if (!(flags&2) || ((flags&8) && *(void *const *)(k+0x60)) ||
        (k[0x133]&2) || !*(const uint32_t *)(k+0xe0)) goto slow;
    unsigned size=*(const uint32_t *)(k+0xf8);
    unsigned units=bucket(size);
    if (!units) goto slow;
    unsigned kind=flags&32 ? TYPED : ATOMIC;
    if (kind==TYPED && !*(const uintptr_t *)(k+8)) goto slow;
    Block *item=take(kind,units);
    if (!item) goto slow;
    *(void **)item=klass;
    if (kind==TYPED) {
        heap.mark(item);
        ADD(typed,1); ADD(marks,1);
    } else {
        size_t end=size<=127 ? ((size+7u)&~7u) : size;
        memset((unsigned char *)item+8,0,end-8);
        ADD(atomic,1);
    }
    InterlockedIncrement64(heap.objects);
    if (*heap.events&0x80) { heap.notify(item,klass); ADD(notifications,1); }
    return item;
slow:
    drain();
    ADD(excluded,1);
    return heap.slow(klass);
}
