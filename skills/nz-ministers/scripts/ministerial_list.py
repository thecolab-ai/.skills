"""Parse the Ministerial List published by the Department of the Prime Minister and Cabinet."""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from html import unescape
from typing import Any

URL = "https://www.dpmc.govt.nz/our-business-units/cabinet-office/ministers-and-their-portfolios/ministerial-list"
LICENCE = "Creative Commons Attribution 4.0 International (attribute to the Department of the Prime Minister and Cabinet)"
_ROLE_WORD = re.compile(r"\b(?:Minister|Ministers|Attorney-General|Leader|Under-Secretary|President|Chair)\b")
_PORTFOLIO = re.compile(
    r"^(?:Parliamentary Under-Secretary to the )?(?:Associate |Lead Coordination )?"
    r"Minister (?:Responsible |of State |in charge )?(?:for|of)(?: the)? (.+)$", re.I)
_GROUPS = {"cabinet ministers": "in Cabinet", "ministers outside cabinet": "outside Cabinet", "parliamentary under-secretaries": "Parliamentary Under-Secretary"}


class ListFormatError(ValueError):
    """The page no longer has the layout this parser knows."""


def _text(value: str) -> str:
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", value)).replace(" ,", ",").split())


def fold(value: str) -> str:
    text = "".join(c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.replace("&", " and ")).split())


def _roles(cell: str) -> list[str]:
    roles: list[str] = []
    for part in re.split(r"<br\s*/?>", cell):
        role = _text(part)
        if not role:
            continue
        if _ROLE_WORD.search(role):
            roles.append(role)
        elif roles:
            roles[-1] += " " + role  # a long title wrapped over two lines
        else:
            raise ListFormatError(f"unrecognised role {role!r} in the Ministerial List")
    return roles


def describe_role(role: str) -> dict[str, Any]:
    acting = bool(re.match(r"acting\b", role, re.I))
    plain = re.sub(r"^acting\s+", "", role, flags=re.I)
    match = _PORTFOLIO.match(plain)
    if plain.startswith("Parliamentary Under-Secretary"):
        kind = "under-secretary"
    elif plain.startswith("Associate "):
        kind = "associate"
    else:
        kind = "minister"
    return {"role": role, "portfolio": match.group(1) if match else plain, "acting": acting, "position": kind}


def parse_list(html: str) -> dict[str, Any]:
    """Return the list's own date, its notes, and every minister with every role."""
    dated = re.search(r"Ministerial List as at (\d{1,2} [A-Z][a-z]+ \d{4})", _text(html))
    if not dated:
        raise ListFormatError("the Ministerial List page does not state its date")
    ministers: list[dict[str, Any]] = []
    for table in re.findall(r"<table\b.*?</table>", html, re.S):
        caption = re.search(r"<caption>(.*?)</caption>", table, re.S)
        if not caption or "pmc-minister" not in table:
            continue
        label = _text(caption.group(1))
        group = next((name for name in _GROUPS if label.casefold().endswith(name)), None)
        if group is None:
            raise ListFormatError(f"unrecognised group {label!r} in the Ministerial List")
        party = label[: -len(group)].strip()
        for row in re.findall(r"<tr>(.*?)</tr>", table.split("<tbody>", 1)[-1], re.S):
            cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
            name = re.search(r"<h4>(.*?)</h4>", cells[0], re.S) if len(cells) == 2 else None
            if not name:
                raise ListFormatError("a Ministerial List row has no minister or has moved columns")
            roles = [
                {**describe_role(role), "listed_as": listed}
                for cell, listed in ((cells[0].replace(name.group(0), ""), "portfolio"), (cells[1], "other responsibility"))
                for role in _roles(cell)
            ]
            if not roles:
                raise ListFormatError(f"{_text(name.group(1))} has no roles in the Ministerial List")
            ministers.append({"name": _text(name.group(1)), "party": party, "rank": _GROUPS[group], "roles": roles})
    leaders = [m["name"] for m in ministers if any(r["role"] == "Prime Minister" for r in m["roles"])]
    if not ministers or len(leaders) != 1 or len(ministers) != len(re.findall(r'class="[^"]*views-field-field-pmc-minister', html)):
        raise ListFormatError(f"the Ministerial List is incomplete: read {len(ministers)} ministers and {len(leaders)} Prime Ministers")
    notes = [_text(item) for item in re.findall(r"<li>(.*?)</li>", html, re.S) if "Acting arrangements" in item or "unless otherwise indicated" in item]
    return {"list_date": datetime.strptime(dated.group(1), "%d %B %Y").date().isoformat(), "notes": notes, "ministers": ministers}


def find_portfolio(ministers: list[dict[str, Any]], query: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Roles for a portfolio, ministers first, plus the names of similar portfolios left out."""
    wanted = re.sub(r"^(?:the )?(?:acting )?(?:associate )?minister (?:responsible )?(?:for|of) (?:the )?|^the ", "", fold(query))
    wanted = re.sub(r" (?:minister|portfolio)$", "", wanted) if wanted not in {"prime minister", "deputy prime minister"} else wanted
    if not wanted:
        return [], []
    every = [{"minister": m["name"], "party": m["party"], "rank": m["rank"], **role} for m in ministers for role in m["roles"]]
    exact = [row for row in every if fold(row["portfolio"]) == wanted]
    partial = [row for row in every if re.search(rf"\b{re.escape(wanted)}", fold(row["portfolio"]))]
    order = {"minister": 0, "associate": 1, "under-secretary": 2}
    found = sorted(exact or partial, key=lambda row: (order[row["position"]], row["acting"]))
    others = sorted({row["portfolio"] for row in partial} - {row["portfolio"] for row in found})
    return found, others
