#!/usr/bin/env python3
"""Verify complaint contacts, service conditions and failure handling offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGES = {k: (ROOT / "tests/fixtures" / (k + ".html")).read_text(encoding="utf-8") for k in cli.SOURCES}


def run(name, code=0, source=None, redirect=None):
    out = io.StringIO()
    page = PAGES.get(name) if source is None else source

    def reply(url, **kwargs):
        if isinstance(page, Exception):
            raise page
        return page.encode(), "text/html", redirect or url.rstrip("/") + "/"

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply) as get, redirect_stdout(out):
        assert cli.main([name, "--json"]) == code
    data = json.loads(out.getvalue())
    meta = data["meta"]
    assert meta["source_url"] and meta["retrieved_at"].endswith("Z") and get.call_count <= 1
    if code:
        assert data["error"]["code"] == code and not data["results"]
        return data["error"]
    result, = data["results"]
    assert meta["paging_complete"] and "unknown" in meta["warning"]
    assert meta["total"] == 1 and meta["contact_count"] == len(result["contacts"])
    assert result["service_hours"] and result["follow_up"]
    return meta, result


def checks():
    meta, h = run("hamilton")
    assert meta["latest_data"] == "2025-07-11" and h["contacts"][0]["number"] == "07 000 0001"
    assert "7am to 8pm" in h["follow_up"][1] and "another household" in h["follow_up"][2]
    meta, t = run("tauranga")
    assert meta["latest_data"] is None and "two sample calls" in t["follow_up"][0]
    assert [c["number"] for c in t["contacts"]] == ["(03) 000 0002", "(07) 000 0003"]
    assert "security company" in t["follow_up"][1]
    assert run("Tauranga City", source=PAGES["tauranga"].replace("&#39;", "’"))[1]["follow_up"][0].startswith("Council’s")
    meta, d = run("dunedin")
    assert meta["latest_data"] == "2025-05-05" and "30 minutes" in d["follow_up"][0]
    assert run("Whangārei", source=PAGES["whangarei"])[1]["contacts"][1]["number"] == "0800 000 007"
    assert "may ask" in run("Palmerston North", source=PAGES["palmerston-north"])[1]["follow_up"][0]
    assert "ring back" in run("horowhenua")[1]["follow_up"][0]
    run("unknown", 2)
    run("hamilton", 6, redirect=cli.SOURCES["hamilton"][1] + "archive")
    for k, s in PAGES.items():
        for bad in (s.replace("</html>", '<a href="/more" REL = "nofollow NEXT">More</a></html>'), "", s[:-12], s.replace("000 ", "x "), s + '<a rel="next">'):
            run(k, 6, bad)
    for k, token in (("hamilton", "another household"),
                     ("tauranga", "policy"), ("dunedin", "24/7"), ("horowhenua", "ring back"),
                     ("palmerston-north", "day or night")):
        run(k, 6, PAGES[k].replace(token, "changed"))
    run("hamilton", 6, PAGES["hamilton"].replace("2025", "2099"))
    run("dunedin", 4, cli.nzfetch.Blocked("403"))
    run("dunedin", 5, cli.nzfetch.FetchError("timeout"))
    assert run("dunedin", 4, cli.nzfetch.RateLimited("429", retry_after="50"))["retry_after"] == "50"

    repeat = "If the noise starts again, contact us and a noise control officer will revisit the address."
    page = PAGES["hamilton"].replace("</html>", f"<p>{repeat}</p><p>{repeat}</p></html>")
    assert run("Hamilton City Council", source=page)[1]["follow_up"] == h["follow_up"] + [repeat]
    when = ("You can complain about excessive noise at any time of day or night, "
            "but it is important to phone when the noise is occurring for this example.")
    page = PAGES["horowhenua"].replace("</html>", f"<p>{when}</p></html>")
    assert run("Horowhenua District", source=page)[1]["follow_up"][-1] == when
    for key, token, index in (("whangarei", "tel:0800000007", 1), ("whangarei", "09 000 0006", 0),
                              ("tauranga", "(03) 000 0002", 0), ("tauranga", "(07) 000 0003", 1)):
        page = PAGES[key].replace(token, "missing")
        if key == "whangarei":
            page = page.replace("</html>", '<footer><a href="tel:0800000007">0800 000 007</a></footer></html>')
        contacts = run(key)[1]["contacts"]
        meta, row = run(key, source=page)
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped"] == [contacts[index]["label"]]
        assert row["contacts"] == [contacts[1-index]]
    page = PAGES["whangarei"].replace('<p><strong>Phone:</strong>&nbsp;<a href="tel:090000006">09 000 0006</a> (24 hours)</p>', '')
    run("whangarei", 6, page)
    page = page.replace("</h1>", "</h1><p>If noise is bothering you, you can call us any time, day or night.</p>")
    meta, row = run("“Whangārei–District”", source=page)
    assert meta["skipped"] == ["Phone"] and row["service_hours"] == "any time, day or night"

    # A footer cannot repair a mismatched link in the complaint instructions.
    for key, link in (("hamilton", 'tel:070000001">07 000 0001'),
                      ("palmerston-north", 'tel:060000005">06 000 0005'),
                      ("horowhenua", 'tel:060000008">(06) 000 0008')):
        footer = f'<footer><a href="{link}</a></footer>'
        page = PAGES[key].replace("tel:", "tel:123").replace("</html>", footer + "</html>")
        run(key, 6, page)
    page = PAGES["whangarei"].replace("report a noise", "report a&nbsp;noise")
    assert run("Whangārei District Council", source=page)[1] == run("whangarei")[1]
    page = page.replace("09 000 0006", "<del>09 000 0006</del>")
    assert run("whangarei", source=page)[0]["skipped"] == ["Phone"]
    page = PAGES["tauranga"].replace("(03) 000 0002", "n.a.")
    assert run("tauranga", source=page)[1]["contacts"] == t["contacts"][1:]


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
