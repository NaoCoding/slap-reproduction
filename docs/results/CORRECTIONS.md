# Data corrections

## raw-c.csv (device C, session 23a04c736f00488cb674c5fbeb484ab5)

- Problem: all 90 data rows had 9 fields while the header has 10; the trailing
  empty `error` field (and its comma) was missing. Likely lost when the file was
  re-added in commit e7ef1e7. All rows have `exit_status` 0.
- Correction: appended an empty `error` field to each data row in the analysis
  copy `results/device-c/raw.csv`. No measured values were changed.
- The committed file `docs/results/raw-c.csv` is kept unmodified as provenance.
  - original sha256: 497ad8b1742723b7ea09401299fe689f6754e118e72c0966241a84e21981bdcd
  - corrected copy sha256: 9e0fefd041edb4ad83123502e9534cd94ab222d836bd1df42593476dacdfa17d
- Corrected by Member C on 2026-12-11.
