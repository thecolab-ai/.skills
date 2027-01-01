#!/usr/bin/env python3
"""Read Mighty Mobile New Zealand's public prepay mobile plan cards."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://www.mightymobile.co.nz/"
LEGAL = URL + "legal"
TERMS = URL + "terms-and-conditions"
LICENCE = "© Mighty Ape Ltd. No open licence identified."
PERIODS = {"annually": ("365-day", "/365 Days"), "monthly": ("monthly", "/mth")}
NOTICE = ("NZD upfront card price. Effective dates unknown. Credits and member discounts excluded. "
          "Personal use in NZ, fair use applies. Actual speeds vary. Auto-renew on by default. "
          "Check terms for hotspot resets and offer conditions.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def single(pattern, raw):
    matches = re.findall(pattern, raw, re.S)
    require(len(matches) == 1, "Missing or ambiguous plan field")
    return text(matches[0])


def read_card(kind, raw, footnotes):
    period, suffix = PERIODS[kind]
    name = single(r"<h2\b[^>]*>(.*?) Plan</h2>", raw)
    require(name and plain(single(r"<a\b[^>]*>(.*?)</a>", raw)) == plain(f"Buy {name} Plan"), "Plan name mismatch")
    price = single(r'aria-label="Price: \$([1-9]\d*\.\d\d)"', raw)
    label = single(r'aria-label="Price:[^"]*"[^>]*>(.*?)</div>', raw)
    visible = label.replace(" ", "")
    require(visible in ("$" + price, "$" + price.removesuffix(".00"))
            and f"{name} Plan {label} {suffix}" in text(raw), "Price or period mismatch")
    items = [text(li) for li in re.findall(r"<li\b[^>]*>(.*?)</li>", raw, re.S)]
    if kind == "annually" and items and plain(items[0]).startswith("thats equivalent to $"):
        items.pop(0)
    if kind == "monthly" and items and items[-1].startswith("Earn up to $"):
        items.pop()
    require(len(items) == 4 and len(re.findall(r"<li\b", raw)) == raw.count("</li>"),
            "Incomplete benefits")
    data, calls, video, hotspot = items
    # Plan cards use different superscripts for the same benefits.
    calls = calls.rstrip("*^").rstrip()
    data = re.sub(r" *[*^](?= 🚀$|$)", "", data)
    hotspot = hotspot.removesuffix(" §")
    require(calls == "Unlimited Standard Calls & TXTs (NZ & AU)" and video.startswith("Good for "),
            "Check calls or texts")
    if re.fullmatch(r"[1-9]\d*GB CAPPED MAX SPEED DATA 🚀", data):
        require(hotspot == "Use your plan data to hotspot at no extra cost", "Check shared hotspot")
    else:
        require(re.fullmatch(r"∞ Unlimited (?:Data at speeds up to [1-9]\d*Mbps|MAX SPEED DATA 🚀)", data)
                and re.fullmatch(r"Up to [1-9]\d*GB high-speed hotspot \(no extra cost\)", hotspot),
                "Check unlimited data or hotspot")
    extras = {"video": video}
    if kind == "annually" and "Buy 1 Get 1 Free" in text(raw):
        extras["offer_label"] = "Buy 1 Get 1 Free"
    if "high-speed hotspot" in hotspot and footnotes:
        note, = footnotes
        cap = re.search(r"[0-9]+GB", hotspot).group()
        conditions = re.fullmatch(r"High-speed hotspot is up to ([0-9]+GB a month on .+), then "
                                  r"([0-9]+(?:\.[0-9]+)?Mbps) for the rest of the month\.", note)
        require(conditions, "Changed hotspot conditions")
        caps = []
        for part in re.split(r", | and ", conditions[1]):
            allowance = re.fullmatch(r"([0-9]+GB) (?:a month )?on (.+)", part)
            if allowance and plain(allowance[2]) == plain(name):
                caps.append(allowance[1])
        require(caps == [cap], "Hotspot cap mismatch")
        extras.update(hotspot_period="monthly", hotspot_after_cap=conditions[2])
    return dict(plan=name, period=period, price_nzd=price, mobile_data=data.removeprefix("∞ ").removesuffix(" 🚀"),
                calls_texts=calls, hotspot=hotspot, **extras)


def parse(page, legal, skipped):
    for source in (page, legal):
        require(source.count("</html>") == 1 and not re.search(r'\brel\s*=\s*["\x27]?next\b', source, re.I),
                "Incomplete or paginated page")
    require("All prices are in NZD" in text(page) and "Fair use" in text(page), "Check price or conditions")
    index = re.findall(r'>([^<>]+) Prepay Plan</div>', legal)
    expected = {}
    for title in index:
        name, duration = re.split(r"\s+[-‐‑‒–—]\s+", text(title))
        require(duration in ("Monthly", "365 Days") and name, "Changed duration in legal index")
        expected[plain(name), "monthly" if duration == "Monthly" else "365-day"] = name
    require(expected and len(expected) == len(index) == legal.count(" Prepay Plan</"), "Check legal index")
    panels = re.split(r'<div id=tab-content-(\w+) role=tabpanel', page)[1:]
    require(sorted(panels[::2]) == sorted(PERIODS), "Missing or unfamiliar plan tab")
    footnotes = [text(p).removeprefix("§ ") for p in re.findall(r"<p\b[^>]*>(.*?)</p>", page, re.S)
                 if "High-speed hotspot is" in p]
    rows = []
    count = 0
    for kind, body in zip(panels[::2], panels[1::2], strict=True):
        cards = re.split(r'<div class="swiper-slide\b[^>]*>', body)[1:]
        require(cards, "Empty billing period")
        require(len(cards) == sum(period == PERIODS[kind][0] for _, period in expected),
                "Plan tab differs from legal index")
        count += len(cards)
        for card in cards:
            content, end, _ = card.partition("</a>")
            try:
                require(end, "Incomplete plan")
                row = read_card(kind, content + end, footnotes)
            except ValueError:
                continue
            key = plain(row["plan"]), row["period"]
            require(key in expected, "Unexpected or duplicate plan")
            del expected[key]
            rows.append(row)
    require(count == len(index) and page.count('aria-label="Price:') <= count,
            "Plan list differs from legal index")
    skipped.extend(f"{name} {period}" for (_, period), name in expected.items())
    return rows


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, allowed_hosts={"www.mightymobile.co.nz"},
                                          timeout=15, max_bytes=500_000)
    if final != url and final != url.rstrip("/") + "/":
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--period", type=lambda s: plain(s).replace(" ", "-"), choices=[v[0] for v in PERIODS.values()])
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "Mighty Ape Ltd", licence=LICENCE, latest_data=None)
    try:
        args = parser.parse_args(argv)
        page = fetch(URL)
        skipped = []
        rows = parse(page, fetch(LEGAL), skipped)
        selected = [r for r in rows if not args.period or r["period"] == args.period]
        meta = provenance(URL, "Mighty Ape Ltd", licence=LICENCE, latest_data=None)
        require(selected, "No verified cards for this selection")
        meta.update(total=len(rows) + len(skipped), returned=len(selected), paging_complete=not skipped, latest_data=None,
                    notice=NOTICE, plan_index=LEGAL, terms=TERMS)
        if "excludes short codes and premium numbers" in text(page):
            meta["notice"] += " Standard numbers only. Short codes and premium numbers excluded."
        if skipped:
            meta.update(skipped=len(skipped), skipped_rows=skipped)
            meta["notice"] += f" Skipped {len(skipped)} cards: {', '.join(skipped)}."
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Mighty Mobile plan cards. {exc}", meta)


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("Mighty Mobile", meta["returned"], "of", meta["total"], "plans")
        print(meta["notice"])
        for row in data["results"]:
            print(row["plan"], row["period"], "NZD", row["price_nzd"], "|", row["mobile_data"],
                  "|", row["calls_texts"], "|", row["hotspot"])
            print("  Video", row["video"])
            if "hotspot_after_cap" in row:
                print("  Monthly hotspot allowance, then", row["hotspot_after_cap"], "for the rest of the month")
            if "offer_label" in row:
                print("  Offer on card", row["offer_label"], "(conditions apply)")
        print(TERMS)
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
