/*
 * lap_probe.c -- benign user-space dependent-load latency probe.
 *
 * It times a fixed chain of dependent pointer-chasing loads over a buffer that
 * is larger than the last-level cache, in two orders:
 *
 *   stride  constant +STRIDE element steps, an address pattern a predictor can
 *           learn
 *   random  a single-cycle random permutation, which no predictor can learn
 *
 * If the strided order is faster, the core is fetching ahead of a dependent
 * load. That is consistent with Load Address Prediction (LAP), but an ordinary
 * stride prefetcher produces the same effect, and this probe cannot tell the
 * two apart. It therefore does NOT prove LAP, and observing no difference does
 * NOT prove a device is unaffected. Distinguishing LAP from the prefetcher
 * needs the authors' privileged artifact (patched kernel plus a kext). This is
 * only a safe precondition check: no privileged instructions, no cache-flush,
 * no attack, nothing written outside this process.
 *
 * Usage:  lap_probe stride|random
 * Output: one line, the nanoseconds for the timed chain, on stdout.
 * On error: a line beginning "Probe error: " on stderr and a non-zero status.
 */
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* N elements * 4 bytes = 64 MiB, chosen to exceed the last-level cache. */
#define N (16u * 1024u * 1024u)
/* Odd, so coprime with N (a power of two): the stride forms one full cycle.
 * 17 elements = 68 bytes, just over one 64-byte cache line, so every step
 * lands on a new line with a constant, learnable delta. */
#define STRIDE 17u
/* Dependent loads per run. Independent of N so the timed work is fixed. */
#define LOADS (8u * 1024u * 1024u)
#define WARMUP (1u * 1024u * 1024u)

#if defined(__APPLE__)
#include <mach/mach_time.h>
static uint64_t now_ns(void) {
    static mach_timebase_info_data_t tb;
    if (tb.denom == 0) mach_timebase_info(&tb);
    return mach_absolute_time() * tb.numer / tb.denom;
}
#else
#include <time.h>
static uint64_t now_ns(void) {
    struct timespec ts;
#if defined(CLOCK_MONOTONIC_RAW)
    clock_gettime(CLOCK_MONOTONIC_RAW, &ts);
#else
    clock_gettime(CLOCK_MONOTONIC, &ts);
#endif
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}
#endif

/* xorshift64*, so the random order does not depend on the platform RNG. */
static uint32_t next_rand(uint64_t *state) {
    uint64_t x = *state;
    x ^= x >> 12;
    x ^= x << 25;
    x ^= x >> 27;
    *state = x;
    return (uint32_t)((x * 0x2545F4914F6CDD1Dull) >> 33);
}

static volatile uint32_t sink;

int main(int argc, char **argv) {
    int random_order;
    if (argc == 2 && strcmp(argv[1], "stride") == 0) {
        random_order = 0;
    } else if (argc == 2 && strcmp(argv[1], "random") == 0) {
        random_order = 1;
    } else {
        fprintf(stderr, "Probe error: usage lap_probe stride|random\n");
        return 2;
    }

    uint32_t *next = malloc((size_t)N * sizeof(uint32_t));
    if (next == NULL) {
        fprintf(stderr, "Probe error: allocation failed\n");
        return 3;
    }

    if (!random_order) {
        for (uint32_t i = 0; i < N; i++)
            next[i] = (uint32_t)(((uint64_t)i + STRIDE) % N);
    } else {
        for (uint32_t i = 0; i < N; i++) next[i] = i;
        /* Sattolo's algorithm gives a single-cycle permutation, so following
         * next[cur] visits every slot before returning to the start. */
        uint64_t state = 0x9E3779B97F4A7C15ull;
        for (uint32_t i = N - 1; i > 0; i--) {
            uint32_t j = next_rand(&state) % i;
            uint32_t tmp = next[i];
            next[i] = next[j];
            next[j] = tmp;
        }
    }

    uint32_t cur = 0;
    for (uint32_t k = 0; k < WARMUP; k++) cur = next[cur];
    sink = cur;

    cur = 0;
    uint64_t start = now_ns();
    for (uint32_t k = 0; k < LOADS; k++) cur = next[cur];
    uint64_t elapsed = now_ns() - start;
    sink = cur;

    free(next);
    if (elapsed == 0) {
        fprintf(stderr, "Probe error: timer returned zero\n");
        return 4;
    }
    printf("%" PRIu64 "\n", elapsed);
    return 0;
}
