/* Diagnostic only. Compare the sequence of references, not their mutable
 * contents. No part of this table is consulted by any execution decision. */
#ifndef BA_TRACE89
#error R89 sources require canonical identities
#endif
enum { SITES89=4096, WIDTH89=32, COL89=10 };
typedef struct {
    B89 array;
    uint32_t n,version;
    B89 cells[WIDTH89];
} Prior89;
static Prior89 prior89[CAP89];
static uint64_t rows89[SITES89][COL89];

static void sources89(unsigned op, B89 l,uintptr_t caller) {
    uintptr_t offset=caller-(uintptr_t)base89;
    if (offset>=0xef5a000) offset=0; /* Includes auxiliary libraries. */
    uint64_t key=(((uint64_t)op+1)<<32)|offset;
    unsigned pos=(unsigned)(key*UINT64_C(11400714819323198485)>>52);
    for (unsigned attempt=0;attempt<SITES89;++attempt,pos=(pos+1)&(SITES89-1)) {
        uint64_t *r=rows89[pos];
        if (r[0] && r[0]!=key) continue;
        r[0]=key;
        r[1]++;
        uint32_t n=get89(l,24),version=get89(l,28);
        B89 a=ref89(l,16);
        r[2]+=n;
        r[3]+=n==0;
        r[4]+=n==1;
        if (op!=OPEN && op!=BOX && op!=ITEM && op!=MOVE) return;
        uint32_t id=identity89(l);
        if (!id) { errors89++; return; }
        Prior89 *prev=prior89+id-1;
        if (!a || n>WIDTH89 || n>get89(a,24)) {
            r[5]++;
            prev->array=NULL;
            return;
        }
        size_t bytes=n*sizeof(B89);
        if (prev->array==a && prev->version==version && prev->n==n) {
            if (memcmp(prev->cells,a+32,bytes)) r[6]++;
            else {
                r[7]++;
                r[8]+=n;
                r[9]+=n!=0;
            }
        }
        prev->array=a;
        prev->n=n;
        prev->version=version;
        memcpy(prev->cells,a+32,bytes);
        return;
    }
    errors89++;
}
OUT89 int ba_sources89(uint64_t *out,size_t count) {
    if (!out || count!=SITES89*COL89 || bounds89[1] || used89) return 0;
    memcpy(out,rows89,sizeof(rows89));
    memset(rows89,0,sizeof(rows89));
    return 1;
}
#define record89(op,l,i,v,post) do {                                  \
    record89(op,l,i,v,post);                                          \
    if (!(post)) sources89(op,l,(uintptr_t)__builtin_return_address(0)); \
} while (0)
