#!/usr/bin/env python3
"""Offline tests for the point command, using trimmed real NZDep2023 rows."""
import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cli  # noqa: E402

SA1 = {"SA12023_code": "7005557", "SA12023_V1": "7005557", "NZDep2023": 6, "NZDep2023_Score": 986,
       "URPopnSA1_2023": 123, "SA22023_name": "Newmarket"}
SA2 = {"SA22023_code": "138501", "SA22023_name": "Newmarket", "SA22023_V1": "138501", "SA22023__1": "Newmarket",
       "SA2_average_NZDep2023": 7, "SA2_average_NZDep2023_score": 1019, "SA32023_name": "Newmarket", "SA32023_code": "51420"}


def run(sa1, sa2, *argv):
    urls = []

    def fetch(url, **_):
        urls.append(url)
        rows = sa1 if "/0/query" in url else sa2
        return {"features": [{"attributes": row} for row in rows]}

    out, err = io.StringIO(), io.StringIO()
    argv = argv or ("--lat", "-36.8716", "--lon", "174.7746", "--json")
    with patch.object(cli.nzfetch, "fetch_json", fetch), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(["point", *argv])
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue(), urls


class PointTests(unittest.TestCase):
    def test_both_areas_are_named_with_their_own_decile(self):
        code, out, _, urls = run([SA1], [SA2])
        data = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual([(a["level"], a["code"], a["decile"]) for a in data["areas"]], [("SA1", "7005557", 6), ("SA2", "138501", 7)])
        self.assertEqual((data["areas"][0]["within_sa2"], data["areas"][1]["name"], data["boundary_year"]), ("Newmarket", "Newmarket", 2023))
        self.assertTrue(data["retrieved_at"].endswith("Z"))
        self.assertIn("geometry=174.7746%2C-36.8716", urls[0])
        text = run([SA1], [SA2], "--lat", "-36.8716", "--lon", "174.7746")[1]
        self.assertIn("SA1 7005557 (in Newmarket SA2): decile 6/10", text)
        self.assertIn("SA2 138501 Newmarket: decile 7/10", text)

    def test_area_without_an_index_is_unknown_not_zero(self):
        empty = {**SA1, "SA12023_code": None, "NZDep2023": None, "NZDep2023_Score": None, "SA22023_name": None}
        data = json.loads(run([empty], [SA2])[1])
        self.assertEqual((data["areas"][0]["code"], data["areas"][0]["decile"], data["areas"][0]["deprivation_band"]), ("7005557", None, "unknown"))
        self.assertIn("missing data", " ".join(data["notes"]))

    def test_boundary_point_lists_every_area(self):
        data = json.loads(run([SA1, {**SA1, "SA12023_code": "7005558", "NZDep2023": 9}], [SA2])[1])
        self.assertEqual([a["decile"] for a in data["areas"]], [6, 9, 7])
        self.assertIn("2 SA1 areas", " ".join(data["notes"]))

    def test_nothing_there_changed_columns_and_bad_points_fail(self):
        self.assertEqual(run([], [])[0:2], (2, ""))
        self.assertEqual(run([{k: v for k, v in SA1.items() if k != "NZDep2023"}], [SA2])[0], 6)
        for lat, lon in (("174.77", "-36.87"), ("nan", "174"), ("51", "0")):
            code, out, _, urls = run([SA1], [SA2], f"--lat={lat}", f"--lon={lon}")
            self.assertEqual((code, out, urls), (2, "", []))


if __name__ == "__main__":
    unittest.main()
