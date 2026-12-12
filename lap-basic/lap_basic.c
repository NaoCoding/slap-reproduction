// lap_basic.c
// SLAP paper Section 4.1-4.2 basic measurement (Striding / Random / SA+RV).
// Based on slap/raw-loop.c in https://github.com/slap-flop/slap-artifacts
// Changes so it runs on a normal macOS without kernel patches:
//   - choose P-core or E-core with pthread_set_qos_class_self_np (paper Sec 4.1)
//   - count cycles with the kperf framework when run with sudo,
//     otherwise use mach_absolute_time (nanoseconds)
// It also builds on Windows (MinGW-w64 gcc or clang); see lap_platform.h for
// what each platform uses. Only Apple CPUs are expected to have the LAP.
//   - loops are not unrolled, so each loop reads the array with one load
//     instruction (dep is volatile, so it is also read from and written
//     back to the stack every iteration)
//
// Usage: ./lap_basic [-n min_iters] [-x max_iters] [-s step] [-r reps] [-f artifact|paper] P|E
//   default: 10..1000 step 10, 100 reps, SA+RV values filled like raw-loop.c
//   -f paper: SA+RV values are random nonzero multiples of S (paper Sec 4.2 text)
// Build with -DPAD=N to put N nop instructions in front of the code, which
// moves every loop to a different address (used by run_layout.sh).
// Output: CSV on stdout (core,iters,experiment,rep,value), info on stderr.

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include "lap_platform.h"

#ifndef STRIDE
#define STRIDE 8        // 8 ints * 4 bytes = 32 bytes, same as the paper
#endif
#define REPS_DEFAULT 100 // median of 100 runs, same as the paper
#define REPS_MAX 1000
#define PAGE_SZ 16384
#define ITERS_MIN 10
#define ITERS_MAX 1000
#define ITERS_STEP 10

#ifndef PAD
#define PAD 0
#endif
#define STR_(x) #x
#define STR(x) STR_(x)
// Never executed. Only shifts the addresses of the code after it.
// One nop is 4 bytes on ARM64 and 1 byte on x86-64.
__asm__(".text\n.p2align 2\n_lap_pad:\n.rept " STR(PAD) "\nnop\n.endr\n");

// ---------- timer: kperf cycles (macOS + root) or the OS clock ----------

static int use_cycles = 0;

static inline uint64_t stamp(void)
{
    if (use_cycles)
        return lap_kperf_cycles();
    lap_serialize();
    uint64_t t = lap_clock();
    lap_serialize();
    return t;
}

// ---------- helpers ----------

static inline __attribute__((always_inline)) int min_int(int a, int b)
{
    return (a < b) ? a : b;
}

static int cmp_u64(const void *a, const void *b)
{
    uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
    return (x > y) - (x < y);
}

static uint64_t timings[REPS_MAX];
static int REPS = REPS_DEFAULT;
static const char *core_name;

static void print_timings(int iters, const char *exp)
{
    for (int r = 0; r < REPS; ++r)
        printf("%s,%d,%s,%d,%" PRIu64 "\n", core_name, iters, exp, r + 1, timings[r]);
}

// Dry run first (brings every address into the cache, so the speedup
// cannot come from prefetching), then time the same loop REPS times.
// Each use of this macro makes its own loop, so each experiment has
// its own load instruction address.
#define MEASURE(ITERS, BODY)                                   \
    do {                                                       \
        volatile int dep = 0;                                  \
        LAP_NO_UNROLL                                          \
        for (int i = 0; i < (ITERS); ++i) { BODY; }            \
        for (int r = 0; r < REPS; ++r) {                       \
            dep = 0;                                           \
            uint64_t t0 = stamp();                             \
            LAP_NO_UNROLL                                      \
            for (int i = 0; i < (ITERS); ++i) { BODY; }        \
            uint64_t t1 = stamp();                             \
            timings[r] = t1 - t0;                              \
        }                                                      \
    } while (0)

static void usage(const char *prog)
{
    fprintf(stderr, "Usage: %s [-n min_iters] [-x max_iters] [-s step] [-r reps] [-f artifact|paper] P|E\n", prog);
}

