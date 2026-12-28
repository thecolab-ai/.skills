"""Monthly AEC index, report and CSV checks without network access."""
from datetime import datetime
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((SKILL / "tests/fixtures/source-sample.json").read_text())
INDEX, REPORT = SAMPLE["index"], SAMPLE["report"]
# A single-territory extract with a corresponding stand-in national total.
CSV = SAMPLE["csv"].replace("\n", "\nNational,Total,156423,,30-Nov-26\n", 1)


def check(csv=CSV, args=(), index=INDEX, report=REPORT, today="2026-12-23", archive=None, redirect=None):
    replies = iter([index] + ([] if archive is None else [archive]) + [report, csv])

    def fetch(url, **kwargs):
        body = next(replies)
        if isinstance(body, Exception):
            raise body
        final = cli.ROOT if redirect and url.endswith(redirect) else url
        return body.encode(), "text/plain", final

    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli, "STATES", ("NT",)), patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        clock.now.return_value = datetime.fromisoformat(today)
        return cli.run([*args, "--json"])


def fixtures():
    data = check()
    first, second = data["results"]
    m = data["meta"]
    assert m["matches"] == 2 and not m["partial"] and m["latest_data"] == "2026-11-30"
    october = '<a href="2026/10.htm">Enrolment statistics as at 31 October</a>'
    for anchor in ('<a class="latest" href="2026/11.htm">', "<a href='2026/11.htm' title='Latest'>"):
        index = INDEX.replace('<a href="2026/11.htm">', anchor).replace("</html>", october + "</html>")
        assert check(index=index)["meta"].get("latest_data") == "2026-11-30"
    broken = INDEX.replace("2026/11.htm", "other.htm").replace("</html>", october + "</html>")
    assert check(index=broken)["error"]["code"] == 6
    assert m["national_electors"] == 156423 and m["state_summaries"]["NT"]["average_per_division"] == 78211
    assert first["electors"] == 76628 and first["deviation_from_average_percent"] == -2.02
    assert check(args=["--search", "Sol", "--state", "nt"])["results"] == [second]
    for state in ("Northern Territory", "N.T.", "Nōrthern—Territory"):
        assert check(args=["--state", state, "--search", "SŌL"])["results"] == [second]
    bad_quote = check(CSV.replace("76628", '"76628'))
    assert bad_quote["results"] == [second] and bad_quote["meta"]["skipped_count"] == 1
    assert bad_quote["meta"]["skipped"][0]["label"] == "NT LINGIARI"
    broken = check(CSV.replace("30-Nov-26", "29-Nov-26"))
    assert broken["error"]["code"] == 6 and broken["meta"]["skipped_count"] == 5
    with patch.object(cli, "run", return_value=broken), patch("sys.stderr", new_callable=StringIO) as err:
        assert cli.main([]) == 6
        assert "Skipped 5 of 5 gazette rows" in err.getvalue() and "NT SOLOMON" in err.getvalue()
    assert check(args=["--search", "absent"])["error"]["code"] == 2
    for value in (CSV.replace("76628", ""), CSV.replace("-2.02", "n/a"), CSV.replace("76628", "70000"),
                  CSV.replace("30-Nov-26", "29-Nov-26", 2), CSV + "\n" + CSV.splitlines()[2],
                  CSV.rsplit("\n", 1)[0]):
        result = check(value)
        assert result["meta"]["partial"] and second in result["results"]
        assert check(value, args=["--search", "absent"])["error"]["code"] == 6


def monthly():
    args = ["--month", "2026-10"]
    link = '<a href="2026/10.htm">Enrolment statistics as at 31 October</a>'
    report = REPORT.replace("30 November", "31 October").replace("11-build", "10-build")
    csv = CSV.replace("30-Nov", "31-Oct")
    assert check(csv, args, link + INDEX, report)["meta"]["latest_data"] == "2026-10-31"
    assert check(args=args, index=link + INDEX)["error"]["code"] == 6
    assert check(args=args)["error"]["code"] == 2
    assert check(args=["--month", "2026-13"])["error"]["code"] == 2
    index = '<a href="2025/index.htm">2025</a>' + INDEX
    archive = INDEX.replace("2026/", "")
    report = REPORT.replace("2026", "2025").replace("buildTable)", "buildTable, )")
    data = check(CSV.replace("Nov-26", "Nov-25"), ["--month", "2025-11"], index, report, archive=archive)
    assert data["meta"]["latest_data"] == "2025-11-30"
    assert not data["meta"]["warnings"]
    assert data["meta"]["source_url"].endswith("/2025/11.htm")
    assert check(args=["--month", "2025-11"], index=index, archive="maintenance")["error"]["code"] == 6
    for suffix in ("index.htm", "11.htm", "11-build.csv"):
        assert check(redirect=suffix)["error"]["code"] == 6
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    assert check(index=missing)["error"]["code"] == 4
    assert check(missing)["error"]["code"] == 6


def older_archive():
    index = '<a href="2024/index.htm">2024</a>' + INDEX
    archive = ('<h1>Monthly Enrolment Statistics State/Division 2024</h1>'
               '<a href="02.htm">Enrolment statistics as at 29 February</a></html>')
    report = (REPORT.replace("2026", "2024").replace("30 November", "29 February")
              .replace("11 December", "18 March").replace("11-build", "02-build"))
    csv = CSV.replace("30-Nov-26", "29-Feb-24")
    args = ["--month", "2024-02"]
    result = check(csv, args, index, report, archive=archive)
    assert result["meta"].get("latest_data") == "2024-02-29"
    assert result["results"] == check()["results"]
    assert check(csv, args, index, report, archive=archive.replace("2024", "2023"))["error"]["code"] == 6
    assert check(csv, args, index, report, archive=archive.replace(
        '<a ', '<a rel="alternate next" '))["error"]["code"] == 6


def hostile():
    for value in ("", CSV.replace("percent", "rate"), CSV.replace("30-Nov-26", "30-Nov-25")):
        assert check(value)["error"]["code"] == 6
    assert "90 days" in check(today="2027-05-01")["meta"]["warnings"][-1]
    assert check(today="2026-11-01")["error"]["code"] == 6
    assert check(report=REPORT.replace("11-build", "10-build"))["error"]["code"] == 6
    assert check(index=INDEX + '<a rel="next">next</a>')["error"]["code"] == 6
    for args in (["--search", "-"], ["--state", "NZ"], ["--unknown"]):
        assert check(args=args)["error"]["code"] == 2
    assert check(index=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert check(cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = check(cli.nzfetch.RateLimited("429", retry_after="15"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "15"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    fixtures()
    monthly()
    older_archive()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
