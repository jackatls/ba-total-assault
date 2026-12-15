/* Standalone boundary checks for the batch-local pools, no battle data. */
#define BA_POOL_TRACE
#include "native-pools-r59.c"
#include <assert.h>
#include <stdio.h>

#ifdef NDEBUG
#error Build with checks enabled
#endif

enum { CAP=53, STRIDE=256 };
static CRITICAL_SECTION lock;
static LONG threaded=1;
static LONG64 objects;
static uint64_t billed;
static unsigned char events;
static uintptr_t granules[MAX_SIZE+1];
static Block *lists[KINDS][NCLASS];
static Block **rows[KINDS]={lists[0],lists[1],lists[2]};
static uint64_t storage[KINDS][CAP][STRIDE/8];
static uint64_t metadata[KINDS][64];
static LONG slow_calls;
static unsigned marked, notices;
static unsigned char fallback;

static void *slow(void *klass) {
    (void)klass;
    InterlockedIncrement(&slow_calls);
    return &fallback;
}
static unsigned raw_calls;
static void *plain_slow(size_t size,int kind) {
    assert(size && (kind==ATOMIC || kind==SCANNED));
    ++raw_calls;
    return &fallback;
}
static void mark(void *p) {
    assert(*(void **)p==metadata[TYPED]);
    ++marked;
}
static void notify(void *p,void *klass) {
    assert(*(void **)p==klass);
    ++notices;
}
static DWORD WINAPI other(LPVOID ignored) {
    (void)ignored;
    assert(!ba_open59() && !ba_close59());
    assert(ba_object59(metadata[0])==&fallback);
    assert(ba_scanned59(32)==&fallback);
    return 0;
}
static void init(unsigned kind, unsigned size, unsigned available) {
    unsigned char *k=(unsigned char *)metadata[kind];
    memset(k,0,sizeof(metadata[0]));
    k[0x132]=2|((kind==TYPED)<<5);
    *(uint32_t *)(k+0xe0)=1;
    *(uint32_t *)(k+0xf8)=size;
    *(uintptr_t *)(k+8)=1;
    unsigned units=(size+15)/16;
    granules[size]=units;
    Block *next=NULL;
    for (unsigned j=available;j>0;j--) {
        Block *p=(Block *)storage[kind][j-1];
        memset(p,kind==TYPED ? 0 : 0xa5,STRIDE);
        p->next=next;
        next=p;
    }
    lists[kind][units]=next;
}
static void check_chain(unsigned kind, unsigned units, unsigned consumed) {
    Block *p=lists[kind][units];
    for(unsigned j=consumed;j<CAP;j++) {
        assert(p==(Block *)storage[kind][j]);
        p=p->next;
    }
    assert(!p);
}

