#!/usr/bin/env python3
"""Repository contract plus offline checks against trimmed real source files."""
import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR.parents[1] / "lib"))

import cli  # noqa: E402
import core  # noqa: E402
import dashboard  # noqa: E402
import periods  # noqa: E402
from contract_test import run_contract_test  # noqa: E402

FIXTURES = SKILL_DIR / "tests" / "fixtures"


def ask(argv, replies, text=False):
    """Run a command against saved replies: {url fragment: bytes or exception}. Returns (exit code, output)."""
    def fetch_bytes(url, **_kw):
        for fragment, reply in replies.items():
            if fragment in url:
                if isinstance(reply, Exception):
                    raise reply
                return reply, "application/octet-stream", url
        raise AssertionError(f"unexpected request: {url}")

    out, err = io.StringIO(), io.StringIO()
    with patch.object(core.nzfetch, "fetch_bytes", fetch_bytes), redirect_stdout(out), redirect_stderr(err):
        code = cli.main(argv if text else [*argv, "--json"])
    if text:
        return code, out.getvalue() + err.getvalue()
    assert not err.getvalue(), err.getvalue()
    payload = json.loads(out.getvalue())
    assert "status" not in payload and isinstance(payload["results"], list)
    assert payload["meta"]["source_url"].startswith("https://") and payload["meta"]["retrieved_at"].endswith("Z")
    assert ("error" in payload) == bool(code), payload
    return code, payload


def failure_checks(argv, url):
    """A blocked, unreachable or missing source is an error with its own exit code, never an empty answer."""
    limited = core.nzfetch.RateLimited("HTTP 429", retry_after="120")
    unreachable, missing = core.nzfetch.FetchError("timed out"), core.nzfetch.UnexpectedReply("HTTP 404")
    for reply, expected in ((limited, 4), (core.nzfetch.Blocked("challenge"), 4), (unreachable, 5), (missing, 6)):
        code, payload = ask(argv, {url: reply})
        assert code == expected == payload["error"]["code"] and payload["results"] == [], payload
    assert ask(argv, {url: limited})[1]["error"]["retry_after"] == "120"
    code, output = ask(argv, {url: limited}, text=True)
    assert code == 4 and "retry after: 120" in output and "Traceback" not in output, output
    print("[PASS] blocked, unreachable and missing sources are errors, not empty answers")

# Real dashboards without their pictures and font files, captured 2026-12-30.
NOVEMBER = (FIXTURES / "november-2026.pdf").read_bytes()
JANUARY = (FIXTURES / "january-2026.pdf").read_bytes()
MISSING = core.nzfetch.UnexpectedReply("HTTP 404 from the site")
SHARD = "https://www.hud.govt.nz/sitemap.xml/sitemap/SilverStripe-CMS-Model-SiteTree/"
READ_PDF = dashboard.read_pdf


def page(name):
    return f'<html><script>{{"dateModified":"2026-12-10 09:00:00"}}</script><a href="/assets/Uploads/{name}.pdf?m=4">PDF</a></html>'.encode()


def source(**extra):
    parts = [cli.USUAL + name for name in ("november-2025", "january-2026", "november-2026")]
    return {
        "for-november-2026": page("nov"), "for-january-2026": page("jan"), "/nov.pdf": NOVEMBER, "/jan.pdf": JANUARY,
        "dashboard-for-": MISSING,
        SHARD + "1": b"<urlset><url><loc>https://www.hud.govt.nz/documents/other</loc></url></urlset>",
        SHARD + "2": ("<urlset>" + "".join(f"<url><loc>{url}</loc></url>" for url in parts) + "</urlset>").encode(),
        "/sitemap.xml": f"<sitemapindex><sitemap><loc>{SHARD}1</loc></sitemap><sitemap><loc>{SHARD}2</loc></sitemap></sitemapindex>".encode(), **extra}


def altered(change):
    """read_pdf with one change to the words on the page."""
    def read(body):
        pages = READ_PDF(body)
        for row in pages[0]["rows"]:
            row["words"] = [change(row, word) for word in row["words"]]
        return pages
    return patch.object(dashboard, "read_pdf", read)


def on(day):
    periods.today = cli.today = lambda: day


