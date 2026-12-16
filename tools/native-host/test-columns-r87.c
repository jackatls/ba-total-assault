/* Layout and rollback unit tests only. No game data or simulated scores. */
#undef NDEBUG
#include <assert.h>
#define BA_STEP_TIMERS
#define BA_CHAINS77
#define BA_MARKS86
#define BA_COLUMNS87
#include "native-steps-r54.c"

static _Alignas(8) Byte stub[0xe21d5b0+32768*8];
static Byte phase87,wait87,kind87,yield87,method87,invoke87;
static uintptr_t scope87[2];
static struct {
    Byte items[64],entry[4][32],iter[4][80],value[4][24],del[4][120],owner[4][160];
} data87,saved87;

static void put(Byte *p,size_t off,Byte *v) {
    memcpy(p+off,&v,sizeof v);
}
static void initial(unsigned offset) {
    image=stub;
    window77=scope87;
    memset(&data87,0,sizeof data87);
    memset(stub+0xe21d5b0,255,32768*8);
    *plan77(&kind87)=(Timer77){&kind87,&yield87,NULL,&method87,&invoke87,&phase87,&wait87,offset};
    for (unsigned i=0;i<4;++i) {
        put(data87.items,32+8*i,data87.entry[i]);
        put(data87.entry[i],16,data87.iter[i]);
        put(data87.iter[i],0,&kind87);
        store_word(data87.iter[i],16,2);
        put(data87.iter[i],24,data87.value[i]);
        put(data87.iter[i],64,data87.value[i]);
        put(data87.value[i],0,&yield87);
        store_word(data87.value[i],16,i);
        put(data87.iter[i],32,data87.del[i]);
        put(data87.iter[i],40,data87.owner[i]);
        store_word(data87.iter[i],48,10);
        store_word(data87.owner[i],offset,i);
        put(data87.del[i],24,&invoke87);
        put(data87.del[i],40,&method87);
        put(data87.del[i],64,data87.owner[i]);
    }
}
static bool attempt(void) {
    return block87(data87.items,3,&phase87,&wait87);
}
static void veto(void) {
    saved87=data87;
    assert(!attempt());
    assert(!memcmp(&saved87,&data87,sizeof data87));
}
int main(void) {
    for (unsigned k=0;k<2;++k) {
        unsigned off=k?144:24;
        initial(off);
        assert(ba_mode86(0)==0);
        veto();
        assert(ba_mode86(1)==1);
        scope87[1]=1;
        assert(ba_mode86(0)==-1);
        scope87[1]=0;
        assert(attempt());
        for (unsigned j=0;j<4;j++) {
            assert(word_at(data87.owner[j],off)==j+1);
            assert(word_at(data87.entry[j],24)==j-1u);
            assert(word_at(data87.iter[j],16)==2);
            assert(pointer_at(data87.iter[j],24)==data87.value[j]);
        }
        initial(off);
        store_word(data87.owner[0],off,INT32_MAX);
        assert(attempt() && word_at(data87.owner[0],off)==0x80000000u);
        for (unsigned j=0;j<4;j++) {
            initial(off);
            store_word(data87.iter[j],48,j+1);
            veto();
            initial(off);
            store_word(data87.entry[j],24,1);
            veto();
            initial(off);
            put(data87.iter[j],64,NULL);
            veto();
            initial(off);
            put(data87.del[j],104,data87.del[0]);
            veto();
        }
        initial(off);
        put(data87.iter[0],40,data87.owner[3]);
        put(data87.del[0],64,data87.owner[3]);
        veto();
        initial(off);
        put(data87.items,32,data87.entry[2]);
        veto();
        initial(off);
        memset(stub+0xe21d5b0,0,32768*8);
        veto();
        initial(off);
        assert(ba_mode86(2)==-1);
    }
    return 0;
}
