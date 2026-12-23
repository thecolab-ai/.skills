#!/usr/bin/env python3
"""Read Tauranga City Council's public boat ramp directory and access notices."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

URL = "https://www.tauranga.govt.nz/parks-and-recreation/marine-and-boating"
OWNER = "Tauranga City Council"
RIGHTS = "© Tauranga City Council. Personal, informational and non-commercial use only."
NOTE = ("Undated council directory. Current restrictions, safety, tides and access are unknown. "
        "These listings do not confirm a ramp is open or a vessel can launch.")
# Keep the two Marine Park ramps separate and detect loss of important qualifiers.
RAMPS = {
    "Sulphur Point - Marine Park four lane": ("tides", "length", "displacement"),
    "Sulphur Point - Marine Park six lane": ("tides", "length", "displacement"),
    "Pilot Bay ramp": ("tides", "parking"),
    "Whareroa": ("head room", "length", "displacement", "summer", "winter"),
    "Kulim Park": ("damaged",),
    "Fergusson Park": ("high tide", "length", "weight", "combined"),
    "6th Avenue": ("high tides",),
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def fold(name):
    return unicodedata.normalize("NFD", name.casefold()).replace("\u0304", "")


def parse(page):
    if (page.count("</html>") != 1 or "<span>Marine and boating</span></h1>" not in page
            or "\ufffd" in page or re.search(r"""rel=['"]next['"]|class="[^"]*pagin""", page, re.I)):
        raise ValueError("Missing or incomplete marine page")
    banner, = re.findall(r'<div class="warningMessage">(.*?)</div>\s*<h3>Boat ramps</h3>', page, re.S)
    section, = re.findall(r'<h3>Boat ramps</h3>(.*?)<h3><a id="pilotbay"', page, re.S)
    intro, listing = re.fullmatch(r"\s*<p>(.*?)</p>\s*<ul>(.*?)</ul>\s*", section, re.S).groups()
    policy = clean(intro)
    if "seven public boat ramps" not in policy or "charge" not in policy or "booking" not in policy:
        raise ValueError("Changed public ramp count or launch conditions")
    items = re.findall(r"<li>(.*?)</li>", listing, re.S)
    if (len(items) != len(RAMPS) or listing.count("<li") != len(items)
            or re.sub(r"<li>.*?</li>", "", listing, flags=re.S).strip()):
        raise ValueError("Incomplete or unexpected ramp list")
    result = []
    for item, (prefix, markers) in zip(items, RAMPS.items()):
        title, details = re.fullmatch(r"<strong>(.*?)</strong>(.*)", item, re.S).groups()
        label = clean(title)
        description = clean(details).removeprefix("-").strip()
        if not label.startswith(prefix) or not all(word in description.casefold() for word in markers):
            raise ValueError("Changed ramp name or missing qualifications")
        result.append(dict(ramp=label, description=description))

    pilot, = re.findall(r'<h3><a id="pilotbay"[^>]*></a>Pilot Bay boat ramp</h3>(.*?)<h4>', page, re.S)
    paragraphs = [clean(p) for p in re.findall(r"<p>(.*?)</p>", pilot, re.S) if clean(p)]
    # Retain the risk, return access and exclusion wording, excluding alert sign-up links.
    if (len(paragraphs) != 6 or "landslide" not in paragraphs[0] or "return" not in paragraphs[1]
            or "Maritime exclusion zone" not in paragraphs[-1] or "Mauao" not in paragraphs[-1]
            or "Pilot Bay" not in clean(banner) or page.count('class="warningMessage"') != 1):
        raise ValueError("Changed Pilot Bay warning or Mauao exclusion details")
    return result, policy, [clean(banner), paragraphs[0], paragraphs[1], paragraphs[-1]]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--ramp", help="part of the name or address")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = fold(args.ramp.strip()) if args.ramp is not None else ""
        if args.ramp is not None and not term:
            raise InputError("Supply a nonblank ramp name")
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.tauranga.govt.nz"}, timeout=15, max_bytes=1_000_000)
        rows, launch, notices = parse(page)
        selected = [r for r in rows if term in fold(r["ramp"])]
        if not selected:
            raise InputError("No matching council ramp label. Access unknown.")
        meta = provenance(URL, OWNER, licence=RIGHTS)
        meta.update(total=len(rows), matched=len(selected), paging_complete=True, launch_conditions=launch,
                    pilot_bay_and_mauao_notices=notices, timezone="Pacific/Auckland", note=NOTE)
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, AttributeError):
        return error_envelope(6, "Missing or changed ramp list or warning. Access unknown.", provenance(URL, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{RIGHTS}\n{meta['matched']} of {meta['total']} ramps · Pacific/Auckland · {NOTE}")
        print(meta["launch_conditions"])
        print("\nPilot Bay and Mauao notices")
        print(*meta["pilot_bay_and_mauao_notices"], sep="\n")
        for row in data["results"]:
            print(f"\n{row['ramp']}\n{row['description']}")
        print(f"{URL} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
