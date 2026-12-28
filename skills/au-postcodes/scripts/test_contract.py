#!/usr/bin/env python3
"""Check complete national data, exact names and error envelopes offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import NOW, fixture
from contract_test import audit_skill


def probe(expected, data, *args, failure=None):
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, \
            patch.object(cli, "fetch_text", side_effect=failure or [data["page"], data["csv"]]), \
            redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = NOW
        code = cli.main([*(args or ("--postcode", "0200")), "--json"])
    result = json.loads(out.getvalue())
    assert code == expected, result
    assert result["meta"]["source_url"] in (cli.PAGE, cli.URL) and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    data = fixture()
    label = "<p><b>Last Updated:</b> December 21st 2026 (<a>Latest Updates</a>)</p>"
    rights = "This dataset is made available via <b><a>Creative Commons Zero (CC0 1.0 Universal)</a></b>"
    updated = dict(data, page=label + rights + data["page"])
    meta = probe(0, updated)["meta"]
    assert meta["latest_data"] == "2026-12-21" and "CC0 1.0" in meta["licence"]
    assert "no longer maintained" in meta["notice"]
    assert "licence" not in probe(0, data)["meta"]
    paged = data["page"].replace("</html>", "<a rel='nofollow next' href='?page=2'>Next</a></html>")
    probe(6, dict(data, page=paged))
    probe(2, data, "--postcode", "0200", "--page", "2")
    hidden = "<!--" + label + rights + "--><script>message='Service unavailable'</script>"
    fallback = probe(0, dict(data, page=hidden + data["page"]))["meta"]
    assert fallback["latest_data"] == "2026-07-01" and "licence" not in fallback
    probe(6, dict(data, page="Service unavailable" + data["page"]), "--postcode", "8888")
    for bad in (label + label, label.replace("21st", "29th"), label.replace("21st", "TBC")):
        probe(6, dict(data, page=bad + data["page"]))
    csv = data["csv"].replace("Example", "ST KILDA", 1)
    csv = "\n".join(line + "," + suffix for line, suffix in
                    zip(csv.splitlines(), ["lgaregion", "Example Shire"] + [""] * 9))
    result = probe(0, dict(data, csv=csv), "--locality", "St. Kīlda")
    assert result["results"][0]["local_government_area"] == "Example Shire"
    assert probe(0, dict(data, csv=csv))["results"][0]["local_government_area"] is None
    with patch.object(cli, "fetch_text", side_effect=[updated["page"], csv]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--locality", "St Kilda"]) == 0
    assert "CC0" in out.getvalue() and "LGA Example Shire" in out.getvalue()
    damaged = dict(data, csv=data["csv"].replace("Example", "Ex�", 1))
    assert probe(0, damaged)["meta"]["skipped_rows"] == [2]
    probe(6, damaged, "--postcode", "0000")
    broken = dict(data, csv=data["csv"].replace("Example", '"unclosed', 1))
    assert probe(0, broken)["meta"]["skipped_rows"] == [2]
    probe(6, broken, "--postcode", "0000")
    for marker in ("removed", "  REMOVED  ", "Removed: invalid", "removed-2020"):
        removed = dict(data, csv=data["csv"].replace("Removed 15-Nov-2020", marker))
        assert probe(0, removed)["meta"]["removed_rows"] == 1
        probe(2, removed, "--postcode", "2345")
    versioned = data["page"].replace(".csv", ".csv?v=2026122501")
    url = cli.URL + "?v=2026122501"
    for final, success in ((url, True), (cli.URL, False), (url + "&v=1", False)):
        replies = [(versioned.encode(), "text/html", cli.PAGE + "/"), (data["csv"].encode(), "text/csv", final)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies) as fetch:
            result = cli.lookup(["--postcode", "0200"])
        assert fetch.call_args.args[0] == url
        if success:
            assert result["results"] and result["meta"]["source_url"] == url
        else:
            assert result["error"]["code"] == 6 and not result["results"]
    edited = dict(data, csv=data["csv"].replace("Removed ", "Amended by publisher "))
    assert probe(0, edited)["meta"]["removed_rows"] == 0
    assert probe(0, data)["results"][0]["postcode"] == "0200"
    assert probe(0, data, "--locality", "EXAMPLE", "--state", "qld")["meta"]["total"] == 2
    assert probe(0, data, "--locality", "Example")["meta"]["total"] == 9
    for option, value in (("--postcode", "200"), ("--postcode", "2345"), ("--locality", "Missing"),
                          ("--locality", " "), ("--locality", "Exam")):
        probe(2, data, option, value)
    probe(2, data, "--postcode", "2346", "--state", "X")
    older = dict(data, page=data["page"].replace("2026", "2024"))
    assert "366 days" in probe(0, older)["meta"]["notice"]
    for old, new in (("2026", "2028"), ("<b>10", "<b>9"), ("</html>", "")):
        probe(6, dict(data, page=data["page"].replace(old, new)))
    names = data["csv"].replace("Example", "O’Connor  Hill", 1).replace("Example", "O'Connor Hill", 1)
    for name in ("O'Connor Hill", "O’Connor Hill", "OConnor   Hill"):
        rows = probe(0, dict(data, csv=names), "--locality", name)["results"]
        assert [r["record_id"] for r in rows] == ["0", "1"] and rows[0]["locality"] == "O’Connor  Hill"
    for old, new in (("9,2346", "8,2346"), ("2346", "246"), ("Delivery Area", "Delivery area")):
        bad = dict(data, csv=data["csv"].replace(old, new, 1))
        meta = probe(0, bad)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and "Skipped 1" in meta["notice"]
        assert "Skipped 1" in probe(6, bad, "--postcode", "8888")["error"]["message"]
    for old, new in (("locality", "renamed"), ("2346,Example,QLD", "2346,Example,NT")):
        probe(6, dict(data, csv=data["csv"].replace(old, new)))
    probe(6, dict(data, csv=data["csv"].split("9,2346")[0]))
    probe(6, dict(data, csv=data["csv"].split("9,2346")[0] + "\n"))
    multiline = data["csv"].replace("Updated 6-Feb-2020", '"Updated\n6-Feb-2020"', 1)
    assert probe(0, dict(data, csv=multiline), "--postcode", "0000")["results"][0]["record_note"] == "Updated\n6-Feb-2020"
    probe(6, dict(data, csv=multiline.split("9,2346")[0]))
    probe(4, data, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, data, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, data, failure=cli.nzfetch.FetchError("timeout"))
    return 0


def check_empty():
    import re
    data = fixture()
    page = re.sub(r"<td>\d+</td>", "<td>0</td>", data["page"].replace("<b>10", "<b>0"))
    header = data["csv"].splitlines()[0]
    verified = probe(0, dict(data, page=page, csv=header))
    assert verified["results"] == [] and "No postcodes listed" in verified["meta"]["notice"]
    probe(6, dict(data, page=page, csv=data["csv"]))
    probe(6, dict(data, csv=header))
    probe(6, dict(data, csv=""))
    probe(6, dict(data, page=data["page"].replace(".csv", ".csv?other=1")))


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    raise SystemExit(main())
