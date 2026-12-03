/* Batch the original IL2CPP entry points. No battle math or timing is replaced. */
#include <stdint.h>

typedef void *(*invoke_fn)(const void *, void *, void **, void **);
typedef void *(*unbox_fn)(void *);
typedef void (*update_fn)(void *, const void *);
typedef void *(*pop_fn)(void *, const void *);
typedef int32_t (*state_fn)(void *, const void *);

typedef struct {
    invoke_fn invoke;
    unbox_fn unbox;
    void *battle;
    const void *update;
    const void *pop_snapshot;
    const void *state;
    update_fn update_direct;
    pop_fn pop_direct;
    state_fn state_direct;
} ba_context;

typedef struct {
    int32_t advanced;
    int32_t finished;
    void *exception;
    int32_t failed_operation; /* 1 state, 2 Update, 3 PopSnapshot */
} ba_result;

__declspec(dllexport) int32_t ba_loop_abi(void) { return 2; }

__declspec(dllexport) void ba_advance(const ba_context *ctx, int32_t limit,
                                    ba_result *result) {
    result->advanced = 0;
    result->finished = 0;
    result->exception = 0;
    result->failed_operation = 0;
    for (int32_t i = 0; i < limit; ++i) {
        void *state = ctx->invoke(ctx->state, ctx->battle, 0, &result->exception);
        if (result->exception) { result->failed_operation = 1; return; }
        if (!state) { result->failed_operation = 1; return; }
        if (*(int32_t *)ctx->unbox(state) == 3) { result->finished = 1; return; }
        ctx->invoke(ctx->update, ctx->battle, 0, &result->exception);
        if (result->exception) { result->failed_operation = 2; return; }
        ctx->invoke(ctx->pop_snapshot, ctx->battle, 0, &result->exception);
        if (result->exception) { result->failed_operation = 3; return; }
        ++result->advanced;
    }
}

/* Exact-build entry-point ABI. Exceptions are deliberately not swallowed:
 * direct mode is isolated in a disposable worker process and fails closed. */
__declspec(dllexport) void ba_advance_direct(const ba_context *ctx, int32_t limit,
                                           ba_result *result) {
    result->advanced = 0;
    result->finished = 0;
    result->exception = 0;
    result->failed_operation = 0;
    for (int32_t i = 0; i < limit; ++i) {
        if (ctx->state_direct(ctx->battle, ctx->state) == 3) {
            result->finished = 1;
            return;
        }
        ctx->update_direct(ctx->battle, ctx->update);
        ctx->pop_direct(ctx->battle, ctx->pop_snapshot);
        ++result->advanced;
    }
}
