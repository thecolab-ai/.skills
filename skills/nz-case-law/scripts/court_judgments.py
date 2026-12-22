"""Parse public Courts of New Zealand judgment cards."""

import re
import unicodedata
from datetime import datetime
from html import unescape
from urllib.parse import urljoin, urlparse


def clean(value: str) -> str:
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", value)).split())


def normalised_tokens(value: str):
    folded = unicodedata.normalize("NFKD", value.casefold())
    folded = "".join(char for char in folded if not unicodedata.combining(char))
    return re.findall(r"[a-z0-9]+", folded)


def text_matches_query(text: str, query: str):
    """Require every query token in a source-backed result excerpt/detail."""
    haystack = set(normalised_tokens(text))
    needles = normalised_tokens(query)
    return bool(needles) and all(token in haystack for token in needles)


def identifier_key(text) -> str:
    """"[2011] NZSC 158", "2011 nzsc 158" and "SC63/2010" / "SC 63/2010" compare as the same thing."""
    return "".join(normalised_tokens(str(text or "")))


def identifiers(row: dict) -> set:
    """Every citation and file number the case record shows, including the judgments listed on its page."""
    decisions = row.get("decisions") or []
    values = [row.get("citation"), row.get("case_number"), *(item.get("citation") for item in decisions)]
    return {key for value in values if (key := identifier_key(value))}


def record_text(row: dict) -> str:
    fields = ("case_name", "citation", "case_number", "summary", "result", "search_excerpt", "case_page_url")
    decisions = row.get("decisions") or []
    return " ".join([*(str(row.get(field) or "") for field in fields),
                     *(f"{item.get('citation') or ''} {item.get('title') or ''}" for item in decisions)])


def judge_match_evidence(text: str, query: str):
    """Return published judge-context evidence, never a bare name hit."""
    tokens = normalised_tokens(query)
    suffixes = {"j", "jj", "cj", "p", "justice", "judge"}
    while tokens and tokens[-1] in suffixes:
        tokens.pop()
    if not tokens:
        return None
    surname = re.escape(tokens[-1])
    folded = unicodedata.normalize("NFKD", unescape(text))
    folded = "".join(char for char in folded if not unicodedata.combining(char))
    patterns = (
        rf"\b{surname}\s+(?:CJ|J|JJ|P)\b",
        rf"\bJustice\s+(?:[A-Z][A-Za-z'’-]+\s+){{0,3}}{surname}\b",
        rf"\b(?:Chief\s+Justice|President)\s+{surname}\b",
    )
    for pattern in patterns:
        match = re.search(pattern, folded, re.I)
        if match:
            start = max(0, match.start() - 80)
            end = min(len(folded), match.end() + 80)
            return " ".join(folded[start:end].split())
    return None


_CHALLENGE_TITLE_RE = re.compile(
    r"<title\b[^>]*>[^<]*(?:access denied|captcha|attention required|just a moment|radware)[^<]*</title>",
    re.I | re.S,
)
_CHALLENGE_BODY_RE = re.compile(
    r"g-recaptcha|hcaptcha|cf-challenge|cf-browser-verification|_incapsula_resource|incapsula|radware captcha|awswaf|token\.awswaf\.com",
    re.I,
)


def _is_access_challenge(html: str) -> bool:
    return bool(_CHALLENGE_TITLE_RE.search(html[:4000]) or _CHALLENGE_BODY_RE.search(html))


def _extract_div_by_class(html: str, class_name: str) -> str | None:
    start_m = re.search(
        rf'<div\b[^>]*class="[^"]*\b{re.escape(class_name)}\b[^"]*"[^>]*>',
        html,
        re.I,
    )
    if not start_m:
        return None
    depth = 1
    pos = start_m.end()
    for tag_m in re.finditer(r"<(/?)div\b[^>]*>", html[pos:], re.I):
        if tag_m.group(1):
            depth -= 1
            if depth == 0:
                return html[pos : pos + tag_m.start()]
        else:
            depth += 1
    return None


