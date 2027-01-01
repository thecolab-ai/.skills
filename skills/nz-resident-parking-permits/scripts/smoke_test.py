"""Offline permit schedules, Auckland directory and live council sanity check."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(args, *pages, code=0, redirect=""):
    replies_iter = iter(pages)

    def fetch(url, **kwargs):
        reply = next(replies_iter)
        if isinstance(reply, Exception):
            raise reply
        return reply.encode(), "text/html", url + redirect

    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        clock.now.return_value = datetime(2027, 6, 30, tzinfo=cli.NZ)
        assert cli.main(args + ["--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_fixtures():
    dcc, at, zone = [(FIXTURES / (key + ".html")).read_text(encoding="utf-8")
                     for key in ("dunedin", "auckland", "zone")]
    local, north = ["dunedin"], ["auckland"]
    invoke(north, at, redirect="/")
    invoke(north, at, code=6, redirect="/archive")
    invoke(north, at.replace("</html>", '<link rel="alternate next"></html>'), code=6)
    args = north + ["--zone", "River Park"]
    data = invoke(local, dcc)
    m, rows = data["meta"], data["results"]
    assert m["returned"] == m["total"] == len(rows) == 5 and not m["partial"] and m["paging_complete"]
    assert m["latest_data"] == "2026/27" and "GST" in m["conditions"] and m["currency"] == "NZD"
    assert rows[-1]["fee_nzd"] == "-$25.00" and "1 April" in rows[-1]["condition"]
    first = next(line for line in dcc.splitlines() if "$10.20" in line)
    for changed in ("", first.replace("10.20", "10.2"), first.replace("<tr>", "<tr hidden>"),
                    first.replace("Replacement", "Other"), first.replace("10.20", "<s>10.20</s>"),
                    first.replace("</tr>", "<td>$20.00</td></tr>"), first + first):
        data = invoke(local, dcc.replace(first, changed))
        assert data["results"] == rows[1:] and data["meta"]["partial"]
        assert data["meta"]["skipped_count"] == max(changed.count("</tr>"), 1)
    for bad in (dcc.replace("-$", "$"), dcc.replace("partial refund", "old"), dcc.replace("Refund if", "� if")):
        assert invoke(local, bad)["results"] == rows[:-1]
    for bad in (dcc.replace("2026/27", "2025/26"), dcc.replace("GST Inclusive", "GST Exclusive"),
                dcc.replace("<table>", "<table hidden>"), dcc.replace("Permit period", "Old period")):
        invoke(local, bad, code=6)

    data = invoke(args, at, zone)
    m = data["meta"]
    assert m["annual_renewal"] == "1 May" and m["zone_updated"] == "2026-06-01"
    assert m["page_updated"] == "2026-04-04" and len(m["zones"]) == m["zone_total"] == 2
    assert data["results"][0]["fee_nzd"] == "$12" and not m["partial"]
    alt = zone.replace("River Park", "Saint Mary's Bay").replace(" annual renewal date:", "'s annual renewal date is")
    other = invoke(north + ["--zone", "St Mary’s Bay"], at, alt)["meta"]
    assert other["annual_renewal"] == "1 May" and "st-marys-bay" in other["zone_url"]
    for bad in (alt, zone.replace("1 May", "31 April"), zone.replace("<p>", "<p hidden>"),
                zone.replace("2026", "2030"), cli.nzfetch.Blocked("403")):
        data = invoke(args, at, bad)
        assert data["results"] and data["meta"]["partial"] and "annual_renewal" not in data["meta"]
        assert "River Park" in data["meta"]["skipped"][0]
    partial = invoke(north, at.replace("<li>", "<li hidden>", 1))["meta"]
    assert partial["zones"] == ["St Mary's Bay"] and partial["skipped_count"] == 1
    for bad in (at.replace("$12", "$12.1"), at.replace("$12", "<del>$12</del>"), at.replace("2026", "2028")):
        invoke(north, bad, code=6)
    for opts, page in ((north, at), (local, dcc)):
        for bad in ("", page[:-12], page + '<a rel="next">', page + page):
            invoke(opts, bad, code=6)
    invoke(north + ["--zone", "unknown"], at, code=2)
    invoke(local + ["--zone", "River Park"], code=2)
    invoke(["unknown"], code=2)
    invoke(local, cli.nzfetch.Blocked("403"), code=4)
    invoke(north, cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(north, cli.nzfetch.RateLimited("429", retry_after="45"), code=4)
    assert limited["error"]["retry_after"] == "45"


def main():
    check_fixtures()
    print("[PASS] fixture fees, zone renewals and failure cases")
    result = cli.lookup(["dunedin"])
    if result.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return 0
    assert "error" not in result and not result["meta"]["partial"], result
    assert result["meta"]["total"] == len(result["results"]) and result["results"]
    print("[PASS] live Dunedin resident permit fees", result["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
