/* Local QPC diagnostic only. One invocation of the selected implementation
 * per real query. No extra hash or comparison call on any path. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <string.h>

#define API __declspec(dllexport)
typedef uint8_t (*Narrow)(const void *,uint32_t,const void *);
typedef uint8_t (*Wide)(const void *,uint64_t,const void *);
static Narrow narrow;
static Wide wide;
typedef struct {uint64_t calls,yes,ticks,order;} Meter;
static Meter measurements[2];
static unsigned depth;

API int choose79(Narrow a,Wide b) {
    if (depth || !a || !b) return 0;
    narrow=a;
    wide=b;
    memset(measurements,0,sizeof measurements);
    return 1;
}
API int64_t snapshot79(Meter *r) {
    LARGE_INTEGER freq;
    if (depth || !r || !QueryPerformanceFrequency(&freq)) return 0;
    memcpy(r,measurements,sizeof measurements);
    return freq.QuadPart;
}
static inline uint8_t record(unsigned k,uint64_t value,uint8_t result,int64_t elapsed) {
    Meter *m=measurements+k;
    ++m->calls;
    m->yes+=!!result;
    m->ticks+=(uint64_t)elapsed;
    m->order=((m->order^value)*UINT64_C(1099511628211)^result)*UINT64_C(1099511628211);
    --depth;
    return result;
}
#define PROBE79(name,kind,width,target) \
API uint8_t name(const void *s,width value,const void *method) { \
    LARGE_INTEGER begin,end; \
    ++depth; \
    QueryPerformanceCounter(&begin); \
    uint8_t answer=target(s,value,method); \
    QueryPerformanceCounter(&end); \
    return record(kind,value,answer,end.QuadPart-begin.QuadPart); \
}
PROBE79(measure32,0,uint32_t,narrow)
PROBE79(measure64,1,uint64_t,wide)