def parse_judgments(html: str, source_url: str, retrieved_at: str, court: str, *, allow_empty: bool = False):
    if _is_access_challenge(html):
        raise ValueError("Courts source returned an access challenge")
    parts = re.split(r'<div\b[^>]*class="judgment"[^>]*>', html, flags=re.I)[1:]
    rows = []
    for part in parts:
        part = part.split('<div class="judgment">', 1)[0]
        # Take the name from the link's own text. High Court cards wrap it in a
        # span, Supreme Court cards do not; looking for the next span instead
        # picked up the following row's label, "Case number".
        link = re.search(r'<a\b[^>]*href="([^"]+\.pdf(?:[^"]*)?)"[^>]*>(.*?)</a>', part, re.I | re.S)

        def field(label: str):
            match = re.search(
                rf'class="judgment__text"[^>]*>\s*{label}\s*</span>(?:(?!class="judgment__row"|class="judgment__label").)*?class="judgment__content"[^>]*>\s*<span\b[^>]*class="judgment__text"[^>]*>(.*?)</span>',
                part,
                re.I | re.S,
            )
            return clean(match.group(1)) if match else None

        title = clean(link.group(2)) if link else None
        citation = field("Case number")
        date_text = field("Date of Judgment")
        summary = field("Summary")
        judges = field("Judge") or field("Judges")
        if not title or not citation or not date_text:
            continue
        try:
            published = datetime.strptime(date_text, "%d %B %Y").date().isoformat()
        except ValueError:
            continue
        pdf = urljoin(source_url, unescape(link.group(1)))
        if urlparse(pdf).hostname != urlparse(source_url).hostname:
            continue
        rows.append(
            {
                "id": citation,
                "case_name": title,
                "citation": citation,
                "court": court,
                "date": published,
                "judges": judges,
                "summary": summary,
                "document_url": pdf,
                "document_format": "pdf",
                "source_url": source_url,
                "retrieved_at": retrieved_at,
                "coverage": "official published-judgment page; coverage varies by court and date",
            }
        )
    if not rows and not allow_empty:
        raise ValueError("Court judgment page contained no recognisable judgment cards")
    return rows


def count_judgment_cards(html: str) -> int:
    return len(re.findall(r'<div\b[^>]*class="judgment"[^>]*>', html, re.I))


def next_page_url(html: str, source_url: str) -> str | None:
    """The listing's own "next" link, if it stays on the same page path."""
    for tag in re.findall(r"<a\b[^>]*>", html, re.I):
        if not re.search(r'class="[^"]*\bpagination__link--next\b', tag):
            continue
        href = re.search(r'href="([^"]+)"', tag)
        if href:
            target = urljoin(source_url, unescape(href.group(1)))
            here, there = urlparse(source_url), urlparse(target)
            if (here.hostname, here.path) == (there.hostname, there.path) and re.fullmatch(r"start=\d+", there.query):
                return target
    return None


def parse_search_total(html: str) -> int | None:
    """How many items the site says it found; None when the page does not say."""
    block = re.search(r'<div\b[^>]*class="[^"]*\bsearch__results\b[^"]*"[^>]*>(.*)', html, re.I | re.S)
    text = clean(block.group(1)[:4000]) if block else ""
    if re.search(r"\bNo items were found\b", text, re.I):
        return 0
    match = re.search(r"\bFound\s+([\d,]+)\s+items?\b", text, re.I)
    return int(match.group(1).replace(",", "")) if match else None


CASE_NUMBER_RE = re.compile(r"\b(?:SC|CA|CIV|CRI|HC)[ -]?\d[\d-]*/\d{4}\b")
COURT_NAMES = (("Supreme Court", "NZSC"), ("Court of Appeal", "NZCA"), ("High Court", "NZHC"))


def case_information_row(article: str, page_url: str, name: str, source_url: str, retrieved_at: str, query: str):
    """A case the Courts site describes without attaching a judgment to the search hit."""
    excerpt_html = re.sub(r"<header\b.*?</header>|<footer\b.*?</footer>", " ", article, flags=re.I | re.S)
    excerpt = clean(excerpt_html)
    number = CASE_NUMBER_RE.search(excerpt)
    # The court is the line after the break in "Case information | name number <br>Supreme Court".
    line = re.search(r"<br\s*/?>(.*?)</p>", excerpt_html, re.I | re.S)
    court_name = clean(line.group(1)) if line else ""
    return {
        "id": number.group(0) if number else page_url.rstrip("/").rsplit("/", 1)[-1],
        "record_type": "case_information",
        "case_name": name,
        "citation": None,
        "case_number": number.group(0) if number else None,
        "court": next((code for label, code in COURT_NAMES if court_name == label), court_name or None),
        "date": None,
        "judges": None,
        "summary": excerpt,
        "document_url": None,
        "document_format": None,
        "case_page_url": page_url,
        "source_url": page_url,
        "search_source_url": source_url,
        "search_query": query,
        "search_match_basis": "official Courts full-text search index",
        "search_excerpt": excerpt,
        "retrieved_at": retrieved_at,
        "coverage": "official case-information page; no neutral citation on the search hit",
    }


