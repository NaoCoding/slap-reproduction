/*
 * lap_probe.c -- benign user-space load-latency characterization probe.
 *
 * Every mode times a fixed number of loads (LOADS) over memory this process
 * allocated itself, and prints the nanoseconds for the timed loop. It uses no
 * privileged or cache-flush instructions, reads nothing outside its own
 * buffers, and performs no attack. Results describe timing behaviour that is
 * CONSISTENT OR INCONSISTENT with Load Address Prediction (LAP, SLAP Section 4);
 * they do not prove LAP, and no effect does not prove a device is unaffected.
 *
 * Usage:  lap_probe MODE
 *
 * Legacy suite (64 MiB buffer, larger than the last-level cache):
 *   stride | random           dependent chain, constant stride vs random cycle
 *
 * Characterization suite (each mode is one benchmark name):
 *   l1_dep_stride             (1) dependent chain over a 16 KiB, L1-resident
 *   l1_dep_random                 set of lines: sequential vs random order.
 *                                 random is the normal load-to-use baseline.
 *   l1_indep_stride           (2) the same addresses and orders, but each
 *   l1_indep_random               address comes from a precomputed list, so the
 *                                 loads do not depend on each other.
 *   train_k1 ... train_k64    (3)(4) dependent chain over the same 16 KiB:
 *                                 runs of k sequential lines, runs visited in
 *                                 random order. Small k never lets a stride
 *                                 settle; each run boundary is one break.
 *   sweep_sNNN_stride         (5) dependent chain over 1024 lines spaced NNN
 *   sweep_sNNN_random             bytes apart, sequential vs random order of
 *                                 the same 1024 addresses (NNN up to 65536,
 *                                 crossing 16 KiB page boundaries from 16384).
 *
 * Output: one line, the nanoseconds for LOADS timed loads, on stdout.
 * On error: a line beginning "Probe error: " on stderr and a non-zero status.
 */
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define LINE 64u
/* Timed loads per run for the characterization modes. */
#define LOADS (4u * 1024u * 1024u)
#define WARMUP (256u * 1024u)
/* 256 lines * 64 B = 16 KiB, well inside every Apple Silicon L1 data cache. */
#define L1_SLOTS 256u
#define SWEEP_SLOTS 1024u

/* Legacy constants, unchanged so chase_stride/chase_random v1 stay comparable. */
#define LEGACY_N (16u * 1024u * 1024u)
#define LEGACY_STRIDE 17u
#define LEGACY_LOADS (8u * 1024u * 1024u)
#define LEGACY_WARMUP (1u * 1024u * 1024u)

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

/* xorshift64*, so random orders do not depend on the platform RNG. */
static uint32_t next_rand(uint64_t *state) {
    uint64_t x = *state;
    x ^= x >> 12;
    x ^= x << 25;
    x ^= x >> 27;
    *state = x;
    return (uint32_t)((x * 0x2545F4914F6CDD1Dull) >> 33);
}

static volatile uint32_t sink;

static int fail(const char *message, int status) {
    fprintf(stderr, "Probe error: %s\n", message);
    return status;
}

static int report(uint64_t elapsed) {
    if (elapsed == 0) return fail("timer returned zero", 4);
    printf("%" PRIu64 "\n", elapsed);
    return 0;
}

static int legacy(int random_order) {
    uint32_t *next = malloc((size_t)LEGACY_N * sizeof(uint32_t));
    if (next == NULL) return fail("allocation failed", 3);
    if (!random_order) {
        for (uint32_t i = 0; i < LEGACY_N; i++)
            next[i] = (uint32_t)(((uint64_t)i + LEGACY_STRIDE) % LEGACY_N);
    } else {
        for (uint32_t i = 0; i < LEGACY_N; i++) next[i] = i;
        /* Sattolo's algorithm: a single-cycle permutation. */
        uint64_t state = 0x9E3779B97F4A7C15ull;
        for (uint32_t i = LEGACY_N - 1; i > 0; i--) {
            uint32_t j = next_rand(&state) % i;
            uint32_t tmp = next[i];
            next[i] = next[j];
            next[j] = tmp;
        }
    }
    uint32_t cur = 0;
    for (uint32_t k = 0; k < LEGACY_WARMUP; k++) cur = next[cur];
    sink = cur;
    cur = 0;
    uint64_t start = now_ns();
    for (uint32_t k = 0; k < LEGACY_LOADS; k++) cur = next[cur];
    uint64_t elapsed = now_ns() - start;
    sink = cur;
    free(next);
    return report(elapsed);
}

enum order { SEQUENTIAL, RANDOM, RUNS };

/* Fill seq with the visiting order of slots 0..slots-1. RUNS keeps runs of
 * `run` consecutive slots and shuffles the order of the runs. */
