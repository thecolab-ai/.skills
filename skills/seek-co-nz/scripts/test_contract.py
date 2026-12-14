#!/usr/bin/env python3
"""Deterministic repository contract test plus offline parser/fetch regressions.

Every fetch goes through the real cli.fetch_text -> nzfetch.fetch_bytes ->
urllib opener path; only the HTTPS handler is replaced by an in-memory fake, so
no socket is ever opened.
"""
from __future__ import annotations

import contextlib
import email.message
import http.client
import io
import json
import os
import sys
import unittest
import urllib.error
import urllib.request
import urllib.response
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from contract_test import audit_skill  # noqa: E402
import cli  # noqa: E402

SKILL_DIR = Path(__file__).resolve().parents[1]
SITE_META = '<meta name="description" content="Find your ideal job at SEEK with 34,567 jobs found in New Zealand.">'

REALISTIC_TWO_CARDS = (
    "<html><head>" + SITE_META + "</head><body>"
    "<h1>2 Python jobs in All New Zealand</h1>"
    '<article data-testid="job-card" data-job-id="111" aria-label="Senior Python Developer">'
    '<a data-automation="jobTitle" href="/job/111?type=standard">Senior <mark>Python</mark> Developer</a>'
    '<a data-automation="jobCompany">Kiwi <span>Bank</span> Ltd</a>'
    '<a data-automation="jobLocation">Wellington Central</a>'
    '<a data-automation="jobLocation">Wellington</a>'
    '<span data-testid="work-arrangement">(Hybrid)</span>'
    "<p>This is a Full time job</p>"
    '<span data-automation="jobSalary"><span>$120k – $140k</span> + super</span>'
    '<span data-automation="jobShortDescription">Build <mark>Python</mark> services.</span>'
    '<a data-automation="jobSubClassification">Developers/Programmers</a>'
    '<a data-automation="jobClassification">(Information &amp; Communication Technology)</a>'
    '<span data-automation="jobListingDate">2d ago</span>'
    "</article>"
    '<article data-testid="job-card" data-job-id="222">'
    '<a data-automation="jobTitle" href="/job/222">Data Engineer</a>'
    '<a data-automation="jobCompany">Fixture Co</a>'
    '<a data-automation="jobLocation">Auckland</a>'
    '<br data-automation="jobSalary">'
    "<p>This is a featured job</p><p>This is a Contract/Temp job</p>"
    "</article>"
    "</body></html>"
)

DETAIL_PAGE = (
    "<html><body><script>\nwindow.SK_DL = {\"jobId\":\"96105415\",\"jobTitle\":\"Python Engineer\","
    "\"advertiserName\":\"Kiwibank\",\"jobStatus\":\"Active\"};\n</script>"
    '<h1 data-automation="job-detail-title">Python Engineer</h1>'
    '<span data-automation="advertiser-name">Kiwibank</span>'
    '<section><div data-automation="jobAdDetails"><div><p>We are hiring</p>.<div><b>Python</b></div></div></div></section>'
    "</body></html>"
)


class FakeHTTPS:
    """Stands in for urllib's HTTPSHandler.https_open; records requested URLs."""

    def __init__(self, body: str = "", status: int = 200, headers: dict | None = None) -> None:
        self.body, self.status, self.headers = body.encode("utf-8"), status, headers or {}
        self.urls: list[str] = []

    @property
    def https_open(self):
        # A plain function so it binds to the handler like the real method.
        return lambda handler, req: self.respond(req)

    def respond(self, req):
        # Mirror the first thing http.client does with a request line, so
        # non-ASCII paths fail exactly as they would on the wire.
        conn = http.client.HTTPSConnection(req.host)
        conn.putrequest(req.get_method(), req.selector)
        self.urls.append(req.full_url)
        msg = email.message.Message()
        msg["Content-Type"] = "text/html; charset=utf-8"
        for key, value in self.headers.items():
            msg[key] = value
        if self.status != 200:
            raise urllib.error.HTTPError(req.full_url, self.status, "fake", msg, io.BytesIO(b""))
        resp = urllib.response.addinfourl(io.BytesIO(self.body), msg, req.full_url, 200)
        resp.msg = "OK"
        return resp


def run_cli(argv: list[str], fake: FakeHTTPS) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    env = {k: v for k, v in os.environ.items() if k.lower() not in {"fetch_proxy", "https_proxy"}}
    with patch.dict(os.environ, env, clear=True), patch.object(
        urllib.request.HTTPSHandler, "https_open", fake.https_open
    ), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(argv)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
    return code, out.getvalue(), err.getvalue()


