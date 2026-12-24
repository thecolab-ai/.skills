#!/usr/bin/env python3
"""Check reduced AT pages and a live cap page."""
from pathlib import Path
from unittest.mock import patch

import cli

RULES = (Path(__file__).resolve().parents[1] / "tests/fixtures/rules.html").read_text()


def fixtures():
    def run(page=RULES, args=("discounts",), code=0, error=None):
        with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=error):
            doc = cli.lookup([*args, "--json"])
        assert doc.get("error", {}).get("code", 0) == code, doc
        assert doc["meta"]["source_url"].startswith(cli.BASE) and doc["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not doc["results"]
        return doc

    data = run()
    first = next(line for line in RULES.splitlines() if 'id="one"' in line)
    for wrapper in ("<template>{}</template>", "<div hidden><div>{}</div></div>", '<div style="display:none">{}</div>'):
        hidden = run(RULES.replace(first, wrapper.format(first)))
        assert hidden["meta"]["skipped"] == ["Example discount"] and hidden["results"] == data["results"][1:]
    # Without the next heading, its terms cannot safely be assigned to either group.
    run(RULES.replace('<h2 id="two">Other discount</h2>', ''), code=6)
    extra = "<at-text-block><p>Free on weekends.</p></at-text-block>"
    continued = RULES.replace("</at-text-block>", "</at-text-block>" + extra, 2)
    assert run(continued)["meta"]["conditions"][-1] == "Free on weekends."
    assert run(continued)["results"][0]["lines"][-1] == "Free on weekends."
    struck = continued.rsplit("Free", 1)
    assert run("<del>Free</del>".join(struck))["meta"]["skipped"] == ["Example discount"]
    assert data["meta"]["latest_data"] == "2024-01-19" and "over a year" in data["meta"]["warning"]
    assert data["meta"]["listed"] == 2 and "contactless" in data["meta"]["conditions"][0]
    assert run(args=("discounts", "--group", "EXAMPLE"))["results"] == data["results"][:1]
    assert run(args=("discounts", "--group", "missing"))["meta"]["match"] == "no match"
    for before, after in [('id="one"', 'hidden id="one"'), ("20%", "<del>20%</del>"),
                          ("25%", ""), ("20%", '<span style="display:none">20%</span>')]:
        bad = run(RULES.replace(before, after))
        assert bad["meta"]["partial"] and bad["meta"]["skipped_count"] == 1
        assert bad["meta"]["skipped"] == ["Other discount" if before == "25%" else "Example discount"]
    for bad in ("", RULES[:-9], RULES.replace("19/01", "30/02"), RULES.replace("2024", "2099"),
                RULES.replace("2024-01", "2024-02"), RULES.replace("</html>", '<a rel="next">Next</a></html>')):
        run(bad, code=6)
    cap = RULES.replace("Discounted fares", cli.PAGES["cap"][1]).replace("Example discount", "About the cap")
    cap = cap.replace("20% off on an AT HOP card.", "<span>I</span><span>f</span> $10 does not apply to contactless.")
    cap = cap.replace("Other discount", "When the cap does not apply").replace(
        "<p>25% off using an AT HOP card.</p>", "<ul><li>ineligible monthly pass</li></ul><h3>Scenario 1</h3><p>Example.</p>")
    doc = run(cap, args=("cap",))
    assert doc["results"][0]["lines"][0].startswith("If $10")
    assert doc["results"][1]["lines"] == ["ineligible monthly pass", "Scenario 1", "Example."]
    assert run(cap.replace("Scenario 1", "Removed"), args=("cap",))["meta"]["partial"]
    run(args=("cap", "--group", "Child"), code=2)
    run(args=("discounts", "--group", " "), code=2)
    run(error=cli.nzfetch.Blocked("403"), code=4)
    run(error=cli.nzfetch.FetchError("timeout"), code=5)
    assert run(error=cli.nzfetch.RateLimited("429", retry_after="15"), code=4)["error"]["retry_after"] == "15"


if __name__ == "__main__":
    fixtures()
    doc = cli.lookup(["cap"])
    assert "error" not in doc and doc["results"], doc.get("error")
    print("[PASS] AT", doc["meta"]["latest_data"], doc["meta"]["listed"], "sections", doc["meta"]["skipped"])
