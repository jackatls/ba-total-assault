/* Diagnostic mirror for the standalone R91 scheduler. A column stores one
 * value per visited actor. A bit in a change mask means the full value
 * changed between observable barriers. No hash, pointer identity or version
 * number authorizes omission of a callback. */
enum { CAP92=64, PH92=STAGES91+1, REF92=10, COL92=REF92+5 };
static const unsigned refs92[REF92]={0xa0,0x278,0x288,0x100,0xb8,0x430,0xf8,0x440,0x290,0x400};
typedef struct {
    Obj91 actor[CAP92];
    uint64_t field[COL92][CAP92];
    unsigned n;
} State92;
static State92 live92;
static uint64_t sum92[PH92][COL92+4];
static uint64_t joined92,repeat92,overflow92,stale92,bad92,windows92;

static bool active92(void) {
    uintptr_t sp=(uintptr_t)&sp;
    return scope91[0] && sp>=scope91[0] && sp<scope91[1];
}
static bool known92(Obj91 p) {
    return ptr91(ptr91(p,0),0x428)==base91+0x12aea40;
}
static void row92(Obj91 p,uint64_t *row) {
    for (unsigned i=0;i<REF92;i++) row[i]=(uintptr_t)ptr91(p,refs92[i]);
    row[REF92]=i91(p,0x418);
    row[REF92+1]=i91(p,0x41c);
    row[REF92+2]=p[0x2ba];
    Obj91 clock=ptr91(p,0x288),tree=ptr91(p,0x290);
    row[REF92+3]=clock ? i91(clock,0x1c) : UINT64_MAX;
    row[REF92+4]=tree ? i91(tree,0x18) : UINT64_MAX;
}
static void join92(Obj91 p) {
    if (!active92() || !known92(p)) return;
    unsigned i=0;
    while (i<live92.n && live92.actor[i]!=p) i++;
    if (i<live92.n) { repeat92++; return; }
    if (i>=CAP92) { overflow92++; return; }
    uint64_t row[COL92];
    row92(p,row);
    live92.actor[i]=p;
    for (unsigned j=0;j<COL92;j++) live92.field[j][i]=row[j];
    live92.n++;
    joined92++;
}
static void barrier92(unsigned phase) {
    if (!active92()) return;
    uint64_t changes[COL92]={0},numeric=0,links=0;
    uint64_t *summary=sum92[phase];
    summary[0]++;
    for (unsigned i=0;i<live92.n;i++) {
        Obj91 p=live92.actor[i];
        if (!known92(p)) { stale92++; continue; }
        summary[1]++;
        uint64_t row[COL92];
        row92(p,row);
        for (unsigned j=0;j<COL92;j++) {
            if (live92.field[j][i]!=row[j]) changes[j]|=UINT64_C(1)<<i;
        }
    }
    /* Sparse commit visits only changed rows of each column. Costs of
     * finding changes and rechecking every row are part of this diagnostic. */
    for (unsigned j=0;j<COL92;j++) {
        uint64_t mask=changes[j];
        if (j<REF92) links|=mask;
        else numeric|=mask;
        while (mask) {
            unsigned i=(unsigned)__builtin_ctzll(mask);
            mask&=mask-1;
            uint64_t row[COL92];
            row92(live92.actor[i],row);
            live92.field[j][i]=row[j];
            summary[4+j]++;
        }
    }
    summary[2]+=__builtin_popcountll(links);
    summary[3]+=__builtin_popcountll(numeric & ~links);
    for (unsigned i=0;i<live92.n;i++) {
        Obj91 p=live92.actor[i];
        if (!known92(p)) continue;
        uint64_t row[COL92];
        row92(p,row);
        for (unsigned j=0;j<COL92;j++) bad92+=live92.field[j][i]!=row[j];
    }
}
__declspec(dllexport) void ba_clear92(void) {
    memset(&live92,0,sizeof live92);
    windows92++;
}
__declspec(dllexport) int ba_columns92(uint64_t *out,size_t n) {
    if (scope91[0] || scope91[1] || live92.n || !out || n!=6+sizeof sum92/sizeof *out) return 0;
    out[0]=joined92; out[1]=repeat92; out[2]=overflow92;
    out[3]=stale92; out[4]=bad92; out[5]=windows92;
    memcpy(out+6,sum92,sizeof sum92);
    joined92=repeat92=overflow92=stale92=bad92=windows92=0;
    memset(sum92,0,sizeof sum92);
    return 1;
}