int main(int argc, char *argv[])
{
    int iters_min = ITERS_MIN, iters_max = ITERS_MAX, iters_step = ITERS_STEP;
    int paper_fill = 0;
    int opt;
    while ((opt = getopt(argc, argv, "n:x:s:r:f:")) != -1) {
        switch (opt) {
        case 'n': iters_min = atoi(optarg); break;
        case 'x': iters_max = atoi(optarg); break;
        case 's': iters_step = atoi(optarg); break;
        case 'r': REPS = atoi(optarg); break;
        case 'f':
            if (strcmp(optarg, "paper") == 0) paper_fill = 1;
            else if (strcmp(optarg, "artifact") == 0) paper_fill = 0;
            else { usage(argv[0]); return 1; }
            break;
        default: usage(argv[0]); return 1;
        }
    }
    if (optind >= argc || (strcmp(argv[optind], "P") != 0 && strcmp(argv[optind], "E") != 0)) {
        usage(argv[0]);
        return 1;
    }
    core_name = argv[optind];
    // Old style still works: ./lap_basic P max_iters step
    if (optind + 1 < argc) iters_max = atoi(argv[optind + 1]);
    if (optind + 2 < argc) iters_step = atoi(argv[optind + 2]);
    if (iters_min < 1 || iters_max < iters_min || iters_step < 1 || REPS < 1 || REPS > REPS_MAX) {
        fprintf(stderr, "Bad iters, step or reps\n");
        return 1;
    }
    lap_clock_init();

    // macOS: P-core = highest QoS, E-core = background QoS (runs only on E-cores).
    const char *core_select;
    if (lap_select_core(core_name[0], &core_select) != 0) {
        fprintf(stderr, "Failed to set QoS class\n");
        return 1;
    }

    use_cycles = lap_kperf_start();
    double ghz_start = lap_estimate_ghz();

    // kperf check: the cycle counter must move during real work.
    if (use_cycles) {
        uint64_t c0 = stamp();
        lap_estimate_ghz();
        uint64_t c1 = stamp();
        if (c1 - c0 < 1000000) {
            lap_kperf_stop();
            use_cycles = 0;
        }
    }

    // Cost of two back-to-back timer reads (median of 1000).
    uint64_t ov[1000];
    for (int i = 0; i < 1000; ++i) {
        uint64_t a = stamp();
        uint64_t b = stamp();
        ov[i] = b - a;
    }
    qsort(ov, 1000, sizeof(uint64_t), cmp_u64);

    unsigned seed = (unsigned)time(NULL);
    srand(seed);

    printf("core,iters,experiment,rep,value\n");
    for (int iters = iters_min; iters <= iters_max; iters += iters_step) {
        // Same buffer size rule as raw-loop.c
        const long pages = 1 + ((long)iters * STRIDE * (long)sizeof(int)) / PAGE_SZ;
        const int write_max = (int)(pages * PAGE_SZ / (long)sizeof(int));
        int *ptr = lap_alloc((size_t)pages * PAGE_SZ);
        if (!ptr) {
            fprintf(stderr, "mmap failed\n");
            return 1;
        }

        // Random: random in-bounds indices (random addresses + random values)
        for (int i = 0; i < write_max; ++i)
            ptr[i] = (int)(lap_rand() % (unsigned)write_max);
        MEASURE(iters, dep = ptr[dep]);
        print_timings(iters, "Random");

        // Striding: index k*S holds (k+1)*S (striding addresses + striding values)
        memset(ptr, 0, pages * PAGE_SZ);
        for (int idx = 0; idx + STRIDE < write_max; idx += STRIDE)
            ptr[idx] = idx + STRIDE;
        MEASURE(iters, dep = ptr[dep]);
        print_timings(iters, "Striding");

        // SA+RV: values are random, but dep += min(value, S) makes the
        // addresses stride by S (striding addresses + random values).
        // artifact: random in [S, write_max) like raw-loop.c
        // paper: random nonzero multiples of S like the text of Sec 4.2
        for (int i = 0; i < write_max; ++i) {
            if (paper_fill)
                ptr[i] = STRIDE * (1 + (int)(lap_rand() % (unsigned)(write_max / STRIDE - 1)));
            else
                ptr[i] = STRIDE + (int)(lap_rand() % (unsigned)(write_max - STRIDE));
        }
        MEASURE(iters, dep += min_int(ptr[dep], STRIDE));
        print_timings(iters, "SA+RV");

        lap_free(ptr, (size_t)pages * PAGE_SZ);
    }

    double ghz_end = lap_estimate_ghz();
    fprintf(stderr, "core=%s\n", core_name);
    fprintf(stderr, "core_select=%s\n", core_select);
    fprintf(stderr, "timer=%s\n", use_cycles ? "kperf" : LAP_CLOCK_NAME);
    fprintf(stderr, "unit=%s\n", use_cycles ? "cycles" : "ticks");
    fprintf(stderr, "ns_per_tick=%.6f\n", lap_clock_ns_per_tick());
    fprintf(stderr, "timer_overhead_median=%" PRIu64 "\n", ov[500]);
    fprintf(stderr, "ghz_start=%.2f\n", ghz_start);
    fprintf(stderr, "ghz_end=%.2f\n", ghz_end);
    fprintf(stderr, "stride_bytes=%d\n", STRIDE * (int)sizeof(int));
    fprintf(stderr, "reps=%d\n", REPS);
    fprintf(stderr, "seed=%u\n", seed);
    fprintf(stderr, "sarv_fill=%s\n", paper_fill ? "paper" : "artifact");
    fprintf(stderr, "pad_nops=%d\n", PAD);
    return 0;
}
