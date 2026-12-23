#!/usr/bin/env python3
"""Check fee cards and the published conditions."""
import json
from pathlib import Path
import cli

CARDS = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())["cards"]
LIST = '<ul class="card__list card-icons__list">' + "".join(CARDS) + '</ul>'


def check_fixture():
    rows = cli.fees(LIST)
    assert rows[0]["listed_fee_aud"] == 40 and "boat" in rows[0]["activity"]
    assert rows[1]["listed_fee_aud"] == 50 and rows[1]["guide_url"].endswith("netting.pdf")
    assert rows[-1]["activity"] == "Marron"


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] network error", data["error"]["message"])
    else:
        assert data["results"] and len(data["results"]) == data["meta"]["total"], data.get("error")
        assert "freshwater" in data["meta"]["conditions"]["concessions"][-1]
        print("[PASS] live fee cards")
