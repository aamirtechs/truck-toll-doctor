"""Tests for truck_toll_doctor."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import truck_toll_doctor as ttd

AS_OF = datetime(2026, 11, 28, tzinfo=timezone.utc)
HEADER = ("transaction_id,transponder_id,truck,date,facility,state,"
          "amount,load_id,receipt_reference")
CLEAN_ROW = ["T-1", "TAG-1", "TRK-01", "2026-11-20 08:00",
             "Dallas North Tollway", "TX", "12.50", "LD-1", "RCP-1"]


def write_csv(directory, rows, header=HEADER, name="tolls.csv"):
    """Write rows to a CSV file in directory and return its path."""
    path = os.path.join(directory, name)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(header + "\n")
        for row in rows:
            handle.write(",".join(row) + "\n")
    return path


def run_rows(rows, **kwargs):
    """Parse and audit rows, returning (transactions, findings)."""
    with tempfile.TemporaryDirectory() as directory:
        path = write_csv(directory, rows)
        transactions, findings = ttd.parse_csv(path, AS_OF)
    findings.extend(ttd.audit(transactions, AS_OF, **kwargs))
    return transactions, findings


def rules(findings):
    """Return the sorted rule names of a finding list."""
    return sorted(item.rule for item in findings)


class TestParsing(unittest.TestCase):
    """Date, money, and CSV parsing."""

    def test_parse_timestamp_iso(self):
        parsed = ttd.parse_timestamp("2026-11-20T08:15:00Z")
        self.assertEqual((parsed.year, parsed.month, parsed.day,
                          parsed.hour, parsed.minute),
                         (2026, 11, 20, 8, 15))

    def test_parse_timestamp_date_only(self):
        parsed = ttd.parse_timestamp("2026-11-20")
        self.assertEqual((parsed.year, parsed.month, parsed.day),
                         (2026, 11, 20))

    def test_parse_timestamp_day_month_year(self):
        parsed = ttd.parse_timestamp("20/11/2026 08:15")
        self.assertEqual((parsed.year, parsed.month, parsed.day),
                         (2026, 11, 20))

    def test_parse_timestamp_invalid_returns_none(self):
        self.assertIsNone(ttd.parse_timestamp("not-a-date"))
        self.assertIsNone(ttd.parse_timestamp(""))
        self.assertIsNone(ttd.parse_timestamp(None))

    def test_parse_money_plain(self):
        amount, valid = ttd.parse_money("12.50")
        self.assertEqual(amount, Decimal("12.50"))
        self.assertTrue(valid)

    def test_parse_money_dollar_and_commas(self):
        amount, valid = ttd.parse_money("$1,200.00")
        self.assertEqual(amount, Decimal("1200.00"))
        self.assertTrue(valid)

    def test_parse_money_negative_invalid(self):
        amount, valid = ttd.parse_money("-5.00")
        self.assertIsNone(amount)
        self.assertFalse(valid)

    def test_parse_money_invalid(self):
        amount, valid = ttd.parse_money("abc")
        self.assertIsNone(amount)
        self.assertFalse(valid)

    def test_parse_money_empty_is_valid_none(self):
        amount, valid = ttd.parse_money("")
        self.assertIsNone(amount)
        self.assertTrue(valid)

    def test_header_aliases(self):
        header = ("id,tag,unit,transaction_date,toll_plaza,state,"
                  "toll_amount,load,receipt_ref")
        rows = [["T-1", "TAG-1", "TRK-01", "2026-11-20 08:00",
                 "Dallas North Tollway", "TX", "12.50", "LD-1",
                 "RCP-1"]]
        with tempfile.TemporaryDirectory() as directory:
            path = write_csv(directory, rows, header=header)
            transactions, findings = ttd.parse_csv(path, AS_OF)
        self.assertEqual(len(transactions), 1)
        self.assertEqual(transactions[0]["transponder"], "TAG-1")
        self.assertEqual(transactions[0]["truck"], "TRK-01")
        self.assertEqual(transactions[0]["facility"],
                         "Dallas North Tollway")
        self.assertEqual(transactions[0]["amount"], Decimal("12.50"))
        self.assertEqual(findings, [])

    def test_bom_header(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "tolls.csv")
            with open(path, "w", encoding="utf-8-sig") as handle:
                handle.write(HEADER + "\n")
                handle.write(",".join(CLEAN_ROW) + "\n")
            transactions, findings = ttd.parse_csv(path, AS_OF)
        self.assertEqual(len(transactions), 1)
        self.assertEqual(findings, [])

    def test_extra_columns_ignored(self):
        header = HEADER + ",notes,source"
        rows = [CLEAN_ROW + ["paid by card", "portal"]]
        with tempfile.TemporaryDirectory() as directory:
            path = write_csv(directory, rows, header=header)
            transactions, findings = ttd.parse_csv(path, AS_OF)
        self.assertEqual(len(transactions), 1)
        self.assertEqual(findings, [])

    def test_missing_id_column_raises(self):
        header = "transponder_id,truck,date,facility,state,amount"
        with tempfile.TemporaryDirectory() as directory:
            path = write_csv(directory, [["TAG-1", "TRK-01",
                                          "2026-11-20", "Plaza",
                                          "TX", "12.50"]],
                             header=header)
            with self.assertRaises(ValueError):
                ttd.parse_csv(path, AS_OF)

    def test_empty_file_raises(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "tolls.csv")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("")
            with self.assertRaises(ValueError):
                ttd.parse_csv(path, AS_OF)

    def test_malformed_row_skipped(self):
        rows = [CLEAN_ROW, ["T-2", "TAG-2", "extra"]]
        transactions, findings = run_rows(rows)
        self.assertEqual(len(transactions), 1)
        self.assertEqual(rules(findings), ["malformed-row"])

    def test_blank_lines_skipped(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "tolls.csv")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(HEADER + "\n\n")
                handle.write(",".join(CLEAN_ROW) + "\n\n")
            transactions, findings = ttd.parse_csv(path, AS_OF)
        self.assertEqual(len(transactions), 1)
        self.assertEqual(findings, [])

    def test_duplicate_transaction_id(self):
        rows = [CLEAN_ROW, list(CLEAN_ROW)]
        rows[1][0] = "T-1"
        rows[1][3] = "2026-11-21 08:00"
        transactions, findings = run_rows(rows)
        self.assertEqual(rules(findings), ["duplicate-transaction"])

    def test_invalid_date(self):
        row = list(CLEAN_ROW)
        row[3] = "not-a-date"
        transactions, findings = run_rows([row])
        self.assertEqual(rules(findings), ["invalid-date"])
        self.assertIsNone(transactions[0]["date"])

    def test_empty_date_is_invalid_date(self):
        row = list(CLEAN_ROW)
        row[3] = ""
        transactions, findings = run_rows([row])
        self.assertEqual(rules(findings), ["invalid-date"])

    def test_invalid_amount(self):
        row = list(CLEAN_ROW)
        row[6] = "abc"
        transactions, findings = run_rows([row])
        self.assertEqual(rules(findings), ["invalid-amount"])
        self.assertIsNone(transactions[0]["amount"])

    def test_negative_amount_invalid(self):
        row = list(CLEAN_ROW)
        row[6] = "-12.50"
        transactions, findings = run_rows([row])
        self.assertEqual(rules(findings), ["invalid-amount"])

    def test_missing_amount(self):
        row = list(CLEAN_ROW)
        row[6] = ""
        transactions, findings = run_rows([row])
        self.assertEqual(rules(findings), ["missing-amount"])

    def test_missing_transponder_truck_facility_state(self):
        row = ["T-1", "", "", "2026-11-20 08:00", "", "", "12.50",
               "LD-1", "RCP-1"]
        transactions, findings = run_rows([row])
        self.assertEqual(rules(findings),
                         ["missing-facility", "missing-state",
                          "missing-transponder", "missing-truck"])

    def test_zero_amount_is_valid(self):
        row = list(CLEAN_ROW)
        row[6] = "0.00"
        transactions, findings = run_rows([row])
        self.assertEqual(findings, [])
        self.assertEqual(transactions[0]["amount"], Decimal("0.00"))


class TestDuplicateToll(unittest.TestCase):
    """Same tag at the same facility inside the time window."""

    def duplicate_rows(self, first="2026-11-20 08:15",
                       second="2026-11-20 08:32"):
        first_row = list(CLEAN_ROW)
        first_row[3] = first
        second_row = list(CLEAN_ROW)
        second_row[0] = "T-2"
        second_row[3] = second
        second_row[8] = "RCP-2"
        return [first_row, second_row]

    def test_within_window_is_duplicate(self):
        transactions, findings = run_rows(self.duplicate_rows())
        self.assertEqual(rules(findings), ["duplicate-toll"])

    def test_exactly_30_minutes_counts(self):
        rows = self.duplicate_rows(second="2026-11-20 08:45")
        transactions, findings = run_rows(rows)
        self.assertEqual(rules(findings), ["duplicate-toll"])

    def test_31_minutes_is_not_duplicate(self):
        rows = self.duplicate_rows(second="2026-11-20 08:46")
        transactions, findings = run_rows(rows)
        self.assertEqual(findings, [])

    def test_different_facility_is_not_duplicate(self):
        rows = self.duplicate_rows()
        rows[1][4] = "Sam Houston Tollway"
        transactions, findings = run_rows(rows)
        self.assertEqual(findings, [])

    def test_different_tag_is_not_duplicate(self):
        rows = self.duplicate_rows()
        rows[1][1] = "TAG-2"
        transactions, findings = run_rows(rows)
        self.assertEqual(findings, [])

    def test_dup_minutes_10_narrows_window(self):
        rows = self.duplicate_rows()
        transactions, findings = run_rows(rows, dup_minutes=10)
        self.assertEqual(findings, [])

    def test_dup_minutes_60_widens_window(self):
        rows = self.duplicate_rows(second="2026-11-20 09:00")
        transactions, findings = run_rows(rows, dup_minutes=60)
        self.assertEqual(rules(findings), ["duplicate-toll"])

    def test_case_insensitive_tag_and_facility(self):
        rows = self.duplicate_rows()
        rows[1][1] = "tag-1"
        rows[1][4] = "dallas north tollway"
        transactions, findings = run_rows(rows)
        self.assertEqual(rules(findings), ["duplicate-toll"])

    def test_missing_date_skips_duplicate_check(self):
        rows = self.duplicate_rows()
        rows[1][3] = "not-a-date"
        transactions, findings = run_rows(rows)
        self.assertEqual(rules(findings), ["invalid-date"])

    def test_duplicate_message_names_earlier_transaction(self):
        transactions, findings = run_rows(self.duplicate_rows())
        self.assertIn("T-1", findings[0].message)
        self.assertIn("17 minutes", findings[0].message)


class TestOverCap(unittest.TestCase):
    """Per-state expected cap."""

    def test_above_cap_is_error(self):
        row = list(CLEAN_ROW)
        row[4] = "George Washington Bridge"
        row[5] = "NY"
        row[6] = "68.00"
        transactions, findings = run_rows([row])
        self.assertEqual(rules(findings), ["toll-over-cap"])

    def test_exactly_at_cap_passes(self):
        row = list(CLEAN_ROW)
        row[5] = "NY"
        row[6] = "45.00"
        transactions, findings = run_rows([row])
        self.assertEqual(findings, [])

    def test_below_cap_passes(self):
        transactions, findings = run_rows([CLEAN_ROW])
        self.assertEqual(findings, [])

    def test_unlisted_state_uses_default_cap(self):
        row = list(CLEAN_ROW)
        row[5] = "WY"
        row[6] = "31.00"
        transactions, findings = run_rows([row])
        self.assertEqual(rules(findings), ["toll-over-cap"])
        row[6] = "29.00"
        transactions, findings = run_rows([row])
        self.assertEqual(findings, [])

    def test_cap_file_overrides_default(self):
        with tempfile.TemporaryDirectory() as directory:
            cap_path = os.path.join(directory, "caps.csv")
            with open(cap_path, "w", encoding="utf-8") as handle:
                handle.write("state,cap\nTX,10.00\n")
            caps = ttd.load_caps(cap_path)
        transactions, findings = run_rows([CLEAN_ROW], caps=caps)
        self.assertEqual(rules(findings), ["toll-over-cap"])

    def test_cap_file_can_raise_cap(self):
        with tempfile.TemporaryDirectory() as directory:
            cap_path = os.path.join(directory, "caps.csv")
            with open(cap_path, "w", encoding="utf-8") as handle:
                handle.write("state,cap\nNY,100.00\n")
            caps = ttd.load_caps(cap_path)
        row = list(CLEAN_ROW)
        row[5] = "NY"
        row[6] = "68.00"
        transactions, findings = run_rows([row], caps=caps)
        self.assertEqual(findings, [])

    def test_cap_file_invalid_cap_raises(self):
        with tempfile.TemporaryDirectory() as directory:
            cap_path = os.path.join(directory, "caps.csv")
            with open(cap_path, "w", encoding="utf-8") as handle:
                handle.write("state,cap\nTX,abc\n")
            with self.assertRaises(ValueError):
                ttd.load_caps(cap_path)

    def test_load_caps_defaults(self):
        self.assertEqual(ttd.DEFAULT_CAPS["TX"], Decimal("25.00"))
        self.assertEqual(ttd.DEFAULT_CAPS["FL"], Decimal("20.00"))
        self.assertEqual(ttd.DEFAULT_CAP, Decimal("30.00"))


class TestNoLoad(unittest.TestCase):
    """Tolls on days with no load assigned."""

    def loads_file(self, directory):
        path = os.path.join(directory, "loads.csv")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("load_id,truck,date\n")
            handle.write("LD-1,TRK-01,2026-11-20\n")
        return ttd.load_loads(path)

    def test_no_file_empty_load_id_is_error(self):
        row = list(CLEAN_ROW)
        row[7] = ""
        transactions, findings = run_rows([row])
        self.assertEqual(rules(findings), ["toll-no-load"])

    def test_no_file_load_id_present_passes(self):
        transactions, findings = run_rows([CLEAN_ROW])
        self.assertEqual(findings, [])

    def test_with_file_exact_match_passes(self):
        with tempfile.TemporaryDirectory() as directory:
            loads = self.loads_file(directory)
            transactions, findings = run_rows([CLEAN_ROW], loads=loads)
        self.assertEqual(findings, [])

    def test_with_file_wrong_truck_is_error(self):
        with tempfile.TemporaryDirectory() as directory:
            loads = self.loads_file(directory)
            row = list(CLEAN_ROW)
            row[2] = "TRK-02"
            transactions, findings = run_rows([row], loads=loads)
        self.assertEqual(rules(findings), ["toll-no-load"])

    def test_with_file_wrong_date_is_error(self):
        with tempfile.TemporaryDirectory() as directory:
            loads = self.loads_file(directory)
            row = list(CLEAN_ROW)
            row[3] = "2026-11-21 08:00"
            transactions, findings = run_rows([row], loads=loads)
        self.assertEqual(rules(findings), ["toll-no-load"])

    def test_with_file_empty_load_id_but_truck_has_load_passes(self):
        with tempfile.TemporaryDirectory() as directory:
            loads = self.loads_file(directory)
            row = list(CLEAN_ROW)
            row[7] = ""
            transactions, findings = run_rows([row], loads=loads)
        self.assertEqual(findings, [])

    def test_with_file_empty_load_id_and_no_load_is_error(self):
        with tempfile.TemporaryDirectory() as directory:
            loads = self.loads_file(directory)
            row = list(CLEAN_ROW)
            row[7] = ""
            row[3] = "2026-11-21 08:00"
            transactions, findings = run_rows([row], loads=loads)
        self.assertEqual(rules(findings), ["toll-no-load"])

    def test_invalid_date_skips_no_load_check(self):
        with tempfile.TemporaryDirectory() as directory:
            loads = self.loads_file(directory)
            row = list(CLEAN_ROW)
            row[3] = "not-a-date"
            transactions, findings = run_rows([row], loads=loads)
        self.assertEqual(rules(findings), ["invalid-date"])


class TestOutOfServiceAndStates(unittest.TestCase):
    """Out-of-service days and states the fleet never ran in."""

    def test_out_of_service_match_is_error(self):
        days = {("TRK-01", datetime(2026, 11, 20).date())}
        transactions, findings = run_rows(
            [CLEAN_ROW], out_of_service=days)
        self.assertEqual(rules(findings), ["toll-out-of-service"])

    def test_out_of_service_other_date_passes(self):
        days = {("TRK-01", datetime(2026, 11, 21).date())}
        transactions, findings = run_rows(
            [CLEAN_ROW], out_of_service=days)
        self.assertEqual(findings, [])

    def test_no_out_of_service_file_skips_check(self):
        transactions, findings = run_rows([CLEAN_ROW])
        self.assertEqual(findings, [])

    def test_load_out_of_service_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "oos.csv")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("truck,date\nTRK-01,2026-11-20\n")
            days = ttd.load_out_of_service(path)
        self.assertEqual(days,
                         {("TRK-01", datetime(2026, 11, 20).date())})

    def test_out_of_service_file_missing_columns_raises(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "oos.csv")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("truck\nTRK-01\n")
            with self.assertRaises(ValueError):
                ttd.load_out_of_service(path)

    def test_unknown_state_is_error(self):
        states = {"TX", "FL", "NY"}
        row = list(CLEAN_ROW)
        row[5] = "CA"
        transactions, findings = run_rows(
            [row], operating_states=states)
        self.assertEqual(rules(findings), ["toll-unknown-state"])

    def test_known_state_passes(self):
        states = {"TX", "FL", "NY"}
        transactions, findings = run_rows(
            [CLEAN_ROW], operating_states=states)
        self.assertEqual(findings, [])

    def test_no_states_file_skips_check(self):
        row = list(CLEAN_ROW)
        row[5] = "CA"
        transactions, findings = run_rows([row])
        self.assertEqual(findings, [])

    def test_states_match_is_case_insensitive(self):
        transactions, findings = run_rows(
            [CLEAN_ROW], operating_states={"TX", "FL"})
        self.assertEqual(findings, [])

    def test_missing_state_skips_unknown_state(self):
        states = {"TX", "FL"}
        row = list(CLEAN_ROW)
        row[5] = ""
        transactions, findings = run_rows(
            [row], operating_states=states)
        self.assertEqual(rules(findings), ["missing-state"])

    def test_load_states_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "states.csv")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("state\nTX\nFL\n")
            states = ttd.load_states(path)
        self.assertEqual(states, {"TX", "FL"})


class TestFutureTollAndReceipt(unittest.TestCase):
    """Future-dated tolls and missing receipts."""

    def test_future_toll_is_error(self):
        row = list(CLEAN_ROW)
        row[3] = "2026-11-29 08:00"
        transactions, findings = run_rows([row])
        self.assertEqual(rules(findings), ["future-toll"])

    def test_toll_on_as_of_date_passes(self):
        row = list(CLEAN_ROW)
        row[3] = "2026-11-28 08:00"
        transactions, findings = run_rows([row])
        self.assertEqual(findings, [])

    def test_toll_before_as_of_passes(self):
        transactions, findings = run_rows([CLEAN_ROW])
        self.assertEqual(findings, [])

    def test_missing_receipt_is_warning(self):
        row = list(CLEAN_ROW)
        row[8] = ""
        transactions, findings = run_rows([row])
        self.assertEqual(rules(findings), ["toll-no-receipt"])
        self.assertEqual(findings[0].severity, "warning")

    def test_receipt_present_passes(self):
        transactions, findings = run_rows([CLEAN_ROW])
        self.assertEqual(findings, [])


class TestSummary(unittest.TestCase):
    """Summary counts and per-truck and per-state totals."""

    def test_summary_counts(self):
        rows = [CLEAN_ROW]
        duplicate = list(CLEAN_ROW)
        duplicate[0] = "T-2"
        duplicate[3] = "2026-11-20 08:20"
        duplicate[8] = "RCP-2"
        rows.append(duplicate)
        no_receipt = list(CLEAN_ROW)
        no_receipt[0] = "T-3"
        no_receipt[2] = "TRK-02"
        no_receipt[3] = "2026-11-21 09:00"
        no_receipt[8] = ""
        rows.append(no_receipt)
        transactions, findings = run_rows(rows)
        summary = ttd.summarize(transactions, findings)
        self.assertEqual(summary["transactions"], 3)
        self.assertEqual(summary["findings"], 2)
        self.assertEqual(summary["errors"], 1)
        self.assertEqual(summary["warnings"], 1)
        self.assertEqual(summary["total_amount"], Decimal("37.50"))
        self.assertEqual(summary["duplicate_tolls"], 1)
        self.assertEqual(summary["no_receipt_tolls"], 1)

    def test_per_truck_totals(self):
        second = list(CLEAN_ROW)
        second[0] = "T-2"
        second[2] = "TRK-02"
        second[3] = "2026-11-21 09:00"
        second[6] = "15.00"
        transactions, findings = run_rows([CLEAN_ROW, second])
        summary = ttd.summarize(transactions, findings)
        self.assertEqual(summary["per_truck"]["TRK-01"]["total"],
                         Decimal("12.50"))
        self.assertEqual(summary["per_truck"]["TRK-02"]["total"],
                         Decimal("15.00"))
        self.assertEqual(summary["per_truck"]["TRK-02"]["transactions"],
                         1)

    def test_per_state_totals(self):
        second = list(CLEAN_ROW)
        second[0] = "T-2"
        second[3] = "2026-11-21 09:00"
        second[5] = "FL"
        second[6] = "15.00"
        transactions, findings = run_rows([CLEAN_ROW, second])
        summary = ttd.summarize(transactions, findings)
        self.assertEqual(summary["per_state"]["TX"]["total"],
                         Decimal("12.50"))
        self.assertEqual(summary["per_state"]["FL"]["total"],
                         Decimal("15.00"))

    def test_invalid_amounts_excluded_from_totals(self):
        bad = list(CLEAN_ROW)
        bad[0] = "T-2"
        bad[3] = "2026-11-21 09:00"
        bad[6] = "abc"
        transactions, findings = run_rows([CLEAN_ROW, bad])
        summary = ttd.summarize(transactions, findings)
        self.assertEqual(summary["total_amount"], Decimal("12.50"))
        self.assertEqual(summary["per_truck"]["TRK-01"]["transactions"],
                         1)

    def test_missing_truck_and_state_grouped(self):
        row = ["T-1", "TAG-1", "", "2026-11-20 08:00",
               "Dallas North Tollway", "", "12.50", "LD-1", "RCP-1"]
        transactions, findings = run_rows([row])
        summary = ttd.summarize(transactions, findings)
        self.assertEqual(summary["per_truck"]["(no truck)"]["total"],
                         Decimal("12.50"))
        self.assertEqual(summary["per_state"]["(no state)"]["total"],
                         Decimal("12.50"))


class TestOutput(unittest.TestCase):
    """Text and JSON rendering."""

    def test_text_output_clean(self):
        transactions, findings = run_rows([CLEAN_ROW])
        summary = ttd.summarize(transactions, findings)
        text = ttd.render_text(transactions, findings, summary)
        self.assertIn("Transactions: 1, findings: 0", text)
        self.assertIn("Total tolls: $12.50", text)
        self.assertIn("Per-truck toll totals:", text)
        self.assertIn("Per-state toll totals:", text)
        self.assertIn("All tolls clean.", text)

    def test_text_output_with_findings(self):
        row = list(CLEAN_ROW)
        row[8] = ""
        transactions, findings = run_rows([row])
        summary = ttd.summarize(transactions, findings)
        text = ttd.render_text(transactions, findings, summary)
        self.assertIn("WARNING [toll-no-receipt] T-1", text)
        self.assertNotIn("All tolls clean.", text)

    def test_totals_table_sorted_by_total_descending(self):
        second = list(CLEAN_ROW)
        second[0] = "T-2"
        second[2] = "TRK-02"
        second[3] = "2026-11-21 09:00"
        second[6] = "15.00"
        transactions, findings = run_rows([CLEAN_ROW, second])
        summary = ttd.summarize(transactions, findings)
        text = ttd.render_text(transactions, findings, summary)
        self.assertLess(text.index("TRK-02"), text.index("TRK-01"))

    def test_largest_tolls_skip_missing_amounts_and_break_ties_by_id(self):
        transactions = [
            {"id": "T-02", "facility": "Second", "amount": Decimal("5.00")},
            {"id": "T-99", "facility": "Missing", "amount": None},
            {"id": "T-01", "facility": "First", "amount": Decimal("5.00")},
        ]
        lines = ttd.render_largest_tolls(transactions)
        self.assertEqual([line.split()[0] for line in lines[3:]],
                         ["T-01", "T-02"])

    def test_json_output(self):
        row = list(CLEAN_ROW)
        row[8] = ""
        transactions, findings = run_rows([row])
        summary = ttd.summarize(transactions, findings)
        report = json.loads(ttd.render_json(
            transactions, findings, summary))
        self.assertEqual(report["transactions"], 1)
        self.assertEqual(report["total_amount"], "12.50")
        self.assertEqual(report["findings"][0]["rule"],
                         "toll-no-receipt")
        self.assertEqual(report["per_truck"]["TRK-01"]["total"],
                         "12.50")
        self.assertEqual(report["per_state"]["TX"]["transactions"], 1)


class TestCli(unittest.TestCase):
    """End-to-end CLI runs and exit codes."""

    def run_cli(self, args):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = ttd.main(args)
        return code, buffer.getvalue()

    def test_check_exit_1_on_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path = write_csv(directory, [CLEAN_ROW])
            row = list(CLEAN_ROW)
            row[6] = "68.00"
            row[5] = "NY"
            bad_path = write_csv(directory, [row], name="bad.csv")
            code, _ = self.run_cli([bad_path, "--check"])
            self.assertEqual(code, 1)
            code, _ = self.run_cli([path, "--check"])
            self.assertEqual(code, 0)

    def test_warnings_only_passes_check_fails_strict(self):
        with tempfile.TemporaryDirectory() as directory:
            row = list(CLEAN_ROW)
            row[8] = ""
            path = write_csv(directory, [row])
            code, _ = self.run_cli([path, "--check"])
            self.assertEqual(code, 0)
            code, _ = self.run_cli([path, "--check", "--strict"])
            self.assertEqual(code, 1)

    def test_json_flag_emits_parseable_json(self):
        with tempfile.TemporaryDirectory() as directory:
            path = write_csv(directory, [CLEAN_ROW])
            code, output = self.run_cli([path, "--json"])
            self.assertEqual(code, 0)
            report = json.loads(output)
            self.assertEqual(report["transactions"], 1)

    def test_highest_toll_state_for_sample_and_clean_exports(self):
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for name, expected in (
                ("sample.csv", "TX (10 transactions, $117.50)"),
                ("clean.csv", "FL (1 transaction, $15.00)")):
            with self.subTest(name=name):
                path = os.path.join(base, "examples", name)
                code, output = self.run_cli([path, "--as-of", "2026-11-28"])
                self.assertEqual(code, 0)
                self.assertIn("Highest toll state: " + expected, output)

    def test_highest_toll_state_is_omitted_without_valid_charges(self):
        with tempfile.TemporaryDirectory() as directory:
            row = list(CLEAN_ROW)
            row[6] = "invalid"
            path = write_csv(directory, [row])
            code, output = self.run_cli([path])
            self.assertEqual(code, 0)
            self.assertNotIn("Highest toll state:", output)

    def test_out_writes_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = write_csv(directory, [CLEAN_ROW])
            out_path = os.path.join(directory, "report.txt")
            code, output = self.run_cli([path, "--out", out_path])
            self.assertEqual(code, 0)
            self.assertEqual(output, "")
            with open(out_path, encoding="utf-8") as handle:
                self.assertIn("Total tolls: $12.50", handle.read())

    def test_bad_as_of_returns_2(self):
        with tempfile.TemporaryDirectory() as directory:
            path = write_csv(directory, [CLEAN_ROW])
            code, _ = self.run_cli([path, "--as-of", "not-a-date"])
            self.assertEqual(code, 2)

    def test_missing_input_file_returns_2(self):
        code, _ = self.run_cli(["/nonexistent/tolls.csv"])
        self.assertEqual(code, 2)

    def test_missing_cap_file_returns_2(self):
        with tempfile.TemporaryDirectory() as directory:
            path = write_csv(directory, [CLEAN_ROW])
            code, _ = self.run_cli([path, "--cap-file",
                                    "/nonexistent/caps.csv"])
            self.assertEqual(code, 2)

    def test_negative_dup_minutes_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = write_csv(directory, [CLEAN_ROW])
            with self.assertRaises(SystemExit):
                self.run_cli([path, "--dup-minutes", "-1"])

    def test_sample_file_end_to_end(self):
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        sample = os.path.join(base, "examples", "sample.csv")
        loads = os.path.join(base, "examples", "loads.csv")
        oos = os.path.join(base, "examples", "out-of-service.csv")
        states = os.path.join(base, "examples", "operating-states.csv")
        caps = os.path.join(base, "examples", "caps.csv")
        code, output = self.run_cli(
            [sample, "--as-of", "2026-11-28", "--loads-file", loads,
             "--out-of-service-file", oos, "--states-file", states,
             "--cap-file", caps])
        self.assertEqual(code, 0)
        self.assertIn("Transactions: 31, findings: 23, errors: 21, "
                      "warnings: 2", output)
        self.assertIn("Total tolls: $491.00", output)
        self.assertIn("Duplicate tolls: 1, tolls with no load: 2, "
                      "tolls over cap: 4, tolls with no receipt: 2, "
                      "out-of-service tolls: 1, tolls in unknown "
                      "states: 3, future tolls: 1", output)

        section = output.split("Per-facility toll totals:\n", 1)[1]
        table = section.split("\n\n", 1)[0].splitlines()
        self.assertEqual(table[0].split(), ["facility", "transactions", "total", "over-cap"])
        self.assertEqual([line.rsplit(None, 3) for line in table[1:]], [
            ["Dallas North Tollway", "6", "$75.50", "0"],
            ["George Washington Bridge", "1", "$68.00", "1"],
            ["Ohio Turnpike", "4", "$57.00", "0"],
            ["Florida Turnpike", "3", "$51.50", "1"],
            ["New Jersey Turnpike", "1", "$42.00", "1"],
            ["Illinois Tollway", "1", "$27.50", "1"],
            ["Kansas Turnpike", "2", "$24.00", "0"],
            ["PA Turnpike", "1", "$22.00", "0"],
            ["I-44 Turner Turnpike", "1", "$19.00", "0"],
            ["I-95 Express", "1", "$18.00", "0"],
            ["I-35W Express", "2", "$17.75", "0"],
            ["Indiana Toll Road", "1", "$16.00", "0"],
            ["Sam Houston Tollway", "1", "$14.25", "0"],
            ["SR-91 Express", "1", "$11.00", "0"],
            ["(no facility)", "1", "$10.00", "0"],
            ["I-405 Express", "1", "$9.50", "0"],
            ["SR-73 Toll Road", "1", "$8.00", "0"],
        ])

    def test_facility_table_uses_cap_override(self):
        with tempfile.TemporaryDirectory() as directory:
            path = write_csv(directory, [CLEAN_ROW])
            caps = write_csv(directory, [["TX", "10"]], header="state,cap", name="caps.csv")
            code, output = self.run_cli([path, "--cap-file", caps])
            self.assertEqual(code, 0)
            table = output.split("Per-facility toll totals:\n")[1].splitlines()
            self.assertEqual(table[1].rsplit(None, 3), ["Dallas North Tollway", "1", "$12.50", "1"])

    def test_clean_file_end_to_end(self):
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        clean = os.path.join(base, "examples", "clean.csv")
        code, output = self.run_cli([clean, "--check"])
        self.assertEqual(code, 0)
        self.assertIn("Transactions: 4, findings: 0, errors: 0, "
                      "warnings: 0", output)
        self.assertIn("All tolls clean.", output)

    def test_sample_file_shows_five_largest_tolls(self):
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        sample = os.path.join(base, "examples", "sample.csv")
        code, output = self.run_cli([sample, "--as-of", "2026-11-28"])
        self.assertEqual(code, 0)
        self.assertLess(output.index("Per-state toll totals:"),
                        output.index("Largest toll charges:"))
        rows = output.split("Largest toll charges:\n", 1)[1].splitlines()[1:]
        self.assertEqual([row.split() for row in rows], [
            ["T-104", "George", "Washington", "Bridge", "$68.00"],
            ["T-114", "New", "Jersey", "Turnpike", "$42.00"],
            ["T-116", "Illinois", "Tollway", "$27.50"],
            ["T-106", "PA", "Turnpike", "$22.00"],
            ["T-111", "Florida", "Turnpike", "$21.50"],
        ])

    def test_warnings_only_file_end_to_end(self):
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        warnings_only = os.path.join(base, "examples",
                                     "warnings-only.csv")
        code, output = self.run_cli([warnings_only, "--check"])
        self.assertEqual(code, 0)
        code, _ = self.run_cli([warnings_only, "--check", "--strict"])
        self.assertEqual(code, 1)
        self.assertIn("Transactions: 2, findings: 2, errors: 0, "
                      "warnings: 2", output)


if __name__ == "__main__":
    unittest.main()
