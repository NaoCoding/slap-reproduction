# Cross-device performance evaluation

This course-project toolkit records and compares benign local Python performance
measurements. The research context is [SLAP: Data Speculation Attacks via Load Address Prediction on Apple Silicon](https://casa.rub.de/forschung/publikationen/detail/slap-data-speculation-attacks-via-load-address-prediction-on-apple-silicon)
(IEEE Symposium on Security and Privacy, 2025). The benchmarks measure ordinary
workload performance and cannot establish LAP activity or vulnerability absence.

Run from the repository root with Python 3.11 or newer.

```sh
python -m pip install -r requirements.txt
python -m evaluation.run_benchmarks results/device-a --repeats 30
```

Each teammate uses a distinct directory name and shares the complete session
directory, containing both metadata.json and raw.csv. Keep the local .device-id
file on the device to reuse its anonymous ID across sessions. On the analysis
machine, assemble the directories under results and run the following commands.

```sh
python -m evaluation.validate_results results/device-a results/device-b results/device-c
python -m evaluation.analyze results/device-a results/device-b results/device-c --output results/summary.csv
python -m evaluation.plot results/device-a results/device-b results/device-c --output results/figures
python -m pytest
```

See [CLI and data format](evaluation/README.md), [methodology](docs/methodology.md),
and [environment notes](docs/environments.md).
