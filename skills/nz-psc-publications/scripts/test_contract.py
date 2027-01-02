#!/usr/bin/env python3
"""Deterministic contract test: repository checks plus offline checks on trimmed source files."""
import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
sys.path.insert(0, str(SKILL / "scripts"))

import cli  # noqa: E402
from contract_test import audit_skill  # noqa: E402

FIXTURES = SKILL / "tests/fixtures"
nzfetch = cli.base.nzfetch


def run_cli(fetch, *argv, json_flag=True):
    """Run a command with every request answered by fetch(url), which returns bytes or raises."""
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(nzfetch, "fetch_text", lambda url, **_: fetch(url).decode("utf-8")), \
            mock.patch.object(nzfetch, "fetch_bytes", lambda url, **_: (fetch(url), "", url)), \
            mock.patch.object(cli.base, "pace", lambda *_: None), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main([*argv, *(["--json"] if json_flag else [])])
    return code, json.loads(out.getvalue()) if json_flag else out.getvalue() + err.getvalue()


LATEST, OIA, NONE = ((FIXTURES / name).read_bytes() for name in ("latest.html", "oia-workforce.html", "none.html"))


class Publications(unittest.TestCase):
    def ask(self, *argv, page=None, error=None, json_flag=True):
        self.asked = []

        def fetch(url):
            self.asked.append(url)
            if error:
                raise error
            if callable(page):
                return page(url)
            return page if page is not None and len(self.asked) > (("--type" in argv) or ("--topic" in argv)) else LATEST
        return run_cli(fetch, *argv, json_flag=json_flag)

    def rows(self, *argv, **kw):
        code, payload = self.ask(*argv, **kw)
        self.assertEqual(code, 0, payload)
        self.assertNotIn("status", payload)
        return payload["results"]

    def test_latest(self):
        code, payload = self.ask("search", "--limit", "3")
        self.assertEqual((payload["meta"]["matched"], payload["meta"]["latest_data"], len(payload["results"])), (3207, "2026-12-23", 3))
        self.assertEqual(payload["results"][1], {
            "title": "MoSR-2026-0318 – AIDE MEMOIRE – Work underway to strengthen trust in the Public Service", "date": "2026-12-18", "types": ["Aide Memoire"],
            "topics": ["Political neutrality", "Trust and confidence"], "file": "pdf - 862 KB",
            "url": "https://www.publicservice.govt.nz/assets/DirectoryFile/MoSR-2026-0318-AIDE-MEMOIRE-Work-underway-to-strengthen-trust-in-the-Public-Service.pdf"})
        self.assertIn("--offset 3", payload["meta"]["more"])

    def test_filters_are_sent_and_checked(self):
        argv = ("search", "workforce", "--type", "oia", "--from", "2026-10-01", "--to", "2026-12-30")
        rows = self.rows(*argv, page=OIA)
        self.assertEqual([r["date"] for r in rows], ["2026-12-01", "2026-11-02", "2026-10-05"])
        self.assertIn("types%5B%5D=158", self.asked[-1])
        self.assertIn("from=2026-10-01&to=2026-12-30", self.asked[-1])
        self.assertEqual(self.ask(*argv, page=LATEST)[0], 6)  # the site ignored the type
        self.assertEqual(self.ask("search", "--from", "2026-12-20", page=OIA)[0], 6)  # and the dates

    def test_words_must_all_match_unless_told(self):
        def sent(*argv):
            self.ask("search", *argv)
            return self.asked[-1].split("q=")[1].split("&")[0]
        self.assertEqual(sent("job", "cuts"), "job+AND+cuts")
        self.assertEqual(sent("job", "cuts", "--any"), "job+cuts")
        self.assertEqual(sent('"job cuts"'), "%22job+cuts%22")
        self.assertEqual(sent("MoSR", "2026-0318"), "MoSR+AND+%222026-0318%22")
        self.assertEqual(sent("chief executive's pay"), "chief+AND+executive+AND+pay")

    def test_no_match(self):
        code, payload = self.ask("search", "zzyzxq", page=NONE)
        self.assertEqual((code, payload["results"], payload["meta"]["matched"]), (0, [], 0))
        self.assertEqual(self.rows("search", "zzyzxq", "--offset", "25", page=NONE.replace(b"1 - 0", b"26 - 0")), [])

    def test_empty_needs_visible_notice_and_matching_filters(self):
        for page in (NONE.replace(b"<p>", b"<p hidden>"), NONE.replace(b"zzyzxq", b"elsewhere"),
                     NONE.replace(b"</body>", b"<p>Loading...</p></body>")):
            self.assertEqual(self.ask("search", "zzyzxq", page=page)[0], 6)
        self.assertEqual(self.ask("search", "zzyzxq", "--type", "oia", page=NONE)[0], 6)

    def test_a_missing_macron_is_pointed_out(self):
        """The live site finds 0 documents for whanau and 6 for whānau, 63 for Maori and 83 for Māori."""
        for word, other in (("whanau", "whānau"), ("Maori", "Māori"), ("Whānau", "whanau")):
            meta = self.ask("search", word, page=NONE.replace(b"zzyzxq", word.encode()))[1]["meta"]
            self.assertIn(repr(other), meta["macrons"])
            self.assertIn("exact words", meta["no_match"])
        for argv in (("Māori", "Maori", "--any"), ("workforce",)):
            self.assertNotIn("macrons", self.ask("search", *argv)[1]["meta"])

    def test_second_page_and_offset(self):
        def page(url):
            return LATEST.replace(b"1 - 25 of", b"26 - 50 of").replace(b"/assets/", b"/assets/2-") if "start=25" in url else LATEST
        rows = self.rows("search", "--offset", "20", "--limit", "10", page=page)
        self.assertEqual((len(rows), "/2-" in rows[4]["url"], "/2-" in rows[5]["url"]), (10, False, True))
        self.assertEqual(self.ask("search", "--limit", "50")[0], 6)
        self.assertEqual(self.ask("search", "--offset", "25")[0], 6)
        self.assertEqual(self.ask("search", "--limit", "50", page=lambda url: page(url).replace(b"/2-", b"/"))[1]["meta"]["repeats_left_out"], 25)

    def test_skipped_title_does_not_shift_offset(self):
        page = LATEST.replace(b'<h2 class="result__title">', b"<h2>", 1)
        self.assertIn("MoSR-2026-0318", self.rows("search", "--limit", "1", "--offset", "1", page=page)[0]["title"])

    def test_undated_excluded_from_date_search(self):
        page = OIA.replace(b"1 December 2026", b"")
        self.assertEqual(len(self.rows("search", "--from", "2026-10-01", page=page)), 2)

    def test_filter_list(self):
        rows = self.rows("filters")
        self.assertIn({"name": "Cabinet Paper", "kind": "type"}, rows)
        self.assertEqual(len([r for r in rows if r["name"] == "Model standards"]), 1)

    def test_bad_questions(self):
        for argv in (("search", "--type", "memes"), ("search", "--type", "cabinet"), ("search", "--topic", "!"), ("search", "--from", "2026-13-01"), ("search", "--to", "last week"),
                     ("search", "--from", "2026-12-01", "--to", "2026-11-01"), ("search", "--limit", "0"), ("search", "--limit", "101"), ("search", "--offset", "-1"),
                     ("search", "--offset", "4000"), ("search", "!!"), ("search", " "), ()):
            code, payload = self.ask(*argv)
            self.assertEqual((code, payload["results"]), (2, []), argv)

    def test_one_odd_record_is_named(self):
        page = LATEST.replace(b'<h2 class="result__title">', b"<h2>", 1).replace(b"18 December 2026", b"Soon", 1)
        payload = self.ask("search", page=page)[1]
        self.assertEqual((payload["meta"]["skipped_count"], len(payload["results"]), payload["results"][0]["date"]), (1, 24, None))
        self.assertIn("Non-Publication", payload["meta"]["skipped"][0]["record"])

    def test_record_without_a_date_or_link_is_kept(self):
        page = LATEST.replace(b"result__title-link", b"other", 1).replace(b'<div class="result__date">23 December 2026</div>', b"")
        code, payload = self.ask("search", page=page)
        row = payload["results"][0]
        self.assertEqual((code, row["url"], row["file"], row["date"], "partial" in payload["meta"]), (0, None, None, None, False))
        self.assertIn("without a link", payload["meta"]["no_link"])

    def test_changed_source(self):
        cut = LATEST[:LATEST.rindex(b'<div class="result">')]
        for page in (b"<html>hello</html>", cut, NONE.replace(b"did not return any results", b""), LATEST.replace(b"1 - 25 of 3207", b""), LATEST.replace(b"types[]", b"kinds[]")):
            code, payload = self.ask("search", page=page)
            self.assertEqual((code, payload["results"]), (6, []))

    def test_blocked_and_down(self):
        self.assertEqual(self.ask("search", error=nzfetch.Blocked("403"))[0], 4)
        self.assertEqual(self.ask("search", error=nzfetch.FetchError("HTTP 503"))[0], 5)




def main() -> int:
    result = audit_skill(SKILL)
    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + outcome.testsRun
    result["checks"].append("source_fixtures")
    result["errors"].extend(f"{case.id()}: {trace.strip().splitlines()[-1]}" for case, trace in outcome.failures + outcome.errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
