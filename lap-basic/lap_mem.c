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

#include <mach/mach_time.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#define STRIDE 8 // ints, 32 bytes
#define REPS_MAX 1000

static inline uint64_t stamp(void)
{
    __asm__ volatile("isb" ::: "memory");
    uint64_t t = mach_absolute_time();
    __asm__ volatile("isb" ::: "memory");
    return t;
}

static uint64_t timings[REPS_MAX];

// Same as lap_basic.c: 200 million dependent adds, adds / ns = GHz.
// Also gives the scheduler time to move the thread to the right core type.
static double estimate_ghz(void)
{
    mach_timebase_info_data_t tb;
    mach_timebase_info(&tb);
    double best = 0;
    for (int r = 0; r < 5; ++r) {
        uint64_t n = 25000000, x = 0;
        uint64_t t0 = mach_absolute_time();
        __asm__ volatile(
            "1:\n"
            "add %0, %0, #1\n"
            "add %0, %0, #1\n"
            "add %0, %0, #1\n"
            "add %0, %0, #1\n"
            "add %0, %0, #1\n"
            "add %0, %0, #1\n"
            "add %0, %0, #1\n"
            "add %0, %0, #1\n"
            "subs %1, %1, #1\n"
            "b.ne 1b\n"
            : "+r"(x), "+r"(n)
            :
            : "cc");
        uint64_t t1 = mach_absolute_time();
        double ghz = 200000000.0 / ((double)(t1 - t0) * tb.numer / tb.denom);
        if (ghz > best)
            best = ghz;
    }
    return best;
}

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
    qos_class_t qos = (core[0] == 'P') ? QOS_CLASS_USER_INTERACTIVE : QOS_CLASS_BACKGROUND;
    if (pthread_set_qos_class_self_np(qos, 0) != 0) {
        fprintf(stderr, "Failed to set QoS class\n");
        return 1;
    }
    double ghz_start = estimate_ghz();
    unsigned seed = (unsigned)time(NULL);
    srand(seed);

    printf("core,iters,experiment,rep,value\n");
    for (int a = optind + 1; a < argc; ++a) {
        const int slots = atoi(argv[a]);
        if (slots < 2) continue;
        const size_t bytes = (size_t)slots * STRIDE * sizeof(int);
        int *ptr = mmap(NULL, bytes, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        int *order = malloc((size_t)slots * sizeof(int));
        if (ptr == MAP_FAILED || !order) {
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
        _Pragma("clang loop unroll(disable)")
        for (int i = 0; i < slots; ++i) dep = ptr[dep];
        for (int r = 0; r < reps; ++r) {
            dep = 0;
            uint64_t t0 = stamp();
            _Pragma("clang loop unroll(disable)")
            for (int i = 0; i < slots; ++i) dep = ptr[dep];
            uint64_t t1 = stamp();
            timings[r] = t1 - t0;
        }
        for (int r = 0; r < reps; ++r)
            printf("%s,%d,RandomCycle,%d,%llu\n", core, slots, r + 1, (unsigned long long)timings[r]);
        munmap(ptr, bytes);
    }
    double ghz_end = estimate_ghz();
    fprintf(stderr, "core=%s\nseed=%u\nreps=%d\nstride_bytes=%d\nghz_start=%.2f\nghz_end=%.2f\n", core, seed,
            reps, STRIDE * (int)sizeof(int), ghz_start, ghz_end);
    return 0;
}
