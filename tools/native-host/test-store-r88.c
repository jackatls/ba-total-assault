/* Deterministic boundary tests for the entity store. Not a battle benchmark. */
#undef NDEBUG
#include <assert.h>
#define BA_TRACE88
#define BA_HISTORY88
#include "native-store-r88.c"

typedef uint8_t Buf;
static Buf stub[0x8090300], dict[48], tree[48], tree_type[0x300];
static Buf node[3][48], object[4][0x190], type[0x800], config[0x1a0];
static uintptr_t scope[2];
static unsigned used,order[32];
static bool change;

static void put(Buf *base,size_t offset,Bytes *p) {
    memcpy(base+offset,&p,sizeof p);
}
static void callback(Bytes *e,Bytes *b,Bytes *m) {
    assert(e && b==dict && m==type && used<32);
    unsigned id=(unsigned)read_int(e,16);
    order[used++]=id;
    if (change && id==0) put(node[2],24,object[3]);
}
static void expire(Bytes *e,Bytes *b,Bytes *m) {
    assert(e==object[1] && b==dict && m==type);
    order[used++]=23;
    write88(e,0x17c,41);
}
static void update_item(Bytes *e,Bytes *b,Bytes *m) {
    assert(e==object[1] && b==dict && m==type);
    order[used++]=19;
    write88(e,0x17c,UINT32_MAX);
}
static void invoke_setup(size_t off,Update fn) {
    put(type,off,(Bytes *)fn);
    put(type,off+8,type);
}
static void traverse(void) {
    used=0;
    assert(!ba_live_entity_values(dict,NULL,dict,0));
    assert(used==3 && order[0]==0 && order[1]==1 && order[2]==(change?3u:2u));
}
int main(void) {
    ba_bind_entity_traversal(stub);
    assert(!ba_bind88(NULL,callback) && !ba_bind88(scope,NULL));
    assert(ba_bind88(scope,callback) && !ba_bind88(scope,callback));
    assert(ba_mode88(-1)==-1 && ba_mode88(3)==-1);
    put(dict,24,tree); put(dict,32,tree);
    put(tree,0,tree_type); put(tree,16,node[1]);
    put(tree_type,0x298,stub+0x8090210);
    write88(tree,32,3);
    put(node[1],32,node[0]); put(node[1],40,node[2]);
    for (unsigned i=0;i<4;++i) {
        put(object[i],0,type);
        write88(object[i],16,i);
        if (i<3) put(node[i],24,object[i]);
    }
    invoke_setup(0x1d8,callback);
    traverse(); /* outside R55 */
    assert(!stats[0][CALL88]);
    scope[0]=1; scope[1]=UINTPTR_MAX;
    assert(ba_mode88(1)==-1);
    traverse();
    traverse();
    assert(stats[0][BUILD88]==1 && stats[0][HIT88]==1);
    change=true;
    traverse(); /* first callback replaces third value at the same version */
    assert(stats[0][REPLACE88]==1);
    write88(tree,36,1);
    traverse();
    assert(stats[0][BUILD88]==2);
    /* Rotate to a different root with the same count. */
    put(tree,16,node[0]); put(node[0],40,node[1]); put(node[1],32,NULL);
    traverse();
    assert(stats[0][BUILD88]==3);
    tables[0].busy=true;
    traverse();
    assert(stats[0][SLOW88]==1 && tables[0].busy);
    tables[0].busy=false;
    Store88 temp;
    assert(!rebuild88(&temp,tree,node[0],1,2));
    assert(!rebuild88(&temp,tree,node[0],1,4));

    /* The actual item clock is re-read even on an identity hit. */
    put(object[1],0x138,config);
    write88(config,0x19c,8); write88(config,0x16c,32);
    uint32_t age=1;
    write88(object[1],0x17c,6);
    used=0;
    tick88(object[1],dict,5,0x12cca20,type,&age,true);
    assert(!used && age==7 && read_int(object[1],0x17c)==7 && stats[5][RESYNC88]==1);
    invoke_setup(0x7d8,callback); invoke_setup(0x7a8,callback);
    invoke_setup(0x7e8,update_item); invoke_setup(0x7c8,expire);
    age=8;
    item88(object[1],dict,&age);
    assert(used==4 && order[0]==1 && order[1]==1 && order[2]==19 && order[3]==23);
    assert(age==42 && read_int(object[1],0x17c)==42);
    object[1][0x14]=1;
    used=0;
    item88(object[1],dict,&age);
    assert(used==3 && order[0]==1 && order[1]==19 && order[2]==23);

    scope[0]=scope[1]=0;
    ba_end88();
    for (size_t i=0;i<sizeof tables;i++) assert(!((Buf *)tables)[i]);
    for (size_t i=0;i<sizeof history88;i++) assert(!((Buf *)history88)[i]);
    assert(ba_mode88(1)==1 && ba_mode88(2)==2);
    return 0;
}
