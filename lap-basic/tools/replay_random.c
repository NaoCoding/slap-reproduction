// replay_random.c
// Rebuild the Random array of one lap_basic run from its seed and follow
// the chain, to see where it ends up (for example ptr[x] == x).
// Usage: ./replay_random seed first_iters step target_iters
//   first_iters/step: the iters list of that run (run.sh: 10 10; run_size.sh: N N)
// It replays the rand() calls in the same order as lap_basic.c, so build it
// on the same OS as the run (rand() differs between macOS and Windows).

#include <stdio.h>
#include <stdlib.h>

#include "../lap_platform.h"

#define STRIDE 8
#define PAGE_SZ 16384

int main(int argc, char *argv[])
{
    if (argc < 5) {
        fprintf(stderr, "Usage: %s seed first_iters step target_iters\n", argv[0]);
        return 1;
    }
    unsigned seed = (unsigned)strtoul(argv[1], NULL, 10);
    int first = atoi(argv[2]), step = atoi(argv[3]), target = atoi(argv[4]);
    srand(seed);
    for (int iters = first; iters <= target; iters += step) {
        long pages = 1 + ((long)iters * STRIDE * 4) / PAGE_SZ;
        int write_max = (int)(pages * PAGE_SZ / 4);
        int *ptr = malloc((size_t)write_max * sizeof(int));
        for (int i = 0; i < write_max; ++i) ptr[i] = (int)(lap_rand() % (unsigned)write_max);
        if (iters == target) {
            int dep = 0, *seen = calloc((size_t)write_max, sizeof(int));
            int step_no = 0, cycle_start = -1;
            while (step_no < iters + 1 && !seen[dep]) {
                seen[dep] = ++step_no;
                dep = ptr[dep];
            }
            if (!seen[dep]) {
                printf("iters=%d: no repeat within %d loads\n", iters, iters);
                return 0;
            }
            cycle_start = seen[dep];
            printf("iters=%d write_max=%d: chain enters a loop after %d loads, loop length %d (at index %d, ptr[%d]=%d)\n",
                   iters, write_max, cycle_start - 1, step_no - cycle_start + 1, dep, dep, ptr[dep]);
            return 0;
        }
        for (int i = 0; i < write_max; ++i) lap_rand(); // SA+RV fill
        free(ptr);
    }
    return 0;
}
