# Environments

Collect the team data on authorized MacBooks. On macOS the collector uses a small
allowlist of sysctl keys for model, chip, and RAM, platform.mac_ver for the
macOS version, and platform.machine for the Python process architecture. Use native
arm64 Python on Apple Silicon when comparing native performance. Under translation
the reported process architecture can differ from the chip architecture.

Clang and Git are optional, and an unavailable probe yields null. The benchmark
workloads require Python alone. Windows supports CLI development and functional
checks, and Mac-specific metadata and RAM are null there. Windows runs measure
the local Windows environment and should stay outside the team MacBook report.

Use Python 3.11 or newer and run from the repository root. Record the exact
Python and dependency versions used, the Git revision, and whether there were
uncommitted workload changes. Each bundle captures the metadata available at
collection time. Keep the random ID file local across sessions. The collector
does not query serial numbers, hardware UUIDs, hostnames, or user accounts.
