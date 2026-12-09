# truck-toll-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/truck-toll-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/truck-toll-doctor/issues)

A zero-dependency Python CLI that audits a carrier's toll
transactions CSV export for the charges that cost a fleet
real money: duplicate toll charges (the same tag charged
twice at the same facility inside a short time window),
tolls on days with no load assigned, tolls above a
per-state expected cap, tolls with no receipt reference,
tolls charged to a truck that was out of service that day,
tolls in states the fleet never operated in, tolls dated
after the as-of date, and bad data such as malformed rows,
invalid dates, and invalid or missing amounts. It also
prints per-truck and per-state toll totals, so a fleet
manager can see where the toll money actually goes.

Toll tags and fleet fuel card portals list charges inside
paid accounts, but no free offline CLI audits a whole toll
export for duplicates, orphan charges, and missing
receipts before the statement is paid. This tool does
that audit offline, from the export alone.

## Install

Requires Python 3.9 or newer. No dependencies beyond the
standard library.

```bash
pip install truck-toll-doctor
```

Or run it straight from the source checkout:

```bash
python3 truck_toll_doctor.py examples/sample.csv --as-of 2026-11-28 --loads-file examples/loads.csv --out-of-service-file examples/out-of-service.csv --states-file examples/operating-states.csv --cap-file examples/caps.csv
```

## Input format

A CSV export with a header row, one row per toll charge.
Columns used: `transaction_id` (or `transaction`, `id`),
`transponder_id` (or `transponder`, `tag_id`, `tag`,
`tag_number`), `truck` (or `truck_id`, `unit`, `unit_id`),
`date` (or `transaction_date`, `datetime`, `timestamp`,
`toll_date`), `facility` (or `toll_facility`, `plaza`,
`toll_plaza`, `facility_name`), `state` (or `state_code`),
`amount` (or `toll_amount`, `charge`, `toll_charge`),
`load_id` (or `load`), and `receipt_reference` (or
`receipt_ref`, `receipt`, `receipt_number`, `receipt_id`).
Extra columns are ignored, so a full export works as-is.
A UTF-8 BOM header is handled. Only `transaction_id` is
required; the other columns are optional, and the checks
that need a missing column are skipped.

Dates accept ISO 8601 with or without a timezone
(`2026-11-20`, `2026-11-20 08:15`,
`2026-11-20T08:15:00Z`), plus day/month/year and
month/day/year forms. A date with no timezone is read as
UTC. Amounts accept a plain number, with an optional
dollar sign and thousands commas. If an amount contains a comma, enclose the CSV field in double quotes, for example `"$1,200.00"`.

```csv
transaction_id,transponder_id,truck,date,facility,state,amount,load_id,receipt_reference
T-101,TAG-1001,TRK-01,2026-11-20 08:15,Dallas North Tollway,TX,12.50,LD-5001,RCP-9001
T-102,TAG-1001,TRK-01,2026-11-20 08:32,Dallas North Tollway,TX,12.50,LD-5001,RCP-9002
T-104,TAG-1003,TRK-03,2026-11-20 10:00,George Washington Bridge,NY,68.00,LD-5003,RCP-9004
T-105,TAG-1004,TRK-04,2026-11-21 07:30,Ohio Turnpike,OH,15.00,,RCP-9005
T-106,TAG-1005,TRK-05,2026-11-21 08:00,PA Turnpike,PA,22.00,LD-5006,RCP-9006
```

An empty `amount` means no amount was recorded, and the
charge is left out of the toll totals. An empty
`receipt_reference` means the charge cannot be proved
against the statement. A toll dated after the `--as-of`
date (compared by calendar day) is dated in the future.

## Reference files

Three checks need small optional reference files, and a
fourth overrides the built-in caps. Without a file, the
check is skipped, except that a toll with no load id at
all is still flagged, because it cannot be tied to any
load. Example files ship in `examples/`.

