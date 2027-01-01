#!/usr/bin/env python3
"""Check BNZ rates without network access."""
import io
import html
import json
from datetime import datetime
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


class Fixed(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2024, 4, 9, tzinfo=tz)


def fixture():
    # Keep the table structure but generate synthetic countries and rates.
    page = (ROOT / "tests/fixtures/rates.html").read_text(encoding="utf-8")
    stamp = "06:20PM (New Zealand local time), 08 April 2024"
    data = {"effectiveDate": stamp}
    for key, token, codes in (("heroRates", "POPULAR", "AUD USD GBP EUR JPY".split()),
                              ("rates", "ALLROWS", sorted(cli.CODES))):
        rows, data[key] = [], []
        for code in codes:
            buy, sell = ("", "") if code == "CNY" else ("1.42", "1.37")
            rows.append(f"<tr><td>Example <small>({code})</small></td><td>{buy}</td><td>{sell}</td></tr>")
            data[key].append(dict(country="Example", currency=code, ttbuy=buy, ttsell=sell))
        page = page.replace(token, "".join(rows))
    return page.replace("STAMP", stamp).replace("DATA", html.escape(json.dumps(data)))


PAGE = fixture()


def invoke(*args, expected=0, page=PAGE, failure=None):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "datetime", Fixed), \
            patch.object(cli, "fetch_text", return_value=page, side_effect=failure):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke()
    url = cli.SOURCE_URL
    alternate = url + "/"
    for final, expected in ((alternate, 0), (url.rstrip("/") + "/other", 6)):
        reply = (PAGE.encode(), "text/html", final)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply):
            result = cli.lookup(["--code", "USD"])
        assert result.get("error", {}).get("code", 0) == expected, result

    meta = data["meta"]
    assert meta["total"] == 30 and meta["partial"] and meta["paging_complete"]
    assert meta["latest_data"] == "2024-04-08T18:20:00+12:00" and not meta["older_than_24h"]
    assert invoke(page=PAGE.replace("08 April", "06 April"))["meta"]["older_than_24h"]
    assert invoke(page=PAGE.replace("08 April", "01 April"))["meta"]["older_than_24h"]
    for raw, hour in (("17:52PM", "17:52"), ("00:12AM", "00:12")):
        assert invoke(page=PAGE.replace("06:20PM", raw))["meta"]["latest_data"][11:16] == hour
    row, = invoke("--code", "usd")["results"]
    assert row["code"] == "USD" and row["you_receive"] == "1.42" and row["you_send"] == "1.37"
    missing = invoke("--code", "CNY")
    assert missing["meta"]["partial"] and missing["results"][0]["you_receive"] is None
    invoke("--code", "XYZ", expected=2)
    invoke(page=PAGE.replace('</html>', '<a href="?page=2">Next</a></html>'), expected=6)
    assert invoke("--code", " ‘ūsD’ ")["results"] == [row]
    countries = PAGE.replace("Example", "Papua New Guinea")
    assert len(invoke("--country", "Pāpua—New Guin’ea", page=countries)["results"]) == 30
    invoke("--country", "Spain", expected=2)
    invoke("--country", " — ", expected=2)
    invoke("--country", "Example", "--code", "AUD", expected=2)
    bands = "<h3>FX volume thresholds</h3><p>NZ Dollar thresholds:</p><ul><li>$0 - $99,999</li><li>$100,000+</li></ul>"
    assert invoke(page=bands + PAGE)["meta"]["volume_thresholds_nzd"] == ["$0 - $99,999", "$100,000+"]
    assert invoke(page=bands.replace("$100,000+", "?") + PAGE)["meta"]["volume_thresholds_nzd"] is None
    assert invoke(page=bands.replace("$100,000+", "<s>$100,000+</s>") + PAGE)["meta"]["volume_thresholds_nzd"] is None
    for bad in ("$90,000+", "$250,000+", "$100,000 - $99,999</li><li>$100,000+",
                "$100,000 - $249,999</li><li class='band'>$250,000 - $499,999</li><li>$500,000+"):
        assert invoke(page=bands.replace("$100,000+", bad) + PAGE)["meta"]["volume_thresholds_nzd"] is None
    assert invoke(page="<!--" + bands + "-->" + PAGE)["meta"]["volume_thresholds_nzd"] is None
    invoke(page=PAGE.replace('</html>', '<a href="/rates?type=all&amp;page=2">2</a></html>'), expected=6)
    invoke(page=PAGE.replace("NZD$99,999.", "<del>NZD$99,999.</del>"), expected=6)
    with patch.object(cli, "fetch_text", return_value=bands + PAGE.replace("ttbuy", "buy", 1)), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Skipped 1: AUD" in out.getvalue() and "$100,000+" in out.getvalue()
    invoke(page=PAGE.replace("<tbody>", "<tbody><del>").replace("</tbody>", "</del></tbody>"), expected=6)
    for odd in (PAGE.replace("1.42", "1.57", 1), PAGE.replace("<td>1.42</td>", "", 1),
                PAGE.replace("ttbuy", "buy", 1), PAGE.replace("currency", "missing", 1),
                PAGE.replace("<td>1.42</td>", "<td><s>1.42</s></td>", 1)):
        partial = invoke(page=odd)
        assert partial["meta"]["skipped"] == ["AUD"] and partial["meta"]["skipped_count"] == 1
        assert partial["meta"]["partial"] and not partial["meta"]["paging_complete"]
        assert len(partial["results"]) == 29 and invoke("--code", "USD", page=odd)["results"] == [row]
        invoke("--code", "AUD", page=odd, expected=6)
    invoke(page=PAGE.replace("Country", "<del>Country</del>"), expected=6)
    for page in ("", PAGE[:-10], PAGE + '<a rel = "alternate next">', PAGE.replace("08 April", "12 April"),
                 PAGE.replace("06:20PM", "17:52AM"), PAGE.replace("99,999", "99"),
                 PAGE.replace("06:20PM", "02:30AM").replace("08 April", "07 April"),
                 PAGE.replace("You send", "You receive"), PAGE.replace("1.37", "1.80"),
                 PAGE.replace("1.42", "0"), PAGE.replace("ttbuy", "buy"), PAGE.replace("AUD", "USD")):
        invoke(page=page, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
