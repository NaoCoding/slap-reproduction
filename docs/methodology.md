# Methodology

Use authorized local computers and agree on the repository revision, repeat count,
Python version, and preparation before collection. Record actual power mode,
charging state, foreground applications, and deviations in a session log. Run
each session uninterrupted. Preserve its raw CSV and metadata together.

Each repeat launches three standard-library workloads in a fixed order.
Version 1 uses a seeded sort of 200,000 32-bit integers, SHA-256 of a
16 MiB generated buffer, and zlib level-6 compression of an 8 MiB generated
buffer. Durations are monotonic elapsed nanoseconds and include process startup,
input creation, workload execution, and process exit. All attempts, including
the first, are retained. Changing a workload or what its timer measures
requires a version bump in the benchmark registry.

Summary rows represent one benchmark per device session. Attempt and failure
counts cover all runs. Descriptive statistics use successful runs and include
sample standard deviation, inclusive quartile interpolation for IQR,
and the coefficient of variation (100 times sample standard deviation divided
by the mean). Sample dispersion and the two-sided 95% Student t interval for the
mean require at least two successes. With one success the IQR is blank. Groups
with zero successes retain counts and blank statistics. Figures show successful
durations in milliseconds. Run-to-run plots leave gaps at failed repeats.

The t interval assumes approximately independent observations with an
approximately normal sampling distribution for the mean. Sequential repeats can
share thermal state and background load, so treat these intervals as nominal
within-session estimates. They do not quantify uncertainty across computers or
sessions. A small sample or many failed runs limits interpretation.

Each device and software environment is a composite condition. Hardware and
macOS effects cannot be isolated when both differ, and the three computers are
not a representative sample. Ordinary timing differences cannot establish LAP
activity. Failure to observe a timing signal cannot establish vulnerability
absence. Keep synthetic fixtures out of empirical results.
