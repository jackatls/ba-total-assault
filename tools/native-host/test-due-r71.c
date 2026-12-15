/* Standalone boundary tests for the R71 read-only predicates. No game data. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <assert.h>
#include <stdio.h>
#define BA_ROSTERS
#define BA_DUE71
#define BA_DUE_TRACE
#include "native-filters-r58.c"

static void link71(B p,size_t k,B value){ memcpy(p+k,&value,sizeof value); }
static void set71(B p,size_t k,uint32_t v){ memcpy(p+k,&v,sizeof v); }
static void page71(size_t offset) {
    uintptr_t at=(uintptr_t)(game+offset)&~(uintptr_t)4095;
    assert(VirtualAlloc((void *)at,4096,MEM_COMMIT,PAGE_READWRITE)==(void *)at);
}
int main(void) {
    unsigned char proc[96]={0},list[40]={0},other[40]={0},items[96]={0},klass[256]={0};
    unsigned char data[24]={0},pred[128]={0},predtype[256]={0},holder[8][40]={0};
    unsigned char value[8][144]={0},optional[72]={0},action[128]={0};
    uintptr_t limits[2]={0,0};
    bounds70=limits;
    game=VirtualAlloc(NULL,0xe200000,MEM_RESERVE,PAGE_NOACCESS);
    assert(game);
    page71(0xdd65818);
    page71(0xe19e1e3);
    link71(proc,16,list);
    link71(proc,24,other);
    link71(proc,56,list);
    assert(reason71(proc,0)==SCOPE71 && reason71(proc,1)==SCOPE71);
    limits[1]=UINTPTR_MAX;
    assert(reason71(proc,0)==INIT71 && reason71(proc,1)==EMPTY71);
    game[0xe19e1e3]=1;
    link71(game,0xdd65818,klass);
    set71(klass,224,1);
    link71(klass,184,data);
    link71(data,8,pred);
    assert(reason71(proc,0)==INIT71);
    link71(data,16,action);
    assert(reason71(proc,0)==EMPTY71);
    set71(other,24,1);
    assert(reason71(proc,0)==SECOND71);
    set71(other,24,0);
    set71(list,24,8);
    assert(reason71(proc,0)==INIT71);
    link71(pred,0,predtype);
    set71(predtype,248,128);
    link71(pred,16,game+0x12fc930);
    link71(pred,24,game+0x12fc930);
    assert(reason71(proc,0)==INIT71);
    game[0xe19e1f6]=1;
    assert(reason71(proc,0)==BAD71);
    link71(list,16,items);
    set71(items,24,7);
    assert(reason71(proc,1)==BAD71);
    set71(items,24,8);
    for (int i=0;i<8;i++) {
        assert(reason71(proc,0)==BAD71 && reason71(proc,1)==BAD71);
        link71(items,32+i*8,holder[i]);
        assert(reason71(proc,0)==BAD71 && reason71(proc,1)==BAD71);
        link71(holder[i],16,value[i]);
    }
    for (int i=0;i<8;i++) {
        assert(quiet71(proc,0) && quiet71(proc,1));
        holder[i][32]=1;
        assert(!quiet71(proc,0) && !quiet71(proc,1));
        holder[i][32]=0;
        link71(value[i],64,action);
        assert(quiet71(proc,0) && !quiet71(proc,1));
        link71(value[i],64,NULL);
        link71(value[i],128,optional);
        assert(quiet71(proc,0) && quiet71(proc,1));
        link71(optional,64,action);
        assert(!quiet71(proc,0) && quiet71(proc,1));
        link71(optional,64,NULL);
        link71(value[i],128,NULL);
    }
    link71(pred,120,action);
    assert(reason71(proc,0)==INIT71);
    link71(pred,120,NULL);
    pred[112]=1;
    assert(reason71(proc,0)==INIT71);
    pred[112]=0;
    link71(pred,24,game+1);
    assert(reason71(proc,0)==INIT71);
    link71(pred,24,game+0x12fc930);
    set71(predtype,248,120);
    assert(reason71(proc,0)==INIT71);
    uint64_t results[2][WIDTH71];
    assert(ba_due_counts71(&results[0][0],WIDTH71)==-1);
    assert(ba_due_counts71(&results[0][0],2*WIDTH71)==0);
    for (int i=0;i<2;i++) {
        assert(results[i][CALL71]==40 && results[i][FAST71]==24);
        assert(results[i][ACTIVE71]==8 && results[i][CALLBACK71]==8);
        assert(!counts71[i][CALL71]);
    }
    assert(VirtualFree(game,0,MEM_RELEASE));
    puts("R71 OK: 80 decisions across 8 positions and 2 pass types, plus guard tests");
    return 0;
}
