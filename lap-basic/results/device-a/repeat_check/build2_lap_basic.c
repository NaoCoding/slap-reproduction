// lap_basic.c
// SLAP paper Section 4.1-4.2 basic measurement (Striding / Random / SA+RV).
// Based on slap/raw-loop.c in https://github.com/slap-flop/slap-artifacts
// Changes so it runs on a normal macOS without kernel patches:
//   - choose P-core or E-core with pthread_set_qos_class_self_np (paper Sec 4.1)
//   - count cycles with the kperf framework when run with sudo,
//     otherwise use mach_absolute_time (nanoseconds)
//   - loops are not unrolled, so each loop has one load instruction
//
// Usage: ./lap_basic P   or   ./lap_basic E   (optional: max_iters step)
// Output: CSV on stdout (core,iters,experiment,rep,value), info on stderr.

#include <dlfcn.h>
#include <mach/mach_time.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>

#define STRIDE 8        // 8 ints * 4 bytes = 32 bytes, same as the paper
#define REPS 100        // median of 100 runs, same as the paper
#define PAGE_SZ 16384
#define ITERS_MIN 10
#define ITERS_MAX 1000
#define ITERS_STEP 10

// ---------- timer: kperf cycles (root) or mach_absolute_time ----------

#define KPC_CLASS_FIXED_MASK 1
#define KPC_MAX_COUNTERS 32

typedef int (*kpc_get_int_t)(int *);
typedef int (*kpc_set_int_t)(int);
typedef int (*kpc_set_u32_t)(uint32_t);
typedef int (*kpc_get_thread_counters_t)(uint32_t, uint32_t, uint64_t *);

static kpc_set_int_t kpc_force_all_ctrs_set;
static kpc_set_u32_t kpc_set_counting;
static kpc_set_u32_t kpc_set_thread_counting;
static kpc_get_thread_counters_t kpc_get_thread_counters;
static int use_cycles = 0;
static int old_force = 0;
static mach_timebase_info_data_t tb;

static inline uint64_t stamp(void)
{
    if (use_cycles) {
        uint64_t c[KPC_MAX_COUNTERS];
        kpc_get_thread_counters(0, KPC_MAX_COUNTERS, c);
        return c[0]; // fixed counter 0 = cycles
    }
    __asm__ volatile("isb" ::: "memory");
    uint64_t t = mach_absolute_time();
    __asm__ volatile("isb" ::: "memory");
    return t;
}

static double ticks_to_ns(uint64_t t)
{
    return (double)t * tb.numer / tb.denom;
}

static void kperf_stop(void)
{
    kpc_set_thread_counting(0);
    kpc_set_counting(0);
    kpc_force_all_ctrs_set(old_force);
}

static int kperf_start(void)
{
    void *lib = dlopen("/System/Library/PrivateFrameworks/kperf.framework/kperf", RTLD_LAZY);
    if (!lib)
        return 0;
    kpc_get_int_t force_get = (kpc_get_int_t)dlsym(lib, "kpc_force_all_ctrs_get");
    kpc_force_all_ctrs_set = (kpc_set_int_t)dlsym(lib, "kpc_force_all_ctrs_set");
    kpc_set_counting = (kpc_set_u32_t)dlsym(lib, "kpc_set_counting");
    kpc_set_thread_counting = (kpc_set_u32_t)dlsym(lib, "kpc_set_thread_counting");
    kpc_get_thread_counters = (kpc_get_thread_counters_t)dlsym(lib, "kpc_get_thread_counters");
    if (!force_get || !kpc_force_all_ctrs_set || !kpc_set_counting ||
        !kpc_set_thread_counting || !kpc_get_thread_counters)
        return 0;
    if (force_get(&old_force) != 0) // fails without root
        return 0;
    if (kpc_force_all_ctrs_set(1) != 0)
        return 0;
    if (kpc_set_counting(KPC_CLASS_FIXED_MASK) != 0 ||
        kpc_set_thread_counting(KPC_CLASS_FIXED_MASK) != 0) {
        kpc_force_all_ctrs_set(old_force);
        return 0;
    }
    atexit(kperf_stop);
    return 1;
}

// ---------- check which core type we are on ----------

// 200 million dependent adds take 200 million cycles, so adds / ns = GHz.
static double estimate_ghz(void)
{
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
        double ghz = 200000000.0 / ticks_to_ns(t1 - t0);
        if (ghz > best)
            best = ghz;
    }
    return best;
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

static uint64_t timings[REPS];
static const char *core_name;

static void print_timings(int iters, const char *exp)
{
    for (int r = 0; r < REPS; ++r)
        printf("%s,%d,%s,%d,%llu\n", core_name, iters, exp, r + 1,
               (unsigned long long)timings[r]);
}

