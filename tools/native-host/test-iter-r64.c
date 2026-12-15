/* Local guard tests only. They never contribute to battle timing or scores. */
#include "native-iter-r64.c"
#undef NDEBUG
#include <assert.h>
#include <stdio.h>
static unsigned misses,marks;
static Ref marker;
static void barrier(void *slot,Ref v) {
    assert(*(Ref*)slot==v);
    ++marks;
}
static Ref other(Ref list,uint32_t i,Ref method) {
    (void)list; (void)i; (void)method;
    ++misses;
    return marker;
}
static Cursor *other_begin(Cursor *out,Ref list,Ref method) {
    (void)out; (void)list; (void)method;
    ++misses;
    return NULL;
}
static uint8_t other_next(Cursor *it,Ref method) {
    (void)it; (void)method;
    ++misses;
    return 3;
}
#define PTR(p,n,v) (*(Ref*)((p)+(n))=(v))
#define NUM(p,n,v) (*(uint32_t*)((p)+(n))=(v))
int main(void) {
    volatile uintptr_t bounds[2]={0,0};
    _Alignas(8) uint8_t list[32]={0},a[48]={0},method[40]={0},klass[312]={0},ctx[288]={0};
    Cursor it={0};
    marker=klass;
    PTR(list,16,a); NUM(list,24,2); NUM(list,28,91);
    NUM(a,24,2); PTR(a,32,method);
    PTR(method,32,klass); PTR(klass,192,ctx);
    assert(ba_bind_iter64(other,other_begin,other_next,barrier,bounds));
    assert(!ba_bind_iter64(other,other_begin,other_next,barrier,bounds));
    assert(ba_item64(list,0,method)==marker);
    assert(!ba_begin64(&it,list,method));
    assert(ba_next64(&it,method)==3);
    bounds[1]=UINTPTR_MAX;
    assert(!ba_begin64(&it,list,method)); /* uninitialized context */
    PTR(ctx,280,method);
    assert(!ba_begin64(&it,NULL,method));
    assert(ba_begin64(&it,list,method)==&it && it.version==91 && !it.index && !it.current);
    assert(ba_item64(list,0,method)==method && ba_item64(list,1,method)==NULL);
    assert(ba_item64(list,2,method)==marker && ba_item64(list,UINT32_MAX,method)==marker);
    assert(ba_item64(NULL,0,method)==marker);
    NUM(list,28,92);
    assert(ba_next64(&it,method)==3 && !it.current && !it.index);
    NUM(list,28,91); PTR(list,16,NULL);
    assert(ba_item64(list,0,method)==marker && ba_next64(&it,method)==3);
    PTR(list,16,a); NUM(a,24,0);
    assert(ba_item64(list,0,method)==marker && ba_next64(&it,method)==3);
    NUM(a,24,2);
    assert(ba_next64(&it,method)==1 && it.current==method && it.index==1);
    assert(ba_next64(&it,method)==1 && it.current==NULL && it.index==2);
    assert(ba_next64(&it,method)==3 && it.index==2);
    klass[0x132]=1;
    assert(!ba_next64(&it,method) && it.index==3);
    assert(!ba_next64(&it,method) && it.index==3);
    assert(misses==14 && marks==3);
    printf("{\"fallback\":%u,\"barriers\":%u}\n",misses,marks);
    return 0;
}
