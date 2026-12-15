/* Structural tests only. No battle or timing claim. */
#ifdef NDEBUG
#undef NDEBUG
#endif
#define BA_AURA_SHADOW
#include "native-aura-r62.c"
#include <assert.h>
#include <stdio.h>

static void store(uint8_t *p, size_t offset, Ref v) {
    memcpy(p+offset,&v,sizeof v);
}
static uint8_t answer(Ref target,Ref pred,uint32_t mode,Ref method) {
    assert(!target && !pred && !method);
    return (uint8_t)mode;
}
static void observe(uint32_t n,bool all,uint32_t replies,uint32_t bits, bool valid_trace) {
    Check c={n,0,all};
    pending=&c;
    for (uint32_t i=0;i<replies;++i) {
        uint32_t value=(bits>>i)&1;
        assert(ba_observe62(NULL,NULL,value,NULL)==value);
    }
    pending=NULL;
    Counts out;
    ba_aura_counts62(&out);
    assert(out.checked==(n<replies?n:replies));
    assert((!out.mismatches && c.seen>=n && (!all || c.seen==n))==valid_trace);
}
int main(void) {
    uint8_t list[0x20]={0},array[0x40]={0},klass[0x180]={0},iface[0x140]={0},pairs[32]={0};
    const size_t reserve=0x1340000+0x6dc9a10;
    uint8_t *base=VirtualAlloc(NULL,reserve,MEM_RESERVE,PAGE_NOACCESS);
    assert(base && ba_bind_aura62(base,answer) && !ba_bind_aura62(base,answer));
    assert(!valid(list));
    store(list,0,klass);
    store(list,0x10,array);
    assert(valid(list));
    list[0x18]=2;
    assert(!valid(list));
    array[0x18]=2;
    store(array,0x28,list);
    assert(valid(list) && !at(list,0) && at(list,1)==list);
    list[0x1b]=128;
    assert(!valid(list));
    list[0x1b]=0;
    assert(!list_dispatch(NULL,iface) && !list_dispatch(list,NULL));
    assert(!list_dispatch(list,iface));
    iface[0x132]=1;
    assert(!list_dispatch(list,iface));
    klass[0x12a]=2;
    store(klass,0xb0,pairs);
    store(pairs,16,iface);
    pairs[24]=2;
    assert(!list_dispatch(list,iface));
    store(klass,0x158,base+0x6dc9a10);
    assert(list_dispatch(list,iface));
    pairs[27]=128;
    assert(!list_dispatch(list,iface));
    pairs[27]=0;
    store(klass,0x158,base+0x6dc9a11);
    assert(!list_dispatch(list,iface));
    observe(3,true,3,7,true);
    observe(3,true,2,3,false);
    observe(3,true,4,15,false);
    observe(3,true,3,5,false);
    observe(3,false,4,11,true);
    observe(3,false,3,7,false);
    observe(3,false,2,3,false);
    observe(1,false,4,14,true);
    assert(VirtualFree(base,0,MEM_RELEASE));
    puts("{\"list_checks\":true,\"shadow_sequences\":8}");
    return 0;
}
