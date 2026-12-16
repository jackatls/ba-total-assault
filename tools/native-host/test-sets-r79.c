/* Standalone structural tests. Full native control runs are separate. */
#define BA_SETS79
#include "native-keys-r66.c"
#include <stdio.h>
#include <stdlib.h>
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"failed at line %d\n",__LINE__);exit(1); } } while (0)

static void store32(unsigned char *p,uint32_t x) {memcpy(p,&x,4);}
static void item(unsigned char *p,unsigned wide,uint64_t key,int next) {
    uint32_t v=(uint32_t)key;
    if (wide) v^=(uint32_t)(key>>32);
    store32(p,v&INT32_MAX);
    store32(p+4,(uint32_t)next);
    memcpy(p+8,&key,wide?8:4);
}

static void test_set(unsigned wide) {
    unsigned char buckets[32+4]={0}, slots[32+16*3]={0};
    CHECK(find79(wide,NULL,slots,0)<0 && find79(wide,buckets,NULL,0)<0);
    CHECK(find79(wide,buckets,slots,0)<0);
    store32(buckets+24,1);
    store32(slots+24,3);
    CHECK(find79(wide,buckets,slots,0)==0);
    uint64_t a=0x80000001u,b=1,c=wide?UINT64_C(0x100000000):0xfffffffeu;
    item(slots+32,wide,a,1);
    item(slots+32+(wide?16:12),wide,b,2);
    item(slots+32+(wide?32:24),wide,c,-1);
    store32(buckets+32,1);
    CHECK(find79(wide,buckets,slots,a)==1);
    CHECK(find79(wide,buckets,slots,b)==1);
    CHECK(find79(wide,buckets,slots,c)==1);
    CHECK(find79(wide,buckets,slots,0)==0);
    /* Same set and key, different live contents. */
    item(slots+32,wide,0,1);
    CHECK(find79(wide,buckets,slots,a)==0);
    CHECK(find79(wide,buckets,slots,0)==1);
    store32(slots+36,0);
    CHECK(find79(wide,buckets,slots,5)<0);
    store32(slots+36,3);
    CHECK(find79(wide,buckets,slots,5)<0);
    store32(buckets+32,4);
    CHECK(find79(wide,buckets,slots,0)<0);
    store32(buckets+24,UINT32_MAX);
    CHECK(find79(wide,buckets,slots,a)<0);
    store32(slots+24,UINT32_MAX);
    store32(buckets+24,1);
    CHECK(find79(wide,buckets,slots,b)<0);
}

int main(void) {
    unsigned char base=0;
    uintptr_t scope[]={0,0};
    CHECK(!ba_begin79());
    CHECK(ba_bind_keys66(&base,scope));
    plans79[0].method=&base;
    scope[1]=1;
    CHECK(!ba_begin79() && plans79[0].method==&base);
    scope[1]=0;
    CHECK(ba_begin79() && !plans79[0].method);
    test_set(0);
    test_set(1);
    puts("R79 bounds, cycles, collisions, live mutations and reset passed");
    return 0;
}
