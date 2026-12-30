#!/usr/bin/env python3
"""Check the mobile offers without network access."""
import io
import json
import re
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/plans.html").read_text(encoding="utf-8")


def invoke(*args, expected=0, page=PAGE, failure=None, final=cli.SOURCE_URL):
    reply = (page.encode(), "text/html", final)
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=reply, side_effect=failure):
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    invoke(final=cli.SOURCE_URL + "/archive", expected=6)
    data = invoke(final=cli.SOURCE_URL + "/")
    meta = data["meta"]
    # Older pages have both tables and the general terms but no calling lists.
    tables = re.sub(r"<p>Any standard landline.*?roaming overseas\.</p>", "", PAGE, flags=re.S)
    legacy = invoke(page=tables)
    assert legacy["results"] == data["results"]
    assert legacy["meta"]["partial"] and legacy["meta"]["calling"] == {}
    assert "unavailable" in legacy["meta"]["conditions"]
    # A second heading must not become part of a country name.
    invoke(page=PAGE.replace("Delta and Beta.", "Delta and Beta. International standard mobiles: Other."), expected=6)
    assert meta["calling"]["pack"]["international_landlines"] == "Alpha (excludes North, South) and Beta."
    assert meta["calling"]["pack"]["international_mobiles"] == "Delta and Beta."
    combo = invoke("--kind", "‘Cōmbo’")["meta"]["calling"]
    assert list(combo) == ["combo"] and combo["combo"]["international_mobiles"] == "Gamma and Beta."
    assert "roaming overseas" in combo["combo"]["excluded"]
    for page, marker in [(PAGE, "Delta and Beta."), (PAGE.replace("Gamma", "Delta"), "Talk Pack and Combo"),
                         (tables, "unavailable")]:
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.SOURCE_URL)), \
                patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(io.StringIO()) as output:
            clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.NZ)
            assert cli.main([]) == 0
        assert marker in output.getvalue()
        assert ("roaming overseas" in output.getvalue()) == (page != tables)
    invoke(page=f"<script>{PAGE}</script>Unavailable</html>", expected=6)
    invoke(page=PAGE.replace("International standard mobiles:", "Other:", 1), expected=6)
    invoke(page=PAGE.replace("The following calls are excluded:", ""), expected=6)
    for change in ("", "<td>extra</td><td>column</td>"):
        broken = PAGE.replace("<td><p>Unlimited* NZ and AU Text</p></td>", change)
        partial = invoke("--kind", "pack", page=broken)
        assert partial["meta"]["skipped_count"] == 1 and partial["meta"]["catalogue_total"] == 15
        assert partial["meta"]["skipped"] == ["Pack row 1 ($84 Text Pack)"]
        assert len(partial["results"]) == 6 and partial["results"][0]["name"] == "$84 Talk Pack"
    assert meta["latest_data"] == "2026-11-02" and meta["gst_included"]
    assert meta["total"] == meta["returned"] == 15 and meta["paging_complete"]
    rows = invoke("--kind", "combo")["results"]
    assert len(rows) == 8 and all(r["auto_renew"] and r["validity"] == "one month" for r in rows)
    assert rows[0]["price_nzd"] == 89 and "301.25MB" in rows[0]["allocation"]
    assert rows[1]["allocation"].endswith("Texts.") and "Unlimited* NZ data." in rows[-1]["allocation"]
    assert not any(r["name"] == "$95 Combo" for r in rows)
    packs = invoke("--kind", "pack")
    assert packs["meta"]["catalogue_total"] == 15 and packs["meta"]["total"] == 7
    assert all(not r["auto_renew"] and r["validity"] == "28 days" for r in packs["results"])
    assert "501.25 MB" in packs["results"][2]["allocation"]
    invoke("--kind", "unknown", expected=2)
    invoke("--page", "2", expected=2)
    old = invoke(page=PAGE.replace("2026", "2024"))
    assert "2024-11-02" in old["meta"]["conditions"] and old["results"] == data["results"]
    line = next(line for line in PAGE.splitlines() if "$88 Data Pack" in line)
    extra = line.replace("$88", "$88.95")
    larger = invoke(page=PAGE.replace(line, line + extra))
    assert larger["meta"]["total"] == 16 and larger["results"][4]["price_nzd"] == 88.95
    assert invoke(page=PAGE.replace(line, ""))["meta"]["total"] == 14
    first = next(line for line in PAGE.splitlines() if "$84 Text Pack" in line)
    for replacement in (first + first, first.replace("Text Pack", "SMS Pack"),
                        first.replace(">$84<", ">84<"), first.replace("Unlimited*", "New")):
        result = invoke("--kind", "combo", page=PAGE.replace(first, replacement))
        assert result["results"] == rows and result["meta"]["partial"]
        assert "Skipped 1" in result["meta"]["conditions"] and "Pack" in result["meta"]["conditions"]
    assert invoke(page=PAGE.replace(">$84<", ">NZ$84<"))["results"] == data["results"]
    for page in (PAGE.replace("$89 Combo", "$99 Combo"), PAGE.replace("501.25 MB", "0 MB"),
                 PAGE.replace("Texts ,", "")):
        assert invoke(page=page)["meta"]["partial"]
    invoke("--kind", "pack", page=PAGE.replace(" Pack</p>", " Plan</p>"), expected=6)
    for page in ("", PAGE + "<a rel=next>More</a>", PAGE[:-20], PAGE + PAGE, PAGE.replace("2026", "2027"),
                 PAGE.replace("include GST", "exclude GST"), PAGE.replace("Allocation", "Service"),
                 PAGE.replace("28 days", "30 days"),
                 PAGE.replace("and auto-renew.", "and may auto-renew."), PAGE.replace("<tr>", "", 1),
                 PAGE.replace("Retired Combos:", "More:"),
                 PAGE + '<a rel="next">Next</a>'):
        invoke("--kind", "combo", page=page, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
