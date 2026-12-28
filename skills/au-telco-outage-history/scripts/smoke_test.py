#!/usr/bin/env python3
"""Check historical CSV register handling and live incidents."""
from contextlib import redirect_stdout
import csv
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli


def run(provider, query):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([provider, query, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].endswith(".csv")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    with patch.object(cli, "MINIMUM", dict.fromkeys(cli.SOURCES, 1)), patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        assert run("unknown", "NSW")[0] == run("launtel", "800")[0] == 2
        fetch.assert_not_called()
        for provider, sample_row in sample.items():
            stream = io.StringIO(newline="")
            writer = csv.writer(stream)
            writer.writerows([cli.HEADERS, sample_row])
            raw = stream.getvalue()
            url = cli.SOURCES[provider][0]
            fetch.return_value = ((raw + "," * 19 + "\r\n").encode(), "text/csv", url)
            code, data = run(provider, "test place")
            assert not code and data["meta"]["latest_data"] == "2001-08-03"
            assert data["meta"]["returned"] == data["meta"]["total"] == 1
            row, = data["results"]
            assert row["reference"] == sample_row[1] and row["areas"] == sample_row[8]
            if provider == "vodafone":
                assert len(row["warnings"]) == 3 and row["duration"] == "4 hr 25 min"
                assert not run(provider, "0800")[0] and run(provider, "0833")[0] == 2
                assert not run(provider, "nt")[0] and run(provider, "sa")[0] == 2
                assert not run(provider, "2001-001")[0]
            else:
                assert not row["warnings"] and not run(provider, "#1010")[0]
            assert run(provider, "nowhere")[0] == 2
            fetch.return_value = (raw.replace(sample_row[7], "999999999999999999 hr 12 min"
                                  if provider == "vodafone" else "999999999999999999.00").encode(), "text/csv", url)
            assert run(provider, "test place")[0] == 6
            fetch.return_value = (raw.encode(), "text/csv", url + "?page=2")
            assert run(provider, "test place")[0] == 6
            header = raw.splitlines(True)[0]
            for blank in (header, header + "," * 19 + "\n"):
                fetch.return_value = (blank.encode(), "text/csv", url)
                code, empty = run(provider, "test place")
                assert empty["meta"]["partial"]
                assert not code and empty["results"] == [] and "unknown" in empty["meta"]["warning"]
            for bad in ("", raw[:-5], raw.replace("2001", "2099"), raw.replace("Outage title", "Title"),
                        raw + raw, raw.replace(sample_row[1], ""), raw.splitlines(True)[0].rstrip(),
                        raw + raw.splitlines(True)[1], raw + "Page 2\n"):
                fetch.return_value = (bad.encode(), "text/csv", url)
                assert run(provider, "example")[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, data = run("launtel", "4000")
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("vodafone", "0800")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("vodafone", "0800")[0] == 5


def main():
    fixtures()
    print("[PASS] fixture CSV, postcodes, discrepancies, dates and errors")
    for provider, term in (("launtel", "QLD"), ("vodafone", "NSW")):
        code, data = run(provider, term)
        if code:
            skip = code in (4, 5)
            print("[SKIP]" if skip else "[FAIL]", provider, data["error"]["message"])
            if not skip:
                return 1
            continue
        assert data["results"] and data["meta"]["total"] >= len(data["results"])
        print("[PASS] live", provider, data["meta"]["total"], data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
