#!/usr/bin/env python3
"""Verify the summer dates and duplicated festival sections offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
PAGES = {cli.ABOUT: ('<h2>LIGHTS ON 19 DEC 2026 – 24 JAN 2027</h2>'
                     '<div class="text-block sample"><p>In Pukekura Park.</p><p>Free to attend, all welcome.</p></div>'),
         cli.SUMMER + "plan-your-visit/accessibility/": (FIXTURES / "accessibility.html").read_text(),
         cli.FAQ: (FIXTURES / "faq.html").read_text(),
         cli.BUS: (FIXTURES / "bus.html").read_text()}


def run(*args, expected=0, redirect=False, change=lambda p: p, failure=None, now=datetime(2026, 12, 24)):
    def fetch(url, **kwargs):
        if failure:
            raise failure
        page = change(f'<meta property="og:url" content="{url}" />' + PAGES[url] * 2 + "</html>")
        return page.encode(), "text/html", cli.SUMMER if redirect else url.removesuffix("/")

    with patch.object(cli.nztime, "now", return_value=now), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.ABOUT and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    run(redirect=True, expected=6)
    data = run()
    meta = data["meta"]
    assert meta["season_start"] == "2026-12-19" and meta["season_end"] == meta["latest_data"] == "2027-01-24"
    assert meta["total"] == meta["returned"] == 5 and not meta["partial"] and not meta["season_ended"]
    assert run(now=datetime(2027, 1, 25))["meta"]["season_ended"]
    rows = {r["topic"]: r for r in data["results"]}
    assert "service dogs" in rows["dogs"]["details"][0]
    assert "10.45pm" in rows["hours"]["details"][-1]
    assert "29 December" in rows["food"]["details"][0]
    assert rows["parking"]["maps"] == [f"https://{cli.HOST}/media/sample/map.pdf"]
    assert rows["bus"]["source_url"] == cli.BUS and "except public holidays" in rows["bus"]["details"][0]
    assert "from Fillis" in rows["bus"]["details"][2] and "50c" in rows["bus"]["details"][-1]
    cost, = run("--topic", "“Cōst”")["results"]
    assert cost["source_url"] == cli.ABOUT and cost["details"] == ["Pukekura Park", "Free to attend, all welcome."]
    assert run("--topic", "bus", change=lambda p: p.replace(" – ", "—"))["results"][0]["maps"]
    for count in (1, -1):
        run("--topic", "cost", expected=6, change=lambda p: p.replace("Free to attend", "Paid entry", count))
    access, = run("--topic", "accessibility")["results"]
    assert access["source_url"] == cli.ACCESS and access["maps"] == rows["parking"]["maps"]
    for term in ("Christmas Day", "8pm", "Festival Hub", "Fernery", "No booking", "QR code"):
        assert term in " ".join(access["details"])
    for time in ("18pm", "8.99pm", "11pm"):
        run("--topic", "accessibility", expected=6, change=lambda p: p.replace("8pm", time))
    # Do not silently drop a new condition outside the paragraph markup.
    run("--topic", "accessibility", expected=6,
        change=lambda p: p.replace("Christmas Day.</p>", "Christmas Day.</p><ul><li>Adults only</li></ul>"))
    run("--topic", "accessibility", expected=6,
        change=lambda p: p.replace("</html>", '<a rel="nofollow next" href="?page=2">More</a></html>')
        if "Christmas Day" in p else p)
    for term in ("Christmas Day", "19 Dec", "10.30pm"):
        run("--topic", "accessibility", expected=6, change=lambda p: p.replace(term, "unknown"))
    for term, name, count in (("Fernery", "Mobility Scooters", 1), ("No booking", "Accessible Transport", 1),
                              ("Bookings are essential", "Wheelchairs", 2)):
        partial = run("--topic", "accessibility", change=lambda p: p.replace(term, "unknown", 1 if count == 1 else -1))
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == count
        assert name in partial["meta"]["skipped"][0] and "QR code" in " ".join(partial["results"][0]["details"])
        assert term not in " ".join(partial["results"][0]["details"])
    for topic in rows:
        assert run("--topic", topic)["results"] == [rows[topic]]
    for args in (("--topic", "winter"), ("--page", "2")):
        run(*args, expected=2)
    for change in (lambda p: "", lambda p: p[:-8], lambda p: p + '<a rel="next">',
                   lambda p: p.replace("2027", "2026"), lambda p: p.replace("JAN", "FEB", 1)):
        run(change=change, expected=6)
    for topic, old, new, count in (("bus", "24 January", "25 January", -1),
                                   ("bus", "except public holidays", "", -1),
                                   ("food", "29 December 2026", "29 December 2024", -1),
                                   ("dogs", "service dogs", "", -1),
                                   ("hours", "10.45pm", "9.45pm", 1),
                                   ("parking", "Bellringer", "", -1)):
        def mutate(p):
            return p.replace(old, new, count)
        m = run(change=mutate)["meta"]
        assert m["partial"] and m["returned"] == 4 and m["skipped"][0].startswith(topic)
        run("--topic", topic, change=mutate, expected=6)
    run(failure=cli.nzfetch.Blocked("403"), expected=4)
    run(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = run(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="40"), expected=4)
    assert limited["error"]["retry_after"] == "40"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    with patch.object(cli, "lookup", return_value=run()), redirect_stdout(io.StringIO()) as out:
        smoke_test.live()
    assert out.getvalue().startswith("[PASS] live 5 topics")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
