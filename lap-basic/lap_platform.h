// lap_platform.h
// Platform layer shared by lap_basic.c and lap_mem.c, so the same programs
// build on macOS (clang) and on Windows (MinGW-w64 gcc or clang).
//
//                 macOS (Apple Silicon)            Windows
//   timer         kperf cycles (sudo) or           x86-64: rdtsc, calibrated to ns
//                 mach_absolute_time               ARM64: QueryPerformanceCounter
//   serialize     isb                              lfence (x86) / isb (ARM64)
//   core select   QoS: USER_INTERACTIVE = P-core,  P: highest priority, power
//                 BACKGROUND = E-core              throttling off; E: EcoQoS
//                                                  (power throttling on). Windows
//                                                  only *prefers* E-cores on
//                                                  hybrid CPUs, it does not pin.
//   memory        mmap                             VirtualAlloc
//   rand          rand()                           two rand() calls (RAND_MAX is
//                                                  only 32767 on Windows)
//
// On macOS everything behaves exactly as before this file existed.

#ifndef LAP_PLATFORM_H
#define LAP_PLATFORM_H

#include <inttypes.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#if defined(_WIN32)
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <pthread.h>
#include <sys/mman.h>
#include <time.h>
#endif

#if defined(__APPLE__)
#include <dlfcn.h>
#include <mach/mach_time.h>
#endif

// Each program uses only some of these helpers.
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"

// ---------- loop without unrolling (one load instruction per experiment) ----------
#if defined(__clang__)
#define LAP_NO_UNROLL _Pragma("clang loop unroll(disable)")
#elif defined(__GNUC__)
#define LAP_NO_UNROLL _Pragma("GCC unroll 1")
#else
#define LAP_NO_UNROLL
#endif

// ---------- serializing instruction around timer reads ----------
static inline void lap_serialize(void)
{
#if defined(__aarch64__) || defined(_M_ARM64)
    __asm__ volatile("isb" ::: "memory");
#elif defined(__x86_64__) || defined(__i386__)
    __asm__ volatile("lfence" ::: "memory");
#else
    __asm__ volatile("" ::: "memory");
#endif
}

// ---------- monotonic clock in "ticks" ----------
// lap_clock_ns_per_tick() converts ticks to nanoseconds.
#if defined(__APPLE__)
static mach_timebase_info_data_t lap_tb;
static void lap_clock_init(void) { mach_timebase_info(&lap_tb); }
static inline uint64_t lap_clock(void) { return mach_absolute_time(); }
static double lap_clock_ns_per_tick(void) { return (double)lap_tb.numer / lap_tb.denom; }
static const char *const LAP_CLOCK_NAME = "mach_absolute_time";
#elif defined(_WIN32) && defined(__x86_64__)
// QueryPerformanceCounter is usually only 10 MHz (one tick = 100 ns), so the
// invariant TSC is read instead and converted to ns with a 50 ms calibration
// against QueryPerformanceCounter.
#include <x86intrin.h>
static double lap_ns_per_tsc;
static void lap_clock_init(void)
{
    LARGE_INTEGER f, q0, q1;
    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&q0);
    uint64_t t0 = __rdtsc();
    do {
        QueryPerformanceCounter(&q1);
    } while ((double)(q1.QuadPart - q0.QuadPart) / (double)f.QuadPart < 0.05);
    uint64_t t1 = __rdtsc();
    double ns = (double)(q1.QuadPart - q0.QuadPart) * 1e9 / (double)f.QuadPart;
    lap_ns_per_tsc = ns / (double)(t1 - t0);
}
static inline uint64_t lap_clock(void) { return __rdtsc(); }
static double lap_clock_ns_per_tick(void) { return lap_ns_per_tsc; }
static const char *const LAP_CLOCK_NAME = "rdtsc";
#elif defined(_WIN32)
static double lap_ns_per_qpc;
static void lap_clock_init(void)
{
    LARGE_INTEGER f;
    QueryPerformanceFrequency(&f);
    lap_ns_per_qpc = 1e9 / (double)f.QuadPart;
}
static inline uint64_t lap_clock(void)
{
    LARGE_INTEGER t;
    QueryPerformanceCounter(&t);
    return (uint64_t)t.QuadPart;
}
static double lap_clock_ns_per_tick(void) { return lap_ns_per_qpc; }
static const char *const LAP_CLOCK_NAME = "QueryPerformanceCounter";
#else
static void lap_clock_init(void) {}
static inline uint64_t lap_clock(void)
{
    struct timespec ts;
#if defined(CLOCK_MONOTONIC_RAW)
    clock_gettime(CLOCK_MONOTONIC_RAW, &ts);
#else
    clock_gettime(CLOCK_MONOTONIC, &ts);
#endif
    return (uint64_t)ts.tv_sec * 1000000000u + (uint64_t)ts.tv_nsec;
}
static double lap_clock_ns_per_tick(void) { return 1.0; }
static const char *const LAP_CLOCK_NAME = "clock_gettime";
#endif

static double lap_ticks_to_ns(uint64_t t) { return (double)t * lap_clock_ns_per_tick(); }

// ---------- kperf cycle counter (macOS + sudo only) ----------
#if defined(__APPLE__)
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
static int lap_old_force = 0;

static inline uint64_t lap_kperf_cycles(void)
{
    uint64_t c[KPC_MAX_COUNTERS];
    kpc_get_thread_counters(0, KPC_MAX_COUNTERS, c);
    return c[0]; // fixed counter 0 = cycles
}

static void lap_kperf_stop(void)
{
    kpc_set_thread_counting(0);
    kpc_set_counting(0);
    kpc_force_all_ctrs_set(lap_old_force);
}

