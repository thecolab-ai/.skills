#!/usr/bin/env python3
"""Offline tests using a trimmed answer from the climate projection service."""
import contextlib
import copy
import io
import json
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

import cli
import source
from source import Page, SkillError

FROST = json.loads((Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "frost.json").read_text(encoding="utf-8"))
NOW = "2026-12-22T00:00:00Z"
ASKED = (["FD", "TNn"], ["2041-2060"], ["ssp245"], "ANN", "1995-2014")


def changed(edit) -> bytes:
    data = copy.deepcopy(FROST)
    edit(data)
    return json.dumps(data).encode()


def attributes(data: dict, index: int) -> dict:
    return data["catalogItems"]["features"][index]["attributes"]


class ParserTests(unittest.TestCase):
    def test_values_pair_with_their_layer(self):
        got = cli.parse(json.dumps(FROST).encode(), *ASKED)
        self.assertEqual(got["FD", None, None], (41.1734, "days"))
        self.assertEqual(got["FD", "2041-2060", "ssp245"], (-13.4331, "days"))
        self.assertEqual(got["TNn", "2041-2060", "ssp245"], (0.258585, "°C"))

    def test_two_baselines_never_mix(self):
        def second(data):
            extra = copy.deepcopy(data["catalogItems"]["features"][1])
            extra["attributes"]["base_period"] = "bp1986-2005"
            data["catalogItems"]["features"].append(extra)
            data["properties"]["Values"].append("-14.9")

        with self.assertRaises(SkillError) as caught:
            cli.parse(changed(second), *ASKED)
        self.assertEqual(caught.exception.code, 6)

    def test_changed_answers_fail(self):
        def twice(data):
            data["catalogItems"]["features"].append(data["catalogItems"]["features"][1])
            data["properties"]["Values"].append("1")

        def lose(data):
            data["catalogItems"]["features"].pop()
            data["properties"]["Values"].pop()

        edits = (lambda d: d["properties"]["Values"].pop(), lambda d: attributes(d, 0).pop("variable_units"), lose, twice,
                 lambda d: d["properties"]["Values"].__setitem__(0, "warm"), lambda d: d["properties"]["Values"].__setitem__(0, "nan"),
                 lambda d: attributes(d, 0).__setitem__("annual_or_season", "DJF"), lambda d: d.pop("catalogItems"))
        for number, edit in enumerate(edits):
            with self.assertRaises(SkillError) as caught:
                cli.parse(changed(edit), *ASKED)
            self.assertEqual(caught.exception.code, 6, number)
        with self.assertRaises(SkillError) as caught:
            cli.parse(b'{"error": {"code": 500, "message": "Error performing identify"}}', *ASKED)
        self.assertEqual(caught.exception.code, 5)


