#!/usr/bin/env python3
"""Offline FRNSW index, date, location and failure checks."""
import json
from unittest.mock import patch

from smoke_test import INDEX, ROOT, XML, cli, fixture_checks, invoke
from contract_test import audit_skill


def hostile_checks():
    args = ["--name", "Example", "--json"]
    import re
    index = re.sub("<tr><td>.*?</tr>", "", INDEX, flags=re.S)
    xml = re.sub("<item>.*?</item>", "", XML, flags=re.S)
    for message in ("Unavailable", "Unable to load"):
        assert invoke(*args, index=index.replace("</table>", message + "</table>"), xml=xml)[0] == 6
    assert invoke(*args, index=index, xml=xml)[0] == 6
    assert invoke(*args, index=index)[0] == 6
    assert invoke(*args, index=INDEX.replace('</html>', '<a href="/more" rel = "nofollow next">Next</a></html>'))[0] == 6
    assert invoke(*args, index=INDEX.replace('</html>', '<a href="?page=2">2</a></html>'))[0] == 6
    for path in ("/contact/contact-details/locations/station-index", cli.PAGE):
        paged = INDEX.replace("</html>", f'<a href="{path}?sort=num&amp;page=2">2</a></html>')
        assert invoke(*args, index=paged)[0] == 6
    for bad in ("", INDEX[:-25], INDEX.replace("Roster", "Staff"), INDEX.replace("800", "009"),
                INDEX.replace("Both", ""),
                INDEX + '<a rel="next">Next</a>'):
        assert invoke(*args, index=bad)[0] == 6
    assert "over 366" in invoke(*args, xml=XML.replace("2026", "2024"))[1]["meta"]["warning"]
    for bad in ("", XML[:-30], XML.replace("800", "009"), XML.replace("2026", "2027"), XML.replace("+1200", ""),
                XML.replace("<item>", '<item><link rel="next"/>', 1),
                XML[:XML.index("<item>")] + XML[XML.index("</item>")+7:]):
        assert invoke(*args, xml=bad)[0] == 6
    for option, value in (("--name", " "), ("--name", "Missing"), ("--number", "-7"),
                          ("--postcode", "1111"), ("--bbox", "10,10,9,9")):
        assert invoke(option, value, "--json")[0] == 2
    assert invoke(*args, index=cli.nzfetch.Blocked("403"))[0] == 4
    assert invoke(*args, xml=cli.nzfetch.FetchError("timeout"))[0] == 5
    code, data = invoke(*args, xml=cli.nzfetch.RateLimited("429", retry_after="120"))
    assert code == 4 and data["error"]["retry_after"] == "120"


def check_station_matches():
    # A damaged duplicate must not make the other entry look unique.
    for cell in ('<td> 009 </td>', '<td class="num">009</td>'):
        index = INDEX.replace("<td>800</td>", cell)
        assert invoke("--number", "9", "--json", index=index)[0] == 6
    assert invoke("--number", "9", "--json", xml=XML.replace("800, Sample", "009 , Sample"))[0] == 6
    for bad in (INDEX.replace('id="stationTable"', 'id="stationTable" hidden'),
                "<!--" + INDEX + "-->", "<template>" + INDEX + "</template>"):
        assert invoke("--name", "Fire", "--json", index=bad)[0] == 6
    index = INDEX.replace("Sample", "St. Marys")
    xml = XML.replace("Sample Fire Station", "ST MARYS Fire Station")
    code, data = invoke("--name", "St Māry’s–Fire", "--json", index=index, xml=xml)
    assert code == 0 and data["results"][0]["name"] == "St. Marys Fire Station"
    for fragment in ("St.", "t. Mary", ". Mārys", "St Mary"):
        code, data = invoke("--name", fragment, "--json", index=index, xml=xml)
        assert code == 0 and [r["number"] for r in data["results"]] == ["800"], fragment
    code, data = invoke("--name", "Mt Sample", "--json", index=INDEX.replace("Sample", "Mt. Sample"),
                        xml=XML.replace("Sample Fire", "Mt. Sample Fire"))
    assert code == 0 and data["results"][0]["number"] == "800"
    for index, xml in (
            (INDEX.replace("Sample", "Example"), XML),
            (INDEX.replace("Retained", ""), XML),
            (INDEX.replace("<tr><td>800", "<tr hidden><td>800"), XML),
            (INDEX.replace("<tr><td>800", '<tr style="visibility:collapse"><td>800'), XML),
            (INDEX, XML.replace("800, Sample Fire", "800,bad, Sample Fire")),
            (INDEX.replace("RW1", "R�1"), XML),
            (INDEX, XML.replace("2333", "")),
            (INDEX, XML.replace("151.3", "nan")),
            (INDEX, XML.replace("800, Sample Fire Station", "")),
            (INDEX, XML.replace("Sample NSW", "Sam�le NSW"))):
        code, data = invoke("--name", "Fire", "--json", index=index, xml=xml)
        meta = data["meta"]
        assert code == 0 and meta["feed_total"] == 2 and meta["returned"] == 1
        assert data["results"][0]["number"] == "009" and meta["partial"]
        assert meta["skipped_count"] == 1 and "Sample" in meta["skipped"][0]
        assert "Sample" in meta["warning"]
        code, data = invoke("--number", "800", "--json", index=index, xml=xml)
        assert code == 6 and data["meta"]["skipped_count"] == 1
    code, data = invoke("--name", "Fire", "--format", "geojson", index=INDEX.replace("Both", ""))
    assert code == 0 and data["features"][0]["properties"]["number"] == "800"
    assert data["meta"]["skipped"] == ["009, Example Fire Station"]


def check_redirects():
    import io
    from contextlib import redirect_stdout
    index = (INDEX.encode(), "text/html", cli.PAGE + "/")
    for final, code in ((cli.SOURCE, 0), (cli.PAGE, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[index, (XML.encode(), "text/xml", final)]), \
                redirect_stdout(io.StringIO()):
            assert cli.main(["--number", "9", "--json"]) == code


if __name__ == "__main__":
    check_redirects()
    check_station_matches()
    import cli
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    fixture_checks()
    hostile_checks()
    report["checks"].append("stations")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
