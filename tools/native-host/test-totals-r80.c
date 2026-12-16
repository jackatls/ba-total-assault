/* Run the R59 suite unchanged, then exercise the R80 commit boundaries. */
#define BA_TOTALS_R80
#define BA_COUNT_R80
#define BA_PREFETCH_R65
#define main test59
#include "test-pools-r59.c"
#undef main

static LONG64 expected_total;

static void check_notice(void *p,void *klass) {
    assert(!unreported && objects==expected_total && *(void **)p==klass);
    ++notices;
}

static DWORD WINAPI not_owner(LPVOID context) {
    (void)context;
    assert(!ba_mode80(0));
    InterlockedIncrement64(&objects);
    return 0;
}

int main(void) {
    assert(!ba_mode80(1));
    assert(test59()==0);
    InitializeCriticalSection(&lock);
    heap.notify=check_notice;
    uint64_t counts[5];
    assert(ba_audit80(counts) && counts[0]==notices && counts[1]==notices);
    assert(counts[2]==notices && counts[3]==0 && counts[4]==notices);
    assert(!ba_mode80(2) && ba_mode80(1));
    events=0;
    LONG64 start=objects;
    init(TYPED,32,CAP);
    init(ATOMIC,64,CAP);
    HANDLE thread=CreateThread(NULL,0,not_owner,NULL,0,NULL);
    assert(thread && WaitForSingleObject(thread,10000)==WAIT_OBJECT_0);
    CloseHandle(thread);
    assert(ba_open59() && !ba_mode80(0) && !ba_audit80(counts));
    for(int i=0;i<7;i++) assert(ba_object59(metadata[TYPED])==storage[TYPED][i]);
    assert(objects==start+1 && unreported==7);
    assert(ba_object59(metadata[ATOMIC])==storage[ATOMIC][0]);
    assert(objects==start+8 && unreported==1);
    assert(ba_atomic59(512)==&fallback && objects==start+9 && !unreported);
    assert(ba_object59(metadata[TYPED])==storage[TYPED][7]);
    expected_total=start+11;
    events=0x80;
    assert(ba_object59(metadata[TYPED])==storage[TYPED][8]);
    events=0;
    assert(ba_object59(metadata[TYPED])==storage[TYPED][9]);
    ((unsigned char *)metadata[SCANNED])[0x132]=0; /* Uninitialized metadata must fallback. */
    assert(ba_object59(metadata[SCANNED])==&fallback && objects==start+12 && !unreported);
    assert(ba_object59(metadata[TYPED])==storage[TYPED][10]);
    assert(ba_close59() && objects==start+13 && !unreported);
    assert(ba_mode80(0) && ba_open59());
    assert(ba_object59(metadata[TYPED])==storage[TYPED][11]);
    assert(objects==start+14 && !unreported);
    assert(ba_close59() && ba_audit80(counts));
    assert(counts[0]==13 && counts[1]==12 && counts[2]==5 && counts[3]==1 && counts[4]==1);
    DeleteCriticalSection(&lock);
    puts("R80 counters, shared total, notification, fallback, refill, idle mode and close OK");
    return 0;
}
