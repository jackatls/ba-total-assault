/* Restricted to the pinned standalone 480345 boolean-use call. No AST
 * or value persists across calls. The verified dispatcher uses its argument
 * record only for SetResult in the four zero-arity integer accessors. */
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#define API __declspec(dllexport)
typedef uint8_t *P;
typedef P (*Evaluate)(P,P);
typedef void (*Callback)(P,int32_t,P,P);
typedef int32_t (*Compare)(P,P);
typedef P (*Box)(P,const void *);
enum { AND, OR, NE, LE, GE, LT, GT, EQ };
static P base,i32,i64;
static const volatile uintptr_t *window;
static Callback dispatch;
static unsigned warm;
static inline P ptr(const void *p,size_t off) {
    P r;
    memcpy(&r,(const uint8_t *)p+off,sizeof r);
    return r;
}
static inline int32_t word(P p,size_t off) {
    int32_t r;
    memcpy(&r,p+off,sizeof r);
    return r;
}
static inline int64_t number(P p) {
    int64_t r;
    if (ptr(p,0)==i32) return word(p,16);
    memcpy(&r,p+16,sizeof r);
    return r;
}
static inline int active(void) {
    uintptr_t p=(uintptr_t)&p;
    return p>=window[0] && p<window[1];
}
typedef struct {
    uint64_t spare[2];
    P result;
    uint8_t set;
    uint8_t pad[15];
} Output;
_Static_assert(offsetof(Output,result)==16 && offsetof(Output,set)==24,"Win64 only");
typedef struct { int32_t op,key; P literal; int reversed; } Term;
typedef struct { Term left,right; int logic; P receiver,method; } Plan;

#ifdef BA_CONDITION_TRACE
typedef struct {
    uint64_t calls,init,other,simple,logical,skipped,callbacks,actual,
             checked,positive,mismatches,wide;
} Counts;
static Counts totals;
typedef struct {
    P receiver,method;
    unsigned seen,used;
    P value[2];
    int32_t key[2];
} Audit;
static Audit *pending;
#define ADD(x) (++totals.x)
API void ba_condition_counts68(Counts *out) {
    *out=totals;
    memset(&totals,0,sizeof totals);
}
API void ba_condition_tap68(P self,int32_t key,P args,P method) {
    Audit *a=active()?pending:NULL;
    dispatch(self,key,args,method);
    if (!a) return;
    ADD(actual);
    if (a->seen>=2 || a->receiver!=self || a->method!=method ||
        !args || !args[24] || !ptr(args,32) || word(ptr(args,32),24)) {
        ADD(mismatches);
        return;
    }
    a->value[a->seen]=ptr(args,16);
    a->key[a->seen++]=key;
}
#else
#define ADD(x) ((void)0)
#endif

static inline int accept(P node,unsigned entry) {
    return node && ptr(ptr(node,0),0x178)==base+entry;
}
static inline int signed_type(P value) {
    return value && (ptr(value,0)==i32 || ptr(value,0)==i64);
}
static int term(P node,Term *out) {
    if (!accept(node,0x1235390)) return 0;
    int32_t op=word(node,32);
    if (op<NE || op>EQ) return 0;
    P fn=ptr(node,16),literal=ptr(node,24);
    int reversed=accept(fn,0x123ab80);
    if (reversed) { P swap=fn; fn=literal; literal=swap; }
    if (!accept(fn,0x1237380) || !accept(literal,0x123ab80)) return 0;
    P id=ptr(fn,16),args=ptr(fn,24),value=ptr(literal,16);
    if (!args || word(args,24)!=0 || !id || !signed_type(value)) return 0;
    int32_t key=word(id,24);
    /* Jump table 0xb07b170. These entries return a boxed Int64, never read
     * a parameter array or pass their FunctionArgs anywhere except SetResult.
     * All other functions stay in the original evaluator. */
    if (key<25 || key>28 || (key==26 && !base[0xe1a2abc]) ||
        (key==27 && !base[0xe1a2ac9])) return 0;
    *out=(Term){op,key,value,reversed};
    return 1;
}
static int plan(P expr,Plan *p) {
    if (!expr || word(expr,16)!=1 || ptr(expr,32) || !ptr(expr,80)) return 0;
    P root=ptr(expr,40),handler=ptr(expr,64);
    if (!accept(root,0x1235390) || !handler || ptr(handler,24)!=base+0x15c6e10) return 0;
    p->receiver=ptr(handler,64);
    p->method=ptr(handler,40);
    if (!p->receiver || !p->method || ptr(p->method,0)!=base+0x15c6e10 ||
        ptr(p->method,8)!=base+0x15c6e10) return 0;
    int32_t op=word(root,32);
    if (op!=AND && op!=OR) {
        p->logic=-1;
        return term(root,&p->left);
    }
    p->logic=op;
    return term(ptr(root,16),&p->left) && term(ptr(root,24),&p->right);
}

