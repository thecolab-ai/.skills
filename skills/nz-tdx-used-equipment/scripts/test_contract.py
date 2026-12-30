#!/usr/bin/env python3
"""Exercise the catalogue against trimmed markup with illustrative records."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/page.html").read_text(encoding="utf-8")


def run(code, *opts, page=PAGE, error=None):
    with patch.object(cli, "read_source", return_value=page, side_effect=error), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main([*opts, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.URL) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    p = run(0)
    row, = p["results"]
    assert row["reference"] == "T100" and row["hours"] == "0" and row["price_display"] == "$15,500 NZD ex-GST"
    assert p["meta"]["partial"] and p["meta"]["skipped_count"] == 2 and p["meta"]["total"] == 3
    assert [s["position"] for s in p["meta"]["skipped"]] == [2, 3]
    assert run(0, "--category", "excavators")["results"] == [row]
    assert run(0, "--query", "t100")["results"] == [row]
    assert row["year"] is None
    spaced = PAGE.replace("Used Test One", "Used 2020 Test EC480DL")
    for query in ("EC 480 DL", "EC–480 DL", "T 100"):
        match, = run(0, "--query", query, page=spaced)["results"]
        assert match["reference"] == "T100" and match["year"] == "2020"
    run(6, "--query", "T 200")
    run(6, "--query", "T200", "--category", "Excavators")
    run(6, "--category", "Other")
    for variant in ("t200", "<strong>T200</strong>", "t200 ", "&#84;200", "T200."):
        changed = PAGE.replace("T200</h3>", variant + "</h3>", 1)
        result = run(6, "--query", "T200", "--category", "Other", page=changed)
        assert result["meta"]["skipped_count"] == 2
        assert run(0, page=changed)["results"] == [row]
    clean = PAGE.replace("T200", "T300", 1)
    items = run(0, page=clean)
    assert not items["meta"]["partial"] and items["results"][2]["hours"] is None
    broken = run(0, page=clean.replace(' id="UsedEquipment_11"', ''))
    assert broken["results"] == items["results"][1:]
    assert broken["meta"]["skipped_count"] == 1 and broken["meta"]["skipped"][0]["reference"] == "T100"
    run(6, page=clean.replace("</html>", '<div id="UsedEquipment_99"></div></html>'))
    for old, new in (("15,500", "15,50"), ("ex-GST", ""), ("hrs", "km"), ("/used/11", "/used/12"),
                     ("One", "&#xFFFD;"), ("Test", "�"), ("T100", "N/A")):
        result = run(0, page=clean.replace(old, new, 1))
        assert result["meta"]["partial"] and result["results"] == items["results"][1:]
        assert result["meta"]["skipped"][0]["position"] == 1
    for markup in ("<h3><del>{}</del></h3>", '<h3 style="text-decoration:line-through">{}</h3>',
                   "<h3 hidden>{}</h3>", "<s><h3>{}</h3></s>"):
        title = "Used Test One - T100"
        changed = clean.replace(f"<h3>{title}</h3>", markup.format(title))
        partial = run(0, page=changed)
        assert partial["results"] == items["results"][1:]
        skip, = partial["meta"]["skipped"]
        assert skip["reference"] == "T100" and "price_display" not in skip
        run(6, "--query", "T100", page=changed)
    for args in (("--query", "absent"), ("--query", " "), ("--category", "missing")):
        run(2, *args)
    for page in ("", PAGE[:-12], PAGE.replace("(2)", "(3)"), PAGE.replace("</html>", "Load more</html>"),
                 PAGE.replace('id="cat_OTHER"', 'id="cat_new"')):
        run(6, page=page)
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    assert run(4, error=cli.nzfetch.RateLimited("429", retry_after="20"))["error"]["retry_after"] == "20"


def check_code_boundaries():
    page = PAGE.replace("Used Test One", "Used 2020 Test EC480DL")
    run(2, "--query", "D2020", page=page)
    assert run(0, "--query", "480 DL", page=page)["results"][0]["reference"] == "T100"
    assert run(0, "--query", "EC480DL", page=page.replace("EC480DL", "EC 480-DL"))["results"]


def check_damaged_duplicates():
    clean = PAGE.replace("T200", "T300", 1)
    broken = clean.replace(' id="UsedEquipment_11"', '').replace('/used/11', '/used/22')
    assert [r["reference"] for r in run(0, page=broken)["results"]] == ["T200"]
    run(6, "--query", "T300", page=broken)
    for code in ("T 200", "T–200"):
        changed = PAGE.replace("T200", code, 1)
        run(6, "--query", "T200", page=changed)
        assert run(0, page=changed)["meta"]["skipped_count"] == 2


def check_empty_results():
    import re
    page = re.sub(r'<div class="item".*?</article>', '</article>', PAGE, flags=re.S)
    page = re.sub(r"\(\d+\)", "(0)", page)
    assert run(0, page=page)["meta"]["total"] == 0
    mixed = re.sub(r'<div class="item".*?</article>', '</article>', PAGE, count=1, flags=re.S).replace("(2)", "(0)")
    assert run(0, "--category", "Excavators", page=mixed)["results"] == []
    assert run(0, "--category", "Other", page=mixed)["results"][0]["reference"] == "T200"
    assert run(0, page=mixed)["meta"]["total"] == 1
    wrapped = mixed.replace("<header><h2>Excavators", '<header class="scontain"> <h3>USED</h3> '
                            '<span>&nbsp;&nbsp;//&nbsp;&nbsp;</span> <h2>Excavators')
    wrapped = wrapped.replace("</article>", '<div class="scontain"> <section> </section> </div> </article>', 1)
    assert run(0, page=wrapped)["results"] == run(0, page=mixed)["results"]
    run(6, page=mixed.replace("(0)", "(1)"))
    run(6, page=mixed.replace("</article>", "Unavailable</article>", 1))
    # A second group with the same label can still contain equipment.
    same = mixed.replace("Other", "Excavators")
    assert run(0, "--category", "Excavators", page=same)["results"]
    run(2, "--category", "Excavators", "--query", "absent", page=same)
    run(2, "--category", "Excavators", "--query", "absent", page=mixed.replace("Other", "EXCAVATORS"))
    run(6, page=page.replace("</article>", "Unavailable</article>"))


def check_redirects():
    body = PAGE.encode()

    def read(destination, payload=body):
        def reply(url, **kwargs):
            return payload, "text/html", destination(url)

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
            data = cli.lookup([])
        return data.get("error", {}).get("code", 0)

    assert read(lambda url: url + "/") == 0
    assert read(lambda url: url + "/maintenance") == 6
    assert read(lambda url: url, b"") == 6


if __name__ == "__main__":
    check_code_boundaries()
    check_damaged_duplicates()
    check_redirects()
    check_empty_results()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    assert report["ok"], report
    fixtures()
    print(json.dumps(report))
