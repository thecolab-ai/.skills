#!/usr/bin/env python3
"""Look up how New Zealand residents feel about tourism: its benefits, its impacts and their say in it, by region."""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))

import nzfetch  # noqa: E402
import nztime  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

PAGE = "https://teic.mbie.govt.nz/teiccategories/datareleases/tss/"
DATA = "https://teic.mbie.govt.nz/teiccategories/datareleases/data/tss/"
HOSTS = {"teic.mbie.govt.nz"}
PUBLISHER = "Ministry of Business, Innovation and Employment (Tourism Sentiment Survey, delivered by Ipsos)"
COUNTRY = "All New Zealand"
AGREE = ("Strongly agree", "Agree", "Neither agree nor disagree", "Disagree", "Strongly disagree", "Don't know")
IMPACT = ("Very positive", "Positive", "Neither positive nor negative", "Negative", "Very negative", "Don't know")
YESNO = ("Yes", "No", "Don't know")
VISITORS = {"all": "Total", "domestic": "Domestic", "international": "International"}
TOPICS = {"community": "Community and everyday life in New Zealand", "culture": "New Zealand values and culture",
          "economy": "The New Zealand economy", "environment": "The natural environment in New Zealand"}
ENGAGEMENT = {  # source key: question as printed on the source page
    "tourism_engagement_sector_involvement": "Have you worked in, or with, the tourism sector (or business related to the tourism sector) in the past 12 months?",
    "tourism_engagement_awareness_channels": "Do you know where you can share any concerns you may have about tourism development in your region?",
    "tourism_engagement_feedback_opportunity": "Have you had the opportunity to share your views on how tourism development should balance community needs "
                                               "and visitor demand?",
    "tourism_engagement_interest": "Would you like to be more involved in tourism development decisions in your region?",
}
NOTE = ("Percent of people surveyed who live in the region named, giving each answer. These are opinions, not measured effects of tourism. "
        "Regional samples are smaller than the national one, so small differences may mean nothing.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text: str) -> str:
    text = "".join(c for c in unicodedata.normalize("NFKD", str(text).casefold()) if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", text.replace("'", "").replace("’", "")))


def number(value):
    """A published number, or None when the source has nothing usable there. Never turns a gap into 0."""
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 100 else None


def pick(query: str, names, what: str) -> str:
    """The one name meant by `query`: an exact name first, then the only name holding all its words."""
    names, wanted = list(names), plain(query)
    found = [n for n in names if plain(n) == wanted] or [
        n for n in names if wanted and all(word in plain(n).split() for word in wanted.split())]
    if len(found) != 1:
        problem = f"{query!r} matches several {what}" if found else f"no {what} matches {query!r}"
        raise InputError(f"{problem}; choose from: {'; '.join(found or names)}")
    return found[0]


def good_rows(rows, key: str, meta: dict, where: str) -> list[dict]:
    """Rows that can be used. An odd one is counted and named in meta, and the rest still answer."""
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{where} is no longer a list of rows")
    good = [r for r in rows if isinstance(r, dict) and isinstance(r.get(key), str) and r[key].strip()]
    if not good:
        raise ValueError(f"no row of {where} has a {key}")
    if len(good) != len(rows):
        partial(meta, f"{len(rows) - len(good)} unreadable row(s) skipped in {where}")
    return good


def partial(meta: dict, why: str) -> None:
    meta["partial"] = True
    if why not in meta.setdefault("not_available", []):
        meta["not_available"].append(why)


def section(data, *path):
    """Step into nested data; a missing level means the file changed."""
    for step in path:
        if not isinstance(data, dict) or not isinstance(data.get(step), (dict, list)) or not data[step]:
            raise ValueError(f"the source file no longer has {' > '.join(map(str, path))}")
        data = data[step]
    return data


def month(value: str) -> str:
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", value):
        raise argparse.ArgumentTypeError(f"{value!r} is not a month like 2026-09")
    return value


def build_parser() -> argparse.ArgumentParser:
    root = Parser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True, parser_class=Parser)
    for name, text in (("benefits", "do residents agree tourism benefits New Zealand, or their own region"),
                       ("impacts", "how residents rate tourism's impact on community, culture, economy and environment"),
                       ("engagement", "do residents work in tourism, have a say in it, or want one")):
        command = commands.add_parser(name, help=text)
        command.add_argument("region", nargs="?", default=COUNTRY, help=f'where the people surveyed live, or "all" to compare (default {COUNTRY})')
        if name == "benefits":
            command.add_argument("--to", choices=("region", "new-zealand"), default="region", help="who benefits: their own region (default) or New Zealand")
        if name != "engagement":
            command.add_argument("--visitors", choices=VISITORS if name == "benefits" else ("domestic", "international"),
                                 help="kind of tourism asked about (default: every kind)")
        if name == "impacts":
            command.add_argument("--topic", choices=TOPICS, help="one topic (default: all four)")
        command.add_argument("--wave", type=month, help="survey wave, YYYY-MM (default: newest)")
        command.add_argument("--all-waves", action="store_true")
        command.add_argument("--json", action="store_true")
    return root


def load(name: str) -> tuple[dict, dict]:
    url = DATA + name
    payload = nzfetch.fetch_json(url, timeout=60, allowed_hosts=HOSTS, same_page=True)
    if not (isinstance(payload, list) and len(payload) == 2 and all(isinstance(part, dict) for part in payload)):
        raise ValueError(f"{name} is no longer a description followed by data")
    meta = {**provenance(url, PUBLISHER), "source_page": PAGE}
    if payload[0].get("publishingDate"):
        meta["published"] = str(payload[0]["publishingDate"])[:10]
    if payload[0].get("license"):
        meta["licence"] = str(payload[0]["license"])
    return section(payload[1], "data"), meta


def wave_name(key: str) -> str:
    year = int(key[:4])
    return {"03": f"Summer {year - 1}/{year % 100:02}", "09": f"Winter {year}"}.get(key[5:7], key)


def choose_waves(args, data: dict, meta: dict) -> list[str]:
    waves = sorted(k for k in data if re.fullmatch(r"\d{4}-(03-31|09-30)", k) and k <= nztime.now().date().isoformat())
    for key in data.keys() - set(waves):
        partial(meta, f"invalid or future wave {key!r} skipped")
    if not waves:
        raise ValueError("the survey file has no waves")
    meta.update(latest_data=waves[-1], note=NOTE)
    age = (nztime.now().date() - date.fromisoformat(waves[-1])).days
    if age > 330:
        meta.setdefault("warnings", []).append(f"STALE: the newest wave is {waves[-1]}, {age} days ago.")
    if args.wave and args.all_waves:
        raise InputError("give --wave or --all-waves, not both")
    if args.all_waves:
        return waves
    chosen = [w for w in waves if w[:7] == args.wave] if args.wave else waves[-1:]
    if not chosen:
        raise InputError(f"no survey wave in {args.wave}; published: {', '.join(w[:7] for w in waves)}")
    return chosen


def answers(row: dict, scale: tuple, meta: dict, where: str) -> dict:
    if scale is YESNO and "Don't know" not in row:
        scale = scale[:2]  # the source gives no row when nobody in the region answered "Don't know"
    out = {answer: number(row.get(answer)) for answer in scale}
    if missing := [a for a, v in out.items() if v is None]:
        partial(meta, f"{where}: no figure for {', '.join(missing)}")
    elif abs(sum(out.values()) - 100) > 0.31:
        partial(meta, f"{where}: published percentages do not total 100% within rounding")
    return out


def ask(args, data: dict, meta: dict, blocks) -> list[dict]:
    """`blocks(data, wave)` yields (labels, {region: answers row}, scale); returns the rows for the region asked for."""
    found = []
    for wave in choose_waves(args, data, meta):
        if not isinstance(data[wave], dict) or not data[wave]:
            partial(meta, f"{wave}: missing survey data")
            continue
        found.extend((wave, labels, regions, scale) for labels, regions, scale in blocks(data[wave], wave, meta))
    names = list(dict.fromkeys(r for _, _, regions, _ in found for r in regions))
    if not names:
        raise ValueError("; ".join(meta.get("not_available", [])) or "the survey file has no regions")
    wanted = {"new zealand": COUNTRY, "nz": COUNTRY, "national": COUNTRY, "manawatu": "Manawatū-Whanganui"}.get(plain(args.region), args.region)
    chosen = sorted(names, key=plain) if plain(wanted) == "all" else [pick(re.sub(r"(?i)\s+region$", "", wanted), names, "region")]
    out = []
    for region in chosen:
        for wave, labels, regions, scale in found:
            where = f"{region}, {wave}, {labels.get('visitors') or labels['question'][:40]}"
            if region not in regions:
                partial(meta, f"{where}: not published")
                continue
            out.append({"wave": wave, "wave_name": wave_name(wave), "residents_of": region, **labels,
                        "percent": answers(regions[region], scale, meta, where)})
    if not out:
        raise ValueError("; ".join(meta["not_available"]))
    return out


def by_region(rows, meta: dict, where: str) -> dict[str, dict]:
    """{region: row}. A block that cannot be read is named as missing, so the others still answer."""
    try:
        return {r["Category"]: r for r in good_rows(rows, "Category", meta, where)}
    except ValueError as exc:
        partial(meta, str(exc))
        return {}


def benefits(args) -> tuple[list[dict], dict]:
    own = args.to == "region"
    data, meta = load("regional_benefits.json" if own else "tourism_benefits.json")
    kinds = [VISITORS[args.visitors]] if args.visitors else list(VISITORS.values())

    def blocks(wave_data, wave, meta):
        if own:  # visitor type > rows per region
            tables = {k: by_region(wave_data.get(k), meta, f"{k} benefits, {wave}") for k in kinds}
        else:  # region > rows per visitor type
            tables = {k: {} for k in kinds}
            for region, rows in wave_data.items():
                for kind, row in by_region(rows, meta, f"benefits, {region}, {wave}").items():
                    if kind in tables:
                        tables[kind][region] = row
        for kind, regions in tables.items():
            label = {"Total": "overall"}.get(kind, kind.lower())
            question = (f"How much do you agree or disagree that {label} tourism benefits your region?" if own
                        else f"How much do you agree or disagree that {label} tourism benefits New Zealand?")
            yield {"question": question, "visitors": label}, regions, AGREE

    return ask(args, data, meta, blocks), meta


def impacts(args) -> tuple[list[dict], dict]:
    data, meta = load("tourism_impact.json")
    kinds = [VISITORS[args.visitors]] if args.visitors else ["Domestic", "International"]
    topics = [TOPICS[args.topic]] if args.topic else list(TOPICS.values())

    def blocks(wave_data, wave, meta):
        for kind in kinds:
            for topic in topics:
                label, block = kind.lower(), wave_data.get(kind)
                regions = by_region(block.get(topic) if isinstance(block, dict) else None, meta, f"{kind} impact on {topic}, {wave}")
                yield {"question": f"Now, thinking about {label} visitors only, what impacts would you say {label} tourism in New Zealand has had on… "
                                   f"{topic[0].lower() + topic[1:] if not topic.startswith('New') else topic}?",
                       "visitors": label, "topic": topic}, regions, IMPACT

    return ask(args, data, meta, blocks), meta


def engagement(args) -> tuple[list[dict], dict]:
    data, meta = load("tourism_engagement.json")

    def blocks(wave_data, wave, meta):
        for key, question in ENGAGEMENT.items():
            regions = {}
            for region, questions in wave_data.items():
                rows = by_region(questions.get(key) if isinstance(questions, dict) else None, meta, f"{question[:40]}..., {region}, {wave}")
                if rows:
                    regions[region] = {answer: row.get("Value") for answer, row in rows.items()}
            yield {"question": question}, regions, YESNO

    return ask(args, data, meta, blocks), meta


COMMANDS = {"benefits": benefits, "impacts": impacts, "engagement": engagement}


def show(rows: list[dict], meta: dict) -> None:
    heading = None
    for row in rows:
        if heading != (row["residents_of"], row["wave"]):
            heading = (row["residents_of"], row["wave"])
            print(f"{row['residents_of']} residents, {row['wave_name']} wave ({row['wave']})")
        print(f"  {row['question']}")
        print("    " + ", ".join(f"{answer} {'not published' if value is None else f'{value:.1f}%'}" for answer, value in row["percent"].items()))
    for line in meta.get("warnings", []):
        print(line)
    if meta.get("partial"):
        print("PARTIAL: " + "; ".join(meta["not_available"]))
    print(f"\n{meta['note']}\nSource: {PUBLISHER}, {PAGE}; {meta.get('licence') or 'licence not stated'}\nFile: {meta['source_url']}; data to {meta['latest_data']}; "
          f"published {meta.get('published', 'date not stated')}; retrieved {meta['retrieved_at']}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    retry_after = None
    try:
        args = build_parser().parse_args(argv)
        if any(isinstance(value, str) and not value.strip() for value in vars(args).values()):
            raise InputError("an argument was given an empty value: give a value or leave it out")
        rows, meta = COMMANDS[args.command](args)
        meta["returned"] = len(rows)
        if args.json:
            print(json.dumps(result_envelope(rows, meta), indent=2, ensure_ascii=False))
        else:
            show(rows, meta)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.RateLimited as exc:
        code, message, retry_after = 4, f"network error: rate limited: {exc}", exc.retry_after
    except nzfetch.Blocked as exc:
        code, message = 4, f"network error: blocked: {exc}"
    except nzfetch.UnexpectedReply as exc:
        code, message = 6, f"source schema changed: {exc}"
    except nzfetch.FetchError as exc:
        code, message = (6, f"source schema changed: {exc}") if exc.status in (404, 410) else (5, f"network error: {exc}")
        retry_after = exc.retry_after
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        code, message = 6, f"source schema changed: {exc}"
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(PAGE, PUBLISHER), retry_after=retry_after),
                         indent=2, ensure_ascii=False))
    else:
        print(f"nz-tourism-sentiment: {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
