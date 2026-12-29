#!/usr/bin/env python3
"""Check Australian trade mark details without network calls."""
from contextlib import redirect_stdout
import io
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
ARGS = ["1234567", "--json"]


def fixtures():
    source = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())["html"]

    url = cli.SOURCE + "/view/1234567"

    def run(page, args=ARGS, final=url):
        reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final)
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]) as fetch:
            result = cli.run(args)
            if fetch.called:
                assert fetch.call_args.kwargs["allowed_hosts"] == {"search.ipaustralia.gov.au"}
                assert fetch.call_args.args[0] == cli.SOURCE + "/view/1234567"
            return result

    assert run(source, final=cli.SOURCE)["error"]["code"] == 6
    assert run(source, final=url + "/")["results"]
    assert run("")["error"]["code"] == 6
    assert run("Service unavailable")["error"]["code"] == 6
    assert run(source.replace("Not accepted", "<del>Not accepted</del>"))["error"]["code"] == 6
    assert run(source.replace("Example goods", "<s>Example goods</s>"))["error"]["code"] == 6
    result = run(source)
    row, = result["results"]
    assert row["recorded_status"] == "lapsed: Not accepted" and row["priority"] == "11 Apr 2008 (Filing)"
    assert row["dates"]["Filing"] == "2008-04-11" and row["dates"]["Lapsed"] == "2009-09-17"
    assert result["meta"]["page_updated"] is None and result["meta"]["paging_finished"]
    assert row["goods_and_services"] == [{"class_number": 25, "description": "Example goods"}]
    print("[PASS] fixture filing, lapse, status, unknown update and class")

    extra = ('<a id="gs_class_35">&nbsp;</a><dl class="list-of-definition goods-service">'
             '<dt>Class 35:</dt><dd>Services &amp; examples</dd></dl>'
             '<dl class="list-of-definition goods-service"><dt>Class 35:</dt><dd>Foreign claim</dd></dl>')
    multi = source.replace("25</a>", "25</a> , <a>35</a>").replace(">Class<", ">Classes<")
    multi = multi.replace("</html>", extra + "</html>")
    out = run(multi, ARGS + ["--class", "35"])
    assert out["meta"]["classes_total"] == 2 and out["meta"]["classes_returned"] == 1
    assert out["meta"]["partial"] and out["results"][0]["classes"] == [25, 35]
    assert out["results"][0]["goods_and_services"][0]["description"] == "Services & examples"
    assert len(run(multi)["results"][0]["goods_and_services"]) == 2
    for number in ("AU trade mark no. 1,234,567", "Trāde–mārk #1 234 567", "‘TM’ 1234567"):
        assert run(source, [number])["results"][0]["number"] == "1234567"
    for number in ("-1234567", "123-4567", "1,23,4567", "IR 1234567", "00,123,456", "123,456,789",
                   "TM -1234567", "AU −1234567", "trade mark no. –1234567"):
        assert run(source, [number])["error"]["code"] == 2
    for link in ("<a rel='nofollow next'>More</a>", '<a href="?page=2">2</a>'):
        assert run(source.replace("</html>", link + "</html>"))["error"]["code"] == 6
    # A missing national panel must not be replaced by a later foreign claim.
    detached = multi.replace('<dl class="list-of-definition goods-service">'
                             '<dt>Class 35:</dt><dd>Services &amp; examples</dd></dl>', '<a>Convention</a>')
    assert run(detached, ARGS + ["--class", "35"])["error"]["code"] == 6
    inline = source.replace("&nbsp;</a>", "<span>&nbsp;</span></a>")
    assert run(inline)["results"] == result["results"]
    qualified = source.replace("Example goods</dd>", "Example goods</dd><p>Excluding shoes</p>")
    assert run(qualified)["error"]["code"] == 6
    image = source.replace("<dt>Words</dt> <dd> EXAMPLE </dd>",
                           "<dt>Image description</dt><dd>WAVE &amp; SUN</dd>")
    assert run(image)["results"][0]["image_description"] == "WAVE & SUN"
    assert row["image_description"] is None
    for replacement in ("{{broken}}", "<s>Example goods</s>"):
        broken_class = multi.replace("Example goods", replacement)
        partial = run(broken_class)
        assert partial["meta"]["skipped_count"] == 1 and partial["meta"]["skipped_classes"] == [25]
        assert partial["meta"]["classes_returned"] == 1 and partial["meta"]["partial"]
        assert partial["results"][0]["goods_and_services"] == out["results"][0]["goods_and_services"]
        assert run(broken_class, ARGS + ["--class", "25"])["error"]["code"] == 6
        assert run(broken_class, ARGS + ["--class", "35"])["results"]
    assert out["meta"]["skipped_count"] == 0
    shown = io.StringIO()
    sample = multi.replace("Example goods", "{{broken}}")
    sample = sample.replace("<dt>Words</dt>", "<dt>Image description</dt><dd>WAVE</dd><dt>Words</dt>")
    reply = (sample.encode(), "text/html", url)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(shown):
        assert cli.main(["1234567"]) == 0
    assert all(s in shown.getvalue() for s in ("Image description WAVE", "Skipped 1", "[25]", "Class 35"))
    print("[PASS] fixture grouped IDs, image description and isolated class failures")
    assert run(source.replace("<dt>Words</dt> <dd> EXAMPLE </dd>", ""))["results"][0]["words"] is None
    before, marker, dates = source.partition('class="list-of-definition dates">')
    changed = dates.replace("dt", "span").replace("dd", "b")
    for broken in (changed, dates.replace("</dl>", "<span>Extra date</span></dl>")):
        assert run(before + marker + broken)["error"]["code"] == 6
    historical = (source
                  .replace("<dt>Priority date</dt> <dd> 11 Apr 2008 (Filing) </dd>", "")
                  .replace(source[source.index('<dl class="list-of-definition dates">'):source.rindex("</dl>") + 5],
                           '<dl class="list-of-definition dates">\n</dl>')
                  .replace("Example goods", " "))
    hist_out = run(historical)
    assert "error" not in hist_out and hist_out["meta"]["filing_date"] is None
    hist_row, = hist_out["results"]
    assert hist_row["dates"] == {} and hist_row["priority"] is None
    assert hist_row["goods_and_services"] == [{"class_number": 25, "description": None}]
    print("[PASS] fixture multiple classes, missing words, historical empty dates/goods and excluded overseas specification")

    for old, new in (("1234567", "7654321"), ("Status", "Stage"), ("Class 25:", "Class 26:"),
                     ("gs_class_25", "gone"), ("11 Apr 2008", "31 Feb 2008"),
                     ("2008", "2099"), ("</html>", ""), ("Example goods", "{{broken}}")):
        error = run(source.replace(old, new))
        assert not error["results"] and error["error"]["code"] == 6
    assert run(multi.replace("gs_class_35", "missing"))["error"]["code"] == 6
    print("[PASS] fixture wrong ID, changed headings, mismatched classes, truncation and future dates")

    for args in (["bad"], ["0"], ["../1234567"], ARGS + ["--class", "32"], ARGS + ["--class", "99"]):
        assert run(source, args)["error"]["code"] == 2
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    assert run(missing)["error"]["code"] == 2
    assert run(cli.nzfetch.Blocked("blocked"))["error"]["code"] == 4
    assert run(cli.nzfetch.FetchError("HTTP 503"))["error"]["code"] == 5
    error = run(cli.nzfetch.RateLimited("HTTP 429", retry_after="15"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "15"
    print("[PASS] fixture no match, invalid queries, unavailable, blocked and rate limited requests")


if __name__ == "__main__":
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
