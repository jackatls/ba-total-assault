/* Standalone effect-template lookup. The selected processor and its list stay
 * live. No entity, list, delegate or query result is saved between calls. */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

enum Processor { STAT, DOT, STATUS, IMMUNE, NUM_TYPES };
enum Result { ABSENT, PRESENT, NEED_PREDICATE, FALLBACK };
typedef const uint8_t *Ref;
typedef uint8_t (*Query)(Ref, uint64_t, uint8_t, Ref);
typedef uint8_t (*DotMatch)(Ref, uint64_t, Ref);

static Query original[NUM_TYPES];
static DotMatch dot_match;
/* 0 before the first successful original query, 1 after the query wrapper
 * initialized, 2 after the original predicate was reached as well. */
static unsigned char ready[NUM_TYPES];

#ifdef BA_TEMPLATES_CHECK
enum Field { BYPASS, CHECKED, HIT, EMPTY, VISITED, EXCLUDED, MISS, WRONG, N_FIELDS };
static uint64_t counts[NUM_TYPES][N_FIELDS];
#define INC(k,f) (++counts[k][f])
__declspec(dllexport) void ba_templates_check52(uint64_t *out) {
    memcpy(out, counts, sizeof(counts));
    memset(counts, 0, sizeof(counts));
}
#else
#define INC(k,f) ((void)0)
#endif

static inline Ref load_ref(Ref row, size_t offset) {
    Ref result;
    memcpy(&result, row+offset, sizeof(result));
    return result;
}
static inline int32_t load_int(Ref row, size_t offset) {
    int32_t result;
    memcpy(&result, row+offset, sizeof(result));
    return result;
}
static inline uint64_t load_hash(Ref row, size_t offset) {
    uint64_t result;
    memcpy(&result, row+offset, sizeof(result));
    return result;
}

static inline enum Result scan(enum Processor kind, Ref processor, uint64_t wanted,
                               uint8_t skip_expired, bool initialized) {
    if (!processor) return FALLBACK;
    Ref list=load_ref(processor, kind==STAT ? 0x38 : 0x10);
    if (!list) return FALLBACK;
    const int32_t n=load_int(list,0x18);
    if (!n) {
        INC(kind,EMPTY);
        return ABSENT;
    }
    Ref values=load_ref(list,0x10);
    if (n<0 || !values || n>load_int(values,0x18)) return FALLBACK;
    for (int32_t i=0;i<n;i++) {
        Ref holder=load_ref(values,0x20+(size_t)i*sizeof(Ref));
        if (!holder) return FALLBACK;
        INC(kind,VISITED);
        if (skip_expired && holder[kind==STATUS ? 0x98 : 0x20]) {
            INC(kind,EXCLUDED);
            continue;
        }
        if (!initialized) return NEED_PREDICATE;
        if (kind==STATUS) {
            /* StatusResult is a value embedded in its holder. */
            if (load_hash(holder,0x50)==wanted) return PRESENT;
        } else {
            Ref value=load_ref(holder,0x10);
            if (!value) return FALLBACK;
            if (kind==DOT) {
                /* A DotAbility can represent several templates. Preserve the
                 * native set membership operation including its comparer. */
                if (dot_match(value,wanted,NULL)) return PRESENT;
            } else if (load_hash(value,0x78)==wanted) {
                return PRESENT;
            }
        }
    }
    return ABSENT;
}

#ifdef BA_TEMPLATES_CROSSOVER
static unsigned use_typed;
__declspec(dllexport) unsigned ba_templates_control52(unsigned enabled) {
    use_typed=enabled;
    return use_typed;
}
#endif

