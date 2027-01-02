"""Find the newest Health and Independence Report and the CSV behind each of its figures."""
import re

import reader as r

HOST = "www.health.govt.nz"
BASE = "https://" + HOST
INDEX = BASE + "/about-us/corporate-publications/health-and-independence-reports"
TITLE = re.compile(r"Figure (\d+): ?(.+)")
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"


def editions(page):
    """Report years with their addresses and publication dates, newest first."""
    out = {}
    for item in r.html_tree(page).all("article"):
        link = next((a for a in item.all("a") if re.fullmatch(r"/publications/health-and-independence-report-20\d\d",
                                                               a.attrs.get("href", ""))), None)
        when = re.search(r"Publication date: (\d{1,2} \w+ 20\d\d)", item.text())
        if link:  # an edition with an odd or missing date still counts, or an older one would pass as the newest
            path = link.attrs["href"]
            try:
                issued = r.long_date(when[1]).isoformat() if when else None
            except ValueError:
                issued = None
            out[int(path[-4:])] = (BASE + path + "-online-version", issued)
    if not out:
        raise ValueError("No Health and Independence Reports were found on the index page.")
    return sorted(((year, *found) for year, found in out.items()), reverse=True)


def figures(page):
    """Every numbered figure with its CSV links, the section text before it and its source line."""
    out, text, now = [], [], None
    for node in r.html_tree(page).walk():
        if not isinstance(node, r.Node):
            continue
        if node.tag in ("h1", "h2", "h3", "h4", "h5", "h6", "p", "figcaption", "caption"):
            words = node.text()
            match = TITLE.fullmatch(words)
            if match:
                now = {"figure": int(match[1]), "title": match[2], "csv": [], "source": None, "before": text}
                out.append(now)
                text = []
            elif node.tag.startswith("h"):
                text = []
            elif now and not text and re.match(r"Source: ", words):
                now["source"] = words[8:]
            elif words and not re.match(r"(Use arrow keys|Loading|Download dataset)", words):
                text = text + [words]
        elif node.tag == "dl" and now and "chart__sources" in node.attrs.get("class", ""):
            now["source"] = re.sub(r"^Source ", "", node.text())
        elif node.tag == "a" and now and re.fullmatch(r"/system/files/[\w./%-]+\.csv", node.attrs.get("href", "")):
            address = BASE + node.attrs["href"]
            if address not in now["csv"]:
                now["csv"].append(address)
    return out


def newest(meta):
    """The newest report's figures. A report listed before its online version exists falls back to the one before."""
    meta["source_url"] = INDEX
    listed = editions(r.fetch_page(INDEX, HOST))
    for place, (year, address, published) in enumerate(listed[:2]):
        try:
            page = r.fetch_page(address, HOST)
        except r.nzfetch.UnexpectedReply as exc:
            if exc.status == 404 and place == 0 and len(listed) > 1:
                meta["edition_warning"] = f"The {year} report is listed but has no online version yet, so the one before it was read."
                continue
            raise
        meta.update(source_url=address, report=f"Health and Independence Report {year}")
        if published:
            meta["published"] = published
        found = figures(page)
        if not found:
            raise ValueError(f"No figures were found in the {year} report.")
        return found
    raise ValueError("No online report could be read.")


def sentences(paragraphs, *words):
    """The report's own sentences that use any of these words, for definitions and targets."""
    text = [s for p in paragraphs for s in re.split(r"(?<=[.)])\s+(?=[A-Z])", re.sub(r"\[\d+\]", "", p))]
    return " ".join(s for s in text if any(w in s.lower() for w in words))
