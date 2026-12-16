/* Optional offline row source for independently recorded negative lookups.
 * Called only AFTER the normal runtime dictionaries have missed. Unknown
 * strings use the original data source, including all of its error behavior. */
#include <stdint.h>
#include <string.h>
#include <stdio.h>
typedef uint8_t *Ptr;
typedef uint8_t (*Load)(Ptr,Ptr,Ptr *);
static Load otherwise;
static uint16_t text[512];
static unsigned length,hits;
__declspec(dllexport) int configure(Load source,const uint16_t *key,unsigned n) {
    if (!source || !key || !n || n>512 || otherwise) return 0;
    memcpy(text,key,2*n);
    length=n;
    otherwise=source;
    return 1;
}
__declspec(dllexport) unsigned observed(void) { return hits; }
__declspec(dllexport) uint8_t lookup(Ptr repo,Ptr key,Ptr *out) {
    uint32_t n;
    if (repo && key && out && !*out) {
        memcpy(&n,key+16,4);
        if (n<=512) {
            fputs("SkillLogicDAO query ",stderr);
            for (unsigned i=0;i<n;++i) {
                uint16_t c;
                memcpy(&c,key+20+2*i,2);
                fputc(c>=32 && c<127?c:'?',stderr);
            }
            fputc('\n',stderr);
            fflush(stderr);
        }
        if (n==length && memcmp(key+20,text,2*n)==0) {
            ++hits;
            return 0;
        }
    }
    return otherwise(repo,key,out);
}
