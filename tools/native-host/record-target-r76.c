/* Independent observer for the offline tests only. Record raw candidate
 * IDs on both sides of the measured sort, including every fallback. */
#include <stdint.h>
#include <string.h>

typedef unsigned char *Ptr;
typedef void (*Sort)(Ptr,Ptr,Ptr,Ptr,Ptr,uint8_t,Ptr);
static Sort next;
static uint32_t *log76;
static size_t limit;

__declspec(dllexport) int start_record76(Sort fn,uint32_t *buffer,size_t capacity) {
    if (next || !fn || !buffer || !capacity) return 0;
    log76=buffer;
    limit=capacity;
    next=fn;
    return 1;
}

static void record_list(Ptr list) {
    if (log76[1]) return;
    if (!list) { log76[1]=1; return; }
    uint32_t n,capacity;
    Ptr items;
    memcpy(&n,list+24,4);
    memcpy(&items,list+16,8);
    if (!items || n+2ull+log76[0]>limit) { log76[1]=2; return; }
    memcpy(&capacity,items+24,4);
    if (n>capacity) { log76[1]=3; return; }
    uint32_t *row=log76+2+log76[0];
    memcpy(row,list+24,8);
    for (uint32_t i=0;i<n;i++) {
        Ptr element;
        memcpy(&element,items+32+8*i,8);
        if (!element) { log76[1]=4; return; }
        memcpy(row+2+i,element+16,4);
    }
    log76[0]+=2+n;
}

__declspec(dllexport) void record_target76(Ptr list,Ptr spec,Ptr source,Ptr pos,Ptr rng,uint8_t flag,Ptr hidden) {
    record_list(list);
    next(list,spec,source,pos,rng,flag,hidden);
    record_list(list);
}
