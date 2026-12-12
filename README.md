# Cross-device performance evaluation

This course-project toolkit records and compares benign local Python performance
measurements. The research context is [SLAP: Data Speculation Attacks via Load Address Prediction on Apple Silicon](https://casa.rub.de/forschung/publikationen/detail/slap-data-speculation-attacks-via-load-address-prediction-on-apple-silicon)
(IEEE Symposium on Security and Privacy, 2025). The benchmarks measure ordinary
workload performance and cannot establish LAP activity or vulnerability absence.

## 1. Collect a session on each MacBook

On each MacBook, open a terminal in the repository root and run the same command
with Python 3.11 or newer.

```sh
python -m evaluation.run_benchmarks result --repeats 30
```

The command creates `result/` with `metadata.json` and `raw.csv`. Send the entire
directory to Member C, even if some attempts failed. Keep
`.device-id` on the original device so later sessions reuse its anonymous ID.
Use a new output directory when recording another session.

### 1b. Collect the address-predictability probe (optional, Apple Silicon)

This runs the benign `lap_probe` (see `experiments/lap_probe/`) instead of the
Python workloads. It needs a C compiler (the Xcode command-line tools on macOS).
It is a precondition check for Load Address Prediction, **not** a reproduction
of SLAP: a strided-faster result is also what an ordinary prefetcher produces,
and no difference does not prove a device is unaffected.

```sh
make -C experiments/lap_probe
python -m evaluation.run_benchmarks result-lap --suite lap_probe --repeats 30
```

`result-lap/` has the same two files and the same schema as a Python session,
so the validate, analyze, and plot steps below work on it unchanged. Send the
directory to Member C. Keep Python and LAP sessions in separate directories; the
tools analyze one suite at a time.

### 1c. Collect the LAP characterization suite (optional, Apple Silicon)

This runs 25 probe modes: an L1 load-to-use test, dependent vs independent loads,
a training/recovery series, and a stride sweep across page boundaries. See
`experiments/lap_probe/README.md` for how to read each one.

```sh
make -C experiments/lap_probe
python -m evaluation.run_benchmarks result-char --suite lap_char --repeats 30
```

Send `result-char/` as its own session directory. The same limits apply: the
results can be consistent with LAP but never prove it.

## 2. Assemble the three sessions on the analysis computer

Copy each `result/` directory into `results/` under Member C's repository root,
renaming the copies to `device-a/`, `device-b/`, and `device-c/`.
The following commands take **session directories** as inputs. Each directory
must contain both files.

```text
results/
  device-a/
    metadata.json
    raw.csv
  device-b/
    metadata.json
    raw.csv
  device-c/
    metadata.json
    raw.csv
```

From the repository root on the analysis computer, install the dependencies.

```sh
python -m pip install -r requirements.txt
```

## 3. Validate the input sessions

Run this command first. It prints the number of sessions, attempts, and failed
attempts. If it reports a validation error, check the indicated session before
continuing. Recorded benchmark failures can still be valid data.

```sh
python -m evaluation.validate_results results/device-a results/device-b results/device-c
```

## 4. Write the summary CSV

This reads the three session directories and creates `results/summary.csv`,
with one row per benchmark and session. The row includes attempt and failure
counts, along with statistics calculated from successful attempts.

```sh
python -m evaluation.analyze results/device-a results/device-b results/device-c --output results/summary.csv
```

## 5. Generate the comparison figures

This reads the same session directories and creates PNG and SVG figures in
`results/figures/`. For a repeat export, give either command a new output path.

```sh
python -m evaluation.plot results/device-a results/device-b results/device-c --output results/figures
```

## Run the tests

```sh
python -m pytest
```

See [CLI and data format](evaluation/README.md), [methodology](docs/methodology.md),
and [environment notes](docs/environments.md).
