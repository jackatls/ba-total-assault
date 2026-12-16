/* Boundary coverage for the live StatType lookup. No battle timing. */
#define BA_STATS_SHADOW
#include "native-stats-r61.c"
static int lookup(Ref map,uint32_t key,uint64_t *out) {
#ifdef BA_STATS_R82
    return find_stat(map,key,out,true);
#else
    return find_stat(map,key,out,false);
#endif
}
#undef NDEBUG
#include <assert.h>
#include <stdio.h>

static void link(uint8_t *p,Ref value) {
    memcpy(p,&value,8);
}
static void store(uint8_t *p,uint32_t value) {
    memcpy(p,&value,4);
}
static uint32_t state=37;
static uint32_t random32(void) {
    state=state*1664525u+1013904223u;
    return state;
}

int main(void) {
    uint8_t fields[8],type[8]={0},singleton[8],map[64]={0},buckets[32+17*4],entries[32+17*24];
    uint32_t keys[17];
    uint64_t values[17],value=0;
    link(singleton,type);
    link(fields,singleton);
    comparer_type=type;
    static_fields=fields;
    assert(lookup(map,0,&value)==0 && !value);
    link(map+16,buckets);
    link(map+24,entries);
    store(buckets+24,17);
    store(entries+24,17);
    unsigned hits=0;
    for (unsigned trial=0;trial<100000;trial++) {
        uint32_t key=random32(),n=random32()%18;
        memset(buckets+32,0,17*4);
        int expected=-1;
        for (uint32_t i=0;i<n;i++) {
            uint32_t k=i==0 && trial%2==0?key:i==1?key^0x80000000u:key+i*17+17;
            keys[i]=k;
            values[i]=(uint64_t)random32()<<32;
            values[i]|=random32();
            if ((trial%5)==0 && i==0) values[i]=0;
            uint32_t h=k&0x7fffffffu;
            uint8_t *row=entries+32+24*i;
            size_t slot=32+4*(h%17);
            store(row,h);
            store(row+4,word(buckets,slot)-1);
            store(row+8,k);
            memcpy(row+16,&values[i],8);
            store(buckets+slot,i+1);
        }
        for (unsigned i=0;i<n;i++) if (keys[i]==key) expected=(int)i;
        assert(lookup(map,key,&value)==(expected>=0));
        if (expected>=0) {
            ++hits;
            assert(value==values[expected]);
            /* Re-read after overwrite and removal. A stale hint would fail. */
            values[expected]^=UINT64_MAX;
            uint8_t *row=entries+32+24*expected;
            memcpy(row+16,&values[expected],8);
            assert(lookup(map,key,&value)==1 && value==values[expected]);
            store(row,UINT32_MAX);
            assert(lookup(map,key,&value)==0 && !value);
            store(row,key&0x7fffffffu);
            assert(lookup(map,key,&value)==1 && value==values[expected]);
        } else assert(value==0);
    }
    store(buckets+32,1);
    store(entries+32,0);
    store(entries+36,0);
    store(entries+40,0x80000000u);
    assert(lookup(map,0,&value)<0); /* same hash, cycle */
    store(buckets+32,18);
    assert(lookup(map,0,&value)<0);
    store(buckets+32,1);
    store(entries+40,0);
    link(fields,NULL);
    assert(lookup(map,0,&value)<0);
    link(fields,singleton);
    store(entries+24,16);
    assert(lookup(map,0,&value)<0);
    store(entries+24,17);
    link(map+48,type);
    assert(lookup(map,0,&value)<0);
    assert(counts.sign_collisions>0 && counts.links>counts.sign_collisions);
    printf("{\"trials\":100000,\"hits\":%u,\"links\":%llu,\"sign_collisions\":%llu}\n",
           hits,(unsigned long long)counts.links,(unsigned long long)counts.sign_collisions);
    return 0;
}
