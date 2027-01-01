#!/usr/bin/env python3
"""Deterministic listing checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, DATA, check_fixture


def run(args, code, page=PAGE, data=DATA):
    output = StringIO()
    with patch.object(cli, "fetch_text", side_effect=[page]), patch.object(cli, "fetch_json", side_effect=[data]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    search = ["--yarn", "dk"]
    assert run(search, 0)["meta"]["variants"] == 2
    assert run(search + ["--shade", "blue"], 0)["results"][0]["shade"] == "102 Blue"
    run(["--shade", "000"], 2)
    run(["--yarn", " "], 2)
    run([], 2)
    for old, new in (("of 1", "of 2"), ("of 1", "of 50"), ("NZD", "AUD"), ("</html>", "")):
        run(search, 6, PAGE.replace(old, new))
    for key, value in (("id", 22), ("product_id", 9), ("option1", "Green"), ("price", "0.00"),
                       ("available", "true"), ("updated_at", "2099-12-01T10:00:00+13:00")):
        data = json.loads(json.dumps(DATA))
        data["products"][0]["variants"][0][key] = value
        if key == "id":  # Neither row has a unique variant URL.
            run(search, 6, data=data)
            continue
        result = run(search, 0, data=data)
        assert [row["shade"] for row in result["results"]] == ["102 Blue"]
        meta = result["meta"]
        assert meta["partial"] and not meta["paging_complete"] and meta["skipped_count"] == 1
        assert data["products"][0]["title"] in meta["skipped"][0]
    missed = run(["--shade", "Red"], 6, data=data)
    assert "101 Red" in missed["meta"]["skipped"][0]
    data = json.loads(json.dumps(DATA))
    data["products"][0]["variants"].pop()
    partial = run(search, 0, data=data)
    assert partial["meta"]["returned"] == 1 and "102 Blue (missing)" in partial["meta"]["skipped"][0]
    data["products"][0]["variants"][0] = None
    run(search, 6, data=data)
    data = json.loads(json.dumps(DATA))
    data["products"].append({"title": "Odd product"})
    partial = run(search, 0, PAGE.replace("of 1", "of 2"), data)
    assert partial["meta"]["skipped"] == ["Odd product"] and len(partial["results"]) == 2
    data["products"].pop()
    data["products"][0]["variants"][0] = None
    assert "variant 1" in run(search, 0, data=data)["meta"]["skipped"][0]
    run(search, 6, data={"products": []})
    run(search, 4, data=cli.nzfetch.Blocked("challenge"))
    run(search, 6, "")
    run(search, 5, cli.nzfetch.FetchError("timeout"))
    run(search, 4, cli.nzfetch.Blocked("blocked"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(search, 4, limited)["error"]["retry_after"] == "60"


def check_duplicate_options():
    data = json.loads(json.dumps(DATA))
    choices = data["products"][0]["variants"]
    choices.append(dict(choices[0], id=23, price="99.00", available=False))
    for _ in range(2):
        result = run(["--yarn", "dk"], 0, data=data)
        assert [row["shade"] for row in result["results"]] == ["102 Blue"]
        assert result["meta"]["skipped_count"] == 2
        choices.reverse()


def check_fragments():
    data = json.loads(json.dumps(DATA))
    product = data["products"][0]
    product["title"] = "Sample 8 Ply DK"
    for term in ("8 p", "8ply"):
        assert len(run(["--yarn", term], 0, data=data)["results"]) == 2


def check_heading():
    args = ["--yarn", "dk"]
    wrapped = PAGE.replace("<h1>", "<h1>  <span>").replace("</h1>", "</span>  </h1>")
    assert len(run(args, 0, page=wrapped)["results"]) == 2
    for tag in ('<h1 hidden>', '<h1 style="display: none">', '<h1 aria-hidden="true">'):
        run(args, 6, page=PAGE.replace("<h1>", tag))
    run(args, 6, page=PAGE.replace("<h1>", "<h1>Different collection</h1><h1>"))


def check_ambiguous_size():
    body = "<p>Ball Size: 50g<br>Ball Size: 100g " + "extra details " * 9 + "</p>"
    assert cli.yarn_details(body)["ball_size_label"] is None


def check_labels():
    data = json.loads(json.dumps(DATA))
    product = data["products"][0]
    product.update(title="Rimu 8ply", body_html="<p>Blend: Wool<br>Weight: 8 Ply<br>Length: Approx. 238m per 50g ball</p>")
    product["variants"][0]["price"] = None
    args = ["--yarn", "“Rīmu 8–ply”", "--shade", "blue"]
    row, = run(args, 0, data=data)["results"]
    assert row["ball_size_label"] == row["length_label"] == "Length: Approx. 238m per 50g ball"
    assert row["fibre_label"] == "Blend: Wool"
    product["body_html"] = "<p>Ball Weight: 50g<br>Length: Approx. 155m (170yds)<br>Fibre Content: Wool</p>"
    row, = run(args, 0, data=data)["results"]
    assert row["ball_size_label"] == "Ball Weight: 50g" and row["fibre_label"] == "Fibre Content: Wool"
    out = StringIO()
    with patch.object(cli, "fetch_text", return_value=PAGE), patch.object(cli, "fetch_json", return_value=data), redirect_stdout(out):
        assert cli.main(args) == 0
    assert all(t in out.getvalue() for t in ("Skipped 1", "155m", "Fibre Content: Wool"))
    product["body_html"] = "<p>Weight: 8ply<br>Fibre: NZ Wool<br>Meterage: Approx. 140m per 50g</p>"
    row, = run(args, 0, data=data)["results"]
    assert row["ball_size_label"].startswith("Meterage:") and row["fibre_label"] == "Fibre: NZ Wool"
    product["body_html"] = "<p>Weight: 50g<br>Length: Approx. 138m</p>"
    assert run(args, 0, data=data)["results"][0]["ball_size_label"] == "Weight: 50g"
    product["body_html"] = "<h3>Features:</h3><ul><li>Fibre Content: NZ Merino</li></ul>"
    assert run(args, 0, data=data)["results"][0]["fibre_label"] == "Fibre Content: NZ Merino"
    for mass in ("50g", "100g hank"):
        product["body_html"] = f"<p>100% Merino Wool<br>Approx 178m<br>{mass}</p>"
        item, = run(args, 0, data=data)["results"]
        assert item["ball_size_label"] == mass and item["length_label"] == "Approx 178m"
        assert item["fibre_label"] == "100% Merino Wool"
    for body in (None, "<p>Weight: 8ply</p>", "<p>Ball Size: 50g<br>Ball Size: 100g</p>",
                 "<!--<p>Ball Size: 20g</p>-->", "<p>Length: 80m</p>", "<p>Approx 900m<br>100g</p>"):
        product["body_html"] = body
        assert run(args, 0, data=data)["results"][0]["ball_size_label"] is None
    run(args, 6, PAGE.replace("<h1>", "<span>").replace("</h1>", "</span>"), data)


def check_empty():
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    empty = (fixtures / "empty.html").read_text()
    feed = json.loads((fixtures / "empty.json").read_text())
    args = ["--yarn", "wool"]
    html = (empty.encode(), "text/html", cli.COLLECTION + "/")
    raw = json.dumps(feed).encode()
    for url, code in ((cli.FEED, 0), (cli.FEED.split("?")[0], 6), (cli.FEED + "&page=2", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[html, (raw, "application/json", url)]):
            assert cli.lookup(args).get("error", {}).get("code", 0) == code
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(html[0], "text/html", cli.BASE)):
        assert cli.lookup(args)["error"]["code"] == 6
    data = run(args, 0, empty, feed)
    assert not data["results"] and "No yarns listed" in data["meta"]["note"]
    run(args, 6, empty)
    for extra in ("<a href='/products/sample'>Sample</a>", "<a rel='nofollow next'>More</a>"):
        run(args, 6, empty.replace("</html>", extra + "</html>"), feed)
    for bad in (PAGE.replace("1 - 1 of 1", "0 - 0 of 0"), empty.replace("0 products", "10 products"),
                empty.replace("0 results", "40 results"), empty.replace("</html>", "<a rel = next></a></html>"),
                empty.replace("Your criteria", "Maintenance"), empty.replace("</html>", "<a rel='next'></a></html>")):
        run(args, 6, bad, feed)


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        check_labels()
        check_duplicate_options()
        check_fragments()
        check_heading()
        check_ambiguous_size()
        report["checks"].extend(["shade labels", "collection coverage", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
