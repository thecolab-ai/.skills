#!/usr/bin/env python3
"""Test matching depot names, address integrity and incomplete or blocked pages."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixture
from contract_test import audit_skill


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    data = fixture()
    url = cli.URL
    alternate = url.removesuffix("/")
    for final, expected in ((alternate, 0), (url.rstrip("/") + "/other", 6)):
        reply = (data["index"].encode(), "text/html", final)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--json"]) == expected, out.getvalue()


    def probe(expected, name="Riverina", index=data["index"], detail=data["detail"], failure=None):
        with patch.object(cli, "fetch_text", side_effect=failure or [index, detail]), \
                redirect_stdout(io.StringIO()) as out:
            code = cli.main([name, "--json"] if name is not None else ["--json"])
        result = json.loads(out.getvalue())
        assert code == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert result["error"]["code"] == code and not result["results"]
        return result

    assert probe(0, None)["meta"]["total"] == 7
    probe(6, detail=data["detail"].replace('</html>', '<a href="?page=2">Next</a></html>'))
    probe(6, None, data["index"].replace('</html>', '<a href="/depots?page=2">Next</a></html>'))
    import re
    empty = re.sub("<li>.*?</li>", "", data["index"], flags=re.S)
    for flags in (["--json"], []):
        args = ["Sydney"] + flags
        with patch.object(cli, "fetch_text", return_value=empty), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0, out.getvalue()
        assert "No depots listed" in out.getvalue(), out.getvalue()
        if flags:
            answer = json.loads(out.getvalue())
            assert answer["results"] == []
            assert answer["meta"]["source_url"] and answer["meta"]["retrieved_at"]
    mixed = re.sub(r"<li>\s*<a href=\"/canberra/\">Canberra</a>\s*</li>", "", data["index"])
    partial = probe(0, None, mixed)
    assert len(partial["results"]) == 6 and "No depots listed in ACT" in partial["meta"]["warning"]
    probe(6, None, empty.replace("ACT</h4>", "ACT</h4>Unavailable"))
    probe(6, None, "<script>" + empty + "</script>")
    probe(6, None, data["index"].replace("li>", "item>"))
    probe(6, None, data["index"].replace("Canberra</a>", "Other</a>", 1))
    assert probe(0, "Riverina", mixed)["results"][0]["address"]
    match = probe(0, "RIVERINA")
    assert match["meta"]["source_url"].endswith("/riverina/")
    assert len(match["results"][0]["trading_hours"]) == 3
    phone = '<h4><span class="phoneEmail">p:</span> <a href="tel:+610255550123"> (02) 5555 0123</a></h4>'
    with_phone = data["detail"].replace("</h4>", "</h4>" + phone)
    assert probe(0, "Rīverina depot", detail=with_phone)["results"][0]["phone"] == "(02) 5555 0123"
    for damaged in (with_phone.replace("(02) 5555 0123", "---"),
                    with_phone.replace("</a>", '</a> or <a href="tel:1300555012">1300 555 012</a>'),
                    with_phone.replace("</div>", phone.replace("(02) 5555 0123", "Number pending") + "</div>", 1)):
        assert probe(0, detail=damaged)["results"][0]["phone"] is None
    assert probe(0, detail=data["detail"].replace("</html>", phone + "</html>"))["results"][0]["phone"] is None
    with patch.object(cli, "fetch_text", side_effect=[data["index"], with_phone]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["Riverina"]) == 0
    assert "(02) 5555 0123" in out.getvalue()
    weekend = probe(0, detail=data["detail"].replace("<td>Sat</td><td>Closed</td>", "<td>Sat</td>"))
    assert len(weekend["results"][0]["trading_hours"]) == 2
    assert "Skipped 1" in weekend["meta"]["warning"] and "Sat" in weekend["meta"]["warning"]
    accented = data["index"].replace("Riverina", "Rīverina")
    assert probe(0, "Riverina", accented)["results"][0]["depot"] == "Rīverina"
    broken = data["index"].replace('href="/mackay/"', 'href=""')
    kept = probe(0, None, broken)
    assert len(kept["results"]) == 6 and kept["meta"]["directory_count"] == 7
    assert "Skipped 1" in kept["meta"]["warning"] and "Mackay" in kept["meta"]["warning"]
    assert "No depots listed" not in kept["meta"]["warning"]
    probe(6, "Mackay", broken)
    assert probe(0, "Riverina", broken)["results"][0]["address"]
    for name, state, old, heading in (
            ("Capricorn Coast", "QLD", "Mackay", "Rockhampton depot"),
            ("Dandenong", "VIC", "Melbourne", "Dandenong - Sub depot"),
            ("Ballarat", "VIC", "Melbourne", "Ballarat - Sub depot")):
        path = "/" + name.lower().replace(" ", "-") + "/"
        index = data["index"].replace(old, name).replace("/" + old.lower() + "/", path)
        detail = data["detail"].replace("Riverina depot", heading).replace("NSW", state)
        result = probe(0, name, index, detail)["results"][0]
        assert result["depot"] == name and result["contact_label"] == heading
        alias = "Rockhampton" if state == "QLD" else heading.replace("-", "–")
        assert probe(0, alias, index, detail)["results"] == [result]
        probe(6, alias, index, detail.replace(heading, "Unknown depot"))
        probe(6, name, index.replace(path, "/different/"), detail)
        probe(6, name, index, detail.replace(state, "WA"))
    index = data["index"].replace("Mackay", "Maryborough").replace("/mackay/", "/maryborough/")
    detail = data["detail"].replace("Riverina depot", "Maryborough depot").replace("NSW", "QLD")
    detail = (detail.split("<tbody>")[0] + "<tbody><tr><td>Mon to Fri: 8.15am - 3.45pm "
              "<br> Public holidays: Closed</td></tr></tbody></table></div></html>")
    row = probe(0, "Maryborough", index, detail)["results"][0]
    assert row["trading_hours"][0] == {"days": "Mon to Fri", "hours": "8.15am - 3.45pm"}
    probe(6, "Maryborough", index, detail.replace("<br>", ""))
    probe(2, "River")
    probe(2, " ")
    probe(6, index="")
    for old, new in (("</html>", ""), ("Riverina", "Sydney"), ("/riverina/", "//example.com/"),
                     ("<html>", '<a rel = "alternate next">')):
        assert old in data["index"]
        probe(6, index=data["index"].replace(old, new, 1))
    for old, new in (("Riverina depot", "Mackay depot"), ("NSW", "VIC"), ("<tr>", ""),
                     ("Public holidays", ""), ("9:23am - 4.12pm", ""), ("</html>", "")):
        assert old in data["detail"]
        probe(6, detail=data["detail"].replace(old, new, 1))
    probe(4, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, failure=[data["index"], cli.nzfetch.FetchError("timeout")])
    return 0


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")

if __name__ == "__main__":
    raise SystemExit(main())
