#!/usr/bin/env python3
"""Offline summer timetable, ride conditions and failure checks."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
HOURS = (FIXTURES / "hours.html").read_text(encoding="utf-8")
RULES = (FIXTURES / "rules.html").read_text(encoding="utf-8")


def query(command, page, code=0, today=date(2026, 12, 24)):
    reply = (page.encode(), "text/html", cli.URLS.get(command)) if isinstance(page, str) else page
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        data = cli.lookup([command, "--json"], today)
    assert data["meta"]["retrieved_at"].endswith("Z")
    assert data.get("error", {}).get("code", 0) == code, data
    if code:
        assert data["results"] == []
    return data


def fixtures():
    import re
    query("hours", re.sub("<p>.*</p>", "", HOURS, flags=re.S), 6)
    timetable = query("hours", HOURS)
    weekends, schools, daily, feb = timetable["results"]
    assert "28 November" in weekends["notices"][1]
    assert schools["notices"] == ["Schools Week 9.30am - 5pm"]
    assert daily["notices"][1] == "Closed Christmas Day."
    assert "2027" in feb["notices"][0] and timetable["meta"]["latest_data"].endswith("February 2027")
    rules = query("rules", RULES)
    assert rules["meta"]["source_url"] == cli.URLS["rules"] and "latest_data" not in rules["meta"]
    height, weight, bands, supervision, ratios, closing = rules["results"]
    assert closing == {"section": "Rides and slides close at 5.30pm.", "notices": ["Queue management earlier."]}
    assert daily["start_date"] == "2026-12-12" and daily["end_date"] == "2027-01-31"
    assert weekends["start_date"] == "2026-11-14" and feb["end_date"] == "2027-02-28"
    assert height["notices"] == ["Jungle Jeeps Driver 120cm+ (with caregiver 16+)",
                                 "Jungle Jeeps Driver 130cm+ (unaccompanied)", "Jungle Jeeps Passenger 110cm+"]
    assert "150kg" in weight["notices"][0] and "180kg" in weight["notices"][0]
    assert bands["notices"] == ["No slide access."] and "5 & under" in supervision["notices"][0]
    assert "one adult" in ratios["notices"][0]


if __name__ == "__main__":
    audit = audit_skill(ROOT)
    assert audit["ok"], audit
    fixtures()
    query("rides", "", 2)
    query("hours", HOURS, 6, date(2027, 3, 1))
    dashed = query("hours", HOURS.replace(" - ", "–").replace("am-", "am—"))
    assert dashed["meta"]["total"] == 4 and "–" in dashed["results"][0]["period"]
    part = query("hours", HOURS.replace("9.30am - 5pm", "unknown"))
    assert part["meta"]["skipped"] == ["Monday 7 - Friday 11 December"]
    assert part["meta"]["skipped_count"] == 1 and part["meta"]["total"] == 3
    assert "Christmas" in part["results"][1]["notices"][1]
    query("hours", (HOURS.encode(), "text/html", cli.URLS["rules"]), 6)
    for marker in ("2027", "Monday 7", "Saturday 12", "</html>"):
        query("hours", HOURS.replace(marker, ""), 6)
    for marker in ("Weight Restrictions", "5.30pm", "Queue management", "adult", "ElementalArea | End"):
        query("rules", RULES.replace(marker, ""), 6)
    for limit in ("120cm+", "110cm+", "150kg", "180kg"):
        for replacement in ("", limit[3:]):
            partial = query("rules", RULES.replace(limit, replacement))
            meta = partial["meta"]
            assert meta["partial"] and meta["skipped_count"] == 1
            assert ("Jungle Jeeps" if "cm" in limit else "All water slides") in meta["skipped"][0]
            assert meta["skipped"][0] in meta["note"]
            assert "130cm+" in str(partial["results"]) and limit not in str(partial["results"])
    extra = RULES.replace("earlier.", "earlier. We recommend an activity.</p><p>More links.")
    assert query("rules", extra)["results"][-1]["notices"] == ["Queue management earlier."]
    query("rules", "", 6)
    # Use a fixed local date for the human output check, independent of the current season.
    data = query("hours", HOURS)
    out = io.StringIO()
    with patch.object(cli, "lookup", return_value=data), redirect_stdout(out):
        assert cli.main(["hours"]) == 0
    assert "2026-12-12 to 2027-01-31" in out.getvalue()
    query("hours", HOURS.replace("</html>", '<a rel="next">Next</a></html>'), 6)
    query("rules", RULES.replace("</html>", '<a rel=next href="/more">Next</a></html>'), 6)
    query("hours", HOURS.replace("</html>", '<a href="?page=2">Next</a></html>'), 6)
    for broken in ("180kgx", "kg?", "18Okg", "180kg2"):
        partial = query("rules", RULES.replace("180kg", broken))
        assert partial["meta"]["skipped_count"] == 1 and "150kg" not in str(partial["results"])
    query("hours", cli.nzfetch.Blocked("403"), 4)
    query("rules", cli.nzfetch.FetchError("timeout"), 5)
    limited = query("hours", cli.nzfetch.RateLimited("429", retry_after="15"), 4)
    assert limited["error"]["retry_after"] == "15"
    print(json.dumps(audit))
