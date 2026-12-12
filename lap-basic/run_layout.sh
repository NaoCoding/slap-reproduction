#!/bin/sh
# Kept for macOS users who are used to "sh run_layout.sh". It now calls run.py,
# which works on macOS and Windows. Set the device letter first:
#   LAP_DEVICE=a sh run_layout.sh        (or: python3 run.py layout --device a)
#   sudo LAP_DEVICE=a sh run_layout.sh   (kperf cycles, macOS only)
set -e
cd "$(dirname "$0")"
exec python3 run.py layout "$@"
