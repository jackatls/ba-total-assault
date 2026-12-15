/* Only checks the compiled expression guards. No battle results or timings. */
#ifdef TEST_PASSIVE75
#include <stdlib.h>
#define BA_PASSIVE_TRACE
#include "native-passive-r75.c"
#define execute eval75
#else
#include "native-conditions-r68.c"
#endif
#undef NDEBUG
#include <assert.h>
#include <stdio.h>

static void assign(P p,unsigned at,P value) {
    memcpy(p+at,&value,sizeof value);
}
static void put(P p,unsigned at,int32_t v) {
    memcpy(p+at,&v,sizeof v);
}
static uint8_t code[0x15c6e11],small[8],large[8];
static uint8_t binary[392],value[392],function[392],node[40],fn[40],literal[24];
static uint8_t args[32],id[32],lhs[32],rhs[32],target[8],meta[16];
static int visits,observed[8];

static void mock(P self,int key,P out,P method) {
    assert(self==target && method==meta && !out[24] && !ptr(out,16));
    observed[visits++]=key;
    assign(out,16,lhs);
    out[24]=1;
}

int main(void) {
    const uintptr_t scope[]={0,UINTPTR_MAX};
    assert(ba_bind_condition68(code,scope,small,large,mock));
    assert(!ba_bind_condition68(code,scope,small,large,mock));
    assign(binary,0x178,code+0x1235390);
    assign(function,0x178,code+0x1237380);
    assign(value,0x178,code+0x123ab80);
    assign(node,0,binary);
    assign(fn,0,function);
    assign(literal,0,value);
    assign(node,16,fn);
    assign(node,24,literal);
    assign(literal,16,rhs);
    assign(fn,16,id);
    assign(fn,24,args);
    assign(lhs,0,large);
    assign(rhs,0,small);
    put(id,24,25);
    put(node,32,LT);
    put(rhs,16,-2);
    int64_t number_left=-3;
    memcpy(lhs+16,&number_left,8);
    Plan p={.receiver=target,.method=meta,.logic=AND};
    assert(term(node,&p.left) && !p.left.reversed);
    assign(node,16,literal);
    assign(node,24,fn);
    put(id,24,28);
    assert(term(node,&p.right) && p.right.reversed);
    assert(!execute(&p) && visits==2 && observed[0]==25 && observed[1]==28);
    p.logic=OR;
    assert(execute(&p) && visits==3 && observed[2]==25);
    p.left.op=GT;
    p.logic=AND;
    assert(!execute(&p) && visits==4 && observed[3]==25);
    p.logic=OR;
    assert(!execute(&p) && visits==6 && observed[4]==25 && observed[5]==28);
    Term t;
    put(args,24,1);
    assert(!term(node,&t));
    put(args,24,0);
    put(id,24,29);
    assert(!term(node,&t));
    put(id,24,24);
    assert(!term(node,&t));
    put(id,24,28);
    assign(rhs,0,meta);
    assert(!term(node,&t));
    assign(rhs,0,small);
    put(node,32,8);
    assert(!term(node,&t));
    assert(!term(NULL,&t));
    int comparisons=0;
    for (int i=-1;i<=1;i++) {
        int truth[]={i!=0,i<=0,i>=0,i<0,i>0,i==0};
        for (int op=NE;op<=EQ;op++,comparisons++) assert(relation(op,i)==truth[op-NE]);
    }
#ifdef TEST_PASSIVE75
    uint8_t kind[320]={0};
    base=calloc(0xe1d5ca1,1);
    assert(base && live75() && !watch_ready75(NULL));
    base[0xe1d5ca0]=0x80;
    assert(!live75());
    base[0xe1d5ca0]=0;
    kind[0x132]=3;
    put(kind,0xe0,1);
    put(kind,0xf8,40);
    assert(!watch_ready75(kind));
    assign(base,0xdd5ccb0,kind);
    assert(watch_ready75(kind));
    kind[0x132]=1;
    assert(!watch_ready75(kind));
    kind[0x132]=3;
    kind[0x133]=2;
    assert(!watch_ready75(kind));
    kind[0x133]=0;
    put(kind,0xf8,48);
    assert(!watch_ready75(kind));
    put(kind,0xf8,40);
    put(kind,0xe0,0);
    assert(!watch_ready75(kind));
    put(kind,0xe0,1);
    first75=1;
    assert(ba_watch75(kind)==1);
    uint64_t counters[N75];
    assert(ba_counts75(counters,N75-1)==-1 && ba_counts75(counters,N75)==0);
    assert(counters[WATCH]==1 && counters[LOCAL]==1 && !counters[KEEP]);
    assert(counters[READS]==6 && counters[SKIP]==2);
    assert(ba_counts75(counters,N75)==0 && !counters[LOCAL] && !counters[READS]);
    free(base);
    puts("R75 passive counters, constructor layout and observer guard passed");
#endif
    printf("{\"comparisons\":%d,\"calls\":%d,\"rejections\":6}\n",comparisons,visits);
    return 0;
}
