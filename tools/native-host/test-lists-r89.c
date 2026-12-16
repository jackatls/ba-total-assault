/* ABI, aliasing and callback boundaries only; no battle numbers produced. */
#include "native-lists-r89.c"
#undef NDEBUG
#include <assert.h>

static uintptr_t limits[2]={1,UINTPTR_MAX};
static unsigned char list[48],small[32+8],large[32+8*5];
static unsigned char other[32+8*5],method[48],type[320],ctx[320],empty_item[8];
static unsigned char pred[16],f[24],g[24],first[8],second[8],third[8];
static unsigned visits,slow;
static void link89(B89 p,size_t off,B89 v) { memcpy(p+off,&v,8); }

static void capacity(B89 l,uint32_t n,B89 m) {
    assert(l==list && n==2 && get89(l,24)==1 && get89(l,28)==2 && m==g);
    assert(ref89(l,16)==small);
    link89(large,32,ref89(small,32));
    link89(l,16,large);
}
static uint8_t move_slow(Cursor89 *it,B89 m) {
    assert(it->src==list && m==method);
    ++slow;
    return 0;
}
static B89 item_slow(B89 l,uint32_t i,B89 m) {
    assert(l==list && m==method);
    ++slow;
    return i?first:NULL;
}
static uint8_t change_item(B89 p,B89 v,B89 m) {
    assert(p==pred && v==second && m==f);
    visits++;
    link89(list,16,other);
    return 1;
}
static uint8_t changes(B89 p,B89 v,B89 m) {
    assert(p==pred && v==(visits?third:second) && m==f);
    if (++visits==1) link89(list,16,other);
    return visits==1;
}
static uint8_t no_hit(B89 p,B89 v,B89 m) {
    assert(p==pred && v && m==f);
    ++visits;
    return 0;
}
static void apply(B89 p,B89 v,B89 m) {
    assert(p==pred && v && m==f);
    ++visits;
}
int main(void) {
    /* Reserve only an address range and commit the one test page. The
     * enable bit stays zero. Real marking is exercised in the worker. */
    B89 area=VirtualAlloc(NULL,0xe47a000,MEM_RESERVE,PAGE_NOACCESS);
    assert(area && VirtualAlloc(area+0xe479000,4096,MEM_COMMIT,PAGE_READWRITE));
    B89 slots[OPS89];
    for (int i=0;i<OPS89;i++) slots[i]=NULL;
    assert(!ba_bind89(area,limits,slots,OPS89));
    base89=area;
    bounds89=limits;
    orig89[MOVE]=(B89)move_slow;
    orig89[ITEM]=(B89)item_slow;
    link89(method,32,type);
    type[0x132]=1;
    put89(type,0xe0,1);
    link89(type,0xc0,ctx);
    link89(type,0xb8,empty_item);
    link89(empty_item,0,small);
    link89(ctx,0,type);
    link89(ctx,0x58,method);
    link89(method,8,(B89)ba_grow89);
    link89(ctx,0x60,g);
    link89(g,8,(B89)capacity);
    put89(small,24,1);
    put89(large,24,5);
    put89(other,24,5);
    ba_init89(list,method);
    assert(ref89(list,16)==small);
    ba_add89(list,first,method);
    Cursor89 it={0};
    assert(ba_open89(&it,list,method)==(B89)&it && it.version==1);
    ba_add89(list,second,method);
    assert(!ba_move89(&it,method) && slow==1 && it.index==0);
    assert(ref89(list,16)==large && get89(list,28)==2 && get89(list,24)==2);
    assert(ba_item89(list,1,method)==second && ba_item89(list,0,method)==first);
    ba_open89(&it,list,method);
    assert(ba_move89(&it,method) && it.value==first);
    link89(large,40,third);
    assert(ba_move89(&it,method) && it.value==third);
    type[0x132]=0;
    assert(!ba_move89(&it,method) && slow==2 && it.index==2);
    type[0x132]=1;
    assert(!ba_move89(&it,method) && it.index==3 && it.value==NULL);
    assert(ba_item89(list,UINT32_MAX,method)==first && slow==3);
    limits[1]=0;
    assert(!ba_item89(list,0,method) && slow==4);
    limits[1]=UINTPTR_MAX;
    put89(list,28,UINT32_MAX);
    ba_set89(list,0,second,method);
    assert(get89(list,28)==0 && ref89(large,32)==second);
    link89(ctx,0xd8,f);
    link89(ctx,0x108,f);
    link89(f,8,(B89)change_item);
    link89(other,32,first);
    link89(other,40,third);
    assert(ba_find89(list,pred,method)==first && visits==1);
    link89(list,16,large);
    link89(f,8,(B89)changes);
    visits=0;
    assert(!ba_every89(list,pred,method) && visits==2);
    link89(f,8,(B89)no_hit);
    assert(!ba_remove89(list,pred,method) && visits==4 && get89(list,28)==0);
    link89(f,8,(B89)apply);
    ba_apply89(list,pred,method);
    assert(visits==6);
    ba_drop89(list,1,method);
    assert(get89(list,24)==1 && get89(list,28)==1 && !ref89(other,40));
    assert(VirtualFree(area,0,MEM_RELEASE));
    return 0;
}
