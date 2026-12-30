#!/usr/bin/env python3
"""Verify fee-year rollover, date attribution and partial results offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixture, pages
from contract_test import run_contract_test


class Fixed(datetime):
    @classmethod
    def now(cls, tz=None):
        assert tz is cli.NZ
        return cls(2027, 6, 30, 23, 59, tzinfo=tz)


def check():
    fixture()
    sample = pages()

    def invoke(code, council, source, redirect=None):
        def reply(url, **kwargs):
            if isinstance(source, Exception):
                raise source
            return source.encode(), "text/html", redirect or url + "/"

        output = io.StringIO()
        with patch.object(cli, "datetime", Fixed), patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply), \
                redirect_stdout(output):
            assert cli.main([council, "--json"]) == code, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
        if code:
            assert data["error"]["code"] == code and data["results"] == []
        return data

    invoke(2, "unknown", "")
    invoke(2, "Hamilton District Council", "")
    for key, name in (("upper-hutt", "“Üpper–Hutt” City Council"), ("hamilton", "Hamilton City"),
                      ("tasman", "Tasman District Council")):
        assert invoke(0, name, sample[key])["results"] == invoke(0, key, sample[key])["results"]
    stale = sample["hamilton"].replace("2026/27", "2025/26", 1)
    mixed = invoke(0, "hamilton", stale)
    assert mixed["meta"]["skipped_count"] == 1 and mixed["meta"]["skipped"][0].startswith("Instalment 1 ")
    assert [r["instalment"] for r in mixed["results"]] == [2, 3, 4]
    stamp = '<p>Last modified: <time datetime="1">17 Aug 2026, 10:57</time></p>'
    dated = sample["tasman"].replace("</html>", stamp + "</html>")
    assert invoke(0, "tasman", dated)["meta"]["page_updated"] == "2026-08-17"
    invoke(6, "tasman", dated.replace("Aug 2026", "Aug 2027"))
    invoke(6, "tasman", dated.replace(stamp, stamp * 2))
    for replacement in ("<p>Last modified: unknown</p>", f"<del>{stamp}</del>",
                        stamp.replace("<time ", "<time hidden "), stamp.replace("17 Aug 2026, 10:57", "N/A")):
        undated = invoke(0, "tasman", dated.replace(stamp, replacement))
        assert undated["meta"]["page_updated"] is None and len(undated["results"]) == 4
    script = dated.replace("<h2>When", "<script><h2>When").replace("</html>", "</script></html>")
    invoke(6, "tasman", script)
    for key, page in sample.items():
        data = invoke(0, key, page)
        assert not data["meta"]["partial"] and data["meta"]["latest_data"] == "2026/2027"
        url = cli.SOURCES[key][1]
        invoke(0, key, page.replace(url, url + "/"))
        invoke(6, key, page, redirect=url + "/archive")
        invoke(6, key, page.replace("</html>", '<a href="/more" REL = "nofollow NEXT">More</a></html>'))
        invoke(6, key, page[:-10])
        invoke(6, key, '<a rel="next">Next</a>' + page)
        try:
            cli.parse(page, key, datetime(2027, 7, 1).date())
        except ValueError:
            pass
        else:
            raise AssertionError("last year's schedule accepted")
    invoke(6, "upper-hutt", sample["upper-hutt"].replace("Invoice due", "Penalty date"))
    invoke(6, "tasman", sample["tasman"].replace("<td>20 August 2026</td>", ""))
    invoke(6, "tasman", sample["tasman"].replace("<table>", "<table hidden>"))
    for key, old, new in (("tasman", "20 August 2026", "20 August 2025"),
                          ("hamilton", "3 September 2026", "31 September 2026"),
                          ("upper-hutt", "July", "June")):
        bad = sample[key].replace(f">{old}<", f">{new}<") if key == "upper-hutt" else sample[key].replace(old, new)
        partial = invoke(0, key, bad)
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert [r["instalment"] for r in partial["results"]] == [2, 3, 4]
    for error, code in ((cli.nzfetch.FetchError("down"), 5), (cli.nzfetch.Blocked("403"), 4),
                        (cli.nzfetch.RateLimited("429", retry_after="20"), 4)):
        assert invoke(code, "tasman", error)["error"].get("retry_after") == error.retry_after


if __name__ == "__main__":
    check()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
