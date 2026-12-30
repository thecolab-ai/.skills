#!/usr/bin/env python3
"""Read the dated NZ My Food Bag menu previews for personal use."""
import unicodedata
import argparse
from collections import Counter
from datetime import date, datetime, time
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

HOST = "www.myfoodbag.co.nz"
BASE = "https://" + HOST
PAGE = BASE + "/on-the-menu"
LAYOUT = BASE + "/page-data/on-the-menu/page-data.json"
QUERY = "3593756770"
PRODUCTS = BASE + "/page-data/sq/d/" + QUERY + ".json"
BAGS = {"my-food-bag": "My Food Bag", "veggie": "My Vegan & Veggie Bag",
        "gluten-free": "My Gluten Free Bag", "gourmet": "My Gourmet Bag",
        "bargain-box": "Bargain Box"}
TERMS = "© My Food Bag Ltd. Personal use only. No redistribution."
NOTE = ("NZ public menu previews only. No confirmed delivery, availability, dietary suitability "
        "or cooking times beyond any wording in the names. Default choices and surcharge values "
        "are for this preview product. Surcharge basis unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def visible_days(page, title):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if ('</html>' not in page or '\ufffd' in page or PRODUCTS.removeprefix(BASE) not in page
            or re.search(r"""\brel\s*=\s*['"]?next\b|>Load more<""", page, re.I)):
        raise ValueError("Incomplete or changed menu page")
    # Gourmet has an extra empty h1 before its date tabs.
    parts = re.split(r'<h1\b[^>]*>(.*?)</h1>', page, flags=re.S)
    groups = {}
    heading = None
    for raw, section in zip(parts[1::2], parts[2::2]):
        heading = html.unescape(raw).strip() or heading
        days = re.findall(r'data-test="RecipeWeekSelector-tab-text">([^<]+)</span>', section)
        if days:
            if (not heading or heading in groups or len(days) != len(set(days))
                    or section.count('RecipeWeekSelector-tab-') != 2 * len(days)):
                raise ValueError("Ambiguous menu dates")
            groups[heading] = days
    if title not in groups:
        raise ValueError("Missing menu week selector")
    return groups[title]


def product(layout, data, title):
    if layout["path"] != "/on-the-menu" or QUERY not in layout["staticQueryHashes"]:
        raise ValueError("Menu data reference changed")
    sections = layout["result"]["data"]["contentfulLandingPage"]["pageSections"]
    section, = [s for s in sections if s.get("title") == title]
    carousel, = section["content"]
    if carousel["__typename"] != "ContentfulRecipeCarousel" or not carousel["sku"]:
        raise ValueError("Missing menu product code")
    products = [e["node"] for e in data["data"]["allProductDb"]["edges"]]
    selected, = [p for p in products if p["sku"] == carousel["sku"]]
    return selected


def readable_name(name):
    return isinstance(name, str) and name.strip() and not re.search(r"[\ufffd\ud800-\udfff]", name)


def meals_for_week(recipes, week, skipped):
    ids = Counter(r["rid"] for r in recipes if isinstance(r, dict) and type(r.get("rid")) is int)
    rows = []
    for position, item in enumerate(recipes, 1):
        item = item if isinstance(item, dict) else {}
        name, rid = item.get("name"), item.get("rid")
        name = name.strip() if readable_name(name) else ""
        if type(rid) is not int or ids[rid] != 1 or not name:
            skipped.append(dict(week=week, position=position, meal=name or None,
                                rid=rid if type(rid) is int else None))
            continue
        row = dict(week=week, meal=name)
        if isinstance(item.get("isDefaultChoice"), bool):
            row["is_default_choice"] = item["isDefaultChoice"]
        amount = item.get("surcharge")
        if type(amount) in (float, int) and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", str(amount)):
            row["surcharge"] = amount
        rows.append(row)
    return rows


def menu(product, days, today):
    skipped = []
    label = product["name"]
    if not readable_name(label):
        raise ValueError("Missing bag name")
    menus, seen = {}, {}
    for group in product["recipeCollections"]:
        if group["productName"] != label:
            raise ValueError("Bag and recipe collection disagree")
        for week in group["collections"]:
            day = week["day"]
            if day not in days:  # Older weeks can remain in the data after their tabs disappear.
                continue
            stamp = datetime.fromisoformat(week["date"])
            when = stamp.date()
            if (stamp.time() != time.min
                    or (stamp.tzinfo and stamp.astimezone(nztime.NZ).utcoffset() != stamp.utcoffset())
                    or day != f"{when:%A} {when.day} {when:%b}"
                    or (when - today).days > 35):
                raise ValueError("Distant, ambiguous or inconsistent menu week")
            recipes = week["recipes"]
            if (not isinstance(recipes, list) or not recipes and
                    (set(week) - {"id", "day", "date", "recipes"} or week.get("error"))):
                raise ValueError("Missing weekly meals")
            key = when.isoformat()
            if day in seen:
                if seen[day] != (key, recipes):
                    raise ValueError("Conflicting copies of a menu week")
                continue
            seen[day] = (key, recipes)
            menus[day] = (key, meals_for_week(recipes, key, skipped))
    if set(menus) != set(days):
        raise ValueError("Missing data for a visible week")
    return dict(menus[day] for day in days), skipped