def parse_search_results(html: str, source_url: str, retrieved_at: str, query: str):
    """Parse judgment hits from the Courts site's official full-text search.

    The global search also returns judges' profiles, speeches and other site
    content. Only results with a canonical ``/cases/`` page are returned here:
    as a judgment when the hit carries an official judgment PDF, otherwise as
    case information.
    """
    if _is_access_challenge(html):
        raise ValueError("Courts search returned an access challenge")
    if not (
        re.search(r'<h1\b[^>]*class="[^"]*\bpage__title\b[^"]*"[^>]*>\s*Search Results\s*</h1>', html, re.I | re.S)
        and 'id="SearchForm_Firesphere_SolrSearch_Forms_SearchForm"' in html
        and re.search(r'<div\b[^>]*class="[^"]*\bsearch__results\b[^"]*"', html, re.I)
    ):
        raise ValueError("Courts search page omitted its recognised results structure")
    rows = []
    for article in re.findall(
        r'<article\b[^>]*class="[^"]*\bresult\b[^"]*"[^>]*>(.*?)</article>',
        html,
        re.I | re.S,
    ):
        page_match = re.search(
            r'<a\b[^>]*class="[^"]*\bresult__link\b[^"]*"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
            article,
            re.I | re.S,
        )
        pdf_match = re.search(
            r'<a\b[^>]*href="([^"]*/assets/cases/[^"]+\.pdf)"[^>]*>\s*(\[[0-9]{4}\]\s+NZ[A-Z]+\s+[0-9]+)',
            article,
            re.I | re.S,
        )
        if not page_match:
            continue
        page_url = urljoin(source_url, unescape(page_match.group(1)))
        if urlparse(page_url).hostname != urlparse(source_url).hostname:
            continue
        if not urlparse(page_url).path.startswith("/cases/"):
            continue
        if not pdf_match:
            rows.append(
                case_information_row(article, page_url, clean(page_match.group(2)), source_url, retrieved_at, query)
            )
            continue
        pdf_url = urljoin(source_url, unescape(pdf_match.group(1)))
        if urlparse(pdf_url).hostname != urlparse(source_url).hostname:
            continue
        citation = clean(pdf_match.group(2))
        court_match = re.search(r"\]\s+(NZ[A-Z]+)\s+", citation)
        if not court_match:
            continue
        # Remove heading/footer navigation while retaining the indexed excerpt
        # that explains why the official search returned the judgment.
        excerpt_html = re.sub(r"<header\b.*?</header>|<footer\b.*?</footer>", " ", article, flags=re.I | re.S)
        search_excerpt = clean(excerpt_html)
        rows.append(
            {
                "id": citation,
                "case_name": clean(page_match.group(2)),
                "citation": citation,
                "court": court_match.group(1).upper(),
                "date": None,
                "judges": None,
                "summary": search_excerpt,
                "document_url": pdf_url,
                "document_format": "pdf",
                "case_page_url": page_url,
                "source_url": page_url,
                "search_source_url": source_url,
                "search_query": query,
                "search_match_basis": "official Courts full-text search index",
                "search_excerpt": search_excerpt,
                "retrieved_at": retrieved_at,
                "coverage": "official site-search judgment hit; verify judge attribution in the linked judgment",
            }
        )
    return list({(row["citation"] or row["case_page_url"]).casefold(): row for row in rows}.values())


