#!/usr/bin/env python3
"""Offline Fremantle location, payment method and coverage checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, PARTS, ROOT, fixtures


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=tz)


def check(number, *args, page=PAGE):
    with patch.object(cli, "datetime", Clock), patch.object(cli, "fetch", side_effect=[page]), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == number, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if number:
        assert data["error"]["code"] == number and not data["results"]
    return data


def main():
    report = audit_skill(ROOT)
    assert report["ok"], report
    fixtures()
    assert check(0, "--park", "1")["meta"]["returned"] == 1
    assert check(0, "--park", " 12b ")["results"][0]["car_park"] == "Beach Street"
    assert check(0, "--park", "street")["meta"]["returned"] == 3
    assert check(0, page=PAGE.replace(PARTS[12], PARTS[12]*2))["meta"]["total"] == 4
    check(2, "--park", "unknown")
    check(2, "--park", " ")
    check(2, "--park", "&#32;")
    check(2, "--page", "2")
    assert "400 days old" in check(0, page=PAGE.replace("2026-07", "2024-07"))["meta"]["note"]
    assert check(0, "--park", "stréet")["meta"]["returned"] == 3
    for old, new in [("2026-07", "2027-07"), ("2026-27", "2025-26"),
                     ("</html>", ""), ("<html>", '<a rel="next">'), ("EasyPark", "Other"),
                     ("<tbody>", "<tbody hidden>"), (PARTS[12], PARTS[12] + PARTS[12].replace("V1", "V2"))]:
        check(6, page=PAGE.replace(old, new))
    wrapper = PAGE.replace('<div class="accordion-item', '<div class="accordion"><div class="accordion-item')
    wrapper = wrapper.replace('</section>', '</div></section>')
    check(0, page=wrapper.replace('<section', '<div hidden>Other panel</div><section'))
    check(6, page=wrapper.replace('<div class="accordion">', '<div class="accordion" hidden>'))
    check(6, page=wrapper.replace('<section', '<main style="display:none"><section').replace('</html>', '</main></html>'))
    check(6, page=PAGE.replace("+00:00", "+00:60"))
    check(6, page=PAGE.replace('<div class="wysiwyg">', '<div hidden class="wysiwyg">'))
    check(6, page=PAGE.replace('<h4>All day parking', '<!--<h4>All day parking').replace('</table>', '</table>-->'))
    check(6, page=PAGE.replace(PARTS[12], '<!--' + PARTS[12] + '-->').replace('</html>', PARTS[12] + '</html>'))
    check(6, page=PAGE.replace(PARTS[12], '<div style="display:none">' + PARTS[12] + '</div>'))
    for old, new in [(PARTS[7], ""), (PARTS[6], PARTS[6]*2), ("$2.90", "<s>$2.90</s>"),
                     ("$2.90", ""), ("$3.80", "unavailable"), ("3hr", "2hr"),
                     ("$2.70", "$2.70</td><td>$3.00"), ("<td>Fishing", "<td hidden>Fishing"),
                     ("<td>Fishing", '<td rowspan=" 2">Fishing'), ("p/ day", "per hr")]:
        page = PAGE.replace(old, new)
        m = check(0, page=page)["meta"]
        assert m["partial"] and m["skipped"] and m["returned"] == 3, m
        check(6, "--park", "31", page=page)
    assert check(0, page=PAGE.replace("$16.00", "$0.00"))["results"][0]["rates"][0]["ticket_machine"] == "$0.00 p/day"
    check(6, page="")
    check(4, page=cli.nzfetch.Blocked("403"))
    check(5, page=cli.nzfetch.FetchError("timeout"))
    d = check(4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))
    assert d["error"]["retry_after"] == "20"
    print(json.dumps(report))


def check_empty():
    empty = "".join(PARTS[:4] + PARTS[11:])
    check(6, page=empty)
    check(6, "--park", "31", page=empty)
    check(6, page=empty.replace("</tbody>", "Error</tbody>"))


def check_park_lookup():
    for query, expected in (("01", "1"), ("Car Park ID #01", "1"), ("car park 31", "31"),
                            ("Fishing Boat Harbor", "31"), ("12–b", "12A & 12B"),
                            ("“12a&12b”", "12A & 12B")):
        row, = check(0, "--park", query)["results"]
        assert row["car_park_id"] == expected
    check(2, "--park", "12")
    padded = PAGE.replace(">1</td>", ">01</td>").replace(">31</td>", ">031</td>")
    for value, expected in (("1", "01"), ("01", "01"), ("Car Park 31", "031")):
        row, = check(0, "--park", value, page=padded)["results"]
        assert row["car_park_id"] == expected
    duplicate = PAGE.replace(PARTS[4], PARTS[4] + PARTS[4].replace(">1</td>", ">01</td>"))
    assert check(0, page=duplicate)["meta"]["skipped_count"] == 2
    check(6, "--park", "1", page=duplicate)
    page = PAGE.replace("Norfolk Street", "Nōrfolk–Street")
    assert check(0, "--park", "Norfolk Street", page=page)["results"][0]["car_park"] == "Nōrfolk–Street"
    url = "https://www.fremantle.wa.gov.au/document/example/"
    anchor = f'<a class="btn" href="{url}">View or download parking location map</a>'
    page = PAGE.replace("<section", anchor + "<section").replace("3hr", "2hr")
    meta = check(0, page=page)["meta"]
    assert meta["map_url"] == url and meta["skipped_count"] == 1
    assert "Fishing Boat Harbour" in meta["skipped"][0]
    assert "map_url" not in check(0, page=page.replace(url, "/different/"))["meta"]
    for other in (anchor.replace("href=", "data-href="), anchor.replace("<a ", "<a hidden "),
                  anchor.replace("</a>", "<span>withdrawn</span></a>"),
                  anchor.replace(f'href="{url}"', f"""href="/other/" title=' href="{url}"'"""),
                  "<del>" + anchor + "</del>"):
        assert "map_url" not in check(0, page=page.replace(anchor, other))["meta"]


def check_redirects():
    url = cli.URL
    body = PAGE
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", url.removesuffix("/"))):
        assert cli.fetch(url) == body
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", cli.URL + "archive/")):
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.fetch(url)


if __name__ == "__main__":
    check_park_lookup()
    check_redirects()
    check_empty()
    main()