def fetch(title):
    options = dict(allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)

    def read(url, as_json=False):
        accept = "application/json,*/*" if as_json else "*/*"
        raw, _, final = nzfetch.fetch_bytes(url, accept=accept, expect_json=as_json, **options)
        if final.partition("#")[0].removesuffix("/") != url:
            raise ValueError("Unexpected menu redirect")
        # Isolate damaged recipe names while keeping the page and SKU layout strict.
        return raw.decode("utf-8-sig", "replace" if url == PRODUCTS else "strict")

    days = visible_days(read(PAGE), title)
    layout = json.loads(read(LAYOUT, True))
    bag = product(layout, json.loads(read(PRODUCTS, True)), title)
    weeks, skipped = menu(bag, days, nztime.now().date())
    return bag["name"], weeks, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("bag", choices=BAGS)
    parser.add_argument("--week", help="exact NZ menu date YYYY-MM-DD")
    parser.add_argument("--search", help="part of a meal name")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(PAGE, "My Food Bag Ltd", licence=TERMS)

    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        if args.search is not None and not term:
            raise InputError("Supply a non-empty meal name")
        if args.week is not None:
            try:
                if date.fromisoformat(args.week).isoformat() != args.week:
                    raise ValueError
            except ValueError:
                raise InputError("Use a valid YYYY-MM-DD week label")
        title = BAGS[args.bag]
        product_name, weeks, skipped = fetch(title)
        if args.week is not None and args.week not in weeks:
            raise InputError("Choose a displayed menu date: " + ", ".join(weeks))
        rows = [row for day, meals in weeks.items() for row in meals
                if (not args.week or args.week == day) and term in plain(row["meal"])]
        empty = [day for day, meals in weeks.items() if not meals]
        uncertain = set(empty) | {s["week"] for s in skipped}
        selected = {args.week} if args.week else set(weeks)
        verified_empty = selected <= set(empty) and not any(s["week"] in selected for s in skipped)
        if not rows and not verified_empty:
            if uncertain and (not args.week or args.week in uncertain):
                raise ValueError("Missing or unreadable meals for " + ", ".join(sorted(uncertain)))
            raise InputError("No matching meal in the selected menu")
        past = [day for day in weeks if day < nztime.now().date().isoformat()]
        counts = {k: len(v) for k, v in weeks.items()}
        info = dict(meta(), menu=title, product=product_name, sources=[PAGE, LAYOUT, PRODUCTS],
                    week_counts=counts, listed=sum(counts.values()), total=len(rows), paging_complete=True,
                    latest_data=max(weeks), updated_at=None, timezone="Pacific/Auckland", note=NOTE + (" Past menu dates still displayed: " + ", ".join(past) if past else ""))
        info.update(skipped=skipped, skipped_count=len(skipped), partial=bool(uncertain))
        if skipped:
            info["note"] += f" Skipped {len(skipped)} incomplete or duplicate meals."
        blank = [day for day in empty if not any(s["week"] == day for s in skipped)]
        if blank:
            info["note"] += " No meals listed for " + ", ".join(blank) + ". Offerings unknown."
        return result_envelope(rows, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return error_envelope(6, f"Unable to verify weekly menu: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], PAGE, file=sys.stderr)
    else:
        info = data["meta"]
        print(TERMS, info["menu"], info["product"], sep=" | ")
        print(f"{info['total']} of {info['listed']} entries across displayed weeks (Pacific/Auckland)")
        print("Week counts", info["week_counts"], "Page update unknown.")
        print(info["note"])
        for entry in info["skipped"]:
            print("Skipped", entry["week"], "position", entry["position"], entry["meal"] or entry["rid"])
        for row in data["results"]:
            labels = []
            if "is_default_choice" in row:
                labels.append("default" if row["is_default_choice"] else "alternative")
            if "surcharge" in row:
                labels.append(f"surcharge {row['surcharge']}")
            print(row["week"], row["meal"], *labels, sep=" — ")
        print(PAGE, "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
