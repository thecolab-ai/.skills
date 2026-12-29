#!/usr/bin/env python3
"""Check both fixture shapes and read a single live index."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
INDEX = (ROOT / "source-sample.html").read_text()
NOTICE = (ROOT / "notice.html").read_text()
NOTICE_ID = "example_region/test"
NOW = datetime.fromisoformat("2026-12-19T03:27:00+00:00")


def check_fixture():
    generated, rows, skipped = cli.parse(INDEX, NOW)
    assert not skipped and generated.isoformat() == "2026-12-19T14:25:00+11:00" and len(rows) == 2
    assert rows[0]["id"] == NOTICE_ID and rows[0]["posted"] == "2026-12-16"
    assert rows[1]["region"] is None and rows[1]["posted"] == "2019-01-03"
    _, (notice,), _ = cli.parse(NOTICE, NOW, NOTICE_ID)
    assert notice["title"] == rows[0]["title"] == "Test stop & stand"
    assert notice["text"] == ["From 20 December:", "Test stop A", "Test stop B"]
    assert notice["modified"] == "2026-12-18"
    # Transport Canberra sometimes leaves both content wrappers open inside </main>.
    unbalanced = NOTICE.replace("</div></div></div>", "</div>")
    assert unbalanced != NOTICE
    assert cli.parse(unbalanced, NOW, NOTICE_ID)[1] == [notice]
    print("[PASS] fixture listing and linked text")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live index exit code {code}: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live index exit code {code}: {data['error']['message']}")
        return 1
    assert data["results"] or "No notices listed" in data["meta"]["scope"]
    assert data["meta"]["total_on_page"] == len(data["results"]) + data["meta"]["skipped_count"]
    assert all(r["posted"] and r["url"] == cli.PREFIX + r["id"] for r in data["results"])
    print(f"[PASS] live {len(data['results'])} posted notices")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
