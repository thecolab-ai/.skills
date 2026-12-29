#!/usr/bin/env python3
"""Offline Australian Athletics and malformed page checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, feed=SAMPLE, failure=None):
    with patch.object(cli.nzfetch, "fetch_text", return_value=feed, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main(["2027-01-01", "--through", "2027-04-30", *args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    assert invoke()["meta"]["latest_data"] == "2027-04-23"
    nav = '<div class="bde-posts-pagination bde-posts-navigation-numbers"><ul><a href="#">1</a><a class="is-active" href="#">2</a></ul></div>'
    second = SAMPLE.replace("</html>", nav + "</html>")
    meta = invoke("--page", "2", feed=second)["meta"]
    assert meta["pages"] == 2 and meta["next_page"] is None and not meta["paging_complete"]
    invoke(feed=second, expected=6)
    invoke("--page", "2", expected=6)
    invoke("--page", "0", expected=2)
    invoke("--through", "2026-01-01", expected=2)
    invoke("--through", "2027-02-29", expected=2)
    import re
    invoke(feed=re.sub(r"<article\b.*?</article>", "", SAMPLE, flags=re.S), expected=6)
    feed = '<div id="dt-post-feed" class="bde-post-loop">\n</div>'
    blank = re.sub(r"<article\b.*</article>", feed, SAMPLE, flags=re.S)
    # The real page for dates with no events is blank here too, with nothing to tell it from a failed feed.
    assert "does not say" in invoke(feed=blank, expected=6)["error"]["message"]
    link = "<a href='/event-calendar/page/2/'>NEXT</a>"
    for old, new in ((feed, feed.replace("\n", "Events unavailable")), (feed, feed.replace("</div>", "")),
                     (feed, f"<!--{feed}-->"), (feed, feed + "</tr>"), (feed, feed + "<p>Unable to load events</p>"),
                     (feed, feed + link)):
        invoke(feed=blank.replace(old, new), expected=6)
    invoke(feed=SAMPLE.replace("</html>", link + "</html>"), expected=6)
    arrows = '<div class="bde-posts-prev-next-link"><a href="/event-calendar/">PREV</a></div>'
    assert invoke("--page", "2", feed=second.replace("</html>", arrows + "</html>"))["meta"]["next_page"] is None
    invoke("--page", "2", feed=second.replace("</html>", arrows.replace("PREV", "NEXT") + "</html>"), expected=6)
    invoke(feed="", expected=6)
    bad = SAMPLE.replace(cli.URL.split("event-")[0], "https://" + cli.URL.split("event-")[0])
    assert invoke(feed=bad)["results"][-1]["omitted_links"] == ["event_url"]
    assert invoke(feed=SAMPLE.replace(">View<", ">NSW Aths<"))["results"][-1]["event_url"]
    first = SAMPLE[SAMPLE.index("<article"):SAMPLE.index("</article>") + len("</article>")]
    assert invoke(feed=SAMPLE.replace(first, first * 2))["results"][1]["duplicate_on_page"]
    full = SAMPLE.replace(first, first * 24)
    result = invoke(feed=full)
    meta = result["meta"]
    assert meta["returned"] == len(result["results"]) == 25
    assert meta["pages"] is meta["total_cards"] is meta["next_page"] is None
    assert not meta["paging_complete"] and "unknown" in meta["notice"]
    invoke("--page", "2", feed=full, expected=6)
    first_nav = nav.replace('class="is-active" ', '').replace('<ul><a ', '<ul><a class="is-active" ')
    invoke(feed=SAMPLE.replace("</html>", first_nav + "</html>"), expected=6)
    paged = invoke(feed=full.replace("</html>", first_nav + "</html>"))["meta"]
    assert paged["pages"] == paged["next_page"] == 2 and not paged["paging_complete"]
    for old, new in [("2027-01-01", "2027-01-02"), ("Location", "Changed"), ("</html>", ""),
                     ("19 Feb 2027", "19 Feb 2026"), ("21 Feb 2027", "17 Feb 2027")]:
        invoke(feed=SAMPLE.replace(old, new), expected=6)
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    limit = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert limit["error"]["retry_after"] == "40"
    print(json.dumps(audit))


if __name__ == "__main__":
    main()
