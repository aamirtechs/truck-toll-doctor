# Changelog

## 1.0.0 - 2026-11-29

Initial release.

* Toll transactions audit over a carrier's toll export CSV:
  duplicate toll charges (the same tag at the same
  facility inside a time window), tolls on days with no
  load assigned, tolls above a per-state expected cap,
  tolls with no receipt reference, tolls charged to a
  truck that was out of service that day, tolls in states
  the fleet never operated in, tolls dated after the
  as-of date, and duplicate transaction ids.
* Per-truck and per-state toll totals, sorted by total
  descending, with Decimal money math on the toll totals.
* Per-state caps with built-in defaults (TX 25.00, FL
  20.00, NY 45.00, NJ 40.00, PA 35.00, OH 20.00, IL
  25.00, IN 20.00, OK 30.00, KS 15.00, default 30.00 for
  unlisted states), overridable with a --cap-file.
* Optional reference files for the fleet-specific checks:
  --loads-file (load_id,truck,date), --out-of-service-file
  (truck,date), and --states-file (state). Without them
  those checks are skipped, except that a toll with no
  load id at all is still flagged.
* Duplicate detection on transponder id and facility
  inside --dup-minutes (default 30); a charge exactly 30
  minutes after the earlier one counts, 31 minutes does
  not.
* Future tolls are compared by calendar day against
  --as-of (default now); a toll on the as-of date passes.
* Data quality checks: duplicate transaction ids,
  malformed rows, invalid or missing dates, invalid or
  missing amounts, negative amounts, and missing
  transponder, truck, facility, or state.
* Defensive date parsing (ISO 8601 with or without a
  timezone, plus common day/month/year forms); a bad row
  is reported as a finding and never crashes the run.
  UTF-8 BOM headers and extra columns handled.
* Findings carry a transaction id, a rule name, a severity
  (error or warning), and a message; errors and warnings
  are counted in the summary.
* Text and --json output, --out file output,
  --cap-file, --loads-file, --out-of-service-file,
  --states-file, --dup-minutes, and --as-of thresholds,
  and a --check CI gate that exits 1 on errors (and on
  warnings with --strict).
* Zero dependencies, Python 3.9 or newer.