static int lap_kperf_start(void)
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
    if (force_get(&lap_old_force) != 0) // fails without root
        return 0;
    if (kpc_force_all_ctrs_set(1) != 0)
        return 0;
    if (kpc_set_counting(KPC_CLASS_FIXED_MASK) != 0 ||
        kpc_set_thread_counting(KPC_CLASS_FIXED_MASK) != 0) {
        kpc_force_all_ctrs_set(lap_old_force);
        return 0;
    }
    atexit(lap_kperf_stop);
    return 1;
}
#else
static inline uint64_t lap_kperf_cycles(void) { return 0; }
static void lap_kperf_stop(void) {}
static int lap_kperf_start(void) { return 0; }
#endif

// ---------- clock estimate: 200 million dependent adds, adds / ns = GHz ----------
// Also gives the scheduler time to move the thread to the right core type.
// Returns 0 on CPUs without an assembly loop here.
static double lap_estimate_ghz(void)
{
    double best = 0;
    for (int r = 0; r < 5; ++r) {
        uint64_t n = 25000000, x = 0;
        uint64_t t0 = lap_clock();
#if defined(__aarch64__) || defined(_M_ARM64)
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
#elif defined(__x86_64__)
        // Recent Intel cores remove chains of "add immediate" at rename, so
        // x86 uses dependent multiplies instead: 3 cycles each on current
        // Intel and AMD cores, so 8 of them count as 24 "adds" below.
        x = 3;
        n = 25000000 / 3;
        __asm__ volatile(
            "1:\n"
            "imulq %0, %0\n"
            "imulq %0, %0\n"
            "imulq %0, %0\n"
            "imulq %0, %0\n"
            "imulq %0, %0\n"
            "imulq %0, %0\n"
            "imulq %0, %0\n"
            "imulq %0, %0\n"
            "subq $1, %1\n"
            "jnz 1b\n"
            : "+r"(x), "+r"(n)
            :
            : "cc");
#else
        (void)x;
        (void)n;
        return 0;
#endif
        uint64_t t1 = lap_clock();
        double ghz = 200000000.0 / lap_ticks_to_ns(t1 - t0);
        if (ghz > best)
            best = ghz;
    }
    return best;
}

// ---------- choose P-core ('P') or E-core ('E') ----------
// Returns 0 on success. *method says what was done (written to the info file).
#if defined(_WIN32)
// Declared here because older MinGW headers do not have them.
typedef struct {
    ULONG Version;
    ULONG ControlMask;
    ULONG StateMask;
} LAP_THREAD_POWER_THROTTLING_STATE;
#define LAP_THREAD_POWER_THROTTLING_CURRENT_VERSION 1
#define LAP_THREAD_POWER_THROTTLING_EXECUTION_SPEED 0x1
#define LAP_THREAD_POWER_THROTTLING 3 // THREAD_INFORMATION_CLASS ThreadPowerThrottling
typedef BOOL(WINAPI *lap_set_thread_info_t)(HANDLE, int, LPVOID, DWORD);
#endif

static int lap_select_core(char core, const char **method)
{
#if defined(__APPLE__)
    qos_class_t qos = (core == 'P') ? QOS_CLASS_USER_INTERACTIVE : QOS_CLASS_BACKGROUND;
    *method = (core == 'P') ? "qos_user_interactive" : "qos_background";
    return pthread_set_qos_class_self_np(qos, 0) != 0;
#elif defined(_WIN32)
    HANDLE self = GetCurrentThread();
    SetThreadPriority(self, core == 'P' ? THREAD_PRIORITY_HIGHEST : THREAD_PRIORITY_LOWEST);
    lap_set_thread_info_t set_info = (lap_set_thread_info_t)(void (*)(void))GetProcAddress(
        GetModuleHandleA("kernel32.dll"), "SetThreadInformation");
    if (!set_info) {
        *method = (core == 'P') ? "priority_highest" : "priority_lowest(no_ecoqos_api)";
        return 0;
    }
    LAP_THREAD_POWER_THROTTLING_STATE s;
    s.Version = LAP_THREAD_POWER_THROTTLING_CURRENT_VERSION;
    s.ControlMask = LAP_THREAD_POWER_THROTTLING_EXECUTION_SPEED;
    s.StateMask = (core == 'E') ? LAP_THREAD_POWER_THROTTLING_EXECUTION_SPEED : 0;
    int ok = set_info(self, LAP_THREAD_POWER_THROTTLING, &s, sizeof(s)) != 0;
    if (core == 'P')
        *method = ok ? "priority_highest+throttling_off" : "priority_highest";
    else
        *method = ok ? "priority_lowest+ecoqos" : "priority_lowest(ecoqos_failed)";
    return 0;
#else
    (void)core;
    *method = "none";
    return 0;
#endif
}

// ---------- page-aligned zeroed memory ----------
static void *lap_alloc(size_t bytes)
{
#if defined(_WIN32)
    return VirtualAlloc(NULL, bytes, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
#else
    void *p = mmap(NULL, bytes, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    return p == MAP_FAILED ? NULL : p;
#endif
}

static void lap_free(void *p, size_t bytes)
{
#if defined(_WIN32)
    (void)bytes;
    VirtualFree(p, 0, MEM_RELEASE);
#else
    munmap(p, bytes);
#endif
}

// ---------- random numbers ----------
// On macOS rand() already covers 0..2^31-1, so it is used as is (the
// replay tool depends on that). Where RAND_MAX is small (Windows: 32767)
// two calls are combined so indices can reach the whole array.
static inline unsigned lap_rand(void)
{
#if RAND_MAX >= 0x7fffffff
    return (unsigned)rand();
#else
    return ((unsigned)rand() << 15) ^ (unsigned)rand();
#endif
}

#pragma GCC diagnostic pop

#endif // LAP_PLATFORM_H