* `--loads-file`: CSV with `load_id,truck,date` columns.
  It also accepts `load` or `id` for `load_id`,
  `truck_id`, `unit`, or `unit_id` for `truck`, and
  `load_date` or `dispatch_date` for `date`.
  A toll is checked against the load assigned to its
  truck on its date. A load id that belongs to another
  truck, or to another day, is a toll with no load. A
  toll with an empty load id passes when its truck has
  any load that day, and fails when it has none.
* `--out-of-service-file`: CSV with `truck,date` columns
  listing the days each truck was out of service. A toll
  charged to a truck on one of its out-of-service days
  is an error.
* `--states-file`: CSV with a `state` column listing the
  states the fleet operates in. A toll in any other
  state is an error.
* `--cap-file`: CSV with `state,cap` columns that
  overrides the built-in per-state caps. The built-in
  caps are TX 25.00, FL 20.00, NY 45.00, NJ 40.00, PA
  35.00, OH 20.00, IL 25.00, IN 20.00, OK 30.00, and KS
  15.00. A cap file changes only the states it lists;
  other states keep their built-in caps, or 30.00 if
  they have no built-in cap. A toll exactly at its cap passes.

## What it checks

Errors, the ones that mean a charge is duplicated, over
cap, orphaned, or badly recorded:

* `duplicate-toll`: the same transponder at the same
  facility within `--dup-minutes` (default 30) of an
  earlier toll, so this looks like the same toll charged
  twice. A charge exactly 30 minutes after the earlier
  one counts; 31 minutes does not.
* `duplicate-transaction`: the same transaction id twice
  in the export, so the same charge is listed twice.
* `toll-no-load`: the toll has no load. With a loads
  file, the load id is not assigned to this truck on
  this date, or no load is assigned to the truck that
  day. Without a loads file, the toll has no load id.
* `toll-over-cap`: the amount is above the expected cap
  for the toll's state. A toll exactly at its cap passes.
* `toll-out-of-service`: the truck was out of service on
  the toll's date, so it cannot have passed a toll plaza
  that day. Skipped without `--out-of-service-file`.
* `toll-unknown-state`: the state is not one of the
  states the fleet operates in. Skipped without
  `--states-file`.
* `future-toll`: the toll's date is after the `--as-of`
  date, compared by calendar day, so the charge is dated
  in the future. A toll on the as-of date passes.
* `malformed-row`: a row with the wrong number of
  fields. The row is skipped and reported, never a crash.
* `invalid-date`: a date that matches no known format, or
  an empty date. The row is still audited on the fields
  that did parse.
* `invalid-amount`: an amount that is not a valid
  non-negative number. It is left out of the toll totals.
* `missing-amount`: an amount left empty, so the charge
  was left out of the toll totals.
* `missing-transponder`: a transponder id left empty, so
  the charge cannot be tied to a tag.
* `missing-truck`: a truck left empty, so the charge
  cannot be tied to a unit.
* `missing-facility`: a toll facility left empty, so the
  charge cannot be tied to a plaza.
* `missing-state`: a state left empty, so the charge
  cannot be checked against a cap or the operating states.

Warnings, patterns worth investigating:

* `toll-no-receipt`: a toll with no receipt reference, so
  the charge cannot be proved against the statement.

The summary reports the total tolls with Decimal money
math, plus the counts of duplicate tolls, tolls with no
load, tolls over cap, tolls with no receipt, out-of-service
tolls, tolls in unknown states, and future tolls. The
per-truck and per-state tables show transaction counts and
totals, sorted by total descending. A charge with no valid
amount is left out of the totals, and a charge with no
truck or no state is grouped under `(no truck)` or
`(no state)`.

## Usage

```bash
python3 truck_toll_doctor.py examples/sample.csv --as-of 2026-11-28 --loads-file examples/loads.csv --out-of-service-file examples/out-of-service.csv --states-file examples/operating-states.csv --cap-file examples/caps.csv
```

Captured output:

