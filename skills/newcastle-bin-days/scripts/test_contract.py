#!/usr/bin/env python3
"""Exercise ambiguous addresses, damaged zones and calendar notices offline."""
import io
from contextlib import redirect_stdout
from datetime import datetime, timezone
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, POINT, fixture
from contract_test import audit_skill

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
EMPTY = json.loads((FIXTURES / "empty.json").read_text())


def checks():
    fixture()
    stamp = {"editingInfo": {"dataLastEditDate": int(datetime.now(timezone.utc).timestamp()*1000)}}
    address = ["--address", "123 Example Street, Newcastle"]
    match = dict(attributes=dict(address="123 Example Street Newcastle", council="Newcastle"),
                 geometry=dict(x=151.66, y=-32.90))
    locations = dict(features=[match], spatialReference={"wkid": 4326})
    public = "<h2>Public holiday collections</h2><p>Christmas changes</p><h2>More</h2></html>"
    # Some council addresses store the abbreviated street type verbatim.
    literal = dict(match, attributes=dict(address="123 Example St Newcastle", council="Newcastle"))
    with patch.object(cli, "query", return_value=dict(locations, features=[literal])) as query:
        assert cli.locate("123 Example St Newcastle") == (151.66, -32.90)
        assert query.call_count == 1 and "'123 EXAMPLE ST NEWCASTLE'" in query.call_args.kwargs["where"]
    with patch.object(cli, "query", side_effect=[EMPTY, locations]) as query:
        assert cli.locate("123 Example St Newcastle") == (151.66, -32.90)
        assert query.call_count == 2
    with patch.object(cli, "query", return_value=dict(locations, features=[literal, literal])) as query:
        with unittest.TestCase().assertRaisesRegex(ValueError, "Ambiguous"):
            cli.locate("123 Example St Newcastle")
        assert query.call_count == 1
    with patch.object(cli, "query", return_value=EMPTY) as query:
        assert cli.locate("290 Kīng St., Newcastle NSW 2300") is None
        assert query.call_args.kwargs["where"] == ("UPPER(address) = '290 KING STREET NEWCASTLE' "
                                                  "AND UPPER(council) = 'NEWCASTLE' AND postcode = 2300")
        cli.locate("“1 O’Brīen–West Rd Newcastle”")
        assert "O''BRIEN-WEST ROAD NEWCASTLE" in query.call_args.kwargs["where"]
    wrong_postcode = dict(match, attributes=dict(match["attributes"], postcode=2301))
    with patch.object(cli, "fetch_json", return_value=dict(locations, features=[wrong_postcode])):
        with unittest.TestCase().assertRaisesRegex(ValueError, "Wrong council or address"):
            cli.locate(address[1] + " NSW 2300")
    pdf = "/sites/default/files/kentico/documents/waste-calendar_area-1_tuesday_0.pdf"
    tag = f'<a href="{pdf}" target="_blank">Tuesday - Area 1 Waste Calendar (PDF, 679 KB)</a>'
    with patch.object(cli, "fetch_json", side_effect=[stamp, SAMPLE] * 2), \
            patch.object(cli, "fetch_text", return_value=tag + public), redirect_stdout(io.StringIO()) as out:
        first, second = cli.lookup(POINT)["results"]
        assert first["printable_calendar_url"] == "https://newcastle.nsw.gov.au" + pdf
        assert second["printable_calendar_url"] is None
        assert cli.main(POINT) == 0 and pdf in out.getvalue()
    for bad in (tag.replace("Area 1", "Area 2"), tag + tag, tag.replace(pdf, "https://example.org"),
                f"<!-- {tag} -->", f"<script>{tag}</script>", tag.replace("<a ", "<a hidden ")):
        assert cli.printable_calendar(bad + public, "Tuesday", 1) is None
    canonical = "https://newcastle.nsw.gov.au/residents-and-community/waste-and-recycling/household-bin-collection"
    with patch.object(cli, "fetch_json", side_effect=[stamp, SAMPLE] * 2), \
            patch.object(cli.nzfetch, "fetch_bytes") as site:
        site.return_value = public.encode(), "text/html", canonical
        meta = cli.lookup(POINT)["meta"]
        assert meta["holiday_notice"] == "Christmas changes" and meta["council_url"] == canonical
        site.return_value = public.encode(), "text/html", canonical + "/other"
        assert cli.lookup(POINT)["meta"]["holiday_notice"] is None
    for flags in (["--json"], []):
        args = address + flags
        with patch.object(cli, "fetch_json", return_value=EMPTY), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0, out.getvalue()
        assert "No matching address listed" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    with patch.object(cli, "fetch_json", return_value=dict(EMPTY, fields=[])):
        assert cli.lookup(address)["error"]["code"] == 6
    with patch.object(cli, "fetch_json") as fetch, patch.object(cli, "fetch_text", return_value=public) as site:
        for bad in ([], ["--address", ""], ["--address", "%"], ["--point", "nan", "-32"],
                    ["--point", "-32.9", "151.66"], ["--point", "151", "-31"], POINT+address):
            assert cli.lookup(bad)["error"]["code"] == 2
        fetch.assert_not_called()
        fetch.side_effect = [locations, stamp, stamp, SAMPLE]
        doc = cli.lookup(address)
        assert doc["meta"]["multiple_zones"] and not doc["meta"]["partial"]
        assert doc["meta"]["holiday_notice"] == "Christmas changes" and len(doc["results"]) == 2
        assert "151.66%2C-32.9" in fetch.call_args.args[0]
        for broken in (dict(locations, features=[match, match]), dict(locations, spatialReference={"wkid": 3857}),
                       dict(locations, features=[dict(match, geometry={"x": 0, "y": 0})]),
                       dict(locations, features=[dict(match, attributes=dict(address="Other", council="Newcastle"))])):
            fetch.side_effect = [broken]
            assert cli.lookup(address)["error"]["code"] == 6
        old = {"editingInfo": {"dataLastEditDate": 1}}
        fetch.side_effect = [locations, old, old, SAMPLE]
        older = cli.lookup(address)
        assert older["results"] and len([m for m in older["meta"]["issues"] if "366 days" in m]) == 2
        for bad in ({"error": {}}, {}, None):
            fetch.side_effect = [bad]
            assert cli.lookup(POINT)["error"]["code"] == 6
        for bad in (dict(SAMPLE, exceededTransferLimit=True), {"features": [None]}, {"features": {}},
                    {"features": []}, dict(EMPTY, nextPage=2)):
            fetch.side_effect = [stamp, bad]
            assert cli.lookup(POINT)["error"]["code"] == 6
        fetch.side_effect = [stamp, EMPTY]
        empty = cli.lookup(POINT)
        assert empty["results"] == [] and "No collection zones listed" in empty["meta"]["scope"]
        a, b = SAMPLE["features"]
        mismatch = {"attributes": dict(a["attributes"], WeekNo=2)}
        wrong_link = {"attributes": dict(b["attributes"], URL=a["attributes"]["URL"])}
        fetch.side_effect = [stamp, dict(features=[a, mismatch, wrong_link])]
        doc = cli.lookup(POINT)
        assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
        assert doc["results"][1]["calendar_url"] is None
        for broken in ("", public.replace("changes", "<del>changes</del>"), public[:-9]):
            fetch.side_effect = [stamp, SAMPLE]
            site.return_value = broken
            doc = cli.lookup(POINT)
            assert doc["meta"]["holiday_notice"] is None and doc["meta"]["partial"]
        fetch.side_effect = [stamp, SAMPLE]
        site.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.lookup(POINT)["meta"]["partial"]
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
        assert cli.lookup(POINT)["error"]["retry_after"] == "15"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert cli.lookup(POINT)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.lookup(POINT)["error"]["code"] == 5


def check_redirects():
    layer = cli.ADDRESSES
    url = layer + "/query?f=json&where=1%3D0"
    canonical = layer + "/query/?where=1=0&f=json"
    body = (FIXTURES / "empty.json").read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = body, "application/json", canonical
        assert cli.fetch_json(url) == EMPTY
        for final in (layer + "/query", layer + "/query?f=json", url.replace("1%3D0", "1%3D1"),
                      url.replace("/query", "/other"), url + "&where=1%3D1"):
            fetch.return_value = body, "application/json", final
            with unittest.TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch_json(url)
        for bad in (b"", b"Maintenance", b'{"nextPage":2}'):
            fetch.return_value = bad, "application/json", url
            with unittest.TestCase().assertRaises(ValueError):
                cli.fetch_json(url)


if __name__ == "__main__":
    for status, expected in ((429, 4), (403, 4), (503, 5)):
        error = {"error": {"code": status}}
        with patch.object(cli, "fetch_json", return_value=error):
            assert cli.lookup(POINT)["error"]["code"] == expected
    check_redirects()
    report = audit_skill(Path(__file__).resolve().parents[1])
    checks()
    report["checks"].append("collection_zones")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
