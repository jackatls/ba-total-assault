/* Standalone boundary checks for the reservation implementation, no battle data. */
#define BA_RESERVE_TRACE
#include "native-reserve-r57.c"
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
static Block *lists[2][NCLASS];
static Block **rows[2]={lists[0],lists[1]};
static uint64_t storage[2][CAP][STRIDE/8];
static uint64_t metadata[2][64];
static LONG slow_calls;
static unsigned marked, notices;
static unsigned char fallback;

static void *slow(void *klass) {
    (void)klass;
    InterlockedIncrement(&slow_calls);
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
    assert(!ba_open57() && !ba_close57());
    assert(ba_object57(metadata[0])==&fallback);
    return 0;
}
static void init(unsigned kind, unsigned size, unsigned available) {
    unsigned char *k=(unsigned char *)metadata[kind];
    memset(k,0,sizeof(metadata[0]));
    k[0x132]=2|(kind<<5);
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
            &events,slow,mark,notify};
    assert(!ba_open57());
    assert(ba_bind_reserve57(&h) && !ba_bind_reserve57(&h));
    assert(ba_object57(metadata[0])==&fallback);
    assert(!ba_close57() && ba_open57() && !ba_open57());
    HANDLE thread=CreateThread(NULL,0,other,NULL,0,NULL);
    assert(thread && WaitForSingleObject(thread,10000)==WAIT_OBJECT_0);
    CloseHandle(thread);
    assert(slow_calls==2 && !objects && !marked);
    assert(ba_close57());
    uint64_t expected=0;
    unsigned samples=0;
    const unsigned sizes[]={16,17,24,32,40,55,96,127,128,129,255,256};
    const unsigned lengths[]={1,15,16,17,31,32,33,52,53};
    for(unsigned i=0;i<sizeof(sizes)/sizeof(*sizes);i++) {
        unsigned size=sizes[i], units=(size+15)/16;
        for(unsigned j=0;j<sizeof(lengths)/sizeof(*lengths);j++) {
            unsigned used=lengths[j];
            for(unsigned k=0;k<2;k++) init(k,size,CAP);
            events=0x80;
            assert(ba_open57());
            for(unsigned x=0;x<used;x++) {
                for(unsigned k=0;k<2;k++) {
                    unsigned char *p=ba_object57(metadata[k]);
                    assert(p==(unsigned char *)storage[k][x] && *(void **)p==metadata[k]);
                    unsigned end=size<128 ? (size+7)&~7u : size;
                    for(unsigned u=8;u<end;u++) assert(!p[u]);
                    if(!k && end<STRIDE) assert(p[end]==0xa5);
                    expected+=units*16;
                    ++samples;
                }
            }
            if(used==CAP) assert(ba_object57(metadata[1])==&fallback);
            assert(ba_close57() && !live && billed==expected);
            for(unsigned k=0;k<2;k++) check_chain(k,units,used);
        }
    }
    assert(objects==samples && marked*2==samples && notices==samples);
    assert(ba_open57());
    for(unsigned j=0;j<8;j++) {
        init(1,40,CAP);
        unsigned char *k=(unsigned char *)metadata[1];
        switch(j) {
        case 0: k[0x132]&=~2; break;
        case 1: *(uint32_t *)(k+0xe0)=0; break;
        case 2: k[0x133]|=2; break;
        case 3: k[0x132]|=8; *(uint64_t *)(k+0x60)=1; break;
        case 4: *(uint64_t *)(k+8)=0; break;
        case 5: *(uint32_t *)(k+0xf8)=257; break;
        case 6: granules[40]=0; break;
        case 7: granules[40]=1; break;
        }
        assert(ba_object57(k)==&fallback);
        check_chain(1,3,0);
    }
    assert(ba_close57() && billed==expected);
    Stats s;
    ba_trace57(&s);
    assert(s.reserved==samples+s.returned && s.byte_reserve==expected+s.byte_return);
    assert(s.typed+s.atomic==samples && s.excluded==8 && s.empty==12);
    assert(s.windows==110 && s.requests==samples+20 && s.byte_used==expected);
    assert(s.notifications==samples && s.marks==marked && slow_calls==22);
    printf("{\"objects\":%u,\"refills\":%llu,\"returned\":%llu,\"billed\":%llu,"
           "\"slow\":%ld,\"windows\":%llu}\n",samples,(unsigned long long)s.refills,
           (unsigned long long)s.returned,(unsigned long long)expected,slow_calls,
           (unsigned long long)s.windows);
    DeleteCriticalSection(&lock);
    return 0;
}