```
ERROR [invalid-amount] T-119: amount 'abc' is not a valid non-negative amount, so it was left out of the toll totals
ERROR [missing-amount] T-120: amount is empty, so the charge was left out of the toll totals
ERROR [duplicate-transaction] T-101: transaction id appears more than once in the export, so the same charge is listed twice
ERROR [malformed-row] row 23: row has 12 fields but the header has 9, so the row was skipped
ERROR [invalid-date] T-123: date 'not-a-date' is not a readable date
ERROR [missing-facility] T-124: toll facility is empty, so the charge cannot be tied to a plaza
ERROR [missing-transponder] T-128: transponder id is empty, so the charge cannot be tied to a tag
ERROR [missing-truck] T-129: truck is empty, so the charge cannot be tied to a unit
ERROR [missing-state] T-130: state is empty, so the charge cannot be checked against a cap or the operating states
ERROR [duplicate-toll] T-102: same transponder TAG-1001 at Dallas North Tollway 17 minutes after transaction T-101, so this looks like the same toll charged twice
ERROR [toll-over-cap] T-104: amount $68.00 is above the expected cap of $45.00 for NY, so the charge looks wrong
ERROR [toll-no-load] T-105: no load is assigned to truck TRK-04 on 2026-11-21, so the toll has no load
ERROR [toll-out-of-service] T-106: truck TRK-05 was out of service on 2026-11-21, so it cannot have passed a toll plaza that day
WARNING [toll-no-receipt] T-107: toll has no receipt reference, so the charge cannot be proved against the statement
ERROR [toll-unknown-state] T-107: state CA is not one of the states the fleet operates in, so the charge does not belong to this fleet
ERROR [toll-unknown-state] T-108: state CA is not one of the states the fleet operates in, so the charge does not belong to this fleet
ERROR [toll-over-cap] T-111: amount $21.50 is above the expected cap of $20.00 for FL, so the charge looks wrong
ERROR [toll-over-cap] T-114: amount $42.00 is above the expected cap of $40.00 for NJ, so the charge looks wrong
ERROR [toll-over-cap] T-116: amount $27.50 is above the expected cap of $25.00 for IL, so the charge looks wrong
WARNING [toll-no-receipt] T-117: toll has no receipt reference, so the charge cannot be proved against the statement
ERROR [toll-unknown-state] T-118: state CA is not one of the states the fleet operates in, so the charge does not belong to this fleet
ERROR [future-toll] T-125: date 2026-11-29 is after the as-of date 2026-11-28, so the charge is dated in the future
ERROR [toll-no-load] T-127: load LD-5001 is not assigned to truck TRK-17 on 2026-11-25, so the toll has no load

Transactions: 31, findings: 23, errors: 21, warnings: 2
Total tolls: $491.00
Highest toll state: TX (10 transactions, $117.50)
Duplicate tolls: 1, tolls with no load: 2, tolls over cap: 4, tolls with no receipt: 2, out-of-service tolls: 1, tolls in unknown states: 3, future tolls: 1

Per-truck toll totals:
name         transactions        total
TRK-03                  2      $110.00
TRK-01                  4       $51.75
TRK-05                  2       $49.50
TRK-02                  2       $39.50
TRK-04                  2       $31.00
TRK-06                  2       $22.00
TRK-07                  2       $19.00
TRK-09                  1       $19.00
TRK-13                  1       $15.00
TRK-17                  1       $15.00
(no truck)              1       $14.00
TRK-14                  1       $14.00
TRK-18                  1       $14.00
TRK-16                  1       $13.00
TRK-12                  1       $12.50
TRK-10                  1       $12.00
TRK-20                  1       $12.00
TRK-15                  1       $10.00
TRK-11                  1        $9.00
TRK-08                  1        $8.75

Per-state toll totals:
name         transactions        total
TX                     10      $117.50
FL                      4       $69.50
NY                      1       $68.00
OH                      4       $57.00
NJ                      1       $42.00
CA                      3       $28.50
IL                      1       $27.50
PA                      1       $22.00
OK                      1       $19.00
IN                      1       $16.00
(no state)              1       $12.00
KS                      1       $12.00

Per-facility toll totals:
facility                 transactions        total over-cap
Dallas North Tollway                6       $75.50        0
George Washington Bridge            1       $68.00        1
Ohio Turnpike                       4       $57.00        0
Florida Turnpike                    3       $51.50        1
New Jersey Turnpike                 1       $42.00        1
Illinois Tollway                    1       $27.50        1
Kansas Turnpike                     2       $24.00        0
PA Turnpike                         1       $22.00        0
I-44 Turner Turnpike                1       $19.00        0
I-95 Express                        1       $18.00        0
I-35W Express                       2       $17.75        0
Indiana Toll Road                   1       $16.00        0
Sam Houston Tollway                 1       $14.25        0
SR-91 Express                       1       $11.00        0
(no facility)                       1       $10.00        0
I-405 Express                       1        $9.50        0
SR-73 Toll Road                     1        $8.00        0

Largest toll charges:
transaction  facility                    amount
T-104        George Washington Bridge    $68.00
T-114        New Jersey Turnpike         $42.00
T-116        Illinois Tollway            $27.50
T-106        PA Turnpike                 $22.00
T-111        Florida Turnpike            $21.50
```

