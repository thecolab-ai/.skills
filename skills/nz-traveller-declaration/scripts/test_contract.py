#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from pathlib import Path

from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_sections():
    import cli
    import html
    from unittest.mock import patch
    from smoke_test import SAMPLE, invoke

    with patch.object(cli, "fetch", return_value=SAMPLE) as fetch:
        code, result = invoke("cruise")
        assert code == 0 and result["meta"]["total"] == 2
        lines = result["results"][1]["paragraphs"]
        assert "offline mode" in lines[3] and lines[6] == "Use the online form."
        assert "resubmit" in lines[10]
        for damaged, missing in ((SAMPLE.replace("first port", "changed"), "Completing your declaration"),
                                 (SAMPLE.replace("<p>", "<div>", 1), "Completing your declaration"),
                                 (SAMPLE.replace("offline mode", "changed"), "How to start a declaration")):
            fetch.return_value = damaged
            code, result = invoke("cruise")
            assert code == 0 and len(result["results"]) == 1
            assert result["meta"]["skipped"] == [missing] and result["meta"]["skipped_count"] == 1
            assert missing in result["meta"]["scope"]
        # The older page ended just after the second heading. Its first
        # section still has both boundaries, even if the new one does not.
        start = SAMPLE.index('<h2 data-anchor-id="how-to-start-a-declaration"')
        previous = SAMPLE[:SAMPLE.index("</h2>", start)] + "</h2>\n</html>"
        for page in (previous, SAMPLE.replace("information-you-need-to-provide", "other")):
            fetch.return_value = page
            code, result = invoke("cruise")
            assert code == 0 and len(result["results"]) == 1
            assert "first port" in result["results"][0]["paragraphs"][1]
            assert result["meta"]["skipped"] == ["How to start a declaration"]
        fetch.return_value = SAMPLE.replace("Start online.", "<p>Start</p><p>online.</p>")
        assert invoke("cruise")[1]["results"][1]["paragraphs"][2] == "Start online."

        # Synthetic air sections with one damaged answer in the stopover panel.
        items = [{"title": name, "content": "<p>Example</p>" + f"<p>{text}</p>" * (n - 1)}
                 for name, (n, text) in cli.PANELS.items()]
        items[1]["content"] = None
        air = 'Last updated: <time datetime="9th October 2025">9th October 2025</time>'
        for key, content in (
            ("submitting-your-declaration", "<p>earliest Group or family</p>" * 10),
            ("long-haul-journey-and-stopovers", '<accordion :items="' + html.escape(json.dumps(items)) + '"></accordion>'),
            ("changing-your-declaration", "<p>resubmit passport control</p>" * 6),
            ("travellers-who-do-not-need-to-complete-a-declaration", "<p>transit area emergency</p>" * 2),
            ("support-and-help", "<p>paper declaration on arrival</p>" * 3),
            ("new-zealand-traveller-declaration-completing-your-declaration-short-version", "")):
            air += f'<h2 data-anchor-id="{key}">{key}</h2>{content}'
        fetch.return_value = air + "</html>"
        code, result = invoke("air")
        assert code == 0 and len(result["results"]) == 7
        assert result["meta"]["skipped"] == ["Travelling without a stopover"]
        assert result["results"][-1]["paragraphs"][0] == "paper declaration on arrival"
        fetch.return_value = fetch.return_value.replace(html.escape(json.dumps(items)),
                                                        html.escape(json.dumps(items[:1] + items[2:])))
        assert invoke("air")[1]["results"] == result["results"]
        fetch.return_value = air[:air.rindex("<h2")] + "</html>"
        code, result = invoke("air")
        assert code == 0 and len(result["results"]) == 6
        assert result["meta"]["skipped"] == ["Travelling without a stopover", "support-and-help"]


if __name__ == "__main__":
    import cli
    import nztime
    assert cli.NZ is nztime.NZ
    check_sections()

    import re
    from unittest.mock import patch
    from smoke_test import SAMPLE, invoke
    with patch.object(cli, "fetch", return_value=SAMPLE + '<link rel="nofollow next" href="/part2">'):
        assert invoke("cruise")[0] == 6
    blank = re.sub(r"<(h3|p|ol)>.*?</\1>", "", SAMPLE, flags=re.S)
    first, middle, end = cli.SECTIONS["cruise"]
    heading = '<h2 data-anchor-id="' + middle + '"'
    mixed = SAMPLE[:SAMPLE.index(heading)] + blank[blank.index(heading):]
    with patch.object(cli, "fetch", return_value=mixed):
        code, data = invoke("cruise")
        assert code == 0 and len(data["results"]) == 1
        assert data["meta"]["skipped"] == ["How to start a declaration"]
        assert data["meta"]["partial"] and not data["meta"]["paging_complete"]
        assert data["meta"]["total"] is None
    url = cli.URL + cli.PAGES["cruise"]
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        hidden = re.sub(r"<!--.*?-->", "", blank, flags=re.S)
        hidden = hidden.replace("<h2 ", "<!--<h2 ", 1).replace("</html>", "--></html>")
        fetch.return_value = (hidden.encode(), "text/html", url)
        assert invoke("cruise")[0] == 6
        fetch.return_value = (blank.encode(), "text/html", url)
        code, result = invoke("cruise")
        assert code == 6 and not result["results"]
        assert "How to start a declaration" in result["error"]["message"]
        fetch.return_value = (blank.replace("content__body", "other").encode(), "text/html", url)
        assert invoke("cruise")[0] == 6
        fetch.return_value = (SAMPLE.encode(), "text/html", url.rstrip("/"))
        assert invoke("cruise")[0] == 0
        fetch.return_value = (SAMPLE.encode(), "text/html", cli.URL + cli.PAGES["sea"])
        assert invoke("cruise")[0] == 6
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
