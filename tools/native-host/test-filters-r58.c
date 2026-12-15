/* Boundary checks for the pure predicate helpers. Never used for timing. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include "native-filters-r58.c"
#ifdef NDEBUG
#error build with assertions enabled
#endif

static uint8_t filter[0xc0],candidate[8],host[0x140],meta[N][0x140],defaults[N][24];
static unsigned seen,order,deny,started;
static Ref holder[N],host_ref=host;

static void setptr(uint8_t *p,Ref value) { memcpy(p,&value,sizeof(value)); }
static void setnum(uint8_t *p,uint32_t value) { memcpy(p,&value,4); }

static void start(Ref arg) {
    assert(arg==host);
    host[0xe0]=1;
    ++started;
}

static uint8_t check(unsigned j,Ref self,Ref entity,uintptr_t param) {
    Ref arg=filter+rules[j].offset;
    unsigned size=rules[j].size;
    assert(self==host && entity==candidate && u32(self+0xe0));
    assert(order<=j && j<N);
    order=j+1;
    seen|=1u<<j;
    if (size<=8) assert(param==(size==4 ? u32(arg) : u64(arg)));
    else {
        assert(!(param&15) && !memcmp((Ref)param,arg,size));
        ((uint8_t*)param)[0]^=1;
        assert(((Ref)param)[0]!=arg[0]);
    }
    return j!=deny;
}
#define MOCK(j) static uint8_t f##j(Ref h,Ref e,uintptr_t p){ return check(j,h,e,p); }
MOCK(0) MOCK(1) MOCK(2) MOCK(3) MOCK(4) MOCK(5)
MOCK(6) MOCK(7) MOCK(8) MOCK(9) MOCK(10)

static unsigned runs;
static void run(unsigned mask,unsigned fail) {
    uint8_t saved[sizeof(filter)];
    memcpy(saved,filter,sizeof(filter));
    seen=order=0;
    deny=fail;
    assert(ba_filters58(candidate,filter)==(fail==N));
    assert(!memcmp(saved,filter,sizeof(filter)));
    assert(seen==(mask&((1u<<(fail+1))-1)));
    ++runs;
}

int main(void) {
    Check table[N]={f0,f1,f2,f3,f4,f5,f6,f7,f8,f9,f10};
    uint8_t *arena=calloc(1,0xde47000);
    assert(arena && !ba_bind_filters58(NULL) && ba_bind_filters58(arena) && !ba_bind_filters58(arena));
    initialize=start;
    finder=&host_ref;
    for (unsigned i=0;i<N;i++) {
        calls[i]=table[i];
        classes[i]=&holder[i];
        holder[i]=meta[i];
        meta[i][0xe0]=1;
        setptr(meta[i]+0xb8,defaults[i]);
    }
    run((1u<<N)-1,N);
    assert(started==1);
    run(0,N);
    /* All mixtures of active and default filters, including every first failure. */
    for (unsigned mask=1;mask<(1u<<N);mask++) {
        for (unsigned i=0;i<N;i++)
            filter[rules[i].offset+(rules[i].kind==LIST_MODE?8:0)]=(mask>>i)&1;
        run(mask,N);
        for (unsigned j=0;j<N;j++) if ((mask>>j)&1) run(mask,j);
    }
    memset(filter,0,sizeof(filter));
    defaults[0][7]=1;
    defaults[4][16]=1;
    meta[1][0xe0]=0;
    setptr(meta[2]+0xb8,NULL);
    holder[3]=NULL;
    run(31,N);
    defaults[0][7]=defaults[4][16]=0;
    meta[1][0xe0]=1;
    setptr(meta[2]+0xb8,defaults[2]);
    holder[3]=meta[3];
    run(0,N);
    _Alignas(8) uint8_t method[64]={0},context[8]={0},type[0x140]={0},pairs[16]={0};
    uint8_t list[32]={0},klass[0x160]={0},vector[0x160]={0},array[32]={0};
    unsigned j=7,bit=1u<<7;
    uint8_t *field=filter+rules[j].offset+8;
    setptr(list,klass);
    setptr(field,list);
    run(bit,j); /* unresolved generic method */
    setptr(arena+empty_method[j],method);
    setptr(method+0x38,context);
    setptr(context,type);
    setptr(pairs,type);
    setnum(pairs+8,1);
    klass[0x12a]=1;
    setptr(klass+0xb0,pairs);
    setptr(klass+0x148,arena+0x4a9000);
    run(bit,j); /* uninitialized interface */
    type[0x132]=1;
    run(bit,j); /* unknown count getter */
    setnum(arena+0x4a9000,0xc318418b);
    run(0,N);
    setnum(list+24,2);
    run(bit,j);
    setptr(field,NULL);
    setptr(defaults[j]+8,list);
    run(bit,j);
    setnum(list+24,0);
    run(0,N);
    setptr(array,vector);
    setptr(field,array);
    memcpy(vector,klass,sizeof(vector));
    setptr(vector+0x148,arena+0x9e8f2c0);
    vector[0x12e]=2;
    run(bit,j);
    vector[0x12e]=1;
    setptr(array+16,pairs);
    run(bit,j);
    setptr(array+16,NULL);
    run(0,N);
    setnum(array+24,1);
    run(bit,j);
    setnum(array+24,0);
    run(0,N);
    setptr(array+16,pairs);
    run(bit,j);
    free(arena);
    printf("{\"masks\":%u,\"calls\":%u,\"initializers\":%u}\n",1u<<N,runs,started);
    return 0;
}
