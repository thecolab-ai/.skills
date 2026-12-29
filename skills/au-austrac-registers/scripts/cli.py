#!/usr/bin/env python3
"""Read one search page from AUSTRAC's public remittance or VASP register."""
import argparse
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://online.apps.austrac.gov.au/"
REGISTERS = {"remittance": ROOT + "rsr/", "vasp": ROOT + "vaspr/"}
SIZE = 20
CAP = 200
LICENCE = "© AUSTRAC for the Commonwealth of Australia 2026. CC BY 4.0 excludes third-party material."
WARNING = "No source date. Currency unknown. Search results may be capped. No assurance of identity or safety."


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def label(value):
    if not isinstance(value, str) or "\ufffd" in value or any(ord(c) < 32 for c in value):
        raise ValueError("Malformed text")
    return value.strip()


def search_term(query):
    # The register refuses some Unicode punctuation. Keep significant name
    # separators (e.g. a hyphen in a trading name) in their ASCII form.
    term = "".join(c for c in unicodedata.normalize("NFD", query)
                   if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    term = re.sub("[‐‑‒–—―−]", "-", term)
    term = re.sub("[‘’ʻʼ]", "'", term)
    if len(term) >= 2 and (term[0], term[-1]) in (("“", "”"), ('"', '"'), ("'", "'")):
        term = term[1:-1].strip()
    number = re.fullmatch(r"(?:(ABN|ACN|ARBN)[: ]+)?([\d .-]+)", term, re.I)
    kind = None
    if number:
        kind, digits = number.groups()
        term = re.sub(r"[ .-]", "", digits)
        widths = {"ABN": (11,), "ACN": (9,), "ARBN": (9,)}
        if not term.isascii() or len(term) not in widths.get((kind or "").upper(), (9, 11)):
            raise Invalid("Use 9 digits for ACN or ARBN, 11 for ABN")
    if not 3 <= len(term) <= 200 or not any(c.isalnum() for c in term):
        raise Invalid("Enter 3 to 200 characters of the registered name or the full number")
    return term, kind.lower() if kind else None


def record(item):
    if not isinstance(item, dict):
        raise ValueError("Malformed register row")
    name = label(item.get("legalName"))
    aliases = item.get("tradingNames")
    if not name or not isinstance(aliases, list):
        raise ValueError("Missing legal or trading names")
    names = (label(v) for v in aliases if v is not None)
    row = dict(legal_name=name, trading_names=list(dict.fromkeys(v for v in names if v)))
    for key, width in (("abn", 11), ("acn", 9), ("arbn", 9)):
        value = item[key]
        if value is not None and value != "":
            value = label(value)
            if not re.fullmatch(r"[0-9]{%d}" % width, value):
                raise ValueError(f"Malformed {key}")
        row[key] = value or None
    conditions = item["conditions"]
    if conditions is not None and not isinstance(conditions, list):
        raise ValueError("Changed conditions indicator")
    row["conditions_indicator"] = "shown" if conditions else "not shown"
    return row


def decode(payload, params, meta, kind=None):
    if not isinstance(payload, dict):
        raise ValueError("Unexpected register response")
    href = payload["_links"]["self"]["href"]
    if (not isinstance(href, str) or href.split("?", 1)[0].removesuffix("/") != ROOT + "remitters"
            or parse_qs(urlsplit(href).query, keep_blank_values=True) != {k: [v] for k, v in params.items()}):
        raise ValueError("Search or page mismatch")
    content = payload["content"]
    total, data = content["totalCount"], content["data"]
    if type(total) is not int or total < 0 or not isinstance(data, list):
        raise ValueError("Invalid register count or rows")
    page = meta["page"]
    offset = (page - 1) * SIZE
    if len(data) != min(SIZE, max(0, total - offset)):
        raise ValueError("Incomplete register page")
    meta.update(total=total, page_size=SIZE, cap_reached=total >= CAP)
    if not total:
        if (set(payload) != {"dlm", "securityClassification", "_links", "content"}
                or payload["dlm"] != "OFFICIAL" or payload["securityClassification"] != "OFFICIAL"
                or set(content) != {"data", "totalCount"} or payload["_links"] != {"self": {"href": href}}):
            raise ValueError("Unrecognised empty register response")
        meta["warning"] = "No register matches listed. Registration unknown. " + WARNING
    if offset and offset >= total:
        raise Invalid("Page beyond the last result")
    rows, skipped = [], []
    for index, item in enumerate(data, 1 + offset):
        try:
            row = record(item)
            term = params["searchTerm"]
            identifiers = (row[kind],) if kind else (row["abn"], row["acn"], row["arbn"])
            if term.isdecimal() and term not in identifiers:
                raise ValueError("Number mismatch")
            rows.append(row)
        except (KeyError, ValueError):
            name = item.get("legalName") if isinstance(item, dict) else None
            skipped.append(dict(position=index, legal_name=name if isinstance(name, str) else None))
    end = offset + len(data)
    meta.update(returned=len(rows), skipped=skipped, skipped_count=len(skipped),
                partial=bool(skipped) or total >= CAP or page > 1 or end < total,
                paging_finished=end >= total, next_page=page + 1 if end < min(total, CAP) else None)
    if total and not rows:
        raise ValueError("No verifiable rows on the requested page")
    return result_envelope(rows, meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("register", choices=REGISTERS)
    parser.add_argument("query", help="Legal or trading name, full ABN, ACN or ARBN")
    parser.add_argument("--page", type=int, default=1, help="One-based page (20 records)")
    parser.add_argument("--json", action="store_true")
    meta = provenance(REGISTERS["remittance"], "AUSTRAC", licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        url = REGISTERS[args.register]
        meta = provenance(url, "AUSTRAC", licence=LICENCE)
        query = " ".join(args.query.split())
        term, kind = search_term(query)
        if not 1 <= args.page <= CAP // SIZE:
            raise Invalid("Choose page 1 to 10")
        params = dict(searchTerm=term, page=str(args.page - 1), orderBy="legalName",
                      pageSize=str(SIZE), direction="1", vasprSearch=str(args.register == "vasp").lower())
        endpoint = url + "remitters/?" + urlencode(params, quote_via=quote)
        raw, _, final = nzfetch.fetch_bytes(endpoint, allowed_hosts={"online.apps.austrac.gov.au"},
                                            timeout=12, max_bytes=500000, accept="application/json,*/*", expect_json=True)
        expected, actual = urlsplit(endpoint), urlsplit(final)
        if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
                or actual.path.removesuffix("/") != expected.path.removesuffix("/")
                or parse_qs(actual.query, keep_blank_values=True) != parse_qs(expected.query, keep_blank_values=True)):
            raise ValueError("Redirect changed the requested resource or parameters")
        payload = json.loads(raw.decode("utf-8"))
        meta = provenance(url, "AUSTRAC", licence=LICENCE)
        meta.update(register=args.register, query=query, search_term=term, page=args.page, warning=WARNING, data_date=None)
        # The register sometimes wraps an access refusal in HTTP 200.
        if isinstance(payload, dict) and payload.get("status") == "FAILURE":
            code = str(payload.get("code"))
            if code in ("403", "405", "429"):
                return error_envelope(4, "AUSTRAC refused this search. Registration unknown.", meta)
            if re.fullmatch(r"5[0-9]{2}", code):
                return error_envelope(5, "AUSTRAC unavailable. Registration unknown.", meta)
            raise ValueError("Register reported a failed search")
        return decode(payload, params, meta, kind)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) or exc.status == 405 else 5
        return error_envelope(code, f"AUSTRAC request failed. {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify AUSTRAC results. {exc}", meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(m["source_url"], "| retrieved", m["retrieved_at"])
        if m.get("query") != m.get("search_term"):
            print("Searched for", m["search_term"])
        print(LICENCE, m.get("warning", WARNING))
        if m.get("skipped"):
            print("Skipped", m["skipped_count"], m["skipped"])
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            print("Page", m["page"], "| returned", m["returned"], "of", m["total"],
                  "| next", m["next_page"], "| partial", m["partial"], "| cap reached", m["cap_reached"])
            for row in data["results"]:
                print(row["legal_name"], "trading names", ", ".join(row["trading_names"]) or "—",
                      "ABN", row["abn"] or "—", "ACN", row["acn"] or "—", "ARBN", row["arbn"] or "—",
                      "conditions indicator", row["conditions_indicator"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
