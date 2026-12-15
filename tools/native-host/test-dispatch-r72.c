/* Standalone boundary tests for the R72. No runtime calls. No game data. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <assert.h>
#include <stdio.h>
#define BA_ROSTERS
#define BA_DUE71
#define BA_ROUTE72
#define BA_ROUTE_TRACE
#include "native-filters-r58.c"

static void link72(B p,size_t k,B value){ memcpy(p+k,&value,sizeof value); }
static void set72(B p,size_t k,uint32_t v){ memcpy(p+k,&v,sizeof v); }

enum { N72=32 };
static uint8_t list[32],items[32+8*N72],other[32+8*N72],entries[N72][32],keys[N72+1],slots[2][16];

static int search(unsigned key,unsigned lane,int reason,int index,unsigned reads) {
    int match=-9;
    uint32_t seen=0;
    int actual=lookup72(list,keys+key,&seen,lane,&match);
    assert(actual==reason && seen==reads);
    if (index>=-1) assert(match==index);
    return actual;
}

static uint8_t child72(B key,B method) {
    assert(key==keys+1 && method==slots[1]);
    entries[0][28]=1;
    link72(list,16,other);
    link72(other,32,entries[1]);
    link72(other,40,entries[0]);
    set72(other,24,2);
    int reason=search(0,STOP72,HIT72,1,2);
    record72(STOP72,reason,2,2);
    return 0;
}

static uint8_t parent72(B key,B method) {
    assert(key==keys && method==slots[0]);
    search(0,STOP72,HIT72,0,1);
    int reason=search(1,START72,ADDED72,-1,1);
    record72(START72,reason,1,1);
    set72(list,24,2);
    assert(!ba_watch72(slots[1],keys+1,entries[1]));
    search(0,STOP72,HIT72,1,2);
    return 1;
}

int main(void) {
    link72(list,16,items);
    set72(items,24,N72);
    for(unsigned i=0;i<N72;++i) {
        link72(items,32+8*i,entries[i]);
        link72(entries[i],16,keys+i);
    }
    for(unsigned n=0;n<=N72;++n) {
        set72(list,24,n);
        for(unsigned i=0;i<=n;++i) {
            int index=i<n?(int)i:-1;
            search(i,STOP72,i<n?HIT72:MISS72,index,i<n?i+1:n);
            if (n==N72) search(i,START72,FULL72,-2,0);
            else if (i==n) search(i,START72,ADDED72,-1,n);
            else {
                search(i,START72,ACTIVE72,index,i+1);
                entries[i][28]=1;
                search(i,START72,FLAG72,index,i+1);
                search(i,STOP72,HIT72,index,i+1);
                entries[i][28]=0;
            }
        }
    }
    set72(list,24,N72+1);
    search(0,STOP72,BAD72,-2,0);
    set72(list,24,2);
    link72(items,32,NULL);
    search(1,STOP72,BAD72,-2,1);
    link72(items,32,entries[0]);
    link72(entries[1],16,keys);
    entries[1][28]=1;
    search(0,START72,ACTIVE72,0,1);
    search(0,STOP72,HIT72,0,1);
    entries[0][28]=1;
    entries[1][28]=0;
    search(0,START72,FLAG72,0,1);
    entries[0][28]=0;
    link72(entries[1],16,keys+1);
    uint32_t seen=0;
    int match=-1;
    assert(lookup72(NULL,keys,&seen,START72,&match)==BAD72);
    assert(lookup72(list,NULL,&seen,STOP72,&match)==BAD72);
    set72(list,24,1);
    link72(slots[0],0,(B)parent72);
    link72(slots[1],0,(B)child72);
    for(unsigned i=0;i<2;++i) link72(slots[i],8,slots[i]);
    assert(ba_watch72(slots[0],keys,entries[0]));
    assert(!depth72 && watched72[0]==2 && watched72[1]==2);
    assert(watched72[2]==1 && watched72[3]==1);
    assert(tally72[START72][NEST72]==1 && tally72[STOP72][NEST72]==1);
    uint64_t counters[PASSES72*COUNT72+4];
    assert(ba_route_counts72(counters,1)==-1);
    assert(!ba_route_counts72(counters,PASSES72*COUNT72+4));
    assert(!watched72[0] && !tally72[START72][NEST72]);
    puts("R72 lookup and reentry boundaries passed");
    return 0;
}