static inline uint8_t run_query(enum Processor k, Ref proc, uint64_t key, uint8_t skip, Ref method) {
#ifdef BA_TEMPLATES_CROSSOVER
    if (!use_typed) return original[k](proc,key,skip,method);
#endif
    enum Result result=scan(k,proc,key,skip,ready[k]==2);
    if (!ready[k] || result>=NEED_PREDICATE) {
        INC(k,BYPASS);
        uint8_t answer=original[k](proc,key,skip,method);
        if (result==NEED_PREDICATE) ready[k]=2;
        else if (!ready[k] && result!=FALLBACK) ready[k]=1;
        return answer;
    }
#ifdef BA_TEMPLATES_CHECK
    uint8_t reference=original[k](proc,key,skip,method);
    INC(k,CHECKED);
    if (result==PRESENT) INC(k,HIT);
    else INC(k,MISS);
    if (reference!=(uint8_t)result) INC(k,WRONG);
    return reference;
#else
    return (uint8_t)result;
#endif
}

#define EXPORT_QUERY(name,kind) \
    __declspec(dllexport) uint8_t ba_template_##name##52(Ref self,uint64_t key,uint8_t skip,Ref method) { \
        return run_query(kind,self,key,skip,method); \
    }
EXPORT_QUERY(stat,STAT)
EXPORT_QUERY(dot,DOT)
EXPORT_QUERY(status,STATUS)
EXPORT_QUERY(immune,IMMUNE)

__declspec(dllexport) int ba_bind_templates52(const Query *defaults,DotMatch match) {
    if (dot_match || !defaults || !match) return 0;
    for (unsigned i=0;i<NUM_TYPES;i++) if (!defaults[i]) return 0;
    memcpy(original,defaults,sizeof(original));
    dot_match=match;
    return 1;
}

#ifdef BA_TEMPLATES_TEST
#undef NDEBUG
#include <assert.h>
static void link_at(uint8_t *p, size_t at, Ref value) {
    memcpy(p+at,&value,sizeof(value));
}
static void store_hash(uint8_t *p, size_t at, uint64_t value) {
    memcpy(p+at,&value,8);
}
static uint8_t member(Ref p, uint64_t key, Ref unused) {
    (void)unused;
    return load_hash(p,0x40)==key || load_hash(p,0x48)==key;
}
static uint64_t state=5321;
static uint64_t next(void) {
    state^=state<<13; state^=state>>7; state^=state<<17;
    return state;
}
int main(void) {
    uint8_t processor[64]={0}, list[32]={0}, array[32+16*8]={0};
    uint8_t holder[16][192]={0}, effect[16][144]={0};
    link_at(processor,16,list);
    link_at(processor,56,list);
    link_at(list,16,array);
    store_hash(array,24,16);
    dot_match=member;
    for (unsigned k=0;k<NUM_TYPES;k++) {
        for (int j=0;j<25000;j++) {
            unsigned n=next()%17;
            store_hash(list,24,n);
            bool skip=next()%2, want=false;
            uint64_t key=next();
            for(unsigned i=0;i<n;i++) {
                bool expired=next()%2;
                uint64_t id=next()%3 ? next() : key;
                uint64_t extra=next()%4 ? next() : key;
                link_at(array,32+8*i,holder[i]);
                link_at(holder[i],16,effect[i]);
                holder[i][k==STATUS?0x98:0x20]=expired;
                store_hash(holder[i],0x50,id);
                store_hash(effect[i],0x78,id);
                store_hash(effect[i],0x40,id);
                store_hash(effect[i],0x48,extra);
                if (!(skip && expired) && (id==key || (k==DOT && extra==key))) want=true;
            }
            assert(scan(k,processor,key,skip,true)==(want?PRESENT:ABSENT));
        }
        store_hash(list,24,17);
        assert(scan(k,processor,1,0,true)==FALLBACK);
        store_hash(list,24,2);
        link_at(array,32,holder[0]);
        link_at(array,40,NULL);
        link_at(holder[0],16,effect[0]);
        store_hash(holder[0],0x50,42);
        store_hash(effect[0],0x78,42);
        store_hash(effect[0],0x40,42);
        store_hash(effect[0],0x48,43);
        assert(scan(k,processor,42,0,false)==NEED_PREDICATE);
        assert(scan(k,processor,42,0,true)==PRESENT);
        assert(scan(k,processor,44,0,true)==FALLBACK);
        assert(scan(k,NULL,42,0,true)==FALLBACK);
    }
}
#endif
