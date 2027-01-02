"""Find and read the CSV files linked from a Public Service Commission data page, and match names in them."""
from __future__ import annotations

import csv
import html
import io
import re
import unicodedata

HOST = "www.publicservice.govt.nz"
SITE = "https://www.publicservice.govt.nz"


class Changed(ValueError):
    pass


class NoMatch(ValueError):
    pass


def fold(text: str) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))
    return " ".join(re.findall(r"[^\W_]+", plain.replace("'", "").replace("’", "")))


def choose(query: str, names: list[str], what: str) -> str:
    """The one name meant: exact, then whole words, then part of a name."""
    wanted = fold(query)
    if not wanted:
        raise NoMatch(f"give a {what}")
    folded = {name: fold(name) for name in names}
    for test in (lambda n: n == wanted, lambda n: f" {wanted} " in f" {n} ", lambda n: wanted in n):
        found = [name for name, plain in folded.items() if test(plain)]
        if len(found) == 1:
            return found[0]
        if found:
            raise NoMatch(f"{what} {query!r} matches more than one: {'; '.join(found)}")
    raise NoMatch(f"{what} {query!r} is not in the source, which has: {'; '.join(names)}")


def link(page: str, name: str) -> str:
    """The address of the one file on the page whose name fits. The folder changes with each release."""
    found = {html.unescape(a) for a in re.findall(r'href="([^"]+)"', page)}
    fits = sorted(a for a in found if re.fullmatch(name, a.split("?")[0].rsplit("/", 1)[-1], re.I))
    if len(fits) != 1:
        raise Changed(f"the page has {len(fits)} links to a file named like {name}, not one")
    if fits[0].startswith("/"):
        return SITE + fits[0]
    if not fits[0].startswith(SITE + "/"):
        raise Changed(f"the file link goes to another site: {fits[0]}")
    return fits[0]


def table(body: bytes, *columns: str) -> list[dict]:
    """The rows of a CSV. Files in one folder use different encodings."""
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = body.decode("cp1252", "replace")
    reader = csv.DictReader(io.StringIO(text, newline=""))
    missing = [c for c in columns if c not in (reader.fieldnames or [])]
    if missing:
        raise Changed(f"a workforce file is missing columns: {', '.join(missing)}")
    rows = [{k.strip(): (v or "").strip() for k, v in row.items() if k} for row in reader]
    if not rows:
        raise Changed("a workforce file has no rows")
    return rows


def number(text: str) -> float | int | None:
    """A plain number, or None when it is not one."""
    if not re.fullmatch(r"-?\d[\d,]*(\.\d+)?(e-?\d+)?", text, re.I):
        return None
    value = float(text.replace(",", ""))
    return int(value) if value.is_integer() else value
