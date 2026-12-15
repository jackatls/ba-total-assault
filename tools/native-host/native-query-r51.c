/* Closed generic enum lookups for the verified standalone battle only.
 * Use the live IList and Dictionary storage. Keep no object across calls. */
#include "native-update.c"

typedef uint32_t (*side_fn)(const uint8_t *, uint32_t, uint32_t, const void *);
static side_fn original_side;
static contains_fn original_contains;
static const uint8_t *side_initialized;
static bool list_ready, side_ready;

#ifdef BA_QUERY_SHADOW
static uint64_t stats[8];
#define COUNT(i) (++stats[i])
__declspec(dllexport) void ba_query_shadow51(uint64_t *dst) {
    memcpy(dst, stats, sizeof(stats));
    memset(stats, 0, sizeof(stats));
}
#else
#define COUNT(i) ((void)0)
#endif

static inline bool list_match(const uint8_t *list, int32_t status, bool *found) {
    int32_t count = read_int(list, 0x18);
    if (count < 0) return false;
    *found = false;
    if (!count) return true;
    const uint8_t *values = read_pointer(list, 0x10);
    if (!values || count > read_int(values, 0x18)) return false;
    for (int32_t i=0; i<count; ++i) {
        if (read_int(values, 0x20 + (size_t)i*4) == status) {
            *found = true;
            break;
        }
    }
    return true;
}

static bool contains_status(const uint8_t *list, int32_t status, const void *method) {
    bool found;
    if (!list_ready || !list || !method || !list_match(list, status, &found)) {
        COUNT(0);
        bool result = original_contains(list, status, method);
        if (list && method && read_int(list, 0x18)>0) list_ready = true;
        return result;
    }
#ifdef BA_QUERY_SHADOW
    bool ref = original_contains(list, status, method);
    COUNT(1);
    if (found) COUNT(2);
    if (ref!=found) COUNT(3);
    return ref;
#else
    return found;
#endif
}

/* Dictionary<GroupTag, GroupTag>. Only the native, uncustomized comparer
 * has identity hashing with bit 31 cleared and integer equality. The value
 * for an absent key is zero only for the subsequent bit-intersection. */
static inline bool group_mask(const uint8_t *dict, uint32_t key, uint32_t *mask) {
    if (!dict || read_pointer(dict, 0x30)) return false;
    *mask = 0;
    const uint8_t *buckets = read_pointer(dict, 0x10);
    if (!buckets) return true;
    const uint8_t *entries = read_pointer(dict, 0x18);
    int32_t size = read_int(buckets, 0x18);
    if (!entries || size<=0 || read_int(entries, 0x18)!=size) return false;
    const uint32_t hash = key & UINT32_C(0x7fffffff);
    uint32_t index = (uint32_t)read_int(buckets, 0x20+4ull*(hash%(uint32_t)size))-1u;
    for (uint32_t seen=0; index!=UINT32_MAX; ++seen) {
        if (index>=(uint32_t)size || seen>=(uint32_t)size) return false;
        const uint8_t *entry=entries+0x20+16ull*index;
        if ((uint32_t)read_int(entry,0)==hash && (uint32_t)read_int(entry,8)==key) {
            *mask=(uint32_t)read_int(entry,12);
            return true;
        }
        index=(uint32_t)read_int(entry,4);
    }
    return true;
}

static bool query_side(const uint8_t *map, uint32_t key, uint32_t target, uint32_t *out) {
    uint32_t first,second;
    if (!map || !group_mask(read_pointer(map,0x10),key,&first) ||
        !group_mask(read_pointer(map,0x18),key,&second)) return false;
    uint32_t side = ((first&target) ? 6u : 0u) | ((second&target) ? 8u : 0u);
    *out = side ? side : 16u;
    return true;
}

__declspec(dllexport) uint32_t ba_live_side51(const uint8_t *map, uint32_t key,
                                             uint32_t target, const void *method) {
    uint32_t side;
    if (!side_ready || !*side_initialized || !query_side(map,key,target,&side)) {
        COUNT(4);
        uint32_t ref=original_side(map,key,target,method);
        side_ready = *side_initialized != 0;
        return ref;
    }
#ifdef BA_QUERY_SHADOW
    uint32_t ref = original_side(map,key,target,method);
    COUNT(5);
    if (side!=16) COUNT(6);
    if (ref!=side) COUNT(7);
    return ref;
#else
    return side;
#endif
}

__declspec(dllexport) int ba_bind_query51(side_fn side, const uint8_t *ready) {
    if (!side || !ready || !contains || original_contains) return 0;
    original_contains=contains;
    contains=contains_status;
    original_side=side;
    side_initialized=ready;
    return 1;
}

#ifdef BA_QUERY_TEST
#undef NDEBUG
#include <assert.h>
static uint32_t seed = 13;
static uint32_t next_value(void) {
    seed=seed*1664525u+1013904223u;
    return seed;
}
static void link_field(uint8_t *row, size_t offset, const void *value) {
    memcpy(row+offset,&value,sizeof(value));
}
static void store_field(uint8_t *row, size_t offset, uint32_t value) {
    memcpy(row+offset,&value,4);
}
int main(void) {
    uint8_t list[32]={0}, array[32+32*4]={0};
    uint8_t map[32]={0}, dict[2][64]={0}, buckets[2][32+4*17]={0}, rows[2][32+16*17]={0};
    link_field(list,16,array);
    store_field(array,24,32);
    for (int j=0;j<2;++j) {
        link_field(map,16+j*8,dict[j]);
        link_field(dict[j],16,buckets[j]);
        link_field(dict[j],24,rows[j]);
        store_field(buckets[j],24,17);
        store_field(rows[j],24,17);
    }
    uint32_t out;
    bool found;
    for (int i=0;i<100000;++i) {
        uint32_t n=(next_value()>>3)%33, key=next_value(), target=next_value();
        store_field(list,24,n);
        for (unsigned k=0;k<n;++k) store_field(array,32+4*k,next_value());
        bool insert=n && (next_value()&8u);
        if (insert) store_field(array,32+4*(next_value()%n),key);
        assert(list_match(list,(int32_t)key,&found) && found==insert);
        uint32_t want=0;
        for (int j=0;j<2;++j) {
            memset(buckets[j]+32,0,17*4);
            unsigned count=(next_value()>>5)%18;
            for (unsigned k=0;k<count;k++) {
                uint32_t candidate=k==0 && (i&(1<<j)) ? key :
                                 (k==1 ? key^0x80000000u : key+17*(k+1));
                uint32_t hash=candidate&0x7fffffff, mask=next_value();
                size_t slot=32+4*(hash%17);
                uint8_t *e=rows[j]+32+16*k;
                store_field(e,0,hash);
                store_field(e,4,(uint32_t)read_int(buckets[j],slot)-1u);
                store_field(e,8,candidate);
                store_field(e,12,mask);
                store_field(buckets[j],slot,k+1);
                if (candidate==key && (mask & target)) want|=j ? 8u:6u;
            }
        }
        assert(query_side(map,key,target,&out) && out==(want?want:16u));
    }
    link_field(dict[0],48,map);
    assert(!query_side(map,3,1,&out));
    link_field(dict[0],48,NULL);
    store_field(buckets[0],32,1);
    store_field(rows[0],32,1);
    store_field(rows[0],36,0);
    assert(!query_side(map,0,1,&out));
    store_field(list,24,33);
    assert(!list_match(list,0,&found));
    return 0;
}
#endif