static int relation(int32_t op,int32_t cmp) {
    switch(op) {
        case NE: return cmp!=0;
        case LE: return cmp<=0;
        case GE: return cmp>=0;
        case LT: return cmp<0;
        case GT: return cmp>0;
        default: return cmp==0;
    }
}
static int test(const Plan *p,const Term *t) {
    ADD(callbacks);
#ifdef BA_CONDITION_TRACE
    (void)p;
    Audit *a=pending;
    if (a->used>=a->seen || a->key[a->used]!=t->key || !signed_type(a->value[a->used])) {
        ADD(mismatches);
        return 0;
    }
    P result=a->value[a->used++];
#else
    Output o={0};
    dispatch(p->receiver,t->key,(P)&o,p->method);
    P result=o.result;
#endif
    P left=t->reversed?t->literal:result;
    P right=t->reversed?result:t->literal;
    if (signed_type(result)) {
        int64_t x=number(left),y=number(right);
        if (ptr(left,0)==ptr(right,0) ||
            (x>=INT32_MIN && x<=INT32_MAX && y>=INT32_MIN && y<=INT32_MAX))
            return relation(t->op,(x>y)-(x<y));
    }
    ADD(wide);
    return relation(t->op,((Compare)(base+0x1235600))(left,right));
}
static int execute(const Plan *p) {
    int left=test(p,&p->left);
    if (p->logic<0) return left;
    if (left==(p->logic==AND)) return test(p,&p->right);
    ADD(skipped);
    return left;
}

API int ba_bind_condition68(P image,const volatile uintptr_t *scope,P small,P large,Callback original) {
    if (base || !image || !scope || !small || !large || small==large || !original) return 0;
    base=image;
    window=scope;
    i32=small;
    i64=large;
    dispatch=original;
    return 1;
}
API P ba_condition68(P expr,P method) {
    Evaluate original=(Evaluate)(base+0x122a7f0);
    if (!active()) return original(expr,method);
    ADD(calls);
    if (!warm || method || !base[0xe19cb71] || !base[0xe1a2ac3] ||
        !base[0xe19cb6e] || !base[0xe19cb6d] || !base[0xe1c3d06] ||
        !ptr(base,0xdd4d0c0) || !ptr(base,0xdd51590) || !word(ptr(base,0xdd51590),0xe0)) {
        ADD(init);
        P value=original(expr,method);
        warm=1;
        return value;
    }
    Plan p;
    if (!plan(expr,&p) || (p.logic>=0 && (!ptr(base,0xdd4f488) || !word(ptr(base,0xdd4f488),0xe0)))) {
        ADD(other);
        return original(expr,method);
    }
    if (p.logic<0) ADD(simple); else ADD(logical);
#ifdef BA_CONDITION_TRACE
    Audit a={.receiver=p.receiver,.method=p.method};
    Audit *outer=pending;
    pending=&a;
    P value=original(expr,method);
    int expected=execute(&p);
    pending=outer;
    ADD(checked);
    if (expected) ADD(positive);
    if (a.used!=a.seen || !value || ptr(value,0)!=ptr(base,0xdd4d0c0) || !!value[16]!=expected)
        ADD(mismatches);
    return value;
#else
    uint8_t result=(uint8_t)execute(&p);
    return ((Box)(base+0x44aa20))(ptr(base,0xdd4d0c0),&result);
#endif
}
