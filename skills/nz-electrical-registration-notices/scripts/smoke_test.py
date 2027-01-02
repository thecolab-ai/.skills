#!/usr/bin/env python3
"""Read the stored pages, then the live notice and news."""
import re
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
NOTICE = cli.INDEX + "electricity-prescribed-classes-of-registration-for-electrical-workers-notice-2025/"
SITE = {
    cli.INDEX: "index.html",
    NOTICE: "notice-2025.html",
    cli.CHANGES: "changes.html",
    cli.NEWS + "?category=78": "news-legislation.html",
    cli.NEWS + "?category=79": "news-registration-1.html",
    cli.NEWS + "?category=79&start=10": "news-registration-2.html",
    cli.NEWS + "next-phase-of-registration-changes-commences-1-september-2026/": "announcement.html",
}
PAGES = {url: (FIXTURES / name).read_text(encoding="utf-8") for url, name in SITE.items()}


def ask(*argv, **changed):
    """Run a command against the stored site. *changed* maps a fixture name to other text or an exception."""
    def reply(url, **_):
        body = changed.get(SITE[url].removesuffix(".html").replace("-", "_"), PAGES[url])
        if isinstance(body, Exception):
            raise body
        return body
    with patch.object(cli.ewrb.nzfetch, "fetch_text", side_effect=reply):
        return cli.run(list(argv))


def fixture() -> None:
    electrician = ask("class", "electrician")
    row, = electrician["results"]
    assert (row["item"], row["class"], row["commences"]) == (6, "Electrician", "2026-09-01")
    assert "(2) An Electrician must not:\n  (a) inspect PEW;" in row["prescribed_electrical_work"]
    assert "or, in place of (1) to (4) inclusive:\n  (5) completed" in row["minimum_standards"]
    assert "2019 Registration Notice until they apply to renew" in row["board_summary"][0]["text"]
    news = ask("news")
    assert [r["published"] for r in news["results"]] == sorted((r["published"] for r in news["results"]), reverse=True)


def main() -> int:
    fixture()
    print("[PASS] fixture: class text, numbering, start date and news order")
    failed = 0
    for argv in (["classes"], ["class", "electrician"], ["news", "--category", "registration"]):
        data = cli.run(argv)
        if "error" in data:
            skip = data["error"]["code"] in (4, 5)
            print("[SKIP] live" if skip else "[FAIL] live", " ".join(argv), f"exit {data['error']['code']}: {data['error']['message']}")
            failed += not skip
            continue
        rows, meta = data["results"], data["meta"]
        assert rows and all(re.fullmatch(r"20\d\d-\d\d-\d\d", r.get("commences") or r.get("published") or "2000-01-01") for r in rows)
        if argv[0] == "classes":
            assert len(rows) + len(meta["skipped"]) >= 30 and meta["issued"]
        print("[PASS] live", " ".join(argv), f"{len(rows)} results")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