class SearchFailClosed(unittest.TestCase):
    # --- failing-input rows (Hawk #453) ---
    def test_count_with_drifted_cards_exits_6(self):
        page = (
            "<h1>1,234 Python jobs in All New Zealand</h1>"
            '<article data-testid="job-card-v2" data-job-id="1">'
            '<a data-automation="jobTitle" href="/job/1">X</a></article>'
        )
        fake = FakeHTTPS(page)
        code, out, err = run_cli(["search", "python", "--json"], fake)
        self.assertEqual(code, 6, (out, err))
        self.assertEqual(out, "")

    def test_homepage_soft404_with_site_meta_exits_6(self):
        page = "<html><head>" + SITE_META + "</head><body><h1>Sorry, we couldn't find that page</h1></body></html>"
        code, out, err = run_cli(["search", "python", "--json"], FakeHTTPS(page))
        self.assertEqual(code, 6, (out, err))
        self.assertNotIn("Traceback", err)

    # --- passing probe rows ---
    def test_no_cards_no_count_exits_6(self):
        code, _out, _err = run_cli(["search", "python", "--json"], FakeHTTPS("<h1>Something went wrong</h1>"))
        self.assertEqual(code, 6)

    def test_valid_empty_no_results_marker(self):
        page = '<div data-automation="noResults"><h1>0 jobs</h1></div>'
        code, out, err = run_cli(["search", "zzqx", "--json"], FakeHTTPS(page))
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual((data["jobs"], data["total_count"], data["returned_count"]), ([], 0, 0))

    def test_valid_empty_couldnt_find_text(self):
        page = "<p>We couldn't find any jobs matching your search</p>"
        code, out, err = run_cli(["search", "zzqx", "--json"], FakeHTTPS(page))
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["jobs"], [])

    def test_valid_empty_entity_encoded_apostrophe(self):
        page = "<p>We couldn&#x27;t find any jobs matching your search</p>"
        code, out, err = run_cli(["search", "zzqx", "--json"], FakeHTTPS(page))
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["jobs"], [])

    def test_valid_empty_no_jobs_found_with_zero_count(self):
        # Re-check #453: "No jobs found" heading plus a zero result count is a real empty search.
        page = "<h1>No jobs found</h1><script>epn.jobs_count=0;</script>"
        code, out, err = run_cli(["search", "zzqx", "--json"], FakeHTTPS(page))
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual((data["jobs"], data["total_count"], data["returned_count"]), ([], 0, 0))

    def test_no_jobs_found_with_positive_count_exits_6(self):
        page = "<h1>No jobs found</h1><script>epn.jobs_count=42;</script>"
        code, _out, _err = run_cli(["search", "zzqx", "--json"], FakeHTTPS(page))
        self.assertEqual(code, 6)

    def test_realistic_two_card_page(self):
        code, out, err = run_cli(["search", "python", "--json"], FakeHTTPS(REALISTIC_TWO_CARDS))
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["returned_count"], 2)
        one, two = data["jobs"]
        self.assertEqual(one["job_id"], "111")
        self.assertEqual(one["title"], "Senior Python Developer")
        self.assertEqual(one["company"], "Kiwi Bank Ltd")
        self.assertEqual(one["location"], "Wellington Central, Wellington")
        self.assertEqual(one["salary"], "$120k – $140k + super")
        self.assertEqual(one["work_arrangement"], "Hybrid")
        self.assertEqual(one["work_type"], "Full time")
        self.assertEqual(one["classification"], "Information & Communication Technology")
        self.assertEqual(one["url"], "https://nz.seek.com/job/111?type=standard")
        self.assertEqual((two["job_id"], two["title"], two["company"], two["salary"]), ("222", "Data Engineer", "Fixture Co", None))
        self.assertEqual(two["work_type"], "Contract/Temp")
        self.assertTrue(two["promoted"])

    def test_nested_salary_not_truncated(self):
        block = '<article data-testid="job-card" data-job-id="5"><a data-automation="jobTitle" href="/job/5">T</a><span data-automation="jobSalary"><span>$120k – $140k</span> + super</span></article>'
        parsed = cli.parse_search_page("<h1>1 job</h1>" + block, source_url="u", elapsed_ms=1, limit=5)
        self.assertEqual(parsed["jobs"][0]["salary"], "$120k – $140k + super")

    # --- own nearby rows ---
    def test_total_count_ignores_site_meta_when_cards_present(self):
        data = cli.parse_search_page(REALISTIC_TWO_CARDS, source_url="u", elapsed_ms=1, limit=10)
        self.assertEqual(data["total_count"], 2)
        no_h1 = REALISTIC_TWO_CARDS.replace("<h1>2 Python jobs in All New Zealand</h1>", "")
        self.assertIsNone(cli.parse_search_page(no_h1, source_url="u", elapsed_ms=1, limit=10)["total_count"])

    def test_no_results_marker_with_positive_count_exits_6(self):
        page = '<h1>57 jobs</h1><div data-automation="noResults"></div>'
        code, _out, _err = run_cli(["search", "python", "--json"], FakeHTTPS(page))
        self.assertEqual(code, 6)

    def test_limit_applies_with_cards(self):
        code, out, _err = run_cli(["search", "python", "--limit", "1", "--json"], FakeHTTPS(REALISTIC_TWO_CARDS))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["returned_count"], 1)


