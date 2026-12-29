#!/usr/bin/env python3
"""Offline tests for the 2026 results pages: totals, status, blocks and unpublished figures."""
import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
sys.path.insert(0, str(SKILL / "scripts"))
import cli  # noqa: E402
import nzfetch  # noqa: E402

OVERALL = (SKILL / "tests/fixtures/results-2026-overall.html").read_text(encoding="utf-8")
HEAD = "<h2>2026 General Election - Official Result</h2>"
NAMES = ["Ōtāhuhu", "Epsom", "Hamilton East", "Hamilton West", *[f"Seat {n}" for n in range(67)]]


def candidates_page(names=NAMES, head=HEAD):
    """Synthetic page in the site's layout: one winner per electorate and 59 list members."""
    seats = [("EXAMPLE, Aroha" if n == 0 else f"MEMBER{n}, Sam", f"{name} Electorate") for n, name in enumerate(names)] + [(f"LISTER{n}, Kim", "List Seat") for n in range(59)]
    cells = "".join(f"<tr><td><div>{name}</div></td><td>{seat}</td></tr>" for name, seat in seats)
    return f'{head}<table id="successful_candidates_table"><thead><tr><th>Candidate</th><th>Seat</th></tr></thead><tr><td><h3>Example Party</h3></td><td></td></tr>{cells}</table>'


STATUS = HEAD + '<table id="electorate-status-table">' + "".join(
    f'<tr><td><a href="./electorate-details-{n + 1:02}.html" class="electorate-link">{name}</a></td></tr>' for n, name in enumerate(NAMES)) + "</table>"


def details_page(total="110"):
    def cell(name, votes):
        return f'<td><div><span data-sort-key="1">{name}</span><span class="float-right">{votes}</span></div></td>'
    return f"""<h2>Ōtāhuhu - Official Result</h2><table id="electorate_details_table"><tr><td>VOTES COUNTED:</td><td>111</td><td>100%</td></tr>
<tr><td>LEADING CANDIDATE:</td><td>EXAMPLE, Aroha</td><td>60</td></tr><tr><td>MAJORITY: </td><td></td><td>15</td></tr></table>
<table id="partyCandidatesResultsTable"><tr><th>Candidates</th><th>Party</th></tr>
<tr>{cell("OTHER, Jo", 45)}{cell("Example Party", 100)}</tr><tr>{cell("EXAMPLE, Aroha", 60)}{cell("Second Party", 9)}</tr>
<tr><td><div><label>Candidate Informals:</label><span>5</span></div></td><td><div><label>Party Informals:</label><span>2</span></div></td></tr>
<tr><td><div><label>TOTAL:</label><span>{total}</span></div></td><td><div><label>TOTAL:</label><span>111</span></div></td></tr></table>"""


PAGES = {cli.pages.OVERALL_URL: OVERALL, cli.pages.CANDIDATES_URL: candidates_page(), cli.pages.STATUS_URL: STATUS,
         cli.pages.BASE_2026 + "electorate-details-01.html": details_page()}


def run(argv, **changes):
    site = {**PAGES, **changes.pop("site", {})}

    def fetch(url, **_kw):
        answer = changes.get("answer", site.get(url, nzfetch.FetchError(f"HTTP 404 from {url}")))
        if isinstance(answer, Exception):
            raise answer
        return answer

    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=fetch), patch.object(sys, "argv", ["cli.py", *argv]), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main()
    return code, out.getvalue(), err.getvalue()


