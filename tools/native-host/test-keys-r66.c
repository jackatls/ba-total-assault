/* Exercise the diagnostic observer only. No simulation or timing here. */
#define BA_KEYS_SHADOW
#include "native-keys-r66.c"
#undef NDEBUG
#include <assert.h>
#include <stdio.h>

static void link_ref(unsigned char *p,unsigned off,Ref value) {
    memcpy(p+off,&value,sizeof value);
}

static unsigned calls;
static uint8_t sample(const void *context,Ref item,Ref method) {
    ++calls;
    return key_at(item,*method)==key_at(context,16);
}

static void test_kind(unsigned g) {
    unsigned char host[64]={0},list[32]={0},array[56]={0};
    unsigned char rows[3][160]={0},fields[3][128]={0},copy[128];
    unsigned char offset=g==STATUS?64:120;
    const Capture capture={.key=UINT64_C(0x180000008)};
    Args args={.match=sample,.context=&capture,.method=&offset};
    Check initial={.kind=g,.host=host,.key=capture.key,.expected=&args,
                   .actual=&args,.list=list,.size=3,.version=8,.mode=1};
    Counts *z=&counts[g];
    link_ref(host,g==STAT?56:16,list);
    link_ref(list,16,array);
    list[24]=array[24]=3;
    list[28]=8;
    for (unsigned i=0;i<3;i++) {
        link_ref(array,32+8*i,rows[i]);
        if (g!=STATUS) link_ref(rows[i],16,fields[i]);
    }
    rows[0][g==STATUS?152:32]=1;
    unsigned char *second=g==STATUS?rows[1]+16:fields[1];
    memcpy(second+offset,&capture.key,8);
    memcpy(copy,second,sizeof copy);
    Ref arg=g==STATUS?copy:second;
    Check c=initial;
    unsigned before=calls;
    assert(watch(&c,arg,&offset)==1 && c.accepted && c.cursor==2);
    assert(z->visited==2 && z->expired==1 && z->callbacks==1 && calls==before+1);
    c=initial;
    c.mode=0;
    assert(!watch(&c,g==STATUS?rows[0]+16:fields[0],&offset) && c.cursor==1);
    assert(watch(&c,arg,&offset) && c.cursor==2 && calls==before+3);
    assert(!z->mismatches);
    assert(!watch(&c,g==STATUS?rows[2]+16:fields[2],&offset));
    assert(z->mismatches==1);  /* another invocation after a successful hit */
    c=initial;
    if (g==STATUS) copy[127]^=1;
    assert(watch(&c,copy,&offset) && z->mismatches==2); /* by-value tail or reference identity */
    c=initial;
    list[28]++;
    assert(!next_item(&c) && z->mismatches==3);
    list[28]--;
    array[24]=1;
    assert(!next_item(&c) && z->mismatches==4);
    array[24]=3;
    link_ref(array,40,NULL);
    assert(!next_item(&c) && z->mismatches==5);
    list[24]=0;
    c.size=c.cursor=0;
    assert(!next_item(&c) && z->mismatches==5);
}

int main(void) {
    for (unsigned g=0;g<KINDS;g++) test_kind(g);
    Counts seen[KINDS];
    ba_keys_counts66(seen);
    for (unsigned g=0;g<KINDS;g++)
        assert(seen[g].mismatches==5 && counts[g].mismatches==0);
    printf("{\"families\":%u,\"forwarded\":%u,\"detected\":%u}\n",KINDS,calls,5u*KINDS);
    return 0;
}