int main(void) {
    InitializeCriticalSection(&lock);
    Heap h={&lock,&threaded,granules,&rows[TYPED],&rows[ATOMIC],&billed,&objects,
            &events,slow,mark,notify,&rows[SCANNED],plain_slow};
    assert(!ba_open59());
    assert(ba_bind_pools59(&h) && !ba_bind_pools59(&h));
    assert(ba_object59(metadata[0])==&fallback);
    assert(!ba_close59() && ba_open59() && !ba_open59());
    HANDLE thread=CreateThread(NULL,0,other,NULL,0,NULL);
    assert(thread && WaitForSingleObject(thread,10000)==WAIT_OBJECT_0);
    CloseHandle(thread);
    assert(slow_calls==2 && !objects && !marked);
    assert(ba_close59());
    uint64_t expected=0;
    unsigned samples=0;
    const unsigned sizes[]={16,17,24,32,40,55,96,127,128,129,255,256};
    const unsigned lengths[]={1,15,16,17,31,32,33,52,53};
    for(unsigned i=0;i<sizeof(sizes)/sizeof(*sizes);i++) {
        unsigned size=sizes[i], units=(size+15)/16;
        for(unsigned j=0;j<sizeof(lengths)/sizeof(*lengths);j++) {
            unsigned used=lengths[j];
            for(unsigned k=0;k<KINDS;k+=2) init(k,size,CAP);
            events=0x80;
            assert(ba_open59());
            for(unsigned x=0;x<used;x++) {
                for(unsigned k=0;k<KINDS;k+=2) {
                    unsigned char *p=ba_object59(metadata[k]);
                    assert(p==(unsigned char *)storage[k][x] && *(void **)p==metadata[k]);
                    unsigned end=size<128 ? (size+7)&~7u : size;
                    for(unsigned u=8;u<end;u++) assert(!p[u]);
                    if(!k && end<STRIDE) assert(p[end]==0xa5);
                    expected+=units*16;
                    ++samples;
                }
            }
            if(used==CAP) assert(ba_object59(metadata[TYPED])==&fallback);
            assert(ba_close59() && !pending && billed==expected);
            for(unsigned k=0;k<KINDS;k+=2) check_chain(k,units,used);
        }
    }
    assert(objects==samples && marked*2==samples && notices==samples);
    assert(ba_open59());
    for(unsigned j=0;j<8;j++) {
        init(TYPED,40,CAP);
        unsigned char *k=(unsigned char *)metadata[TYPED];
        switch(j) {
        case 0: k[0x132]&=~2; break;
        case 1: *(uint32_t *)(k+0xe0)=0; break;
        case 2: k[0x133]|=2; break;
        case 3: k[0x132]|=8; *(uint64_t *)(k+0x60)=1; break;
        case 4: *(uint64_t *)(k+8)=0; break;
        case 5: *(uint32_t *)(k+0xf8)=259; break;
        case 6: granules[40]=0; break;
        case 7: granules[40]=1; break;
        }
        assert(ba_object59(k)==&fallback);
        check_chain(TYPED,3,0);
    }
    assert(ba_close59() && billed==expected);
    assert(raw_calls==1);
    init(SCANNED,32,CAP);
    init(ATOMIC,32,CAP);
    assert(ba_open59());
    for(unsigned i=0;i<7;i++) {
        Block *q=ba_scanned59(32);
        assert(q==(Block *)storage[SCANNED][i] && !q->next);
        assert(ba_atomic59(32)==storage[ATOMIC][i]);
        expected+=64;
    }
    assert(pending>0 && billed+pending==expected);
    assert(ba_atomic59(512)==&fallback && !pending && billed==expected);
    /* Simulate public refill while the worker still owns part of its list. */
    Block later={NULL};
    assert(!lists[SCANNED][2]);
    lists[SCANNED][2]=&later;
    assert(ba_close59() && !pending && billed==expected);
    check_chain(ATOMIC,2,7);
    Block *q=lists[SCANNED][2];
    for (unsigned j=7;j<CAP;j++,q=q->next) assert(q==(Block *)storage[SCANNED][j]);
    assert(q==&later && !q->next && raw_calls==2);
    Stats s;
    ba_trace59(&s);
    assert(s.taken==samples+14 && s.billed==expected && s.bytes==expected);
    assert(s.typed+s.atomic==samples && s.excluded==20 && s.empty==12);
    assert(s.windows==111 && s.scanned==7 && s.plain==7 && s.skipped==1);
    assert(s.notifications==samples && s.marks==marked && slow_calls==22);
    assert(s.loads==218 && s.restored==194 && s.joined==1);
    printf("{\"objects\":%u,\"loads\":%llu,\"restored\":%llu,\"billed\":%llu,"
           "\"slow\":%ld,\"windows\":%llu,\"raw\":14,\"joined\":1}\n",samples,(unsigned long long)s.loads,
           (unsigned long long)s.restored,(unsigned long long)expected,slow_calls,
           (unsigned long long)s.windows);
    DeleteCriticalSection(&lock);
    return 0;
}