def parse_case_page(html: str, source_url: str, retrieved_at: str):
    """Parse the canonical Courts case page linked by a search result.

    Pages headed with a neutral citation are judgments. Pages headed with a file
    number such as ``SC 58/2018`` describe a case and link its decisions.
    """
    if _is_access_challenge(html):
        raise ValueError("Courts case page returned an access challenge")
    heading_match = re.search(
        r'<h1\b[^>]*class="[^"]*\bcase__title\b[^"]*"[^>]*>(.*?)</h1>',
        html,
        re.I | re.S,
    )
    date_match = re.search(
        r'<p\b[^>]*class="[^"]*\bcase__date\b[^"]*"[^>]*>(.*?)</p>',
        html,
        re.I | re.S,
    )
    pdf_match = re.search(
        r'<p\b[^>]*class="[^"]*\bcase__decision\b[^"]*"[^>]*>.*?<a\b[^>]*href="([^"]+\.pdf)"',
        html,
        re.I | re.S,
    )
    if heading_match and not re.search(r"\[[0-9]{4}\]\s+NZ[A-Z]+\s+[0-9]+", clean(heading_match.group(1))):
        return parse_case_information_page(html, clean(heading_match.group(1)), source_url, retrieved_at)
    if not heading_match or not date_match or not pdf_match:
        raise ValueError("Courts case page contained no recognisable judgment metadata")
    heading = clean(heading_match.group(1))
    citation_match = re.search(r"\[[0-9]{4}\]\s+NZ[A-Z]+\s+[0-9]+", heading)
    if not citation_match:
        raise ValueError("Courts case page omitted its neutral citation")
    citation = citation_match.group(0)
    try:
        published = datetime.strptime(clean(date_match.group(1)), "%d %B %Y").date().isoformat()
    except ValueError as exc:
        raise ValueError("Courts case page used an unrecognised judgment date") from exc
    summary_html = _extract_div_by_class(html, "case__summary")
    pdf_url = urljoin(source_url, unescape(pdf_match.group(1)))
    if urlparse(pdf_url).hostname != urlparse(source_url).hostname:
        raise ValueError("Courts case page linked a judgment on an unexpected host")
    court_match = re.search(r"\]\s+(NZ[A-Z]+)\s+", citation)
    return {
        "id": citation,
        "case_name": heading[: citation_match.start()].rstrip(" -"),
        "citation": citation,
        "court": court_match.group(1).upper() if court_match else None,
        "date": published,
        "judges": None,
        "summary": clean(summary_html) if summary_html is not None else None,
        "document_url": pdf_url,
        "document_format": "pdf",
        "case_page_url": source_url,
        "source_url": source_url,
        "retrieved_at": retrieved_at,
        "coverage": "official canonical case page; judge panel is not a structured page field",
    }


def parse_case_information_page(html: str, heading: str, source_url: str, retrieved_at: str):
    number = CASE_NUMBER_RE.search(heading)
    summary_html = _extract_div_by_class(html, "case__summary")
    result_html = _extract_div_by_class(html, "case__result")
    if not number or 'class="case__details"' not in html:
        raise ValueError("Courts case page contained no recognisable case metadata")
    decisions = []
    for block in re.findall(r'<p\b[^>]*class="[^"]*\bcase__related-decision\b[^"]*"[^>]*>(.*?)</p>', html, re.I | re.S):
        label = re.search(r'class="case__related-decision-source"[^>]*>(.*?)</span>', block, re.I | re.S)
        link = re.search(r'<a\b[^>]*href="([^"]+\.pdf)"[^>]*>(.*?)</a>', block, re.I | re.S)
        if not label or not link:
            continue
        url = urljoin(source_url, unescape(link.group(1)))
        if urlparse(url).hostname != urlparse(source_url).hostname:
            continue
        # Judgment files are named by citation, e.g. 2011-NZSC-158.pdf.
        named = re.search(r"/(\d{4})-(NZ[A-Z]+)-(\d+)\.pdf$", urlparse(url).path)
        decisions.append(
            {
                "type": clean(label.group(1)),
                "title": clean(link.group(2)),
                "citation": f"[{named.group(1)}] {named.group(2)} {named.group(3)}" if named else None,
                "document_url": url,
            }
        )
    return {
        "id": number.group(0),
        "record_type": "case_information",
        "case_name": heading[: number.start()].rstrip(" -"),
        "citation": None,
        "case_number": number.group(0),
        "court": {"SC": "NZSC", "CA": "NZCA"}.get(number.group(0)[:2]),
        "date": None,
        "judges": None,
        "summary": clean(summary_html) if summary_html is not None else None,
        "result": clean(result_html) if result_html is not None else None,
        "decisions": decisions,
        "document_url": None,
        "document_format": None,
        "case_page_url": source_url,
        "source_url": source_url,
        "retrieved_at": retrieved_at,
        "coverage": "official case-information page; open the linked decisions for the judgments",
    }
