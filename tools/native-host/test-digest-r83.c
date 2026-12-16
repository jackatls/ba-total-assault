/* Boundary tests. No simulated battle data or timing. */
#include "native-digest-r83.c"
#undef NDEBUG
#include <assert.h>
#ifdef NDEBUG
#error "Enable assertions"
#endif

static uint8_t klass[64],type83[32],slots[0x218],managed[256];
static unsigned native_calls;
static const uint8_t *get_name(const uint8_t *t,const void *m) {
    assert(t==type83 && m==slots);
    return managed;
}
static const uint8_t *other_name(const uint8_t *t,const void *m) {
    assert(t==type83 && m==slots);
    return NULL;
}
static uint32_t digest(const uint8_t *s,const void *m) {
    ++native_calls;
    assert(!m);
    if (!s) return 0;
    uint32_t n,ret=17;
    memcpy(&n,s+16,4);
    for(uint32_t i=0;i<2*n;i++) ret=31u*ret+s[20+i];
    return ret;
}
static void put(uint8_t *at,const void *v) { memcpy(at,&v,sizeof(v)); }
static void set_name(const char *p) {
    uint32_t n=(uint32_t)strlen(p);
    assert(n<=MAX83);
    memset(managed,0,sizeof(managed));
    memcpy(managed+16,&n,4);
    for (uint32_t i=0;i<n;i++) managed[20+2*i]=(uint8_t)p[i];
    put(klass+16,p);
}
static uint32_t read_event(void) { return ba_event_digest83(type83,klass); }

int main(void) {
    uint64_t result[LEN83],hash_stats[8];
    put(type83,slots);
    put(type83+16,klass+32);
    put(slots+0x208,(const void *)get_name);
    put(slots+0x210,slots);
    klass[0x2a]=0x12;
    assert(ba_digest_bind83(NULL,digest)==-1);
    int shadowing=ba_digest_bind83(get_name,digest);
    assert(shadowing>=0 && ba_digest_bind83(get_name,digest)==-1);
    set_name("First");
    assert(ba_digest_begin83());
    uint32_t a=read_event();
    assert(native_calls==1 && !counts83[CALLS83]);
    assert(ba_hash_begin47(0) && !ba_digest_begin83() && !ba_digest_end83(result));
    assert(read_event()==a && read_event()==a && native_calls==2u+(unsigned)shadowing);
    /* Same bucket and length, the last byte differs. */
    set_name("Firsu");
    uint32_t b=read_event();
    assert(a!=b && read_event()==b);
    set_name("First");
    assert(read_event()==a && counts83[FILLS83]==3 && counts83[HITS83]==2);
    klass[0x2a]=0x15; assert(read_event()==a);
    klass[0x2a]=0x12; klass[0x2b]=0x20; assert(read_event()==a);
    klass[0x2b]=0;
    put(type83+16,klass+24); assert(read_event()==a);
    put(type83+16,klass+32);
    put(slots+0x208,(const void *)other_name); assert(!read_event());
    put(slots+0x208,(const void *)get_name);
    set_name("Test"); managed[21]=3; read_event();
    set_name("\xc3\xa9"); read_event();
    set_name(""); read_event();
    char buf[MAX83+1];
    memset(buf,'a',MAX83); buf[MAX83]=0;
    set_name(buf); read_event();
    assert(counts83[BYPASS83]==8);
    buf[MAX83-1]=0; set_name(buf);
    uint32_t long_name=read_event(); assert(read_event()==long_name);
    ba_hash_end47(hash_stats);
    assert(ba_digest_end83(result));
    assert(result[CALLS83]==15 && result[HITS83]==3 && result[FILLS83]==4);
    assert(result[CHECKED83]==(shadowing?3:0) && !result[BAD83]);
    assert(ba_digest_begin83() && ba_hash_begin47(0));
    assert(read_event()==long_name && !counts83[HITS83]);
    if(shadowing) {
        /* Inject a changed native result to prove mismatch detection. */
        managed[20]++;
        assert(read_event()!=long_name && counts83[BAD83]==1);
    }
    ba_hash_end47(hash_stats);
    assert(ba_digest_end83(result));
    return 0;
}
