#!/usr/bin/env python3
"""Canonical Python CLI for nz-skinny-broadband."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import unicodedata
import re
from datetime import datetime
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.skinny.co.nz/broadband"
PUBLISHER = "Skinny"
LICENCE = "Skinny terms apply, no open licence identified"

# The rel attribute can contain several space-separated link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])""", re.I)


def option(value):
    """Normalise typography in command choices without changing source text."""
    value = unicodedata.normalize("NFKD", unescape(value))
    value = "".join(c for c in value if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    value = re.sub(r"""["'`ʻʼ‘-‟′-‶＇]""", "", value.casefold())
    return "-".join(re.sub("[-‐-―−]", " ", value).split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


NOTICE = ("NZD recurring prices, effective date and freshness unknown. Discount needs eligible "
          "Skinny 4-weekly mobile plan ($27+) active on same account on renewal, one per account. "
          "Fixed-line From price also requires compatible BYO modem ($5 off first 12 months). "
          "Availability varies. Setup, modem and delivery charges may apply. Early termination fee "
          "on 12-month plans. Unlimited wireless subject to fair use. Speeds are peak-time national "
          "averages, not guarantees.")
TECH = {"WBB": "wireless", "Fibre 500": "fibre", "Fibre Max": "fibre", "VDSL": "copper", "ADSL": "copper"}


def text(markup):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", markup)).split())


# Only this image omits the speed in its filename. Visually read 27 Dec 2026 NZ.
ADSL_IMAGE = "096e6859437321d14c03826fc4df2461b82ed9e63b1fae52d50ef8b009343a12"


def adsl_speed(url):
    try:
        raw, _, final = nzfetch.fetch_bytes(url, timeout=10, max_bytes=150_000,
                                           allowed_hosts={"www.skinny.co.nz"})
    except nzfetch.FetchError:
        return None
    if final == url and hashlib.sha256(raw).hexdigest() == ADSL_IMAGE:
        return 10
    return None


def fees(block, wireless):
    # Inline spans can split one amount into two digits.
    body = text(re.sub(r"</?span\b[^>]*>", "", block))
    modem = re.search(r"Free modem on a 12-\s*month term \$(\d+) if on open term\. "
                      r"\$(\d+) shipping fee applies", body)
    install = re.search(r"Zero cost (?:standard )?install on a 12-month term "
                        r"\$(\d+) standard install on open term\b", body)
    if not modem:
        return None
    if install:
        open_install = int(install[1])
    elif wireless and "Zero cost install No hidden install costs" in body:
        open_install = 0
    else:
        return None
    return dict(open_term_modem=int(modem[1]), modem_shipping=int(modem[2]),
                open_term_standard_install=open_install,
                twelve_month_modem=0, twelve_month_standard_install=0)


def offer(block, today):
    allowance, = re.findall(r'class="favourite broadband"[^>]*>([^<]+)<', block)
    prefix, = re.findall(r'class="from">([^<]*)<', block)
    (promo, period), = re.findall(r'class="price"><sub>\$</sub>([1-9]\d*)</span><span class="mth">(/mth|/30 days)</span>', block)
    usual, = re.findall(r'class="old-price"[^>]*>Usually \$([1-9]\d*)<', block)
    image, = re.findall(r'<div class="image"><img src="([^"]+)" /><span>average download speed', block)
    match = re.fullmatch(r"/assets/Broadband/([1-9]\d*)Mbps-(WBB|Fibre-500|Fibre-Max|VDSL)-v\d+\.png", image)
    if match:
        speed, label = match.groups()
        label = label.replace("-", " ")
    elif re.fullmatch(r"/assets/ADSL-v\d+\.jpg", image):
        speed, label = None, "ADSL"
    else:
        raise ValueError("Check speed image")
    service = TECH[label]
    wireless = service == "wireless"
    body = text(block)
    (basis, stamp), = re.findall(r"Based on (Spark|Industry) [^(]+\(MBNZ ([A-Za-z]+ \d{4})\)", body)
    measured = datetime.strptime(stamp, "%B %Y").date()
    if measured > today:
        raise ValueError(f"Future speed reference {stamp}")
    if (wireless != (period == "/30 days") or prefix != ("" if wireless else "From")
            or basis != ("Industry" if service == "copper" else "Spark")
            or wireless != ("using Smart Modem 2" in body)
            or not re.fullmatch(r"[1-9]\d*GB|Unlimited", allowance)
            or not wireless and allowance != "Unlimited"):
        raise ValueError("Unexpected technology, period, allowance or speed")
    if ("Skinny Mobile customers can save $10." not in body
            or ("BYO modem saves you $5 for the first 12 months." in body) == wireless
            or "Early termination fee applies on 12 month plans." not in body
            or int(usual) - int(promo) != (10 if wireless else 15)
            or wireless and allowance == "Unlimited" and "Fair use applies." not in body):
        raise ValueError("Check Skinny discounts, fees and fair use")
    return dict(service=service, fees_nzd=fees(block, wireless),
                technology="4G wireless" if wireless else label, allowance=allowance,
                usual_nzd=int(usual), discounted_nzd=int(promo), from_price=bool(prefix),
                period="30 days" if wireless else "month", average_download_mbps=int(speed) if speed else None,
                speed_image="https://www.skinny.co.nz" + image,
                speed_source=basis + (" Smart Modem 2" if wireless else ""), mbnz_month=measured.strftime("%Y-%m"))


def parse(page, today):
    blocks = page.split('class="combo_block combo_block___broadband"')
    if (len(blocks) != 8 or "</html>" not in page or NEXT_LINK.search(page)
            or 'An eligible Skinny mobile plan (4-weekly $27 or above)' not in text(blocks[0])
            or "1 discount per account. Mobile plan must be active on broadband plan renewal date" not in text(blocks[0])):
        raise ValueError("Missing or changed plan cards or discount conditions")
    rows, seen, skipped = [], set(), []
    for number, block in enumerate(blocks[1:], 1):
        try:
            row = offer(block, today)
            key = row["technology"], row["allowance"]
            if key in seen:
                raise ValueError("Repeated card")
        except ValueError:
            label = re.search(r"(WBB|Fibre-500|Fibre-Max|VDSL|ADSL)-v\d+", block)
            size = re.search(r'class="favourite broadband"[^>]*>([^<]+)<', block)
            name = label[1].replace("-", " ") if label else "unknown technology"
            skipped.append(f"card #{number} {name} {size[1] if size else ''}".strip())
            continue
        seen.add(key)
        rows.append(row)
    if not rows:
        raise ValueError("No verifiable plans")
    return rows, skipped


def lookup(argv):
    parser = ArgumentParser(description="Skinny NZ broadband plan cards", allow_abbrev=False)
    parser.add_argument("--service", type=option, choices=("wireless", "fibre", "copper"))
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        raw, _, final = nzfetch.fetch_bytes(SOURCE_URL, timeout=15, max_bytes=500_000, allowed_hosts={"www.skinny.co.nz"})
        if final != SOURCE_URL:
            raise ValueError("Unexpected page redirect")
        page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", raw.decode("utf-8"), flags=re.I | re.S)
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        today = datetime.now(NZ).date()
        rows, skipped = parse(page, today)
        selected = [r for r in rows if not args.service or args.service == r["service"]]
        if not selected:
            raise ValueError("Cannot verify requested service. Skipped: " + ", ".join(skipped))
        for row in selected:
            if row["technology"] == "ADSL":
                row["average_download_mbps"] = adsl_speed(row["speed_image"])
        meta.update(price_date=None, freshness_unknown=True, timezone="Pacific/Auckland",
                    catalogue_total=len(rows) + len(skipped), skipped=len(skipped), skipped_names=skipped,
                    total=len(selected), returned=len(selected), paging_complete=True, conditions=NOTICE,
                    partial=bool(skipped) or any(r["average_download_mbps"] is None or r["fees_nzd"] is None
                                                 for r in selected))
        if skipped:
            meta["conditions"] += f" Skipped {len(skipped)} unverified cards: {', '.join(skipped)}."
        if any(row["average_download_mbps"] is None for row in selected):
            meta["conditions"] += " ADSL speed graphic unavailable or unrecognised."
        if any(row["fees_nzd"] is None for row in selected):
            meta["conditions"] += " Some modem or installation charges could not be verified."
        body = text(page)
        if "Contact us to apply the discount" in body and "discount cannot be backdated" in body:
            meta["conditions"] += " Existing broadband customers adding mobile must request the discount. No backdating."
        if "fee is pro-rated" in body and "first 6 months or" in body:
            meta["conditions"] += " Card and FAQ early termination schedules differ. Fee amount unverified."
        if any((today - datetime.strptime(r["mbnz_month"], "%Y-%m").date()).days > 210 for r in selected):
            meta["conditions"] += " Some speed references are over 210 days old."
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Check Skinny plans: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"Skinny | {meta['total']} of {meta['catalogue_total']} plans")
        print(meta["conditions"])
        for row in data["results"]:
            price = ("from " if row["from_price"] else "") + str(row["discounted_nzd"])
            print(f"{row['technology']} {row['allowance']} | usual {row['usual_nzd']}, "
                  f"conditional {price} per {row['period']} | {row['average_download_mbps'] or 'unknown'} "
                  f"Mbps down ({row['speed_source']}, MBNZ {row['mbnz_month']})")
            charges = row["fees_nzd"]
            if charges:
                print(f"  Open term modem ${charges['open_term_modem']}, standard install "
                      f"${charges['open_term_standard_install']} | both free on 12-month term | "
                      f"modem shipping ${charges['modem_shipping']}")
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
