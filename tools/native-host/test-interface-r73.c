/* No game calls. Exercise concrete metadata slots and the cache policy. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <assert.h>
#include <stdio.h>
#define BA_ROSTERS
#define BA_DUE71
#define BA_ROUTE72
#define BA_IFACE73
#define BA_IFACE_TRACE
#define BA_IFACE_SHADOW
#include "native-filters-r58.c"

static void put73(B to,unsigned off,B value) { memcpy(to+off,&value,sizeof value); }
static void u16at73(B to,unsigned off,uint16_t value) { memcpy(to+off,&value,sizeof value); }
static uint8_t iface[2][320],types[12][512],objects[12][16],pairs[12][32],rebound[32];
static uint8_t fn[24],method[24];

static B pair_at(unsigned n,unsigned key) { return types[n]+0x138+16*key; }

static void configure(unsigned n) {
    put73(objects[n],0,types[n]);
    types[n][0x132]=1;
    u16at73(types[n],0x126,2);
    u16at73(types[n],0x12a,2);
    put73(types[n],0xb0,pairs[n]);
    for (unsigned k=0;k<2;++k) {
        iface[k][0x132]=1;
        put73(pairs[n],k*16,iface[k]);
        u16at73(pairs[n],k*16+8,(uint16_t)k);
        put73(pair_at(n,k),0,fn+2*n+k);
        put73(pair_at(n,k),8,method+2*n+k);
    }
}
int main(void) {
    for (unsigned n=0;n<12;++n) configure(n);
    for (unsigned i=0;i<SITES73;++i) {
        B a=lookup73(objects[0],iface[0],i,0);
        assert(a==pair_at(0,0) && !records73[i][0].type);
        assert(lookup73(objects[0],iface[0],i,1)==a);
        assert(lookup73(objects[0],iface[0],i,1)==a);
        assert(counters73[i][WARM73]==1);
        assert(lookup73(objects[0],iface[1],i,1)==pair_at(0,1));
        assert(lookup73(objects[1],iface[1],i,1)==pair_at(1,1));
        assert(counters73[i][CHECK73]==4 && !counters73[i][WRONG73]);
    }
    ba_reset73();
    assert(!records73[0][0].type);
    for (unsigned i=0;i<10000;++i) {
        unsigned n=(i*35u>>3)%12,k=i%2;
        assert(lookup73(objects[n],iface[k],SITES73-1,1)==pair_at(n,k));
    }
    unsigned last=SITES73-1;
    assert(counters73[last][REPLACE73]>100);
#ifdef BA_CENTER74
    _Static_assert(SITES73==4 && WAYS73==1, "Center must keep one slot per site");
    assert(!counters73[last][ALT73]);
    for (unsigned n=0;n<80;++n) {
        unsigned index=n%2;
        assert(lookup73(objects[index],iface[0],last,1)==pair_at(index,0));
        assert(records73[last][0].type==types[index]);
    }
    assert(!counters73[last][ALT73]);
    assert(ba_counts73(&counters73[0][0],29*NF73)==-1);
#else
    for (unsigned n=0;n<8;++n) lookup73(objects[n],iface[0],last,1);
    uint64_t replacements=counters73[last][REPLACE73];
    for (unsigned n=0;n<80;++n) lookup73(objects[n%8],iface[0],last,1);
    assert(counters73[last][REPLACE73]==replacements && counters73[last][ALT73]>=80);
#endif
    assert(!counters73[last][WRONG73]);
    ba_reset73();
    assert(lookup73(objects[0],iface[0],0,1)==pair_at(0,0));
    memcpy(rebound,pairs[0],32);
    u16at73(rebound,8,1);
    put73(types[0],0xb0,rebound);
    assert(lookup73(objects[0],iface[0],0,1)==pair_at(0,1));
    put73(pair_at(0,1),0,fn+5);
    assert(get(lookup73(objects[0],iface[0],0,1),0)==fn+5);
    types[2][0x132]=0;
    types[3][0x133]=0x10;
    for (unsigned i=2;i<=3;++i) {
        ba_reset73();
        assert(lookup73(objects[i],iface[0],0,1)==pair_at(i,0));
        assert(!records73[0][0].type);
    }
    assert(!stable73(types[1],iface[0],pair_at(1,0)+1));
    assert(!stable73(types[1],iface[0],pair_at(1,2)));
    uint64_t trace[SITES73][NF73];
    assert(ba_counts73(&trace[0][0],1)==-1);
    assert(ba_counts73(&trace[0][0],SITES73*NF73)==1);
    for(unsigned i=0;i<SITES73;++i) {
        assert(!trace[i][WRONG73] && !counters73[i][CALL73]);
    }
    printf("%d sites, %d ways: class, interface, live pair, eviction and table rebinding passed\n", SITES73, WAYS73);
    return 0;
}