// Dry run first (brings every address into the cache, so the speedup
// cannot come from prefetching), then time the same loop REPS times.
// Each use of this macro makes its own loop, so each experiment has
// its own load instruction address.
#define MEASURE(ITERS, BODY)                                   \
    do {                                                       \
        volatile int dep = 0;                                  \
        _Pragma("clang loop unroll(disable)")                  \
        for (int i = 0; i < (ITERS); ++i) { BODY; }            \
        for (int r = 0; r < REPS; ++r) {                       \
            dep = 0;                                           \
            uint64_t t0 = stamp();                             \
            _Pragma("clang loop unroll(disable)")              \
            for (int i = 0; i < (ITERS); ++i) { BODY; }        \
            uint64_t t1 = stamp();                             \
            timings[r] = t1 - t0;                              \
        }                                                      \
    } while (0)

int main(int argc, char *argv[])
{
    if (argc < 2 || argc > 4 || (strcmp(argv[1], "P") != 0 && strcmp(argv[1], "E") != 0)) {
        fprintf(stderr, "Usage: %s P|E [max_iters] [step]\n", argv[0]);
        return 1;
    }
    core_name = argv[1];
    // Default 10..1000 step 10 like the paper. Larger max is for newer chips.
    const int iters_max = (argc >= 3) ? atoi(argv[2]) : ITERS_MAX;
    const int iters_step = (argc >= 4) ? atoi(argv[3]) : ITERS_STEP;
    if (iters_max < ITERS_MIN || iters_step < 1) {
        fprintf(stderr, "Bad max_iters or step\n");
        return 1;
    }
    mach_timebase_info(&tb);

    // P-core: highest QoS. E-core: background QoS (runs only on E-cores).
    qos_class_t qos = (core_name[0] == 'P') ? QOS_CLASS_USER_INTERACTIVE : QOS_CLASS_BACKGROUND;
    if (pthread_set_qos_class_self_np(qos, 0) != 0) {
        fprintf(stderr, "Failed to set QoS class\n");
        return 1;
    }

    use_cycles = kperf_start();
    double ghz_start = estimate_ghz();

    // kperf check: the cycle counter must move during real work.
    if (use_cycles) {
        uint64_t c0 = stamp();
        estimate_ghz();
        uint64_t c1 = stamp();
        if (c1 - c0 < 1000000) {
            kperf_stop();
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
    for (int iters = ITERS_MIN; iters <= iters_max; iters += iters_step) {
        // Same buffer size rule as raw-loop.c
        const int pages = 1 + (iters * STRIDE * (int)sizeof(int)) / PAGE_SZ;
        const int write_max = pages * PAGE_SZ / (int)sizeof(int);
        int *ptr = mmap(NULL, pages * PAGE_SZ, PROT_READ | PROT_WRITE,
                        MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (ptr == MAP_FAILED) {
            fprintf(stderr, "mmap failed\n");
            return 1;
        }

        // Random: random in-bounds indices (random addresses + random values)
        for (int i = 0; i < write_max; ++i)
            ptr[i] = rand() % write_max;
        MEASURE(iters, dep = ptr[dep]);
        print_timings(iters, "Random");

        // Striding: index k*S holds (k+1)*S (striding addresses + striding values)
        memset(ptr, 0, pages * PAGE_SZ);
        for (int idx = 0; idx + STRIDE < write_max; idx += STRIDE)
            ptr[idx] = idx + STRIDE;
        MEASURE(iters, dep = ptr[dep]);
        print_timings(iters, "Striding");

        // SA+RV: values are random, but dep += min(value, S) makes the
        // addresses stride by S (striding addresses + random values)
        for (int i = 0; i < write_max; ++i)
            ptr[i] = STRIDE + rand() % (write_max - STRIDE);
        MEASURE(iters, dep += min_int(ptr[dep], STRIDE));
        print_timings(iters, "SA+RV");

        munmap(ptr, pages * PAGE_SZ);
    }

    double ghz_end = estimate_ghz();
    fprintf(stderr, "core=%s\n", core_name);
    fprintf(stderr, "timer=%s\n", use_cycles ? "kperf" : "mach_absolute_time");
    fprintf(stderr, "unit=%s\n", use_cycles ? "cycles" : "ticks");
    fprintf(stderr, "ns_per_tick=%.6f\n", ticks_to_ns(1000000) / 1000000.0);
    fprintf(stderr, "timer_overhead_median=%llu\n", (unsigned long long)ov[500]);
    fprintf(stderr, "ghz_start=%.2f\n", ghz_start);
    fprintf(stderr, "ghz_end=%.2f\n", ghz_end);
    fprintf(stderr, "stride_bytes=%d\n", STRIDE * (int)sizeof(int));
    fprintf(stderr, "reps=%d\n", REPS);
    fprintf(stderr, "seed=%u\n", seed);
    return 0;
}