The sample has 32 rows; the malformed row 23 is skipped, so
31 transactions are audited. The headline numbers are 23
findings, 21 errors, 2 warnings, and total tolls of $491.00.
T-102 is the same tag charged twice at the same plaza 17
minutes apart. T-104 is a $68.00 George Washington Bridge
crossing against a $45.00 New York cap, and T-111 is $21.50
against a $20.00 Florida cap, $1.50 over. T-105 has no load
at all for TRK-04 on 2026-11-21, and T-127 claims load
LD-5001, which belongs to TRK-01 on 2026-11-20, not to
TRK-17 on 2026-11-25. T-106 was charged while TRK-05 was
out of service. T-107 and T-108 are California tolls for a
fleet that never operated in California, and T-107 also has
no receipt. T-125 is dated 2026-11-29, one day after the
as-of date. T-126 passes at the default 30-minute window:
it is 65 minutes after T-101 and 48 minutes after T-102.
TRK-03 is the most expensive truck at $110.00 across 2
transactions, and TX is the most expensive state at $117.50.

Use it as a CI gate: `--check` exits 1 when any error is
found, and 0 otherwise. On the sample above it exits 1:

```bash
python3 truck_toll_doctor.py examples/sample.csv --as-of 2026-11-28 --loads-file examples/loads.csv --out-of-service-file examples/out-of-service.csv --states-file examples/operating-states.csv --cap-file examples/caps.csv --check
```

On `examples/clean.csv`, four clean tolls, it exits 0:

```bash
python3 truck_toll_doctor.py examples/clean.csv --check
```

```

Transactions: 4, findings: 0, errors: 0, warnings: 0
Total tolls: $52.50
Highest toll state: FL (1 transaction, $15.00)
Duplicate tolls: 0, tolls with no load: 0, tolls over cap: 0, tolls with no receipt: 0, out-of-service tolls: 0, tolls in unknown states: 0, future tolls: 0

Per-truck toll totals:
name         transactions        total
TRK-22                  1       $15.00
TRK-23                  1       $14.00
TRK-21                  1       $12.50
TRK-24                  1       $11.00

Per-state toll totals:
name         transactions        total
FL                      1       $15.00
OH                      1       $14.00
TX                      1       $12.50
KS                      1       $11.00

Per-facility toll totals:
facility             transactions        total over-cap
Florida Turnpike                1       $15.00        0
Ohio Turnpike                   1       $14.00        0
Dallas North Tollway            1       $12.50        0
Kansas Turnpike                 1       $11.00        0

All tolls clean.
```

With `--strict`, `--check` also fails on warnings.
`examples/warnings-only.csv` has two tolls with no receipt
reference, so it passes `--check` (exit 0) and fails
`--check --strict` (exit 1).

