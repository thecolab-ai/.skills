#!/usr/bin/env python3
"""Check mobile mammography dates and table scope."""
from pathlib import Path
import cli

TABLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/table.html").read_text()


BODY = ('<html><h2>Mobile breast screening units</h2>'
        + "".join(f'<h3 class="accordion-header">{area}</h3>{TABLE}' for area in sorted(cli.REGIONS))
        + '<h2>Regular clinics</h2>Last updated&nbsp;</span><time datetime="2026-07-22"></time></html>')


def fixture():
    stamp, rows = cli.parse(BODY)
    assert stamp == "2026-07-22" and len(rows) == 24
    assert [v["start"] for v in rows[2]["windows"]] == ["2025-03-05", "2025-05-08"]


def main():
    fixture()
    print("[PASS] fixture")
    result = cli.run(["--search", "Lower Hutt"])
    if "error" in result:
        error = result["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert result["results"] and all("Hutt" in r["community"] or "Hutt" in r["location"] for r in result["results"])
    print("[PASS] live Lower Hutt", result["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