OUTAGE_H1 = "<h1>Search is temporarily unavailable</h1>"
# Re-check 7 (#453 ad18031): "No jobs found" is an empty search only as the results
# <h1>; anywhere else on an outage page it must not turn the outage into success.
NO_JOBS_FOUND_ROWS = [
    ("outage h1 + footer 'No jobs found in your saved search'",
     OUTAGE_H1 + "<footer>No jobs found in your saved search</footer>", 6),
    ("h1 No jobs found + jobs_count=0", "<h1>No jobs found</h1><script>epn.jobs_count=0;</script>", 0),
    ("extra whitespace in h1", "<h1>\n  No   jobs\n found  </h1><script>epn.jobs_count=0;</script>", 0),
    ("uppercase h1", "<h1>NO JOBS FOUND</h1><script>epn.jobs_count=0;</script>", 0),
    ("h1 + positive jobs_count", "<h1>No jobs found</h1><script>epn.jobs_count=42;</script>", 6),
    ("h1, count absent", "<h1>No jobs found</h1>", 0),
    ("h1 with nested span + query qualifier", "<h1><span>No jobs found</span> for &quot;zzqx&quot;</h1>", 0),
    ("entity nbsp in h1", "<h1>No&nbsp;jobs found</h1>", 0),
    ("outage + sidebar paragraph", "<h1>Something went wrong</h1><aside><p>No jobs found</p></aside>", 6),
    ("outage + saved-search widget", OUTAGE_H1 + '<div class="saved-search">No jobs found nearby</div>', 6),
    ("outage + nav h2", "<h1>Something went wrong</h1><nav><h2>No jobs found</h2></nav>", 6),
    ("outage + commented-out h1", OUTAGE_H1 + "<!-- <h1>No jobs found</h1> -->", 6),
    ("outage + h1 inside a script string", OUTAGE_H1 + '<script>var t="<h1>No jobs found</h1>";</script>', 6),
    ("saved-search h1 mentioning it + outage h1",
     "<h1>Saved searches: No jobs found yet</h1>" + OUTAGE_H1, 6),
]


class NoJobsFoundScope(unittest.TestCase):
    def test_rows(self):
        for name, body, expected in NO_JOBS_FOUND_ROWS:
            with self.subTest(row=name):
                code, out, err = run_cli(["search", "python", "--json"], FakeHTTPS(f"<html><body>{body}</body></html>"))
                self.assertEqual(code, expected, (out, err))
                self.assertNotIn("Traceback", err)
                if expected == 0:
                    self.assertEqual(json.loads(out)["jobs"], [])


class SearchUrls(unittest.TestCase):
    def test_slug_regressions(self):
        cases = {
            ("c++", None): "https://nz.seek.com/c-jobs/in-all-new-zealand",
            ("C#", None): "https://nz.seek.com/c-jobs/in-all-new-zealand",
            (".NET developer", None): "https://nz.seek.com/net-developer-jobs/in-all-new-zealand",
            ("nurse", "Hawke's Bay"): "https://nz.seek.com/nurse-jobs/in-hawke-s-bay",
            ("Māori advisor", None): "https://nz.seek.com/m-ori-advisor-jobs/in-all-new-zealand",
        }
        for (kw, where), url in cases.items():
            fake = FakeHTTPS(REALISTIC_TWO_CARDS)
            argv = ["search", kw, "--json"] + (["--where", where] if where else [])
            code, _out, err = run_cli(argv, fake)
            self.assertEqual(code, 0, err)
            self.assertEqual(fake.urls, [url], kw)

    def test_symbol_only_inputs_exit_2_without_fetch(self):
        for argv in (["search", "+++"], ["search", "nurse", "--where", "!!!"]):
            fake = FakeHTTPS(REALISTIC_TWO_CARDS)
            code, _out, _err = run_cli(argv + ["--json"], fake)
            self.assertEqual(code, 2, argv)
            self.assertEqual(fake.urls, [])


