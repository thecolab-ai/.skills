#!/usr/bin/env python3
"""Synthetic tests. No network, live personal data or downloaded fixtures."""
import contextlib
import csv
import io
import json
import unittest

from pathlib import Path

from history import HEADER, SnapshotError, compare, screen, snapshot

X, Y = "9400000000009", "9400000000016"


def export(*rows, day="20250101", encoding="utf-8-sig"):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(HEADER)
    for key, value, label in rows:
        writer.writerow([key, value, label, "hidden\naddress", "NZ", "hidden@example.invalid", day])
    return buf.getvalue().encode(encoding)


class TestHistory(unittest.TestCase):
    def test_identifiers_as_exact_strings(self):
        self.assertEqual(screen(X), "pass")
        self.assertEqual(screen("9400000000008"), "checksum")
        self.assertEqual(screen("9.4E+12"), "scientific")
        for value in ("", "NULL", " " + X, X[:-1], "9300000000002", "９４00000000009"):
            self.assertEqual(screen(value), "missing_or_format")

    def test_ordered_pairs_counterexamples_and_privacy(self):
        a = export(("1", X, " A "), ("2", X, "secret"), ("3", Y, "C"), ("4", X, "D"))
        b = export(("1", Y, "a"), ("2", Y, "B"), ("3", X, "Changed"), ("4", X, "D Ltd"),
                   day="20260101")
        result = compare(a, b, "changes")
        self.assertEqual(result["counts"], dict(
            common_single_ids=4, both_pass=4, nzbn_changes=3, both_changed=2,
            label_changes=3, usable_label_changes=3, excluded_label_changes=0, placeholder_changes=0,
            changed_exponent_labels_both_sides=0, distinct_changed_ordered_pairs=2))
        self.assertEqual(result["rows"][1]["records"], [3, 3])  # multiline address
        self.assertFalse(result["rows"][0]["label_changed"])
        for token in (X, Y, "secret", "hidden", "@", "address"):
            self.assertNotIn(token, json.dumps(result).lower())

    def test_exclude_multi_on_either_side(self):
        one, two, three = ("1", X, "A"), ("2", X, "B"), ("3", X, "C")
        a = export(one, one, one, two, three, ("4", Y, "D"))
        b = export(one, two, two, three, ("5", X, "E"))
        result = compare(a, b, "all")
        self.assertEqual(result["before"]["multiple_ids"], 1)
        self.assertEqual(result["after"]["single_ids"], 3)
        self.assertEqual([r["rfx"] for r in result["rows"]], ["3"])
        self.assertEqual(compare(a, b)["rows"], [])

    def test_same_report_different_captures(self):
        a = export(("1", "9.42903E+12", "9.42903E+12"), ("2", X, "Café"), encoding="cp1252")
        b = export(("1", X, "9.43E+12"), ("2", X, "CAFÉ"), encoding="cp1252")
        result = compare(a, b, "changes")
        self.assertTrue(result["same_report_date"] and result["different_bytes"])
        self.assertEqual(result["before"]["encoding"], "cp1252")
        self.assertEqual(result["after"]["encoding"], "cp1252")
        self.assertEqual(result["counts"]["changed_exponent_labels_both_sides"], 1)
        self.assertEqual(result["counts"]["both_pass"], 1)
        self.assertIsNone(result["rows"][0]["nzbn_changed"])
        self.assertNotIn("E+12", json.dumps(result))
        self.assertEqual(compare(a, b, "none")["rows"], [])

    def test_reject_invalid_input(self):
        r = ("1", X, "A")
        a = export(r)
        b = export(r, day="20250102")
        for raw in (b"<html>", export(), export(r, day="20250230"), export(("A", X, "A")),
                    a + b"1,2,3\n", a + b"2,,,,,,20250102\n"):
            with self.assertRaises(ValueError):
                snapshot(raw)
        with self.assertRaises(ValueError):
            compare(b, a)

    def test_profile_contrast_and_default_cli(self):
        import subprocess
        import sys
        base = Path(__file__).resolve().parents[1]
        files = [base / "tests" / "fixtures" / name for name in ("before.csv", "after.csv")]
        proc = subprocess.run([sys.executable, str(base / "scripts" / "cli.py"), "compare",
                               *map(str, files), "--json"], capture_output=True, check=True,
                              text=True, timeout=10)
        data = json.loads(proc.stdout)["results"][0]
        self.assertEqual(data["counts"]["common_single_ids"], 6)
        self.assertEqual(data["counts"]["label_changes"], 2)
        self.assertEqual(data["counts"]["nzbn_changes"], 1)
        self.assertEqual(data["profile_controls"]["contrasts"], 1)
        self.assertEqual(data["rows"], [])
        self.assertEqual(data["profile_controls"]["examples"], [])
        a, b = (f.read_bytes() for f in files)
        report = compare(a, b, "all")
        pair = report["profile_controls"]["examples"][0]
        self.assertEqual(pair, [{"status": "unchanged", "rfx": ["0001", "0002"]},
                                {"status": "one_new_label", "rfx": ["0003", "0004"]}])
        self.assertIsNone(report["rows"][-1]["nzbn_changed"])
        self.assertTrue(report["rows"][2]["other_fields_equal"])
        self.assertFalse(report["rows"][4]["other_fields_equal"])
        for value in (X, Y, "Example", "Test A", "Test B"):
            self.assertNotIn(value, json.dumps(report))

    def test_conflicting_or_incomplete_groups(self):
        base = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
        a, b = ((base / name).read_bytes() for name in ("before.csv", "after.csv"))
        for placeholder in (b"NULL", b"-", b"N/A", b"9.4E+12", b""):
            summary = compare(a, b.replace(b"Example Beta", placeholder, 1))
            self.assertEqual(summary["counts"]["excluded_label_changes"], 1)
            self.assertEqual(summary["counts"]["placeholder_changes"], int(placeholder in (b"N/A", b"-")))
            self.assertEqual(summary["profile_controls"]["groups"]["unavailable"], 1)
            self.assertEqual(summary["profile_controls"]["contrasts"], 0)
        single_group = compare(a.replace(b"Test B", b"Test A"), b)["profile_controls"]
        self.assertEqual(single_group["comparable_multi_profile_nzbns"], 0)
        duplicate = compare(a + a.splitlines(keepends=True)[1], b)
        self.assertEqual(duplicate["before"]["multiple_ids"], 1)
        self.assertEqual(duplicate["profile_controls"]["contrasts"], 0)
        mixed = compare(a, b.replace(b"Example Beta", b"Another", 1))["profile_controls"]
        self.assertEqual(mixed["groups"]["mixed"], 1)
        self.assertEqual(mixed["contrasts"], 0)
        extra = b"0007,9400000000009,Example C,Test C,NZ,,20250101\n"
        old = a + extra + extra.replace(b"0007", b"0008")
        one = b + extra.replace(b"20250101", b"20250401")
        for broken in [one, one + (one.splitlines(keepends=True)[-1] * 2)]:
            profile = compare(old, broken)["profile_controls"]
            self.assertEqual(profile["groups"]["unavailable"], 1)
            self.assertEqual(profile["comparable_multi_profile_nzbns"], 0)
            self.assertEqual(profile["contrasts"], 0)

    def test_mixed_encoding_fails_closed(self):
        # Review repro: Café is valid UTF-8 in both, one stray Windows-1252 byte in before.
        a = (",".join(HEADER) + "\n0001,9400000000009,Caf\xc3\xa9 Ltd,a,NZ,,20250101\n"
             "0002,9400000000016,Stray\x92s,a,NZ,,20250101\n").encode("latin-1")
        b = (",".join(HEADER) + "\n0001,9400000000009,Caf\xc3\xa9 Ltd,a,NZ,,20250401\n"
             "0002,9400000000016,Stray\xe2\x80\x99s,a,NZ,,20250401\n").encode("latin-1")
        with self.assertRaises(SnapshotError) as caught:
            compare(a, b)
        self.assertEqual(caught.exception.side, "before")
        self.assertIn("mojibake", caught.exception.reason)
        # Without mojibake, a Windows-1252 file still cannot pair with a UTF-8 file.
        plain = a.replace(b"Caf\xc3\xa9", b"Cafe")
        with self.assertRaises(SnapshotError) as caught:
            compare(plain, b)
        self.assertEqual(caught.exception.side, "before")
        self.assertIn("other file is UTF-8", caught.exception.reason)
        with self.assertRaises(SnapshotError) as caught:
            compare(b.replace(b"20250401", b"20250101"), plain.replace(b"20250101", b"20250401"))
        self.assertEqual(caught.exception.side, "after")
        for lead in ("Ã©", "Â£", "Ä“", "â€™"):
            with self.assertRaisesRegex(ValueError, "mojibake"):
                snapshot(export(("1", X, lead + " Ltd"), ("2", Y, "Stray’s"), encoding="cp1252"))

    def test_consistent_encodings_still_compare(self):
        for encoding in ("utf-8-sig", "cp1252"):
            a = export(("1", X, "Café Ltd"), ("2", Y, "Stray’s"), encoding=encoding)
            b = export(("1", X, "CAFÉ LTD"), ("2", Y, "STRAY’S"), day="20250401", encoding=encoding)
            result = compare(a, b)
            self.assertEqual(result["before"]["encoding"], encoding)
            self.assertEqual(result["after"]["encoding"], encoding)
            self.assertEqual(result["counts"]["label_changes"], 0)
            self.assertEqual(result["counts"]["usable_label_changes"], 0)

    def test_errors_name_the_failing_side(self):
        good = export(("1", X, "A"))
        for raw, reason in ((export(("1", X, "A"), day="20250230"), "Invalid report date"),
                            (good + b"2,,,,,,20250102\n", "Mixed report dates at record 3"),
                            (b"<html>", "Unexpected supplier header"),
                            (good + b"1,2,3\n", "Malformed record 3")):
            with self.assertRaises(SnapshotError) as caught:
                compare(good, raw)
            self.assertEqual(caught.exception.side, "after")
            self.assertIn(reason, caught.exception.reason)
        with self.assertRaises(SnapshotError) as caught:
            compare(export(("1", X, "A"), day="20260101"), good)
        self.assertIn("reverse order", caught.exception.reason)
        self.assertEqual(compare(good, good)["rows"], [])  # library default matches the CLI

    def test_cli_failures(self):
        import subprocess
        import sys
        import tempfile
        cli = Path(__file__).with_name("cli.py")

        def run(*args):
            return subprocess.run([sys.executable, str(cli), *map(str, args)], capture_output=True,
                                  text=True, timeout=10, check=False)

        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp, "a.csv"), Path(tmp, "b.csv")
            a.write_bytes(export(("1", X, "Café Ltd"), ("2", Y, "Stray’s"), encoding="cp1252")
                          .replace("Café".encode("cp1252"), "Café".encode("utf-8")))
            b.write_bytes(export(("1", X, "Café Ltd"), ("2", Y, "Stray’s"), day="20250401"))
            proc = run("compare", a, b)
            self.assertEqual(proc.returncode, 6)
            self.assertIn(str(a), proc.stderr)
            self.assertIn("mojibake", proc.stderr)
            proc = run("compare", a, b, "--json")
            self.assertEqual(proc.returncode, 6)
            self.assertIn(str(a), json.loads(proc.stdout)["error"]["message"])
            proc = run("compare", b, b, "--json")
            self.assertEqual(proc.returncode, 6)
            self.assertIn("same file", json.loads(proc.stdout)["error"]["message"])
            self.assertEqual(run("compare", b, b, "--js").returncode, 2)
            self.assertEqual(run("compare", "/dev/zero", b, "--json").returncode, 2)
            a.write_bytes(export(("1", X, "Café Ltd"), encoding="cp1252"))
            b.write_bytes(export(("1", X, "CAFÉ LTD"), day="20250401", encoding="cp1252"))
            proc = run("compare", a, b)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("encoding cp1252", proc.stdout)
            self.assertIn("Label changes  0", proc.stdout)
            import cli as module
            limit, module.MAX_BYTES = module.MAX_BYTES, 10
            try:
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(module.main(["compare", str(a), str(b), "--json"]), 6)
                self.assertIn("input limit", json.loads(out.getvalue())["error"]["message"])
            finally:
                module.MAX_BYTES = limit


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestHistory)
    status = unittest.TextTestRunner().run(suite)
    if not status.wasSuccessful():
        raise SystemExit(1)
    print("[PASS] fixture synthetic MBIE supplier snapshots and identifier checks")
