# Build the benign user-space dependent-load latency probe.
# Usage: make        (builds ./lap_probe)
#        make clean

CC ?= cc
CFLAGS ?= -O2 -Wall -Wextra -std=c11

lap_probe: lap_probe.c
	$(CC) $(CFLAGS) -o $@ $<

.PHONY: clean
clean:
	rm -f lap_probe
