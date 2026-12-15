/* Boundary checks for R76 without loading a managed runtime. */
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#define API
#define BA_TARGET_TRACE
typedef unsigned char *B;
static B game;
static B get(B p,size_t i) { B q; memcpy(&q,p+i,8); return q; }
static uint32_t word(B p,size_t i) { uint32_t x; memcpy(&x,p+i,4); return x; }
static bool inside;
static bool in71(void) { return inside; }
#include "native-target-r76.h"

static uint8_t region[0xe1d5ca1];
static void assign(B dst,int off,uint32_t v) { memcpy(dst+off,&v,4); }

int main(void) {
    uint8_t list[32]={0},storage[32]={0},spec[40]={0},pos[12]={0};
    uint8_t target[88]={0},comparison[128]={0};
    B items=storage;
    game=region;
    memcpy(list+16,&items,8);
    assign(list,24,2);
    assign(storage,24,2);
    assert(!active76());
    inside=true;
    assert(active76());
    game[0xe1d5ca0]=0x80;
    assert(!active76());
    game[0xe1d5ca0]=0;
#define OK76 permits76(list,spec,list,pos,0,NULL)
    assert(!OK76);
    game[0xe19e540]=1;
    assert(OK76);
    assert(!permits76(NULL,spec,list,pos,0,NULL));
    assert(!permits76(list,NULL,list,pos,0,NULL));
    assert(!permits76(list,spec,NULL,pos,0,NULL));
    assert(!permits76(list,spec,list,NULL,0,NULL));
    assert(!permits76(list,spec,list,pos,1,NULL));
    assert(!permits76(list,spec,list,pos,0,items));
    for (unsigned i=0;i<=5;i++) {
        assign(spec,16,i);
        assert(OK76==(i!=3 && i!=4));
    }
    assign(spec,0,10);
    assert(!OK76);
    assign(spec,0,1);
    assign(list,24,3);
    assert(!OK76);
    assign(storage,24,17);
    for (unsigned n=0;n<=17;n++) {
        assign(list,24,n);
        assert(OK76==(n>0 && n<=16));
    }
    memset(list+16,0,8);
    assign(list,24,1);
    assert(!OK76);
    for (unsigned i=0;i<40;i++) spec[i]=(uint8_t)(i*19);
    memset(pos,0x8f,sizeof pos);
    capture76(target,list,spec,items,pos,0);
    assert(get(target,0)==list && !get(target,8) && !get(target,16));
    assert(get(target,24)==items && !memcmp(target+32,pos,12) && !word(target,44));
    assert(!memcmp(target+48,spec,40));
    spec[0]=1;
    assert(target[48]==0);
    Binding76 k={list,spec,pos,items};
    delegate76(comparison,k,target);
    for (int i=0;i<128;i+=8) {
        B ref=i==0?spec:i==16 || i==24?items:i==32 || i==64?target:i==40?pos:i==56?game+0xe35e0:NULL;
        assert(get(comparison,i)==ref);
    }
    uint64_t out[NF76];
    assert(ba_counts76(out,NF76-1)==-1 && ba_counts76(NULL,NF76)==-1);
    stats76[MANY76]=4;
    assert(ba_counts76(out,NF76)==0 && out[MANY76]==4);
    assert(ba_counts76(out,NF76)==0 && out[MANY76]==0);
    return 0;
}
