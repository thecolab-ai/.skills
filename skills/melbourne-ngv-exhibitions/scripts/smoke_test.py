#!/usr/bin/env python3
"""Check abbreviated listing cards and the live exhibition grid."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def card(slug, title, phase, venue, info):
    return (f'<a href="{cli.ROOT}/exhibition/{slug}/" class="feature rd-card grid-item all">'
            f'<div class="rd-tag-wrap"><span class="rd-card__tag">{phase}</span>'
            f'<span class="rd-card__tag">Exhibition</span><span class="rd-card__tag">{venue}</span></div>'
            f'<span class="rd-card__title">{title}</span><span class="rd-card__small">Subtitle</span>'
            f'<span class="rd-card__info"><span class="rd-card__small">{info}</span></span></a>')


def fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    source = ('<section data-section-label="whats-on-listing">'
              + "".join(card(*row) for row in sample) + "</section></html>")

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2027, 2, 3)

    with patch.object(cli, "datetime", Clock), patch.object(cli, "fetch_page") as fetch:
        assert run("--venue", "Queensland")[0] == 2
        fetch.assert_not_called()
        fetch.return_value = source
        code, data = run()
        assert not code and len(data["results"]) == data["meta"]["total"] == 4
        a, b, c, d = data["results"]
        assert a["end_date"] == "2027-02-03" and a["admission"] == "ticketed"
        assert b["start_date"] == "2027-04-12" and b["period"] == "Upcoming"
        assert c["end_date"] is c["admission"] is None and c["end_month"] == "2027-04"
        assert d["end_date"] is d["end_month"] is None and d["dates"] == "Ongoing"
        code, data = run("--venue", "international", "--search", "TWO")
        assert not code and data["results"] == [b]
        assert run("--search", "unknown")[0] == 2
        hidden = "Unavailable<!--" + source.split("</html>")[0] + "--></html>"
        for bad in ("", hidden, source[:-10],
                    source.replace("card__info", "changed"),
                    source.replace("</html>", '<a rel="next"></html>')):
            fetch.return_value = bad
            assert run()[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, data = run()
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


def main():
    fixtures()
    print("[PASS] fixture cards, dates, filters and failures")
    code, data = run("--venue", "Australia")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["results"] and all(r["venue"] == "NGV Australia" for r in data["results"])
    print("[PASS] live NGV Australia exhibitions", data["meta"]["returned"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
