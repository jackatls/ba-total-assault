/* Optional small object reservation for the standalone 480345 worker.
 * Never substitute an existing object. Pop only unused native free blocks
 * under their own allocator lock, and return each unconsumed tail before
 * the deferred-GC interval closes. No locks held across native calls.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <string.h>

#define API __declspec(dllexport)
enum { NCLASS=32, MAX_SIZE=256, RESERVE=16, TYPED=1, ATOMIC=0 };
typedef struct Block { struct Block *next; } Block;
typedef struct {
    Block *head, *tail;
    Block **origin;
    uint32_t count;
} Local;
typedef void *(*NewFn)(void *);
typedef void (*MarkFn)(void *);
typedef void (*NotifyFn)(void *,void *);

typedef struct {
    CRITICAL_SECTION *lock;
    volatile LONG *threaded;
    volatile uintptr_t *granules;
    Block ***typed;
    Block ***atomic;
    uint64_t *allocated;
    LONG64 *objects;
    volatile unsigned char *events;
    NewFn slow;
    MarkFn mark;
    NotifyFn notify;
} Heap;
static Heap heap;
static Local bins[2][NCLASS];
static volatile DWORD owner;
static DWORD worker;
static int bound;
static uint64_t live;  /* bits for bins touched during the active interval */

#ifdef BA_RESERVE_TRACE
typedef struct {
    uint64_t requests, typed, atomic, excluded, empty, refills, reserved, returned,
             byte_reserve, byte_return, byte_used, marks, notifications, windows;
} Stats;
static Stats stats;
#define ADD(k,n) (stats.k+=(n))
API void ba_trace57(Stats *out) { *out=stats; memset(&stats,0,sizeof(stats)); }
#else
#define ADD(k,n) ((void)0)
#endif

API int ba_bind_reserve57(const Heap *h) {
    if (bound || !h || !h->lock || !h->threaded || !*h->threaded || !h->granules ||
        !h->typed || !*h->typed || !h->atomic || !*h->atomic || *h->typed==*h->atomic ||
        !h->allocated || !h->objects || !h->events || !h->slow || !h->mark || !h->notify) return 0;
    heap=*h;
    worker=GetCurrentThreadId();
    bound=1;
    return 1;
}

API int ba_open57(void) {
    if (!bound || owner || live || GetCurrentThreadId()!=worker || !*heap.threaded) return 0;
    ADD(windows,1);
    owner=worker;
    return 1;
}

static __declspec(noinline) Block *refill(unsigned kind, unsigned units, Local *b) {
    EnterCriticalSection(heap.lock);
    Block **origin=(kind==TYPED ? *heap.typed : *heap.atomic)+units;
    Block *head=*origin;
    if (head) {
        Block *last=head;
        unsigned count=1;
        while (count<RESERVE && last->next) {
            last=last->next;
            ++count;
        }
        *origin=last->next;
        last->next=NULL;
        b->origin=origin;
        b->tail=last;
        b->head=head;
        b->count=count;
        live|=UINT64_C(1)<<(kind*NCLASS+units);
        *heap.allocated+=(uint64_t)count*(units<<4);
        ADD(refills,1); ADD(reserved,count); ADD(byte_reserve,count*(units<<4));
    }
    LeaveCriticalSection(heap.lock);
    return head;
}

API int ba_close57(void) {
    if (GetCurrentThreadId()!=worker || owner!=worker) return 0;
    owner=0;
    if (!live) return 1;
    EnterCriticalSection(heap.lock);
    int ok=*heap.threaded!=0;
    while (live) {
        unsigned i=(unsigned)__builtin_ctzll(live);
        live&=live-1;
        unsigned kind=i/NCLASS, units=i%NCLASS;
        Local *b=&bins[kind][units];
        Block **origin=(kind==TYPED ? *heap.typed : *heap.atomic)+units;
        if (origin!=b->origin || (b->head!=NULL)!=(b->count!=0)) { ok=0; continue; }
        if (b->count) {
            uint64_t bytes=(uint64_t)b->count*(units<<4);
            if (*heap.allocated<bytes || b->tail->next) { ok=0; continue; }
            b->tail->next=*origin;
            *origin=b->head;
            *heap.allocated-=bytes;
            ADD(returned,b->count); ADD(byte_return,bytes);
        }
        *b=(Local){0};
    }
    LeaveCriticalSection(heap.lock);
    return ok;
}

/* Leave initialization, nullable boxing, finalizers, unknown descriptors,
 * unavailable size bins and slow GC paths to the checked original entry. */
API void *ba_object57(void *klass) {
    if (owner!=GetCurrentThreadId()) return heap.slow(klass);
    ADD(requests,1);
    const unsigned char *k=(const unsigned char *)klass;
    unsigned flags=k[0x132];
    if (!(flags&2) || ((flags&8) && *(void *const *)(k+0x60)) ||
        (k[0x133]&2) || !*(const uint32_t *)(k+0xe0)) goto slow;
    unsigned size=*(const uint32_t *)(k+0xf8);
    if (size<16 || size>MAX_SIZE) goto slow;
    unsigned kind=(flags>>5)&1;
    if (kind==TYPED && !*(const uintptr_t *)(k+8)) goto slow;
    uintptr_t units=heap.granules[size];
    if (!units || units>=NCLASS || units*16<size) goto slow;
    Local *bin=&bins[kind][units];
    Block *item=bin->head;
    if (!item) {
        item=refill(kind,(unsigned)units,bin);
        if (!item) {
            ADD(empty,1);
            return heap.slow(klass);
        }
    }
    bin->head=item->next;
    --bin->count;
    ADD(byte_used,units*16);
    *(void **)item=klass;
    if (kind==TYPED) {
        /* The same native page operation as the allocator's inlined version. */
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
    ADD(excluded,1);
    return heap.slow(klass);
}
