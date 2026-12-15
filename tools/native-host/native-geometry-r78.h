#ifdef BA_R41_DIAGNOSTIC
static uint64_t hits78[2];
__declspec(dllexport) void ba_hits78(uint64_t *out) {
    memcpy(out, hits78, sizeof(hits78));
}
#define HIT78(index) (++hits78[index])
#else
#define HIT78(index) ((void)0)
#endif

static bool geometry78(Bytes *handler, Movement *sample) {
    /* Only the geometric result is shared. Timer, cooldown, activation,
     * and writes are evaluated separately on each live instance. */
    uint64_t bits;
    memcpy(&bits, handler + 0x68, sizeof(bits));
    if (sample->valid && bits == sample->prior_bits) {
        HIT78(0);
    } else {
        HIT78(1);
        __m128 previous = pair_at(handler, 0x68);
        if (!finite_pair(previous))
            return false;
        __m128 diff = _mm_sub_ps(_mm_sub_ps(sample->center, sample->delta), previous);
        __m128 squares = _mm_mul_ps(diff, diff);
        __m128 distance = _mm_add_ss(squares, _mm_shuffle_ps(squares, squares, 0x55));
        sample->displaced = _mm_ucomigt_ss(distance, _mm_set_ss(sample->threshold)) != 0;
        sample->prior_bits = bits;
        sample->valid = true;
        __m128 next = sample->displaced ? sample->center : _mm_add_ps(sample->delta, previous);
        _mm_storel_epi64((__m128i *)&sample->result_bits, _mm_castps_si128(next));
    }
    return true;
}
