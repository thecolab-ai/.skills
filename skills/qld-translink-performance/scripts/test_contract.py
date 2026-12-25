#!/usr/bin/env python3
"""Check metric identity, date and file boundaries, units and unsuccessful requests."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import FILES, fixtures


def check(code, report, *argv, body=None, failure=None, minimum=1, final=None):
    out = io.StringIO()
    reply = ((FILES.get(report, "") if body is None else body).encode(), "text/csv", final or cli.URLS.get(report))
    with patch.dict(cli.MIN_MONTHS, {report: minimum}), redirect_stdout(out), \
         patch.object(cli.nzfetch, "fetch_bytes", return_value=reply, side_effect=failure):
        assert cli.main([report, *argv, "--json"]) == code, out.getvalue()[:360]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    else:
        assert data["meta"]["source_url"] == cli.URLS[report]
    return data


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    assert check(0, "seq", "--mode", "bus")["results"][0]["passenger_trips"] == 11605772
    assert check(0, "regional", "--mode", "Regional Air")["results"][0]["passenger_trips"] == 13837
    for report, expected in (("tram", ["0.9459", "0.9987"]), ("bus", ["0.9146"]),
                             ("train", ["0.9449"]), ("train-reliability", ["0.998"])):
        data = check(0, report, "--month", "2026-09")
        assert list(data["results"][0]["proportions"].values()) == expected
        assert data["meta"]["unit"].startswith("proportion")
    check(2, "seq", "--month", "")
    check(2, "regional", "--month", "2026-09")
    check(2, "seq", "--mode", "Rail")
    check(2, "bus", "--mode", "Bus")
    check(2, "other")
    check(6, "seq", minimum=2)
    for old in ("Mode", "Citytrain", "Sep-2026,Tram,1673267\n", "11605772"):
        check(6, "seq", body=FILES["seq"].replace(old, ""))
    for bad in ("", FILES["train"], FILES["bus"][:-1], FILES["bus"].replace("2026", "2099"),
                FILES["bus"].replace("0.91", "1.91"), FILES["bus"] + "Jul-2026,0.2\n",
                FILES["bus"] + "Sep-2026,0.8\n"):
        check(6, "bus", body=bad)
    # The portal redirects a download to its file store. Any other destination is refused.
    name = cli.URLS["bus"].removeprefix(cli.BASE).replace("/download/", "/") + "?ETag=1"
    check(0, "bus", final="https://www.data.qld.gov.au/ckan-opendata-attachments-prod/resources/" + name)
    for final in ("https://www.data.qld.gov.au/", "https://example.org/store/resources/" + name,
                  "https://www.data.qld.gov.au/store/resources/other" + name):
        check(6, "bus", final=final)
    check(6, "bus", body=FILES["bus"].splitlines()[0] + "\n")
    check(4, "seq", failure=cli.nzfetch.Blocked("403"))
    check(5, "train", failure=cli.nzfetch.FetchError("timeout"))
    limited = check(4, "tram", failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
