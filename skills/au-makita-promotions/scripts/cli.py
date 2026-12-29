#!/usr/bin/env python3
"""Read Makita Australia promotion cards by exact model number."""
import argparse
from datetime import datetime
import json
import re
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "makita.com.au"
BASE = "https://" + HOST
ROOT = BASE + "/promotions"
MODEL = re.compile(r"[A-Z0-9][A-Z0-9.-]{1,39}")
NOTE = ("Published promotion cards only. Date-only values, time zone unknown. Article revision may predate promotions. Card refresh unknown. "
        "Periods may have ended. Check the linked terms. Eligibility and bonus details unverified.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(value, message):
    if not value:
        raise ValueError(message)


def article_revision(page):
    dates = set()
    for block in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S):
        try:
            graph = empty_page.no_error(json.loads(block))
        except json.JSONDecodeError:
            continue
        if not isinstance(graph, dict) or not isinstance(graph.get("@graph"), list):
            continue
        for item in graph["@graph"]:
            if not isinstance(item, dict) or item.get("@type") != "Article" or item.get("url") != ROOT:
                continue
            entity = item.get("mainEntityOfPage")
            if not isinstance(entity, dict) or entity.get("url") != ROOT:
                continue
            stamp = item.get("dateModified")
            if isinstance(stamp, str):
                try:
                    datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
                except ValueError:
                    continue
                dates.add(stamp)
    return dates.pop() if len(dates) == 1 else None


def parse(page):
    require("</html>" in page and "\ufffd" not in page and "Promotions & <br><span>Redemption Offers</span>" in page
            and not re.search(r"""rel=['"]next|class="pagination""", page), "Incomplete promotions page")
    empty_page.whole_list(page)
    cards = re.split(r'<div class="[^"]*\bbgm-promotion-banner"[^>]*>', page)[1:]
    require(cards and len(cards) == page.count("APPLICABLE MODELS") == page.count("FINAL CLAIM DATE")
            == page.count("PROMOTION PERIOD") == page.count('bgm-bonus-models"'),
            "Empty or incomplete promotion list")
    rows = []
    for card in cards:
        banner, = re.findall(r'<img [^>]*src="(https://makita\.com\.au/images/promotions/[\w./-]+)"', card)
        link, = re.findall(r'<a href="(/service-support/[a-zA-Z0-9_-]+)" class="el-link-back [^"]+">', card)
        require(".." not in banner and banner.startswith(BASE + "/images/promotions/" + link.split("/")[-1] + "/"),
                "Campaign and banner disagree")
        models, = re.findall(r'<p class="[^"]*bgm-bonus-models">([^<]+)</p>', card)
        ids = [m.strip() for m in models.split(",")]
        require(len(ids) == len(set(ids)) and all(MODEL.fullmatch(m) for m in ids), "Unrecognised model list")
        date = r"(\d{2}/\d{2}/\d{4})"
        dates, = re.findall(r"PROMOTION PERIOD</p>\s*<p [^>]+>" + date + " - " + date
                            + r"</p>\s*<p [^>]+>FINAL CLAIM DATE</p>\s*<p [^>]+>" + date + "</p>", card)
        start, end, final = [datetime.strptime(d, "%d/%m/%Y").date().isoformat() for d in dates]
        require(start <= end <= final, "Inconsistent promotion dates")
        rows.append(dict(models=ids, promotion_start=start, promotion_end=end, final_claim_date=final,
                         banner_url=banner, campaign_url=BASE + link))
    require(len({r["banner_url"] for r in rows}) == len(rows), "Repeated promotion banner")
    return rows


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--model", help="Exact model number as listed, case insensitive")
    parser.add_argument("--json", action="store_true")
    retry = None

    def metadata():
        return provenance(ROOT, "Makita Australia", licence="© Makita Australia. All rights reserved.")

    try:
        args = parser.parse_args(argv)
        model = None if args.model is None else args.model.strip().upper()
        if model is not None and not MODEL.fullmatch(model):
            raise InputError("Supply one model number")
        page = nzfetch.fetch_text(ROOT, allowed_hosts={HOST}, timeout=12, max_bytes=2_000_000, same_page=True)
        cards = parse(page)
        rows = [r for r in cards if model is None or model in r["models"]]
        if not rows:
            raise InputError("No matching model on this page. Eligibility unknown.")
        doc = result_envelope(rows, dict(metadata(), total=len(cards), returned=len(rows), model=model,
                                         latest_data=article_revision(page), paging_complete=True, note=NOTE))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = f"network error: {exc}"
    except ValueError as exc:
        code, message = 6, f"Cannot verify Makita promotion cards: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({ROOT})", file=sys.stderr)
    else:
        print(ROOT, doc["meta"]["retrieved_at"], NOTE)
        print("Article modified", doc["meta"]["latest_data"] or "unknown")
        print(f"{len(rows)} of {len(cards)} cards on one page")
        for r in rows:
            print(", ".join(r["models"]))
            print(f"  {r['promotion_start']} to {r['promotion_end']} | Final claim {r['final_claim_date']}")
            print(" ", r["banner_url"], r["campaign_url"])
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
