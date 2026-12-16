/* Address lifetime, last lane and replacement tests for the diagnostic store.
 * This test never executes a battle. */
#include "native-frame-r91.c"
#include "frame-columns-r92.h"
#include <assert.h>

static void write_ptr92(uint8_t *p,size_t n,void *value) {
    memcpy(p+n,&value,sizeof value);
}
static uint8_t dummy_image[0x12aea41];
int main(void) {
    static uint8_t actors[CAP92+1][0x450],type[0x430],counter[0x20],status[0x20];
    uintptr_t scope[2]={0};
    uint64_t result[6+PH92*(COL92+4)];
    size_t len=sizeof result/sizeof *result;
    base91=dummy_image;
    scope91=scope;
    write_ptr92(type,0x428,base91+0x12aea40);
    for (unsigned i=0;i<=CAP92;i++) write_ptr92(actors[i],0,type);
    write_ptr92(actors[63],0x288,counter);
    write_ptr92(actors[63],0x290,status);
    join92(actors[0]);
    assert(!live92.n);
    scope[0]=1;
    scope[1]=UINTPTR_MAX;
    for (unsigned i=0;i<CAP92;i++) join92(actors[i]);
    join92(actors[0]);
    join92(actors[CAP92]);
    assert(overflow92==1 && repeat92==1 && live92.n==64);
    counter[0x1c]=10;
    status[0x18]=1;
    actors[0][0x418]=8;
    actors[0][0x2ba]=1;
    barrier92(ENTITY91);
    assert(sum92[ENTITY91][2]==0 && sum92[ENTITY91][3]==2);
    assert(live92.field[REF92+3][63]==10 && live92.field[REF92+4][63]==1);
    write_ptr92(actors[63],0x288,NULL);
    barrier92(EFFECT91);
    assert(sum92[EFFECT91][2]==1 && sum92[EFFECT91][3]==0);
    assert(live92.field[REF92+3][63]==UINT64_MAX);
    barrier92(POST91);
    assert(sum92[POST91][2]==0 && sum92[POST91][3]==0);
    assert(!ba_columns92(result,len));
    scope[0]=scope[1]=0;
    assert(!ba_columns92(result,len));
    ba_clear92();
    assert(!ba_columns92(result,len-1));
    assert(ba_columns92(result,len));
    assert(result[0]==64 && result[1]==1 && result[2]==1 && !result[3] && !result[4] && result[5]==1);
    assert(ba_columns92(result,len));
    for (size_t i=0;i<len;i++) assert(result[i]==0);
    return 0;
}