class JobIds(unittest.TestCase):
    def assert_rejected(self, job_id: str) -> None:
        fake = FakeHTTPS(DETAIL_PAGE)
        code, out, err = run_cli(["job", job_id, "--json"], fake)
        self.assertEqual(code, 2, (job_id, err))
        self.assertEqual(fake.urls, [], job_id)
        self.assertNotIn("Traceback", err)

    # --- failing-input rows ---
    def test_fullwidth_digits_exit_2(self):
        self.assert_rejected("１２３")

    def test_arabic_indic_digits_exit_2(self):
        self.assert_rejected("١٢٣")

    # --- passing probe rows ---
    def test_non_numeric_and_traversal_exit_2(self):
        for job_id in ("abc123", "96105415abc", "../../account", "not-a-job-id"):
            self.assert_rejected(job_id)

    def test_padded_id_is_stripped_and_fetched(self):
        fake = FakeHTTPS(DETAIL_PAGE)
        code, out, err = run_cli(["job", " 96105415 ", "--json"], fake)
        self.assertEqual(code, 0, err)
        self.assertEqual(fake.urls, ["https://nz.seek.com/job/96105415"])
        job = json.loads(out)["job"]
        self.assertEqual((job["job_id"], job["title"], job["company"]), ("96105415", "Python Engineer", "Kiwibank"))
        self.assertEqual(job["description"], "We are hiring . Python")

    def test_minified_sk_dl(self):
        page = '<script>window.SK_DL={"jobId":"1","jobTitle":"X","advertiserName":"Y"};window.Z=1;</script>'
        data = cli.parse_detail_page(page, source_url="u", elapsed_ms=1)
        self.assertEqual((data["job"]["job_id"], data["job"]["title"], data["job"]["company"]), ("1", "X", "Y"))

    def test_detail_soft404_exits_6(self):
        page = '<script>window.SK_DL = {"pageType":"error"};\n</script><h1>Page not found</h1>'
        code, _out, _err = run_cli(["job", "123", "--json"], FakeHTTPS(page))
        self.assertEqual(code, 6)

    # --- own nearby rows ---
    def test_zero_and_leading_zero_exit_2(self):
        self.assert_rejected("0")
        self.assert_rejected("0123")

    def test_single_digit_ascii_id_fetches(self):
        fake = FakeHTTPS(DETAIL_PAGE)
        code, _out, err = run_cli(["job", "7", "--json"], fake)
        self.assertEqual(code, 0, err)
        self.assertEqual(fake.urls, ["https://nz.seek.com/job/7"])


class Transport(unittest.TestCase):
    def test_exit_codes(self):
        for status, expected in ((403, 4), (429, 4), (404, 5)):
            fake = FakeHTTPS(status=status, headers={"Retry-After": "30"} if status == 429 else None)
            code, _out, err = run_cli(["job", "123", "--json"], fake)
            self.assertEqual(code, expected, (status, err))

    def test_allowlist_rejects_foreign_hosts(self):
        for url in ("https://evil.example/job/1", "https://nz.seek.com.evil.example/job/1"):
            fake = FakeHTTPS(DETAIL_PAGE)
            with patch.object(urllib.request.HTTPSHandler, "https_open", fake.https_open), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as raised:
                    cli.fetch_text(url)
            self.assertEqual(raised.exception.code, 5)
            self.assertEqual(fake.urls, [])


def main() -> int:
    with patch("socket.create_connection", side_effect=AssertionError("network forbidden in offline tests")):
        suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
        result = unittest.TextTestRunner(stream=sys.stderr, verbosity=1).run(suite)
        audit = audit_skill(SKILL_DIR)
    audit["ok"] = bool(audit["ok"]) and result.wasSuccessful()
    audit["checks"].append("offline_parser_and_fetch_regressions")
    print(json.dumps(audit, indent=2, ensure_ascii=False, allow_nan=False))
    return 0 if audit["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
