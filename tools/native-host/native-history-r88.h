/* Diagnostic only. Measure row survival after structural changes without
 * using observed history to select any action or altering the engine. */
#if !defined(BA_TRACE88) || defined(BA_SHADOW88)
#error Enable only in an instrumented R88 worker.
#endif
enum { SIZE88=4096, N88=8 };
typedef struct {
    Bytes *object;
    unsigned phase,kind;
    uint64_t sequence;
    uint32_t value;
} History88;
static History88 history88[SIZE88];
static uint64_t churn88[2][N88];

__declspec(dllexport) int ba_history88(uint64_t *out,unsigned n) {
    if (!out || n!=2*N88 || !bounds88 || bounds88[0] || bounds88[1]) return 0;
    memcpy(out,churn88,sizeof churn88);
    memset(churn88,0,sizeof churn88);
    return 1;
}

static void observe88(unsigned phase,Bytes *obj,size_t offset,bool same,
                      uint32_t before,uint32_t after) {
    if (phase>=PHASES88) return;
    unsigned kind=offset==0x48?0:1;
    uint64_t *c=churn88[kind];
    c[0]++;
    uint64_t sequence=stats[phase][CALL88];
    uintptr_t h=((uintptr_t)obj>>4)*UINT64_C(11400714819323198485);
    for (unsigned i=0;i<SIZE88;++i) {
        History88 *r=&history88[((h>>52)+i)&(SIZE88-1)];
        if (!r->object) c[1]++;
        else if (r->object!=obj || r->phase!=phase || r->kind!=kind) continue;
        else if (r->sequence==sequence) c[2]++;
        else if (r->sequence+1!=sequence) c[3]++;
        else {
            c[same?4:5]++;
            if (r->value!=before) c[6]++;
        }
        *r=(History88){obj,phase,kind,sequence,after};
        return;
    }
    c[7]++;
}
