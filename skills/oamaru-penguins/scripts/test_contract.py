#!/usr/bin/env python3
"""Verify ticket isolation and freshness without network access."""
import json

from smoke_test import ROOT, HOME, TERMS, VIEW, cli, fixture, run
from contract_test import audit_skill


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixture()
    for arg in ("daytime", "--page", "--date", "--limit", "--js"):
        run(args=[arg], expected=2)
    for page in ("", VIEW[:-10], VIEW * 2, VIEW + "<a rel='next'>", HOME, VIEW.replace("Allow", "")):
        run(view=page, expected=6)
    for token in ("New Zealand", "include GST", "16 years", "25 minutes", "dated for that day"):
        run(terms=TERMS.replace(token, ""), expected=6)
    for token in ("aged 16 years or over", "valid ticket", "approximately 25 minutes", "include GST"):
        run(terms=TERMS.replace(token, f"<del>{token}</del>"), expected=6)
    for token in ("Allow 2-3 hours", "Bookings are essential", "bright screen lighting"):
        run(view=VIEW.replace(token, f"<span hidden>{token}</span>"), expected=6)
    for extra in ('<a href="?page=2">Next</a>', "<p>Unable to load prices</p>"):
        run(view=VIEW.replace("</html>", extra + "</html>"), expected=6)
    for stand in ("General", "Premium"):
        heading = f"<h2> {stand} viewing </h2>"
        for replacement in (heading.replace("<h2>", '<h2 style="text-decoration:line-through">'),
                            heading.replace("viewing", "<s>viewing</s>"), heading.replace("<h2>", "<h2 hidden>")):
            data = run(view=VIEW.replace(heading, replacement))
            assert data["meta"]["partial"] and data["meta"]["prices_returned"] == 5
            assert not data["results"][0]["prices_nzd"][stand] and data["meta"]["skipped"] == [stand + " table"]
    for value in ("2025", "2030", "unknown"):
        stale = run(home=HOME.replace("2026", value))
        row, = stale["results"]
        assert stale["meta"]["partial"] and stale["meta"]["prices_returned"] == 10
        assert row["start_local"] is None and row["last_night_ashore"] is None
    for value in ("", "seven", "6:35pm", "7:65pm", "<s>7:35pm</s>"):
        row, = run(view=VIEW.replace("7:35pm", value))["results"]
        assert row["start_local"] is None and row["last_night_ashore"] == 293
    assert run(home=HOME.replace("293", "0"))["results"][0]["last_night_ashore"] is None
    assert run(home=HOME.replace("293", "0"), view=VIEW.replace("293", "0"))["results"][0]["last_night_ashore"] == 0
    adult = next(line for line in VIEW.splitlines() if "$48" in line)
    for replacement in ("", adult + adult.replace("48", "44"), adult.replace("Adult", ""),
                        adult.replace("<tr>", "<tr hidden>"), adult.replace("td>", "th>"),
                        adult.replace("$48.00", "<s>$48.00</s>"), adult.replace("48", "4�"),
                        adult.replace("$48.00", ""), adult.replace("</td>", "</td><td>more</td>")):
        data = run(view=VIEW.replace(adult, replacement))
        fares = data["results"][0]["prices_nzd"]
        assert data["meta"]["partial"] and data["meta"]["prices_returned"] == 9
        assert "Adult" not in fares["General"] and fares["Premium"]["Adult"] == "69.00"
    for old, new in (("<table>", "<table hidden>"), ("General viewing", ""), ("</table>", "")):
        data = run(view=VIEW.replace(old, new, 1))
        assert data["meta"]["partial"] and data["meta"]["prices_returned"] == 5
    for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        assert run(view=exc, expected=code)["error"].get("retry_after") == exc.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
