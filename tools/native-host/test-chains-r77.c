/* R77 guard boundaries only, no battle outputs or timing assertions. */
#include <assert.h>
#define BA_STEP_TIMERS
#define BA_CHAINS77
#include "native-steps-r54.c"

static void put77(Byte *p,unsigned off,Byte *q) { memcpy(p+off,&q,sizeof q); }
static Byte region[0xe1d5ca1];

int main(void) {
    uintptr_t bounds[2]={0};
    assert(!ba_bind_chains77(bounds));
    assert(ba_bind_timers69(region));
    assert(!ba_bind_chains77(NULL));
    assert(ba_bind_chains77(bounds) && !ba_bind_chains77(bounds));
    assert(!ba_bind_steps54_v2(region,region+1,region+2));
    assert(ba_bind_steps54_v2(region,region+1,region+8));
    assert(!active77());
    assert(ba_chain_mode77(-1)==-1 && ba_chain_mode77(0)==0);
    bounds[1]=UINTPTR_MAX;
    assert(!active77() && ba_chain_mode77(1)==-1);
    bounds[1]=0;
    assert(ba_chain_mode77(1)==1);
    bounds[1]=UINTPTR_MAX;
    assert(active77());
    region[0xe1d5ca0]=0x80;
    assert(!active77());
    region[0xe1d5ca0]=0;

    Byte mgr[24]={0},list[32]={0},items[64]={0},entries[3][32]={{0}};
    Byte iter[80]={0},yield[24]={0},type[CAP77*64+8]={0},klass[8]={0};
    Byte phase[8]={0},wait[8]={0},methods[32]={0},del[120]={0},owner[160]={0};
    put77(mgr,16,list);
    put77(list,16,items);
    store_word(list,24,3);
    store_word(items,24,3);
    for (int i=0;i<3;++i) {
        put77(items,32+i*8,entries[i]);
        put77(entries[i],16,iter);
        store_word(entries[i],24,3);
    }
    put77(iter,0,type);
    put77(iter,24,yield);
    put77(iter,32,del);
    put77(iter,40,owner);
    put77(iter,64,yield);
    put77(del,64,owner);
    put77(yield,0,klass);
    put77(methods,0,image+0x995ad60);
    store_word(iter,16,2);
    assert(chain77(mgr,2,true,phase,wait)==2);
    learn77(iter,methods,yield,phase,wait);
    assert(chain77(mgr,2,false,phase,wait)==-1);
    assert(word_at(entries[2],24)==3);
    assert(chain77(mgr,2,true,wait,phase)==2);
    assert(chain77(mgr,3,true,phase,wait)==3);
    store_word(items,24,1);
    assert(chain77(mgr,2,true,phase,wait)==2);
    store_word(items,24,3);
    put77(entries[1],16,NULL);
    assert(chain77(mgr,2,true,phase,wait)==1);
    assert(word_at(entries[2],24)==2);
    assert(word_at(entries[0],24)==3);
    put77(entries[1],16,iter);
    /* A new owner list is read after any interruption. */
    put77(mgr,16,NULL);
    assert(chain77(mgr,1,true,phase,wait)==1);
    put77(mgr,16,list);
    put77(iter,0,type+CAP77*64);
    assert(plan77(type)==plan77(pointer_at(iter,0)));
    assert(chain77(mgr,1,true,phase,wait)==1);
    put77(iter,0,type);
    put77(yield,0,phase);
    assert(chain77(mgr,1,true,phase,wait)==1);
    put77(yield,0,klass);
    assert(chain77(mgr,1,true,phase,wait)==-1);
    assert(word_at(entries[0],24)==2 && word_at(entries[1],24)==2);
    /* Expiration and signed overflow must not perform a partial increment. */
    store_word(entries[1],24,0);
    store_word(owner,24,41);
    store_word(iter,48,42);
    assert(chain77(mgr,1,true,phase,wait)==1);
    assert(word_at(owner,24)==41 && word_at(iter,16)==2);
    store_word(owner,24,UINT32_MAX);
    store_word(iter,48,0);
    assert(chain77(mgr,1,true,phase,wait)==1);
    assert(word_at(owner,24)==UINT32_MAX);
    store_word(iter,48,17);
    put77(del,104,phase);
    assert(chain77(mgr,1,true,phase,wait)==1);
    put77(del,104,NULL);
    put77(del,40,phase);
    assert(chain77(mgr,1,true,phase,wait)==1);
    put77(del,40,NULL);
    put77(iter,64,NULL);
    assert(chain77(mgr,1,true,phase,wait)==1);
    put77(iter,64,yield);
    put77(methods,0,image+0x995af60);
    learn77(iter,methods,yield,phase,wait);
    store_word(owner,144,16);
    assert(chain77(mgr,1,true,phase,wait)==1);
    assert(word_at(owner,144)==16 && word_at(iter,16)==2);
    return 0;
}
