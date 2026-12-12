#!/bin/sh
# Kept for macOS users who are used to "sh run_size.sh". It now calls run.py,
# which works on macOS and Windows. Set the device letter first:
#   LAP_DEVICE=a sh run_size.sh        (or: python3 run.py size --device a)
#   sudo LAP_DEVICE=a sh run_size.sh   (kperf cycles, macOS only)
set -e
cd "$(dirname "$0")"
exec python3 run.py size "$@"
