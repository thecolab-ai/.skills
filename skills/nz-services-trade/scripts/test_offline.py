#!/usr/bin/env python3
"""Offline tests with trimmed rows of the September 2026 quarter download, zipped here."""
import io
import unittest
import zipfile

from offline_support import SourceFaults, ask, fixture, page_fixture, text

LIST = "https://www.stats.govt.nz/information-releases/?dateFiltersID=3528"
PAGE = "https://www.stats.govt.nz/information-releases/international-trade-september-2026-quarter/"
FILE = ("https://www.stats.govt.nz/assets/Uploads/International-trade/International-trade-September-2026-quarter/Download-data/"
        "international-trade-september-2026-quarter.zip")


def archive(trade=fixture("trade.csv"), **leave_out):
    out = io.BytesIO()
    members = {"output_csv_full.csv": trade, "services_classification.csv": fixture("services.csv"), "country_classification.csv": fixture("countries.csv")}
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as handle:
        for name, body in members.items():
            if name != leave_out.get("without"):
                handle.writestr(name, body)
    return out.getvalue()


REPLIES = {LIST: page_fixture("list.json"), PAGE: page_fixture("page.json"), FILE: archive()}


class Services(SourceFaults, unittest.TestCase):
    FIRST_URL, REPLIES, ARGS = LIST, REPLIES, ("trade", "--service", "computer services", "--country", "Australia", "--flow", "exports")

    def values(self, *args):
        code, data = ask(REPLIES, "trade", *args)
        self.assertEqual(code, 0, data)
        return [(r["quarter"], r["flow"], r["service_code"], r["country_code"], r["value_nzd"]) for r in data["results"]]

    def test_incomplete_latest_release_cannot_select_an_older_one(self):
        import json
        from offline_support import page
        raw = json.loads(fixture("list.json"))
        for key in ("PageLink", "PageDate"):
            listing = dict(raw)
            first = next(r for r in raw["PaginatedBlockPages"] if "/information-releases/" in r["PageLink"])
            listing["PaginatedBlockPages"] = [{**first, key: ""}, *raw["PaginatedBlockPages"]]
            self.assertEqual(self.fail_with(page(listing))[0], 6, key)

    def test_bad_value_is_not_a_missing_row(self):
        body = fixture("trade.csv").replace(b"126565000.0", b"unreadable")
        _, data = ask({**REPLIES, FILE: archive(body)}, *self.ARGS)
        self.assertNotIn("no_rows_for", data["meta"])
        self.assertFalse(data["meta"]["complete"])

    def test_corrupt_classification_is_a_source_error(self):
        whole = bytearray(archive())
        spot = whole.find(b"Computer services")
        self.assertGreater(spot, 0)
        whole[spot] = ord("X")
        self.assertEqual(ask({**REPLIES, FILE: bytes(whole)}, *self.ARGS)[0], 6)

    def test_published_values(self):
        self.assertEqual(self.values(*self.ARGS[1:]), [("2026Q3", "exports", "A12092", "AU", 126565000.0)])
        got = self.values("--service", "computer services", "--country", "all", "--flow", "exports", "--quarter", "2026-09")
        self.assertEqual(got[0][3:], ("US", 201071000.0))
        self.assertNotIn("TOT", [r[3] for r in got])
        self.assertEqual(self.values("--service", "total", "--country", "total")[0][4], 8152958699.0)

    def test_exact_name_does_not_pull_in_children(self):
        self.assertEqual({r[2] for r in self.values("--service", "travel", "--country", "US")}, {"A1204"})
        self.assertEqual({r[2] for r in self.values("--service", "software", "--country", "UK", "--flow", "exports")}, {"A12083", "A120921"})

    def test_repeated_names_carry_their_parent(self):
        _, data = ask(REPLIES, "services", "--match", "passenger")
        self.assertEqual([(r["name"], r["parent"]) for r in data["results"]], [("Sea transport: Passenger", "A12031"), ("Air transport: Passenger", "A12032")])

    def test_confidential_is_not_zero(self):
        _, data = ask(REPLIES, "trade", "--service", "A12083", "--country", "GB", "--flow", "exports")
        self.assertEqual([(r["value_nzd"], r["flag"]) for r in data["results"]], [(None, "confidential")])
        self.assertEqual(data["meta"]["confidential_rows"], 1)
        self.assertIn("not zero", text(REPLIES, "trade", "--service", "A12083", "--country", "GB", "--flow", "exports"))

    def test_no_row_is_an_empty_answer_that_says_so(self):
        code, data = ask(REPLIES, "trade", "--service", "health related travel", "--country", "Fiji", "--flow", "exports")
        self.assertEqual((code, data["results"], len(data["meta"]["no_rows_for"])), (0, [], 1))
        self.assertIn("does not show the trade was zero", data["meta"]["warnings"][0])

    def test_quarters(self):
        got = self.values("--service", "A12", "--country", "AU", "--flow", "imports", "--quarters", "3")
        self.assertEqual([r[0] for r in got], ["2026Q3", "2026Q2", "2026Q1"])
        for args in (["--quarter", "2010Q1"], ["--quarters", "80"], ["--quarter", "2026Q5"], ["--quarter", "2026-08"], ["--quarter", "2026Q3", "--quarters", "2"]):
            self.assertEqual(ask(REPLIES, *self.ARGS, *args)[0], 2, args)

    def test_unknown_names(self):
        for args in (["--service", "dairy", "--country", "AU"], ["--service", "travel", "--country", "Narnia"], ["--service", "travel"]):
            self.assertEqual(ask(REPLIES, "trade", *args)[0], 2, args)

    def test_limit_is_marked_and_largest_comes_first(self):
        _, data = ask(REPLIES, "trade", "--service", "travel", "--country", "all", "--flow", "exports", "--limit", "1")
        self.assertEqual((len(data["results"]), data["meta"]["complete"]), (1, False))

    def test_odd_rows_are_skipped_and_named(self):
        body = fixture("trade.csv").replace(b'"AU","Services","126565000.0","F"', b'"AU","Services","","F"') + b'"2026","Exports","A12","AU","Services","1.0","F"\n'
        _, data = ask({**REPLIES, FILE: archive(body)}, *self.ARGS)
        self.assertEqual((data["meta"]["skipped_records"], data["meta"]["complete"], data["results"]), (2, False, []))

    def test_damaged_and_changed_files(self):
        whole = bytearray(archive())
        spot = whole.find(b"126565000.0")
        whole[spot] = ord("9")
        self.assertEqual(ask({**REPLIES, FILE: bytes(whole)}, *self.ARGS)[0], 6)
        self.assertEqual(ask({**REPLIES, FILE: archive()[:5000]}, *self.ARGS)[0], 6)
        self.assertEqual(ask({**REPLIES, FILE: archive(without="output_csv_full.csv")}, *self.ARGS)[0], 6)
        self.assertEqual(ask({**REPLIES, FILE: archive(fixture("trade.csv").replace(b"product_type", b"kind"))}, *self.ARGS)[0], 6)


if __name__ == "__main__":
    unittest.main()
