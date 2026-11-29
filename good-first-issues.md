# Good first issues

Seeded issues for new contributors. File each one on GitHub with
the `good first issue` and `help wanted` labels.

## 1. Add a per-facility summary table

Title: Show a per-facility summary after the per-state table

Description: Add a third table after the per-state toll
totals, one row per facility (facility, transactions,
total, over-cap tolls), so a fleet manager can see which
plazas cost the most and which ones keep charging over the
cap. Tolls with no facility are grouped under
`(no facility)`.

Difficulty: Easy

Acceptance criteria: the table appears with the correct rows
for the sample file (Dallas North Tollway: 6 transactions,
$75.50, 0 over cap; George Washington Bridge: 1, $68.00,
1 over cap; Ohio Turnpike: 4, $57.00, 0 over cap; Florida
Turnpike: 3, $51.50, 1 over cap; New Jersey Turnpike: 1,
$42.00, 1 over cap; Illinois Tollway: 1, $27.50, 1 over
cap; Kansas Turnpike: 2, $24.00, 0 over cap; PA Turnpike:
1, $22.00, 0 over cap; I-44 Turner Turnpike: 1, $19.00,
0 over cap; I-95 Express: 1, $18.00, 0 over cap; I-35W
Express: 2, $17.75, 0 over cap; Indiana Toll Road: 1,
$16.00, 0 over cap; Sam Houston Tollway: 1, $14.25, 0 over
cap; SR-91 Express: 1, $11.00, 0 over cap; (no facility):
1, $10.00, 0 over cap; I-405 Express: 1, $9.50, 0 over
cap; SR-73 Toll Road: 1, $8.00, 0 over cap); JSON output
is unchanged; a test checks the table rows.

## 2. Add a largest-tolls table

Title: Show the largest single toll charges

Description: After the per-state toll totals, print a short
table of the five largest single toll charges (transaction
id, facility, amount), so a fleet manager can see at a
glance which charges to dispute first. Tolls with no valid
amount are excluded. Ties should break by transaction id.

Difficulty: Easy

Acceptance criteria: the table appears in text output with
the correct top five for the sample file (T-104 first at
$68.00, then T-114 at $42.00, T-116 at $27.50, T-106 at
$22.00, and T-111 at $21.50); JSON output is unchanged;
a test checks the table rows.

## 3. Add a truck filter flag

Title: Let fleets audit only one truck

Description: A fleet manager chasing one truck's statement
does not care about the rest of the fleet. Add a --truck
flag that only audits tolls charged to the given truck
(case-insensitive), so one unit can be checked on its own.
When the flag is absent, the current behavior stays: every
toll is audited.

Difficulty: Easy

Acceptance criteria: with --truck TRK-01 the sample file
audits 4 transactions (T-101, T-102, T-110, T-126) with 1
finding (1 error: T-102 duplicate-toll); a test covers the
filter and the case-insensitive match; README documents the
flag.

## 4. Report the state with the highest toll total in the summary

Title: Print the most expensive state for tolls

Description: Add one line to the text summary naming the
state with the highest toll total (state, transaction
count, total), so a fleet manager can act on the worst
case without reading every table. When there are no
transactions with a valid amount, the line is omitted.

Difficulty: Easy

Acceptance criteria: the line appears for the sample file
naming TX with 10 transactions and $117.50; it appears for
the clean file naming FL with 1 transaction and $15.00;
JSON output is unchanged; a test checks both cases.