class Results2026(unittest.TestCase):
    def test_overall_result(self):
        code, out, err = run(["results", "--year", "2026", "--json"])
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        seats = {row["party"]: row["total_seats"] for row in payload["data"] if row["total_seats"]}
        self.assertEqual(seats, {"National Party": 40, "Labour Party": 36, "Green Party": 17, "ACT New Zealand": 13, "New Zealand First Party": 12, "Opportunity Party": 7, "Te Pāti Māori": 5})
        self.assertEqual(payload["data"][0]["party_votes"], 819014)
        self.assertEqual({row["result_status"] for row in payload["data"]}, {"official"})
        self.assertIn("updated on 8 December", payload["source"]["freshness"])
        code, out, _ = run(["party-vote", "--year", "2026", "--limit", "1", "--json"])
        self.assertTrue(json.loads(out)["warnings"][0].startswith("Showing 1 of 17"))

    def test_incomplete_or_changed_pages_fail(self):
        for name, page in (
            ("a party row is missing", OVERALL.replace("277,568", "277,567")),
            ("no total", OVERALL.replace("Total</span>", "Sum</span>")),
            ("columns moved", OVERALL.replace("List Seats", "Electorate votes")),
            ("cut off", OVERALL[: len(OVERALL) // 2]),
            ("status unknown", OVERALL.replace("Official Result", "Interim Result")),
        ):
            with self.subTest(name):
                self.assertEqual(run(["results", "--year", "2026"], answer=page)[0], 6)
        code, _, err = run(["candidate", "Aroha", "--year", "2026"], answer=candidates_page(NAMES[:-1]))
        self.assertEqual(code, 6)
        self.assertIn("70 of 71", err)

    def test_preliminary_count_is_labelled(self):
        code, out, _ = run(["results", "--year", "2026", "--json"], answer=OVERALL.replace("Official Result", "Preliminary Count"))
        payload = json.loads(out)
        self.assertEqual((code, payload["data"][0]["result_status"]), (0, "preliminary"))
        self.assertTrue(payload["warnings"][0].startswith("PRELIMINARY"))

    @patch.object(cli, "utc_now", lambda: "2026-12-10T00:00:00Z")
    def test_candidate_and_electorate(self):
        code, out, _ = run(["candidate", "aroha example", "--year", "2026", "--json"])
        row = json.loads(out)["data"][0]
        self.assertEqual((code, row["party"], row["electorate"]), (0, "Example Party", "Ōtāhuhu"))
        code, out, err = run(["electorate", "Otahuhu", "--year", "2026", "--json"])
        self.assertEqual(code, 0, err)
        row = json.loads(out)["data"][0]
        self.assertEqual(row["winning_candidate"], {"candidate": "EXAMPLE, Aroha", "valid_votes": 60, "majority": 15, "party": "Example Party"})
        self.assertIsNone(row["turnout"])
        for name in ("Hon Aroha Example", "Aroha Example MP", "Rt Hon Dr Example"):
            self.assertTrue(json.loads(run(["candidate", name, "--year", "2026", "--json"])[1])["data"], name)
        self.assertEqual(json.loads(run(["electorate", "Otahuhu electorate", "--year", "2026", "--json"])[1])["data"], [row])
        code, out, err = run(["electorate", "Otahuhuu", "--year", "2026", "--json"])
        self.assertEqual((code, out), (2, ""))
        self.assertIn("no 2026 electorate matches", err)
        code, _, err = run(["electorate", "Seat", "--year", "2026"])
        self.assertEqual(code, 2)
        self.assertIn("matches 67 electorates", err)
        wrong = {cli.pages.BASE_2026 + "electorate-details-01.html": details_page(total="111")}
        self.assertEqual(run(["electorate", "Ōtāhuhu", "--year", "2026"], site=wrong)[0], 6)

    def test_blocked_and_challenge_pages_say_so(self):
        challenge = "<html><title>Just a moment...</title><body>cf-chl-widget</body></html>"
        for answer in (nzfetch.Blocked("HTTP 403; configure FETCH_PROXY"), challenge):
            code, out, err = run(["results", "--year", "2026", "--json"], answer=answer)
            problem = json.loads(err)
            self.assertEqual((code, out, problem["error"]), (4, "", "blocked"))
            self.assertIn("no results were read", problem["message"])
            self.assertNotIn("PROXY", problem["message"])
        self.assertEqual(run(["results", "--year", "2026"], answer=nzfetch.FetchError("timed out"))[0], 5)
        # The site's ordinary pages carry a challenge script; that alone is not a block.
        self.assertEqual(run(["results", "--year", "2026"], answer=OVERALL + "<script src='/cdn-cgi/challenge-platform/main.js'></script>")[0], 0)

    def test_unknown_electorate_in_earlier_years_is_an_error(self):
        turnout = (Path(__file__).resolve().parents[1] / "tests/fixtures/turnout.csv").read_text(encoding="utf-8")
        code, out, err = run(["electorate", "Nowhere", "--year", "2023", "--json"], answer=turnout)
        self.assertEqual((code, out), (2, ""), err)
        self.assertIn("no 2023 electorate matches", err)

    def test_turnout_is_not_on_these_pages(self):
        code, out, err = run(["turnout", "--year", "2026", "--json"])
        self.assertEqual((code, out, json.loads(err)["error"]), (7, "", "not_available"))
        self.assertIn("has not checked", json.loads(err)["message"])


if __name__ == "__main__":
    unittest.main()