The duplicate window is tunable. With `--dup-minutes 60`,
T-126 becomes a second duplicate, 48 minutes after T-102,
and the sample run leaves 24 findings and 22 errors, with
2 duplicate tolls:

```bash
python3 truck_toll_doctor.py examples/sample.csv --as-of 2026-11-28 --loads-file examples/loads.csv --out-of-service-file examples/out-of-service.csv --states-file examples/operating-states.csv --cap-file examples/caps.csv --dup-minutes 60 --check
```

Without the reference files, the loads, out-of-service,
and operating-state checks are skipped, and only a toll
with no load id at all is flagged as having no load. The
same sample then leaves 18 findings and 16 errors, with 1
toll with no load, 0 out-of-service tolls, and 0 tolls in
unknown states:

```bash
python3 truck_toll_doctor.py examples/sample.csv --as-of 2026-11-28 --check
```

`--json` emits the summary, the per-truck and per-state
totals, and the findings as JSON (money amounts as
strings, to keep the cents exact). Use `--out` to save the
report to a file instead of printing it. The report is still
saved when `--check` exits 1 because of audit findings.

The per-facility totals and largest toll charges appear
only in the text report.

## Options

| Flag | Meaning |
| --- | --- |
| `--cap-file` | CSV with state,cap columns that overrides the built-in per-state caps |
| `--loads-file` | CSV with load_id,truck,date columns used to check tolls against assigned loads |
| `--out-of-service-file` | CSV with truck,date columns listing days each truck was out of service |
| `--states-file` | CSV with a state column listing the states the fleet operates in |
| `--dup-minutes` | Time window in minutes inside which the same tag at the same facility counts as a duplicate charge (default: 30) |
| `--as-of` | Date to compare toll dates against, for example 2026-11-28 (default: now) |
| `--json` | Emit JSON instead of text |
| `--check` | Exit 1 if any error is found |
| `--strict` | With --check, also exit 1 on warnings |
| `--out` | Write the report to a file |

## Edge cases

* A row with too many or too few fields is a malformed-row
  error and is skipped; the rest of the file is still
  audited.
* A bad date is an invalid-date error, and the row is
  still audited on the fields that did parse, so one bad
  date never hides the other problems on the charge. A
  row with an unreadable date is skipped by the checks
  that need a date: duplicates, loads, out-of-service,
  and future tolls.
* A toll exactly at its per-state cap passes, and a toll
  exactly 30 minutes after an earlier toll at the same
  facility counts as a duplicate, while 31 minutes does
  not. `--dup-minutes 0` still flags charges with the same
  tag, facility, and timestamp; it does not turn off the
  duplicate check.
* A toll with an amount present but invalid is an
  `invalid-amount` error and is left out of the toll
  totals; it does not also get a `missing-amount` error.
* A toll with no load id passes the loads check when its
  truck has any load that day, and fails when it has none.
  Without a loads file, only a toll with no load id at
  all is flagged.
* Duplicate tolls are matched on transponder id and
  facility (case-insensitive) inside the time window, so
  a double charge is caught even when the transaction id
  differs. A toll with a missing tag, facility, or date
  is skipped by that check.
* A blank line in the file is skipped silently.
* `--as-of` makes runs reproducible: without it, the
  future-toll check compares against the current time,
  by calendar day.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

The suite covers date and money parsing, header
aliases and BOM handling, malformed rows, duplicate
transaction ids and duplicate tolls at and around the
30-minute boundary, the --dup-minutes flag, per-state caps
at and around the cap including cap file overrides and the
default cap, tolls with no load with and without a loads
file, out-of-service days, unknown states, future tolls,
missing receipts, invalid and missing dates and amounts,
missing transponder, truck, facility, and state, summary
counts and per-truck and per-state totals, text and JSON
output, and `--check` and `--strict` exit codes.

If pytest is installed, run the same suite with `python3 -m pytest -q`.

## License

MIT. See [LICENSE](LICENSE).