class CommandTests(unittest.TestCase):
    def run_cli(self, body: bytes, *arguments: str) -> tuple:
        out = io.StringIO()
        with mock.patch.object(cli, "fetch", return_value=Page(body, NOW)) as fetch, mock.patch.object(cli, "remember"), contextlib.redirect_stdout(out):
            code = cli.main(["point", *arguments, "--json"])
        self.url = urllib.parse.unquote_plus(fetch.call_args[0][0]) if fetch.call_args else ""
        return code, json.loads(out.getvalue())

    frost = ("--lat", "-43.8", "--lon", "171.8", "--topic", "frost", "--scenario", "middle")

    def test_answer_names_its_baseline(self):
        code, got = self.run_cli(json.dumps(FROST).encode(), *self.frost)
        self.assertEqual((code, got["meta"]["baseline"], got["meta"]["complete"]), (0, "1995-2014", True))
        first = got["results"][0]
        self.assertEqual((first["baseline_period"], first["baseline_value"], first["projected_changes"][0]["change"]), ("1995-2014", 41.17, -13.43))
        self.assertIn("base_period='bp1995-2014'", self.url)
        self.assertNotIn("1986", self.url)
        self.assertIn("NOT FORECASTS", got["meta"]["notes"][0])

    def test_a_seasonal_count_is_not_called_yearly(self):
        def winter(data):
            for index in range(4):
                attributes(data, index)["annual_or_season"] = "JJA"

        names = lambda got: [r["variable"] for r in got["results"]]
        _, got = self.run_cli(json.dumps(FROST).encode(), *self.frost)
        self.assertEqual(names(got), ["frost days a year (below 0°C)", "temperature on the coldest day of the year"])
        self.assertNotIn("SEASON ONLY", " ".join(got["meta"]["notes"]))
        code, got = self.run_cli(changed(winter), *self.frost, "--season", "winter")
        self.assertEqual((code, names(got)), (0, ["frost days each winter (below 0°C)", "temperature on the coldest day of winter"]))
        self.assertIn("SEASON ONLY: every figure is for winter (June to August)", " ".join(got["meta"]["notes"]))
        for topic in cli.VARIABLES.values():
            for _, plain, *_ in topic:
                self.assertRegex(plain, r"\{(each|the)\}")

    def test_missing_value_is_null(self):
        code, got = self.run_cli(changed(lambda d: d["properties"]["Values"].__setitem__(1, "NoData")), *self.frost)
        self.assertEqual((code, got["results"][0]["projected_changes"][0]["change"]), (0, None))
        # Regression: one blank among good values was reported as complete.
        for index in range(4):
            code, got = self.run_cli(changed(lambda d: d["properties"]["Values"].__setitem__(index, "NoData")), *self.frost)
            notes = [n for n in got["meta"]["notes"] if n.startswith("PARTIAL")]
            self.assertEqual((code, got["meta"]["complete"], len(notes)), (0, False, 1))
            self.assertRegex(notes[0], r"\((baseline|\d{4}-\d{4}, \w+ emissions)\)\.$")

    def test_no_data_is_an_error(self):
        sea = changed(lambda d: d["properties"].__setitem__("Values", ["NoData"] * 4))
        code, got = self.run_cli(sea, *self.frost)
        self.assertEqual((code, "sea" in got["error"]["message"]), (2, True))
        code, got = self.run_cli(b'{"value": "NoData", "properties": {}, "catalogItems": {"features": []}}', *self.frost)
        self.assertEqual((code, "--season annual" in got["error"]["message"]), (2, True))

    def test_changed_unit_fails(self):
        for index in range(4):
            self.assertEqual(self.run_cli(changed(lambda d: attributes(d, index).__setitem__("variable_units", "%")), *self.frost)[0], 6)

    def test_missing_variable_is_partial(self):
        def drop(data):
            keep = [i for i in range(4) if attributes(data, i)["variable_name"] == "FD"]
            data["properties"]["Values"] = [data["properties"]["Values"][i] for i in keep]
            data["catalogItems"]["features"] = [data["catalogItems"]["features"][i] for i in keep]

        code, got = self.run_cli(changed(drop), *self.frost)
        self.assertEqual((code, got["meta"]["complete"], len(got["results"])), (0, False, 1))
        self.assertIn("PARTIAL", " ".join(got["meta"]["notes"]))

    def test_bad_input(self):
        for arguments in (("--lat", "-33.8", "--lon", "151", "--topic", "frost"), ("--lat", "nan", "--lon", "171", "--topic", "frost"),
                          ("--lat", "-43", "--lon", "171", "--topic", "wind"), ("--lat", "-43", "--lon", "171", "--topic", "frost", "--period", "2030")):
            self.assertEqual(self.run_cli(b"{}", *arguments)[0], 2, arguments)

    def test_blocked_and_down_are_errors(self):
        for raised, code in ((source.nzfetch.Blocked("wall"), 4), (source.nzfetch.FetchError("down"), 5)):
            with mock.patch.object(source.nzfetch, "fetch_bytes", side_effect=raised), \
                    mock.patch.object(source, "_cache_file", return_value=Path("/nonexistent/x")), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(cli.main(["point", *self.frost, "--json"]), code)
            self.assertEqual(json.loads(out.getvalue())["results"], [])


def passed() -> bool:
    suite = unittest.defaultTestLoader.loadTestsFromName(__name__)
    out = io.StringIO()
    result = unittest.TextTestRunner(stream=out).run(suite)
    if not result.wasSuccessful():
        import sys
        print(out.getvalue(), file=sys.stderr)
    return result.wasSuccessful() and result.testsRun > 0


if __name__ == "__main__":
    unittest.main()