static void build_order(uint32_t *seq, uint32_t slots, enum order kind, uint32_t run) {
    uint64_t state = 0x9E3779B97F4A7C15ull;
    if (kind == RUNS) {
        uint32_t runs = slots / run;
        uint32_t *ids = malloc((size_t)runs * sizeof(uint32_t));
        if (ids == NULL) { kind = SEQUENTIAL; }
        else {
            for (uint32_t i = 0; i < runs; i++) ids[i] = i;
            for (uint32_t i = runs - 1; i > 0; i--) {
                uint32_t j = next_rand(&state) % (i + 1);
                uint32_t tmp = ids[i]; ids[i] = ids[j]; ids[j] = tmp;
            }
            for (uint32_t r = 0; r < runs; r++)
                for (uint32_t j = 0; j < run; j++) seq[r * run + j] = ids[r] * run + j;
            free(ids);
            return;
        }
    }
    for (uint32_t i = 0; i < slots; i++) seq[i] = i;
    if (kind == RANDOM) {
        /* Fisher-Yates; linking seq[i] -> seq[i+1] (wrapping) is one cycle. */
        for (uint32_t i = slots - 1; i > 0; i--) {
            uint32_t j = next_rand(&state) % (i + 1);
            uint32_t tmp = seq[i]; seq[i] = seq[j]; seq[j] = tmp;
        }
    }
}

/* slots must be a power of two. spacing is the byte distance between slots. */
static int characterize(uint32_t slots, uint32_t spacing, enum order kind,
                        uint32_t run, int dependent) {
    size_t bytes = (size_t)slots * spacing;
    unsigned char *buf = malloc(bytes);
    uint32_t *seq = malloc((size_t)slots * sizeof(uint32_t));
    uint32_t *addr = malloc((size_t)slots * sizeof(uint32_t));
    if (buf == NULL || seq == NULL || addr == NULL) {
        free(buf); free(seq); free(addr);
        return fail("allocation failed", 3);
    }
    build_order(seq, slots, kind, run);
    for (uint32_t i = 0; i < slots; i++) addr[i] = seq[i] * spacing;
    /* Each visited slot holds the byte offset of the next slot in the order. */
    for (uint32_t i = 0; i < slots; i++) {
        uint32_t target = addr[(i + 1) & (slots - 1)];
        memcpy(buf + addr[i], &target, sizeof target);
    }

    uint64_t start = 0, elapsed;
    uint32_t mask = slots - 1;
    if (dependent) {
        uint32_t off = addr[0];
        for (uint32_t k = 0; k < WARMUP; k++) off = *(const uint32_t *)(buf + off);
        sink = off;
        off = addr[0];
        start = now_ns();
        for (uint32_t k = 0; k < LOADS; k++) off = *(const uint32_t *)(buf + off);
        elapsed = now_ns() - start;
        sink = off;
    } else {
        uint32_t sum = 0;
        for (uint32_t k = 0; k < WARMUP; k++) sum += *(const uint32_t *)(buf + addr[k & mask]);
        sink = sum;
        sum = 0;
        start = now_ns();
        for (uint32_t k = 0; k < LOADS; k++) sum += *(const uint32_t *)(buf + addr[k & mask]);
        elapsed = now_ns() - start;
        sink = sum;
    }
    free(buf); free(seq); free(addr);
    return report(elapsed);
}

int main(int argc, char **argv) {
    if (argc != 2) return fail("usage lap_probe MODE", 2);
    const char *mode = argv[1];
    unsigned value;
    char tail[16];

    if (strcmp(mode, "stride") == 0) return legacy(0);
    if (strcmp(mode, "random") == 0) return legacy(1);
    if (strcmp(mode, "l1_dep_stride") == 0) return characterize(L1_SLOTS, LINE, SEQUENTIAL, 0, 1);
    if (strcmp(mode, "l1_dep_random") == 0) return characterize(L1_SLOTS, LINE, RANDOM, 0, 1);
    if (strcmp(mode, "l1_indep_stride") == 0) return characterize(L1_SLOTS, LINE, SEQUENTIAL, 0, 0);
    if (strcmp(mode, "l1_indep_random") == 0) return characterize(L1_SLOTS, LINE, RANDOM, 0, 0);
    if (sscanf(mode, "train_k%u%15s", &value, tail) == 1) {
        if (value == 0 || value > L1_SLOTS || (value & (value - 1)) != 0)
            return fail("train run length must be a power of two up to 256", 2);
        return characterize(L1_SLOTS, LINE, RUNS, value, 1);
    }
    if (sscanf(mode, "sweep_s%u_%15s", &value, tail) == 2) {
        if (value < LINE || value > 65536u || value % LINE != 0)
            return fail("sweep spacing must be a multiple of 64 up to 65536", 2);
        if (strcmp(tail, "stride") == 0) return characterize(SWEEP_SLOTS, value, SEQUENTIAL, 0, 1);
        if (strcmp(tail, "random") == 0) return characterize(SWEEP_SLOTS, value, RANDOM, 0, 1);
    }
    return fail("unknown mode", 2);
}
