#!/usr/bin/env python3
"""Exercise both layouts, missing prices and failure paths without network access."""
from contextlib import redirect_stdout
import io
import json
import re
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, fixture
from contract_test import run_contract_test

LIST = f"""<urlset xmlns="urn:fixture/schemas/sitemap/0.9">
<url><loc>{cli.ROOT}example-optical.html</loc><lastmod>2026-08-21T04:49:47+00:00</lastmod></url>
<url><loc>{cli.ROOT}example-sunglasses.html</loc><lastmod>2026-10-22T01:44:48+00:00</lastmod></url>
<url><loc>{cli.ROOT}faq-sunglasses.html</loc></url></urlset>"""
FRAME = ["frame", "example-optical"]


def run(args, code, sources):
    out = io.StringIO()
    with patch.object(cli, "fetch", side_effect=sources), patch.object(cli, "MIN_PAGES", 2), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    with patch.object(cli, "MIN_PAGES", 2), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(LIST.encode(), "", cli.ROOT)):
        assert cli.lookup(["find", "example"])["error"]["code"] == 6
    with patch.object(cli, "MIN_PAGES", 2), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(LIST.encode(), "", cli.INDEX + "/")):
        assert cli.lookup(["find", "example"])["error"]["code"] == 6
    run(["find", "example"], 6, [""])
    fixture()
    hidden = re.sub(r'<span data-price.*?</span></span>', r'<!--\g<0>-->', PAGE, flags=re.S)
    run(FRAME, 6, [LIST, hidden])
    run(["frame", "“Éxample–optical”"], 0, [LIST, PAGE])
    # Distinct exact sitemap handles must survive whitespace/dash normalisation.
    double = LIST.replace("example-sunglasses", "example--optical")
    exact = PAGE.replace("example-optical", "example--optical")
    result = run(["frame", "example--optical"], 0, [double, exact])
    assert result["results"][0]["handle"] == "example--optical"
    extra = LIST.replace("</urlset>", f"""<url><loc>{cli.ROOT}sunglasses.html</loc></url>
    <url><loc>{cli.ROOT}model-l-sunglass.html</loc><lastmod>2026-01-01T00:00:00Z</lastmod>
    <image:image><image:title>Model Large</image:title></image:image></url>
    <url><loc>{cli.ROOT}simple.html</loc><lastmod>2026-01-01T00:00:00Z</lastmod>
    <image:image><image:title>Simple</image:title><image:caption>Simple optical frame in black</image:caption></image:image></url>
    </urlset>""").replace("<urlset ", '<urlset xmlns:image="urn:fixture/schemas/sitemap-image/1.1" ')
    result = run(["find", "Mōdel–Large sunglasses"], 0, [extra])
    assert result["meta"]["total"] == 4 and result["meta"]["skipped_count"] == 0
    row, = result["results"]
    assert row["sitemap_name"] == "Model Large" and row["handle"] == "model-l-sunglass"
    assert row["kind"] == "sunglasses"
    assert run(["find", "simple"], 0, [extra])["results"][0]["kind"] == "optical"
    damaged = extra.replace("2026-01-01", "oops", 1).replace("</urlset>", "<url/></urlset>")
    partial = run(FRAME, 0, [damaged, PAGE])["meta"]
    assert partial["skipped_count"] == 2 and partial["skipped"][0]["handle"] == "model-l-sunglass"
    assert partial["skipped"][1]["entry"] == 7
    run(["find", "model"], 6, [damaged])
    duplicate = extra.replace("model-l-sunglass", "example-optical")
    assert run(["find", "simple"], 0, [duplicate])["meta"]["skipped_count"] == 1
    result = run(["find", "EXAMPLE"], 0, [LIST])
    assert result["meta"]["partial"] and result["meta"]["returned"] == result["meta"]["total"] == 2
    run(FRAME, 6, [LIST, PAGE.replace("</html>", "<a rel = 'next' href='?page=2'>Next</a></html>")])
    run(FRAME, 6, [LIST, PAGE.replace("</html>", "<a rel='nofollow next' href='?page=2'>Next</a></html>")])
    data = run(FRAME, 0, [LIST, PAGE])
    assert data["meta"]["latest_data"] == data["results"][0]["page_modified"]
    older = re.sub('<div class="frame-table">.*?</div>', """<div class="frame-options">
<p><span class="label">Frame fit</span><span class="value">Medium</span></p>
<p><span class="label">Measurements</span><span class="value">48 - 21 - 142</span></p></div>""", PAGE, flags=re.S)
    unpriced = re.sub('<span data-price.*?</span></span>', 'Out of stock', older, flags=re.S).replace('"price":150', '"price":0')
    row, = run(FRAME, 0, [LIST, unpriced])["results"]
    assert row["price_aud"] is None and row["temple_length_mm"] == 142
    for cmd in ("frame", "find"):
        run([cmd, "absent"], 2, [LIST])
        run([cmd, "../bad"], 2, [])
    run(FRAME + ["--page", "2"], 2, [])
    for bad in (LIST[:-10], LIST.replace("example-sunglasses", "example-optical"), LIST.replace("2026", "2099")):
        run(FRAME, 6, [bad])
    for bad in ("", PAGE[:-10], PAGE.replace("$150", "$100"), PAGE.replace("AUD", "USD"),
                PAGE.replace("millimetres", "inches"), PAGE.replace("51 - 18", "51"),
                PAGE.replace("example-optical", "other"), PAGE.replace("<html>", '<html rel="next">'),
                unpriced.replace("Out of stock", "Available"), PAGE.replace('"price":150', '"price":0')):
        run(FRAME, 6, [LIST, bad])
    run(FRAME, 5, [cli.nzfetch.FetchError("timeout")])
    run(FRAME, 4, [LIST, cli.nzfetch.Blocked("403")])
    limited = cli.nzfetch.RateLimited("429", retry_after="20")
    assert run(FRAME, 4, [LIST, limited])["error"]["retry_after"] == "20"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(ROOT))