def main() -> int:
    on(date(2026, 12, 30))
    code, data = ask(["homes"], source())
    rows = {r["region"]: (r["approved"], r["delivered"], r["expected"]) for r in data["results"]}
    assert code == 0 and rows == {
        "Northland": (58, 13, 71), "Auckland": (483, 511, 994), "Waikato": (138, 73, 211), "Bay of Plenty": (211, 126, 337), "East Coast": (9, 5, 14),
        "Hawke's Bay": (144, 53, 197), "Taranaki": (12, 5, 17), "Manawatū/Whanganui": (6, 0, 6), "Wellington": (145, 52, 205),
        "Tasman/Nelson/Marlborough": (95, 4, 99), "West Coast": (0, 0, 0), "Canterbury": (0, 70, 70), "Otago": (11, 0, 11), "Southland": (0, 0, 0)}, rows
    board = data["meta"]["dashboards"][0]
    assert data["meta"]["latest_data"] == "2026-11-30" and board["page_updated"] == "2026-12-10" and not data["meta"]["partial"], data["meta"]
    assert sum(r[2] for r in rows.values()) == board["national_expected_homes"]["Budget 2024 social housing"] + board["national_expected_homes"]["Budget 2025 social housing Auckland"]
    assert any("proposed homes" in w for w in data["meta"]["warnings"]) and any("Kāinga Ora" in w for w in data["meta"]["warnings"]), data["meta"]
    print("[PASS] fixture: all 14 regions, adding up to the dashboard's own national figure")

    code, data = ask(["homes", "--region", "Nelson", "--region", "hawkes bay", "--programme", "social", "--programme", "maori", "--month", "2026-01", "--month", "2026-11"], source())
    got = [(r["region"], r["month"], r["programme"], r["approved"], r["expected"], "note" in r) for r in data["results"]]
    assert ("Hawke's Bay", "2026-01", "Māori housing", 65, 194, True) in got and ("Hawke's Bay", "2026-11", "Māori housing", 162, 194, False) in got and len(got) == 8, got
    assert any("counts Nelson as part of" in w for w in data["meta"]["warnings"]) and any("2025-01-31, which looks like a mistake" in w for w in data["meta"]["warnings"]), data["meta"]
    print("[PASS] earlier months, both programmes and a source typo that is pointed out")

    # An edition that is not at the usual address is found through the sitemap; early in a month the last one may not be out yet.
    on(date(2027, 1, 10))
    assert ask(["homes", "--region", "Otago"], source())[1]["results"][0]["month"] == "2026-11"
    on(date(2027, 1, 28))
    assert ask(["homes", "--region", "Otago"], source())[1]["results"][0]["month"] == "2026-11"
    on(date(2027, 4, 28))
    assert ask(["homes", "--region", "Otago"], source())[1]["meta"]["warnings"][0].startswith("STALE")
    on(date(2026, 12, 30))
    code, data = ask(["editions"], source())
    assert [r["month"] for r in data["results"]] == ["2026-11", "2026-01", "2025-11"], data
    for argv, said in (
        (["homes", "--region", "Gisborne"], "no region named"), (["homes", "--month", "2025-12"], "Months with one: 2025-11, 2026-01, 2026-11"),
        (["homes", "--month", "2025-08"], "groups regions differently"), (["homes", "--month", "2027-05"], "future"), (["homes", "--month", "November"], "YYYY-MM"),
        (["homes", "--programme", "private"], "invalid choice"), (["homes"] + [a for n in range(1, 8) for a in ("--month", f"2026-0{n}")], "at most"),
    ):
        code, data = ask(argv, source())
        assert code == 2 and said in data["error"]["message"], (argv, data)
    print("[PASS] newest edition is found; unknown regions and months are refused")

    with altered(lambda _row, word: ("4x3", *word[1:]) if word[0] == "483" else word):
        code, data = ask(["homes"], source())
        assert code == 0 and data["meta"]["partial"] and len(data["results"]) == 13 and any("INCOMPLETE" in w and "Auckland" in w for w in data["meta"]["warnings"]), data["meta"]
    with altered(lambda _row, word: ("139", *word[1:]) if word[0] == "138" else word):
        warnings = ask(["homes"], source())[1]["meta"]["warnings"]
        assert any("Waikato: the published total for approved is 240, but" in w for w in warnings), warnings
    with altered(lambda _row, word: ("999", *word[1:]) if word[0] == "994" else word):
        assert any("own national figure is 2232" in w for w in ask(["homes"], source())[1]["meta"]["warnings"])
    # Columns in another order, or numbers moved from under their headings, must not be read.
    with altered(lambda _row, word: ("Expected", *word[1:]) if word[0] == "Approved" else ("Approved", *word[1:]) if word[0] == "Expected" else word):
        assert ask(["homes"], source())[0] == 6
    with altered(lambda row, word: (word[0], word[1] + 30, word[2] + 30, word[3]) if word[0].isdigit() else word):
        assert ask(["homes"], source())[0] == 6
    assert ask(["homes"], source(**{"/nov.pdf": NOVEMBER[:20000]}))[0] in (5, 6)
    assert ask(["homes"], {"for-november-2026": b"<html>no file</html>"})[0] == 6
    assert ask(["editions"], source(**{"/sitemap.xml": b"<html></html>"}))[0] == 6
    print("[PASS] one unreadable region is named; swapped columns, moved numbers and cut-off files are errors")

    failure_checks(["editions"], "/sitemap.xml")
    code, data = ask(["homes"], {"dashboard-for-": core.nzfetch.Blocked("challenge")})
    assert code == 4 and data["results"] == [], data
    return run_contract_test(SKILL_DIR)


if __name__ == "__main__":
    raise SystemExit(main())
