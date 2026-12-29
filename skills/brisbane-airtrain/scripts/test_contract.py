#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402
from fixture_checks import check_fixtures, run  # noqa: E402


def main() -> int:
    root = Path(__file__).resolve().parents[1] / "tests/fixtures"
    page = (root / "hours.html").read_text()
    run("hours", page, 6, final="https://www.airtrain.com.au/")
    info = ('<p>Airtrain &amp; Tram requires a transfer at Helensvale.</p>'
            '<p>Airtrain’s full timetable <a href="/timetable/">here</a></p>')
    varied = page.replace("–", "—").replace("Central", "Cēntral").replace("Off-Peak", "Off–Peak")
    result = run("hours", varied.replace("</html>", info + "</html>"))
    assert result["meta"]["timetable_url"].endswith("/timetable/")
    assert "Helensvale" in result["meta"]["tram_transfer"]
    assert result["results"][2]["route"] == "Cēntral — Airport"
    for old, new in (("4:31am", "4:77am"), ("Central", "Unknown"), ("<td>4:31am</td>", "")):
        partial = run("hours", page.replace(old, new, 1))
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert "WEEKDAYS" in partial["meta"]["skipped"][0] and len(partial["results"]) == 5
    short = re.sub(r"<tr>\s*<td>Central.*?</tr>", "", page, count=1, flags=re.S)
    assert "Central" in run("hours", short)["meta"]["skipped"][0]
    duplicate = page.replace("Central – Airport", "Gold Coast – Airport", 1)
    warning = run("hours", duplicate)["meta"]["scope"]
    assert "WEEKDAYS Central – Airport (missing)" in warning
    blank = re.sub(r"<tr>\s*<td>(?!Route).*?</tr>", "", page, flags=re.S)
    mixed = re.sub(r"<tr>\s*<td>(?!Route).*?</tr>", "", page, count=3, flags=re.S)
    data = run("hours", mixed)
    assert len(data["results"]) == 3 and data["meta"]["partial"]
    assert "WEEKDAYS" in data["meta"]["scope"] and "unknown" in data["meta"]["scope"]
    run("hours", page + '<link rel = next href="?page=2">', 6)
    for incomplete in (blank, blank.replace("</table>", "Unavailable</table>")):
        run("hours", incomplete, 6)
    full = (root / "changes.html").read_text()
    extra_body = full.replace(
        "</table>", '</table></div><div class="service-change-item-left">Additional closure')
    ambiguous = run("changes", extra_body)
    assert ambiguous["meta"]["skipped"] == ["January 2027"]
    assert len(ambiguous["results"]) == 1
    partial = run("changes", full.replace("Boggo Road and Banoon", ""))
    assert "Saturday 2" in partial["meta"]["skipped"][0]
    assert len(partial["results"][1]["impacts"]) == 1 and partial["meta"]["skipped_count"] == 1
    assert len(partial["results"][1]["impacts"][0]["links"]) == 2
    partial = run("changes", full.replace("Moorooka, March 2026 to late 2027.", ""))
    assert partial["meta"]["skipped"] == ["Station closure"] and len(partial["results"]) == 1
    incomplete = full.replace('<div class="service-change-item-title">January 2027</div>', "")
    partial = run("changes", incomplete)
    assert partial["meta"]["skipped"] == ["notice 2"] and len(partial["results"]) == 1
    changes = full.split('<div class="service-change-item">')[0]
    run("changes", changes + "</html>", 6)
    run("changes", changes + "<main><h1>Service Changes</h1></main></html>", 6)
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_fixtures()
        result["checks"].extend(("provenance", "json_errors", "airtrain_periods", "track_changes"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
