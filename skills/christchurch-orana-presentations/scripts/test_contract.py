#!/usr/bin/env python3
"""Test day and time alignment, withdrawn cells, week rollover and errors."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

from smoke_test import ROOT, PAGE, cli, fixture, run
from contract_test import audit_skill


def check_empty():
    import re
    empty = re.sub(r"\[1,\[\[0,\{.*?\}\]\]\]", "[1,[]]", PAGE)
    empty = re.sub(r"<time>.*?</section>", "</div></section>", empty, flags=re.S)
    # Seven dated empty lists must agree with the visible weekday grid.
    assert run()["meta"]["dates_without_verified_entries"] == ["2026-12-25"]
    zero = run(empty)
    assert zero["results"] == [] and len(zero["meta"]["dates_without_verified_entries"]) == 7
    with patch.object(cli, "lookup", return_value=zero), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0 and "No presentations listed" in out.getvalue()
    run(empty.replace("</section>", "<span>Giraffe*</span></section>"), expected=6)
    run(empty.replace("monday", "other"), expected=6)
    run(empty.replace("</section>", "Unavailable</section>"), expected=6)
    run(PAGE.replace("<time>", "<span>").replace("</time>", "</span>"), expected=6)


def check_notices():
    banner = (
        '<astro-island><div role="region" aria-label="Site announcement">'
        '<div aria-hidden="false"><span>Summer events</span></div>'
        '<div aria-hidden="true"><span>Park closed until at least Monday &amp; Tuesday</span>'
        '<a href="/news/closure/">Learn More</a></div>'
        '<button aria-label="Dismiss announcement"></button></div></astro-island>'
    )
    page = PAGE.replace("<html>", "<html>" + banner)
    doc = run(page)
    assert doc["results"] == run()["results"]
    assert doc["meta"]["announcements"] == ["Summer events", "Park closed until at least Monday & Tuesday"]
    assert "Park closed until at least" in doc["meta"]["warning"]
    nested = page.replace("Park closed", "<span>Park closed</span>")
    assert run(nested)["meta"]["announcements"] == doc["meta"]["announcements"]
    split = page.replace("Park closed until", "Park closed</span><span>until")
    assert run(split)["meta"]["announcements"] == doc["meta"]["announcements"]
    linked = page.replace("Park closed", '<a href="/news/">Park closed</a>')
    assert run(linked)["meta"]["announcements"] == doc["meta"]["announcements"]
    assert not run()["meta"]["announcements"]
    with patch.object(cli, "lookup", return_value=doc), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert out.getvalue().index("Park closed") < out.getvalue().index("Open Daily")
    run(page.replace("<span>Park closed", "<strong>Park closed"), expected=6)
    run(final_url=cli.URL + "moved", expected=6)
    spelling = PAGE.replace("Tiger", "Keepers talk", 1).replace(">Tiger<", ">Kēeper’s—talk<")
    assert run(spelling)["results"][4]["presentation"] == "Kēeper’s—talk"
    # Normalising the name must not hide a disagreement about the printed key.
    for label in ("Giraffe＊", "Giraffe*—"):
        changed = PAGE.replace(">Giraffe*<", ">" + label + "<", 2)
        assert run(changed)["meta"]["returned"] == 6
    assert "Tiger" in " ".join(run(PAGE.replace(">Tiger<", ">Lion<"))["meta"]["skipped"])


if __name__ == "__main__":
    run(PAGE + '<link REL = "alternate next" href="?page=2">', expected=6)
    check_notices()
    check_empty()
    report = audit_skill(ROOT)
    fixture()
    for arg in ("Monday", "--day", "--page", "--limit", "--js"):
        run(args=[arg], expected=2)
    with redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--unknown", "--json"]) == 2
    assert json.loads(out.getvalue())["error"]["code"] == 2
    run(day=20, expected=6)
    assert "week has ended" in run(day=28)["meta"]["warning"]
    for day in (21, 27):
        assert run(day=day)["meta"]["returned"] == 7
    for change in ("", PAGE[:-10], PAGE * 2, PAGE + "<a rel='next'>", PAGE.replace("Monday", "Tuesday"),
                   PAGE.replace("25 Dec", "26 Dec"), PAGE.replace("4:00pm", "5:00pm"),
                   PAGE.replace("*Hand feed", "*Optional"), PAGE.replace("weekStart", "other"),
                   PAGE.replace("2026-12-21", "2026-12-22"), PAGE.replace("<section>", "<section hidden>"),
                   PAGE.replace("Excluding", "Including"), PAGE.replace("timetable", "events")):
        run(change, expected=6)
    for old, new in (("Tiger", "Lion"), (">Tiger<", ">Lion<"), (">Tiger<", "><del>Tiger</del><"),
                     (">Tiger<", ">Ti�er<"), (">Tiger<", "><b hidden>Tiger</b><"),
                     ("<time>2:00", "<time>2:30"), ("<time>2:00", "<time hidden>2:00"),
                     ("<time>2:00", "<time>unknown"), ("<div><span>Tiger</span></div>", "")):
        doc = run(PAGE.replace(old, new, 1))
        assert doc["meta"]["partial"] and doc["meta"]["returned"] == 6
        assert all(r["presentation"] == "Giraffe*" for r in doc["results"])
    for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        assert run(exc, code)["error"].get("retry_after") == exc.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
