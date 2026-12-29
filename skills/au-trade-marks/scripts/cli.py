#!/usr/bin/env python3
"""Read one Australian trade mark by its national number."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

SOURCE = "https://search.ipaustralia.gov.au/trademarks/search"
OWNER = "IP Australia"
PAGING = re.compile(r"""\srel\s*=\s*(?:["'][^"'<>]*\s|["']?)next(?=[\s"'/>])|[?&]page=\d""", re.I)
WARNING = ("Recorded Australian details only. Currency and legal effect unknown. "
           "Restoration or proceedings can affect status. Excludes ownership, endorsements, "
           "oppositions, history and overseas specifications.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def parse(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("number", help="Australian trade mark number")
    parser.add_argument("--class", dest="class_no", type=int, help="only show goods and services for this class")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    # Normalise the label only. Never collapse a range or a signed number into an ID.
    match = re.fullmatch(r"([^0-9]*?)([1-9][0-9]{0,7}|[1-9][0-9]{0,2}([, ])[0-9]{3}(?:\3[0-9]{3})?)",
                         " ".join(args.number.split()))
    if not match:
        raise InvalidInput("Use the Australian mark number in digits without leading zeros")
    prefix = match[1].strip().removesuffix("#").strip()
    if re.search(r"[-\u2010-\u2015\u2212]$", prefix):
        raise InvalidInput("Use an unsigned Australian trade mark number")
    if prefix and not re.fullmatch(r"(?:au |australian )?(?:trade ?mark|tm)(?: (?:no\.?|number))?|au|no\.?",
                                  plain(prefix)):
        raise InvalidInput("Unrecognised Australian trade mark number label")
    args.number = match[2].replace(",", "").replace(" ", "")
    if len(args.number) > 8:
        raise InvalidInput("Australian mark number too long")
    if args.class_no is not None and not 1 <= args.class_no <= 45:
        raise InvalidInput("Class must be in 1–45")
    return args


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", text)).split())


def single(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1:
        raise ValueError("missing or duplicate record section")
    return matches[0]


def fields(text, allow_empty=False, allow_blank=False):
    pair = re.compile(r"<dt\b[^>]*>(.*?)</dt>\s*<dd\b[^>]*>(.*?)</dd>", re.S)
    pairs = pair.findall(text)
    if (allow_empty or allow_blank) and clean(pair.sub("", text)):
        raise ValueError("unparsed date or goods content")
    if (not allow_empty and not pairs) or len(pairs) != text.count("<dt") or len(pairs) != text.count("<dd"):
        raise ValueError("incomplete field list")
    result = {}
    for key, raw in pairs:
        if re.search(r"<(?:del|s|strike)\b|<[^>]*\bline-through\b", key + raw, re.I):
            raise ValueError("withdrawn trade mark text")
        key, value = clean(key), clean(raw)
        if not key or key in result or "\ufffd" in value or "{{" in value:
            raise ValueError("missing, unreadable or duplicate field")
        if not value:
            if not allow_blank:
                raise ValueError("missing, unreadable or duplicate field")
            value = None
        result[key] = value
    return result


def read_record(page, args, today):
    page = visible_html(page)
    if page.count("</html>") != 1 or "goods-service-container" not in page or PAGING.search(page):
        raise ValueError("incomplete or paged trade mark page")
    summary = fields(single(r'<dl class="list-of-definition list-up-down tm-numbers">(.*?)'
                            r'<div class="[^"]*word-image-container">', page))
    if summary["Number"] != args.number:
        raise ValueError("wrong Australian number")
    status = summary["Status"].removeprefix("●").strip()
    if not status:
        raise ValueError("missing status")
    dates = fields(single(r'<dl class="list-of-definition dates">(.*?)</dl>', page), allow_empty=True)
    dates = {key: datetime.strptime(value, "%d %b %Y").date().isoformat() for key, value in dates.items()}
    if dates.get("Filing") and dates["Filing"] > (today + timedelta(days=1)).isoformat():
        raise ValueError("future filing date")
    label, = (summary[k] for k in ("Class", "Classes") if k in summary)
    classes = [int(value.strip()) for value in label.split(",")]
    if len(set(classes)) != len(classes) or any(not 1 <= n <= 45 for n in classes):
        raise ValueError("invalid or duplicate class numbers")
    # Convention details may repeat a class with a different specification.
    # Only the Australian goods lists have a matching gs_class anchor.
    panels = re.findall(r'<a id="gs_class_([0-9]+)"[^>]*>(?:(?!</?a\b).)*</a>\s*'
                        r'<dl class="list-of-definition goods-service">(.*?)</dl>', page, re.S)
    if sorted(int(n) for n, _ in panels) != sorted(classes) or len(panels) != page.count('id="gs_class_'):
        raise ValueError("incomplete or inconsistent goods and services")
    goods, skipped = [], []
    for n, panel in panels:
        try:
            items = fields(panel, allow_blank=True)
            if list(items) != [f"Class {n}:"]:
                raise ValueError("mismatched goods heading")
        except ValueError:
            skipped.append(int(n))
            continue
        if args.class_no is None or int(n) == args.class_no:
            goods.append({"class_number": int(n), "description": items[f"Class {n}:"]})
    if args.class_no is not None and args.class_no not in classes:
        raise InvalidInput(f"Class {args.class_no} is absent from the published classes {classes}")
    if not goods:
        raise ValueError(f"Cannot verify goods for classes {skipped}")
    return dict(number=args.number, international_number=summary.get("IR number"), words=summary.get("Words"),
                image_description=summary.get("Image description"),
                kind=summary["Kind"], recorded_status=status, priority=summary.get("Priority date"),
                dates=dates, classes=classes, goods_and_services=goods), skipped


def run(argv):
    url = SOURCE

    def fail(code, message, exc=None):
        return error_envelope(code, message, provenance(url, OWNER),
                              retry_after=getattr(exc, "retry_after", None))

    try:
        args = parse(argv)
        url += "/view/" + args.number
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"search.ipaustralia.gov.au"}, timeout=20,
                                            max_bytes=2_000_000)
        if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
            raise ValueError("Redirect changed the requested trade mark number")
        text = raw.decode("utf-8", "replace")
        row, skipped = read_record(text, args, datetime.now(timezone.utc).date())
        meta = provenance(url, OWNER)
        meta.update(total=1, returned=1, paging_finished=True, classes_total=len(row["classes"]),
                    classes_returned=len(row["goods_and_services"]), class_filter=args.class_no,
                    partial=len(row["goods_and_services"]) < len(row["classes"]),
                    filing_date=row["dates"].get("Filing"), page_updated=None, warning=WARNING,
                    skipped_count=len(skipped), skipped_classes=skipped)
        if skipped:
            meta["warning"] += f" Skipped {len(skipped)} unreadable class description(s) for {skipped}."
        return result_envelope([row], meta)
    except InvalidInput as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc)
    except nzfetch.UnexpectedReply as exc:
        if exc.status == 404 and not exc.limited:
            return fail(2, "Trade mark page not found. Status unknown.")
        return fail(6, str(exc), exc)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc)
    except (ValueError, KeyError) as exc:
        return fail(6, f"Cannot verify trade mark page: {exc}")


def main(argv):
    payload = run(argv)
    error = payload.get("error")
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta, row = payload["meta"], payload["results"][0]
        print(f"{OWNER} · {row['number']} · {row['words'] or 'words unknown'} · {row['kind']}")
        if row["image_description"]:
            print("Image description", row["image_description"])
        print(f"{row['recorded_status']} · priority {row['priority'] or 'unknown'}")
        if row["international_number"]:
            print("IR number", row["international_number"])
        print(" · ".join(f"{key} {value}" for key, value in row["dates"].items()) or "Dates unknown")
        print(f"Classes {row['classes']} · descriptions {meta['classes_returned']} of {meta['classes_total']}")
        for item in row["goods_and_services"]:
            print(f"Class {item['class_number']} · {item['description'] or 'unknown'}")
        print(f"{meta['warning']}\nPage update unknown · retrieved {meta['retrieved_at']}\n{meta['source_url']}")
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
