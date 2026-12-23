#!/usr/bin/env python3
"""Exercise VFA directory matching and full profile extraction offline."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contextlib import redirect_stdout
import io
from contract_test import audit_skill


def invoke(name="Murray cod", expected=0, profile=SAMPLE["profile"], index=SAMPLE["index"],
           failure=None, redirect=False):
    def respond(url, **kwargs):
        if failure:
            raise failure
        page = profile if url.endswith("/murray-cod") else index
        return page.encode(), "text/html", cli.URL if redirect else url

    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.dict(cli.GUIDES, {
            "freshwater": ("freshwater-scale-fish", (2,))}), patch.object(cli.nzfetch, "fetch_bytes", respond):
        clock.now.return_value = datetime(2026, 12, 23)
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main(["freshwater", name, "--json"])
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
    assert invoke("MURRay")["meta"]["latest_data"] == "2026-05-21"
    assert invoke()["meta"]["directory_updated"] == "2026-05-20"
    aged = invoke(profile=SAMPLE["profile"].replace("21 May 2026", "01 Jun 2021"))
    assert aged["meta"]["latest_data"] == "2021-06-01" and aged["meta"]["warnings"]
    assert aged["results"][0]["fields"][0]["text"] == "Murray cod"
    aged_index = SAMPLE["index"].replace("20 May 2026", "01 Jun 2021")
    assert invoke(index=aged_index)["meta"]["warnings"]
    wrapped = SAMPLE["index"].replace("Murray cod", "Murray\n  cod")
    assert invoke("Murray  cod", index=wrapped)["results"][0]["directory_name"] == "Murray cod"
    with patch.object(cli, "ZoneInfo", side_effect=cli.ZoneInfoNotFoundError("missing")):
        invoke(expected=3)
    assert "Trout cod" in invoke("cod", expected=2)["error"]["message"]
    invoke("unknown", expected=2)
    invoke("", expected=2)
    invoke(redirect=True, expected=6)
    invoke(index=SAMPLE["index"].replace("/trout-cod", "/../x"), expected=6)
    extra = SAMPLE["profile"].replace("75cm", "75cm (see below)")
    invoke(profile=extra, expected=6)
    extra = extra.replace("</main>", "<p>Other waters</p><ul><li>Lake A</li><li>Lake B</li></ul></main>")
    assert invoke(profile=extra)["results"][0]["additional_text"] == "Other waters\nLake A\nLake B"
    protected = SAMPLE["profile"].replace("Legal size", "Additional information").replace(
        "Minimum: ", "Protected species: ")
    assert "Protected species" in invoke(profile=protected)["results"][0]["fields"][-1]["text"]
    # Tasmanian whitebait has only names and a prohibition with further details.
    details = "Taking or possessing is prohibited. Endangered in Example Inlet."
    whitebait = SAMPLE["profile"].replace("Legal size", "Additional information").replace(
        "<strong>Minimum: </strong>55cm<br /><strong>Maximum:</strong> 75cm", details
    ).replace("21 May 2026", "01 Jun 2021")
    result = invoke(profile=whitebait)
    assert result["results"][0]["fields"][-1] == {"label": "Additional information", "text": details}
    assert result["meta"]["latest_data"] == "2021-06-01" and result["meta"]["warnings"]
    invoke(profile=whitebait.replace("Taking or possessing is prohibited. ", ""), expected=6)
    unwanted = SAMPLE["profile"].replace("Legal size", "Unwanted species").replace(
        "<strong>Minimum: </strong>55cm<br /><strong>Maximum:</strong> 75cm", "Example warning. Return immediately.")
    field = invoke(profile=unwanted)["results"][0]["fields"][-1]
    assert field == {"label": "Unwanted species", "text": "Example warning. Return immediately."}
    for rel in ["rel='next'", "rel = NEXT", 'rel="alternate next"']:
        invoke(profile=SAMPLE["profile"].replace("</main>", f"<a {rel}></a></main>"), expected=6)
    for withdrawn in ["<del>99cm</del>", "<s>99cm</s>", "<span hidden>99cm</span>",
                      '<span style="text-decoration:line-through">99cm</span>']:
        invoke(profile=SAMPLE["profile"].replace("55cm", withdrawn), expected=6)
    map_note = SAMPLE["profile"].replace("75cm", "75cm. See below for map.")
    invoke(profile=map_note, expected=6)
    image = '<img src="/map.png" alt="" />'
    assert invoke(profile=map_note.replace("</main>", image + "</main>"))["meta"]["partial_coverage"]
    diagram = ('<table><tbody><tr><td>' + image + '</td></tr>'
               '<tr><td><p>Fish illustration</p></td></tr></tbody></table>')
    illustrated = SAMPLE["profile"].replace("</main>", diagram * 2 + "</main>")
    assert invoke(profile=illustrated)["results"][0]["additional_text"].splitlines() == ["Fish illustration"] * 2
    invoke(profile=illustrated.replace(image, "Other size"), expected=6)
    for old, new in [("Common name/s", "Other"), ("<td>", ""), ("2026", "2027"),
                     ("</html>", ""), ("</main>", '<a rel="next"></a></main>')]:
        invoke(profile=SAMPLE["profile"].replace(old, new, 1), expected=6)
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    limit = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert limit["error"]["retry_after"] == "40"
    print(json.dumps(audit))


if __name__ == "__main__":
    main()
