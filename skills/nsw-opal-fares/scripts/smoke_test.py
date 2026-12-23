#!/usr/bin/env python3
"""Exercise the page format offline and one passenger table live."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())


def record(values, tag="td"):
    return "<tr>" + "".join(f"<{tag}>{v}</{tag}>" for v in values) + "</tr>"


def page(gold=False):
    items, text = [], ""
    name = "Gold Opal" if gold else "Adult"
    for label in ("Metro and train fares", "Bus fares", "Ferry fares", "Light rail fares"):
        ferry = label == "Ferry fares"
        header = ["Distance", name + (" fare" if gold or ferry else " peak fare")]
        if not ferry or gold:
            header.append(name + " off-peak fare")
        rows = SAMPLE["gold_ferry" if gold else "ferry"] if ferry else SAMPLE["ordinary"]
        body = "".join(record(row) for row in rows)
        html = f"<table><thead>{record(header, 'th')}</thead><tbody>{body}</tbody></table>"
        if ferry:
            html += "<p>Private ferries · OpalPay</p>"
            if gold:
                text = f"2d:T{len(html.encode()):x}," + html
                html = "$2d"
        if label.startswith("Metro"):
            html += "<p>Airport station access fee</p>"
        items.append({"id": "test", "type": "paragraph--headless_accordion_item", "label": label, "content": html})
    stream = text + '\n' + json.dumps({"items": items}, separators=(",", ":"))
    title = "Senior and pensioner" if gold else "Adult"
    caps = SAMPLE["gold_caps" if gold else "caps"]
    return (f"<html><title>{title} Opal fares | transportnsw.info</title><p>{caps} {SAMPLE['footer']}</p>"
            f"<script>self.__next_f.push({json.dumps([1, stream], separators=(',', ':'))})</script></html>")


def check_fixture():
    for gold in (False, True):
        rows, caps = cli.parse(page(gold), "gold" if gold else "adult")
        assert len(rows) == 9 and rows[6]["band_or_service"] == "Newcastle Stockton ferry"
        assert ("$1.80" if gold else "$15.20") in caps
    print("[PASS] Opal table fixtures")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["gold", "--mode", "ferry", "--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    if code:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert data["meta"]["returned"] == len(data["results"]) >= 2
    assert any("Stockton" in r["band_or_service"] for r in data["results"])
    print("[PASS] live Gold ferry rows", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
