// lap_mem.c
// Baseline for the LAP vs prefetcher comparison (run_size.sh).
// Same loop as lap_basic.c (dep = ptr[dep], dep is volatile), but the array
// holds one random cycle through every 32-byte slot (Sattolo's algorithm),
// so the loop really visits the whole array in random order. No prefetcher
// can guess these addresses, so once the array is bigger than the caches
// every load waits for memory.
// (The Random experiment in lap_basic.c fills random indices; following them
// soon goes round a short loop, so it only touches a few thousand slots.)
//
// Usage: ./lap_mem [-r reps] P|E slots...
//   each slot is 32 bytes, the loop runs once around the cycle (slots loads)
// Output: CSV on stdout (core,iters,experiment,rep,value) like lap_basic.
// Builds on macOS and Windows through lap_platform.h.

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include "lap_platform.h"

#define STRIDE 8 // ints, 32 bytes
#define REPS_MAX 1000

static inline uint64_t stamp(void)
{
    lap_serialize();
    uint64_t t = lap_clock();
    lap_serialize();
    return t;
}

static uint64_t timings[REPS_MAX];

int main(int argc, char *argv[])
{
    int reps = 21, opt;
    while ((opt = getopt(argc, argv, "r:")) != -1) {
        if (opt == 'r') reps = atoi(optarg);
        else { fprintf(stderr, "Usage: %s [-r reps] P|E slots...\n", argv[0]); return 1; }
    }
    if (optind + 1 >= argc || (strcmp(argv[optind], "P") != 0 && strcmp(argv[optind], "E") != 0) ||
        reps < 1 || reps > REPS_MAX) {
        fprintf(stderr, "Usage: %s [-r reps] P|E slots...\n", argv[0]);
        return 1;
    }
    const char *core = argv[optind];
    lap_clock_init();
    const char *core_select;
    if (lap_select_core(core[0], &core_select) != 0) {
        fprintf(stderr, "Failed to set QoS class\n");
        return 1;
    }
    double ghz_start = lap_estimate_ghz();
    unsigned seed = (unsigned)time(NULL);
    srand(seed);

    printf("core,iters,experiment,rep,value\n");
    for (int a = optind + 1; a < argc; ++a) {
        const int slots = atoi(argv[a]);
        if (slots < 2) continue;
        const size_t bytes = (size_t)slots * STRIDE * sizeof(int);
        int *ptr = lap_alloc(bytes);
        int *order = malloc((size_t)slots * sizeof(int));
        if (!ptr || !order) {
            fprintf(stderr, "allocation failed\n");
            return 1;
        }
        // Sattolo: a random permutation that is one single cycle
        for (int i = 0; i < slots; ++i) order[i] = i;
        for (int i = slots - 1; i > 0; --i) {
            int j = (int)(((uint64_t)rand() * (uint64_t)(RAND_MAX + 1u) + (uint64_t)rand()) % (uint64_t)i);
            int t = order[i]; order[i] = order[j]; order[j] = t;
        }
        // slot i points to slot order[i]
        for (int i = 0; i < slots; ++i) ptr[i * STRIDE] = order[i] * STRIDE;
        free(order);

        volatile int dep = 0;
        LAP_NO_UNROLL
        for (int i = 0; i < slots; ++i) dep = ptr[dep];
        for (int r = 0; r < reps; ++r) {
            dep = 0;
            uint64_t t0 = stamp();
            LAP_NO_UNROLL
            for (int i = 0; i < slots; ++i) dep = ptr[dep];
            uint64_t t1 = stamp();
            timings[r] = t1 - t0;
        }
        for (int r = 0; r < reps; ++r)
            printf("%s,%d,RandomCycle,%d,%" PRIu64 "\n", core, slots, r + 1, timings[r]);
        lap_free(ptr, bytes);
    }
    double ghz_end = lap_estimate_ghz();
    fprintf(stderr, "core_select=%s\ntimer=%s\nns_per_tick=%.6f\n", core_select, LAP_CLOCK_NAME,
            lap_clock_ns_per_tick());
    fprintf(stderr, "core=%s\nseed=%u\nreps=%d\nstride_bytes=%d\nghz_start=%.2f\nghz_end=%.2f\n", core, seed,
            reps, STRIDE * (int)sizeof(int), ghz_start, ghz_end);
    return 0;
}
