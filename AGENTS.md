# Repository instructions

- Do not use pnpm store or other commands that generate redundant files or code.
- Keep the workflow in the five Python CLIs under evaluation. Share schema and parsing
  in common.py. Store one metadata JSON and one raw CSV per session.
- Use pathlib, explicit encodings, and standard-library code for collection and
  validation. Keep platform probes optional. Support Windows and macOS.
- Run python -m pytest. Use temporary directories and explicitly synthetic fixtures.
- Only benchmark authorized local devices using benign workloads. Preserve raw
  attempts, failures, provenance, and the synthetic or measured origin.
- Report device comparisons descriptively. Hardware and OS effects can be confounded.
  Ordinary performance timings do not establish LAP activity or vulnerability absence.
