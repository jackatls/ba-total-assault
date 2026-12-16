/* R91. Ordered battle scheduler for the verified standalone 480345 worker.
 * R63 still publishes the jump table and the native prologue owns the stack.
 * No reference into the managed heap survives any of these calls. */
#include "native-digest-r83.c"

typedef uint8_t *Obj91;
typedef void (*One91)(Obj91);
typedef void (*Two91)(Obj91,Obj91);
typedef void (*Three91)(Obj91,Obj91,Obj91);
typedef Obj91 (*Property91)(Obj91,Obj91);
typedef uint8_t (*Test91)(Obj91,int,Obj91,Obj91);
typedef struct { Obj91 list; uint32_t index,version; Obj91 current; } Iter91;
typedef Iter91 *(*Iterate91)(Iter91 *,Obj91,Obj91);
typedef uint8_t (*Next91)(Iter91 *,Obj91);
typedef void (*Start91)(Obj91,uint32_t,Obj91);
static Obj91 base91;
static Three91 dots91;
static const volatile uintptr_t *scope91;

enum { ENTER91, EARLY91, BEFORE91, DECIDE91, PRE91, ENTITY91, EFFECT91, POST91,
       EVENTS91, LATE91, FINISH91, PARTY91, STAGES91 };
enum { FRAMES91, PASS091, PASS191, PASS291, ACTORS91, CUSTOM91, SKIP91,
       WARM91, SPECIAL91, PRETEAM91, POSTTEAM91, RARE91, N91 };
static uint64_t count91[N91];
#ifdef BA_TRACE91
static uint64_t total91[STAGES91];
static inline uint64_t now91(void) {
    LARGE_INTEGER t;
    QueryPerformanceCounter(&t);
    return (uint64_t)t.QuadPart;
}
#define BEGIN91 uint64_t tick91=now91()
#define END91(k) do { uint64_t end91=now91(); total91[k]+=end91-tick91; tick91=end91; } while(0)
#define HIT91(k) (++count91[k])
#else
#define BEGIN91 ((void)0)
#define END91(k) ((void)0)
#define HIT91(k) ((void)0)
#endif

__declspec(dllexport) int ba_bind91(Obj91 base,const volatile uintptr_t *bounds,Three91 dots) {
    if (base91 || !base || !bounds || bounds[0] || bounds[1] || !dots) return 0;
    dots91=dots;
    base91=base;
    scope91=bounds;
    return 1;
}
__declspec(dllexport) int ba_read91(uint64_t *out,size_t n) {
    if (!base91 || scope91[0] || scope91[1] || !out || n!=N91+STAGES91+1) return -1;
    memcpy(out,count91,sizeof count91);
    memset(count91,0,sizeof count91);
#ifdef BA_TRACE91
    LARGE_INTEGER freq;
    QueryPerformanceFrequency(&freq);
    out[N91+STAGES91]=(uint64_t)freq.QuadPart;
    memcpy(out+N91,total91,sizeof total91);
    memset(total91,0,sizeof total91);
    return 1;
#else
    memset(out+N91,0,(STAGES91+1)*sizeof *out);
    return 0;
#endif
}

#define FN91(type,rva) ((type)(base91+(rva)))
static inline Obj91 ptr91(Obj91 obj,size_t field) {
    Obj91 v;
    memcpy(&v,obj+field,sizeof v);
    return v;
}
static inline uint32_t i91(Obj91 obj,size_t field) {
    uint32_t v;
    memcpy(&v,obj+field,sizeof v);
    return v;
}
static inline Obj91 need91(Obj91 p) {
    if (!p) FN91(void (*)(void),0x461ff0)();
    return p;
}
static inline Obj91 prop91(Obj91 p,unsigned slot) {
    Obj91 k=ptr91(p,0);
    return ((Property91)ptr91(k,slot))(p,ptr91(k,slot+8));
}
static inline void exec91(Obj91 p,unsigned slot) {
    Obj91 k=ptr91(p,0);
    ((Two91)ptr91(k,slot))(p,ptr91(k,slot+8));
}
static inline void send91(Obj91 p,unsigned slot,Obj91 b) {
    Obj91 k=ptr91(p,0);
    ((Three91)ptr91(k,slot))(p,b,ptr91(k,slot+8));
}
static inline void call91(Obj91 obj,unsigned slot,unsigned rva) {
    FN91(Two91,rva)(need91(ptr91(obj,slot)),NULL);
}
static inline void apply91(Obj91 obj,unsigned slot,unsigned rva,Obj91 b) {
    FN91(Three91,rva)(need91(ptr91(obj,slot)),b,NULL);
}

/* Only expand the checked actor implementation. Component reads stay after
 * the preceding callbacks, including both visits to fields 288 and 100. */
static inline void actor91(Obj91 actor,Obj91 b) {
    Obj91 k=ptr91(actor,0);
    Obj91 fn=ptr91(k,0x428);
    if (fn!=base91+0x12aea40) {
        HIT91(CUSTOM91);
        ((Three91)fn)(actor,b,ptr91(k,0x430));
        return;
    }
    HIT91(ACTORS91);
    FN91(Two91,0x12aeb50)(actor,b);
    k=ptr91(actor,0);
    if (!((Test91)ptr91(k,0x468))(actor,0x44c,NULL,ptr91(k,0x470))) {
        call91(actor,0x288,0x1316700);
        apply91(actor,0x100,0x12ee3b0,b);
        call91(actor,0xb8,0x12fe4a0);
    } else HIT91(SKIP91);
    apply91(actor,0xa0,0x1302c30,b);
    call91(actor,0x278,0x12ea000);
    apply91(actor,0x288,0x13167e0,b);
    dots91(need91(ptr91(actor,0x100)),b,NULL);
    call91(actor,0x430,0x12d5c90);
    call91(actor,0xf8,0x13060a0);
    Obj91 extra=ptr91(actor,0x440);
    if (extra) exec91(extra,0x178);
}

