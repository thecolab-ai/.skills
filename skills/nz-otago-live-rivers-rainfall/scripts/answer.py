"""Command-line plumbing for this skill: typed errors, the JSON envelope, input checks and text output."""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402


class Invalid(ValueError):
    """The question cannot be asked of this source (exit 2)."""


class Changed(ValueError):
    """The source answered in a form this skill does not recognise (exit 6)."""


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)

    def error(self, message):
        raise Invalid(message)


def need(ok, message):
    if not ok:
        raise Changed(message)


def fold(text):
    """Compare names without case, macrons, curly quotes or extra spaces."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", str(text)) if not unicodedata.combining(c))
    return " ".join(plain.replace("\u2019", "'").replace("\u2018", "'").replace("\u200b", "").casefold().split())


def day(text):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        raise argparse.ArgumentTypeError(f"{text!r} is not a date in YYYY-MM-DD form")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a real date") from None


def positive(text):
    if not re.fullmatch(r"[1-9][0-9]{0,5}", text):
        raise argparse.ArgumentTypeError(f"{text!r} is not a whole number above zero")
    return int(text)


def choose(wanted, names, label):
    """The source's own names that match: an exact name wins, otherwise every name containing the text."""
    names = sorted({name for name in names if name}, key=fold)
    exact = [name for name in names if fold(name) == fold(wanted)]
    found = exact or [name for name in names if fold(wanted) in fold(name)]
    if not found:
        if len(names) > 40:
            near = difflib.get_close_matches(fold(wanted), [fold(name) for name in names], n=8, cutoff=0.45)
            close = [name for name in names if fold(name) in near]
            raise Invalid(f"{label} {wanted!r} is not among the {len(names)} in this source."
                          + (f" Closest: {'; '.join(close)}." if close else "") + " Leave the filter out to list them all.")
        raise Invalid(f"{label} {wanted!r} is not in this source. It has: {'; '.join(names)}")
    return found


def page(rows, limit):
    """The first `limit` rows and the counts that show whether anything was left out."""
    shown = rows[:limit] if limit else rows
    return shown, {"matched": len(rows), "returned": len(shown), "truncated": len(shown) < len(rows)}


def skips(skipped):
    """Records that could not be read, always declared. `skipped` holds {"record", "reason"} entries."""
    return {"partial": bool(skipped), "skipped_count": len(skipped), "skipped": skipped}


def answer(argv, parser, work, source):
    """Run one question. `source` holds source_url, publisher and licence."""
    meta = provenance(**source)
    try:
        args = cli_args.parse(parser, argv)
        rows, extra = work(args)
        facts = {key: extra.pop(key, source.get(key)) for key in ("source_url", "publisher", "licence")}
        meta = provenance(**facts, latest_data=extra.pop("latest_data", None), retrieved_at=extra.pop("retrieved_at", None))
        meta.update(extra)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, f"The source no longer answers at this address: {exc}", meta, retry_after=exc.retry_after)
    except nzfetch.FetchError as exc:
        blocked = isinstance(exc, nzfetch.Blocked)
        return error_envelope(4 if blocked else 5, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else f"unexpected structure ({type(exc).__name__}: {exc})"
        return error_envelope(6, f"The source has changed or is incomplete: {reason}", meta)


def main(argv, parser, work, line, source):
    data = answer(argv, parser, work, source)
    if "--json" in argv:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return data.get("error", {}).get("code", 0)
    if "error" in data:
        print(f"error: {data['error']['message']}", file=sys.stderr)
        if "retry_after" in data["error"]:
            print(f"retry after: {data['error']['retry_after']}", file=sys.stderr)
        return data["error"]["code"]
    meta = data["meta"]
    for row in data["results"]:
        print(line(row))
    if not data["results"]:
        print("No matching record in this source.")
    if meta.get("truncated"):
        print(f"Showing {meta['returned']} of {meta['matched']} matches. Raise --limit for more.")
    if meta.get("partial"):
        print(f"PARTIAL: {meta['skipped_count']} record(s) could not be read:")
        for item in meta["skipped"]:
            print(f"  {item['record']}: {item['reason']}")
    for note in meta.get("notes", []):
        print(f"Note: {note}")
    if meta.get("latest_data"):
        print(f"Latest data: {meta['latest_data']}")
    print(f"Source: {meta['source_url']} ({meta['publisher']}), retrieved {meta['retrieved_at']}")
    if meta.get("licence"):
        print(f"Terms: {meta['licence']}")
    return 0
