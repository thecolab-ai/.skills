#!/usr/bin/env python3
"""Exercise the branch CLI offline, including missing fields."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    source = (ROOT / "tests/fixtures/locator.html").read_text(encoding="utf-8")

    # Repeat the trimmed map cards in the list view.
    cards = source[source.index(cli.CARD):source.index('<div id="map"')]
    source = source.replace("</body>", cards + "</body>")

    def invoke(args, code=0, reply=source, final=cli.SOURCE):
        if isinstance(reply, str):
            reply = (reply.encode(), "text/html", final)
        output = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), redirect_stdout(output):
            actual = cli.main(args)
        data = json.loads(output.getvalue())
        assert actual == code, data
        assert data["meta"]["source_url"] == cli.SOURCE and data["meta"]["publisher"]
        assert data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
        return data

    def run(query, code=0, reply=source, final=cli.SOURCE):
        data = invoke([query, "--json"], code, reply, final)
        if code:
            return data["error"]
        assert data["meta"]["total"] == len(data["results"]) == 1
        assert data["meta"]["directory_count"] == 2 and data["meta"]["paging_complete"]
        assert data["meta"]["latest_data"] is None and data["meta"]["warning"]
        return data["results"][0]

    store = run("test")
    assert run("test", final=cli.SOURCE + "/") == store
    run("test", 6, final=cli.SOURCE + "/other")
    assert store["name"] == "Tēst" and store["address"] == "1 Example Road, Testville 1234"
    assert store["phone"] == "00-000-0000" and store["hours_text"] is None
    other = run("other")
    assert other["phone"] is None and other["address"] is None
    assert "Sunday: CLOSED" in other["hours_text"]
    assert run("1234") == store
    run("absent", 2)
    run(" ", 2)
    # A lost card boundary can leave an extra branch outside the recognised heads.
    orphan = '<h6>Lost</h6><div class="text_part">2 Example Road</div>'
    run("test", 6, source.replace("</body>", orphan + "</body>"))
    run("Lost", 6, source.replace("<body>", "<body>" + orphan))
    changed = source.replace('class="text_part"', 'class="other"', 1)
    assert invoke(["other", "--json"], reply=changed)["meta"]["skipped_count"] == 1
    for old, new in (("Tēst", "Other"), ("Example Road", "Different Road"), ("</html>", ""),
                     ("tel:00", "tel:11"), ("data-info", "data-missing"),
                     ("loc_item", "changed"), ("</html>", '<a rel="next">Next</a></html>')):
        run("test", 6, source.replace(old, new, 1))
    for old, new in (("Sunday", "Friday"), ("CLOSED", "10 am")):
        damaged = source.replace(old, new, 1)
        data = invoke(["test", "--json"], reply=damaged)
        assert data["results"] == [store]
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["directory_count"] == 2
        assert meta["skipped"][0]["name"] == "Other"
        invoke(["other", "--json"], 6, damaged)
    damaged = source.replace("tel:00", "tel:11", 1)
    assert invoke(["other", "--json"], reply=damaged)["meta"]["skipped"][0]["name"] == "Tēst"
    bad_marker = source.replace("&quot;title&quot;", "&quot;other&quot;", 1)
    assert invoke(["other", "--json"], reply=bad_marker)["meta"]["skipped"][0]["name"] == "Tēst"
    duplicates = source.replace("Other", "Tēst")
    assert invoke(["test", "--json"], 6, duplicates)["meta"]["skipped_count"] == 2
    assert run("Example Rd. Testville") == store
    road = source.replace("1 Example Road", "78-86 Queen's Dr")
    assert run("78–86 Queen’s Drive", reply=road)["address"].startswith("78-86")
    assert run("George Street Dunedin", reply=source.replace("Other", "George St, Dunedin"))["name"] == "George St, Dunedin"
    pinned = source.replace('[{', '[{&quot;lat&quot;:&quot;-36.5&quot;,&quot;lng&quot;:174.5,')
    broken = pinned.replace("Sunday", "Friday", 1)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(broken.encode(), "text/html", cli.SOURCE)), \
            redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
        assert cli.main(["test"]) == 0
    assert "174.5 -36.5" in out.getvalue() and "Skipped 1 Other" in err.getvalue()
    assert run("test", reply=pinned)["coordinates"] == [174.5, -36.5]
    assert run("test", reply=pinned.replace("-36.5", "NaN"))["coordinates"] is None
    box = ["--bbox", "174,-37,174.5,-36.5"]
    geo = invoke(box + ["--format", "geojson"], reply=pinned)
    assert geo["type"] == "FeatureCollection" and geo["meta"]["skipped"][0]["name"] == "Other"
    feature, = geo["features"]
    assert feature["geometry"] == {"type": "Point", "coordinates": [174.5, -36.5]}
    assert feature["properties"]["name"] == "Tēst"
    assert invoke(["other", "--format=geojson"], reply=pinned)["features"][0]["geometry"] is None
    invoke(["test", "--bbox", "171,-37,172,-36", "--json"], 2, pinned)
    invoke(["--bbox", "171,-37,172,-36", "--json"], 6, pinned)
    invoke(["--bbox", "174,NaN,175,-36", "--format=geojson"], 2, pinned)
    invoke(["--json"], 2)
    run("test", 6, source.replace("</body>", '<a rel = "next" href="?page=2">More</a></body>'))
    run("test", 6, "<html></html>")
    run("test", 4, cli.nzfetch.Blocked("challenge"))
    run("test", 5, cli.nzfetch.FetchError("timeout"))
    assert run("test", 4, cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))["retry_after"] == "25"


def check_empty_results():
    import re
    source = (ROOT / "tests/fixtures/locator.html").read_text()
    page = source[:source.index(cli.CARD)] + source[source.index('<div id="map"'):]
    page = re.sub(r"\[.*?\]", "[]", page)
    for bad in (page, page + "<a rel='next'>Next</a>", page.replace("</body>", "Unavailable</body>")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad.encode(), "text/html", cli.SOURCE)), redirect_stdout(io.StringIO()):
            assert cli.main(["Greenlane", "--json"]) == 6


if __name__ == "__main__":
    check_empty_results()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("branch_directory")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