/* Three independent ordered passes. No list, capacity or current value from
 * a previous pass can be used here. The native iterator handles version
 * failure, metadata setup and the final unsuccessful MoveNext. Dispose is ret. */
static inline void actors91(Obj91 b,unsigned pass) {
    Iter91 it;
    Obj91 list=need91(prop91(b,0x178));
    FN91(Iterate91,0x6dc99d0)(&it,list,ptr91(base91,0xddd2c70));
    while (FN91(Next91,0x4dfd8c0)(&it,ptr91(base91,0xddae6e0))) {
        Obj91 p=it.current;
        if (!p) continue;
        HIT91(PASS091+pass);
        if (pass==0) {
            FN91(Three91,0x12ad950)(p,b,NULL);
            FN91(Two91,0x12ad2e0)(p,NULL);
        } else if (pass==1) {
            Obj91 c=FN91(Property91,0x12c6450)(p,NULL);
            FN91(Two91,0x131d960)(need91(c),NULL);
            FN91(Two91,0x12ae500)(p,b);
        } else actor91(p,b);
    }
}
__declspec(dllexport) void ba_party91(Obj91 b) {
    BEGIN91;
    actors91(b,2);
    END91(PARTY91);
}

static inline Obj91 timers91(void) {
    if (!base91[0xe19c00a]) {
        FN91(One91,0x461de0)(base91+0xdd61dd8);
        base91[0xe19c00a]=1;
    }
    Obj91 k=ptr91(base91,0xdd61dd8);
    if (!i91(k,0xe0)) {
        FN91(One91,0x44aac0)(k);
        k=ptr91(base91,0xdd61dd8);
    }
    return need91(ptr91(ptr91(k,0xb8),0));
}
static inline void team91(Obj91 b,unsigned getter,bool late) {
    Obj91 t=prop91(b,getter);
    if (!t) {
        if (!late) need91(t);
        return;
    }
    unsigned slot=late ? 0x1e8 : 0x1d8;
    Obj91 k=ptr91(t,0),fn=ptr91(k,slot);
    if (late && fn==base91+0x1579980) {
        HIT91(POSTTEAM91);
        FN91(Three91,0x156f7e0)(t,b,NULL);
        Obj91 c=ptr91(t,0x170);
        if (c && ptr91(c,0x38)) apply91(c,0x38,0x12f4430,b);
    } else if (!late && fn==base91+0x15796c0) {
        HIT91(PRETEAM91);
        FN91(Three91,0x156f5e0)(t,b,NULL);
        exec91(need91(ptr91(t,0x168)),0x178);
        if (ptr91(t,0x170)) {
            FN91(Two91,0x1579740)(t,b);
            exec91(need91(ptr91(t,0x170)),0x178);
        }
    } else ((Three91)fn)(t,b,ptr91(k,slot+8));
}

/* The original state machine owns entry, initial table publication, the final
 * 14018c0 tail and all non-progress states. Each function below is a barrier. */
__declspec(dllexport) void ba_progress91(Obj91 b) {
    BEGIN91;
    ++count91[FRAMES91];
    FN91(One91,0x9f4cd90)(NULL);
    Obj91 clock=ptr91(b,0x1a0);
    FN91(void (*)(void),0x57be0)();
    uint32_t frame=i91(need91(clock),0x30);
    Obj91 log=ptr91(b,0x208);
    if (log) FN91(Start91,0x1594a60)(log,frame,NULL);
    Obj91 view=ptr91(b,0x210);
    if (view) {
        frame=i91(need91(ptr91(b,0x1a0)),0x30);
        memcpy(view+0x98,&frame,sizeof frame);
    }
    END91(ENTER91);
    FN91(Two91,0x15eb930)(timers91(),NULL);
    END91(EARLY91);
    Obj91 p=ptr91(b,0x258);
    if (p) send91(p,0x178,b);
    p=ptr91(b,0x250);
    if (p) FN91(Three91,0x141a0e0)(p,b,NULL);
    p=ptr91(b,0x268);
    if (p) FN91(Three91,0x144bc50)(p,b,NULL);
    END91(BEFORE91);
    if (!base91[0xe19ef01]) {
        HIT91(WARM91);
        FN91(One91,0x14012c0)(b);
    } else {
        actors91(b,0);
        actors91(b,1);
    }
    END91(DECIDE91);
    team91(b,0x188,false);
    team91(b,0x1a8,false);
    END91(PRE91);
    if (ptr91(ptr91(b,0),0x1e8)==base91+0x14452a0) {
        HIT91(SPECIAL91);
        FN91(Two91,0x1403010)(b,NULL);
        apply91(b,0x380,0x1427600,b);
    } else {
        HIT91(RARE91);
        exec91(b,0x1e8);
    }
    END91(ENTITY91);
    FN91(One91,0x13feec0)(b);
    END91(EFFECT91);
    team91(b,0x188,true);
    team91(b,0x1a8,true);
    END91(POST91);
    apply91(b,0x1e8,0x1431530,b);
    call91(b,0x1f8,0x1428600);
    END91(EVENTS91);
    FN91(Two91,0x15ec420)(timers91(),NULL);
    END91(LATE91);
    FN91(One91,0x14016e0)(b);
    log=ptr91(b,0x208);
    if (log) FN91(Two91,0x1595800)(log,NULL);
    END91(FINISH91);
}
