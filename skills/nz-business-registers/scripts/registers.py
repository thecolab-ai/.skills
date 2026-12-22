"""Drive the Companies Office's public register searches and read their pages.

Both registers run on the same platform. A search page is a form whose ids change on every visit, and a
record can only be opened from the search that found it, so each lookup is one short anonymous visit:
open the search page, search, open the record, open a tab. The visit's cookies come from the site itself
and are dropped when the program ends.
"""
from __future__ import annotations

import http.cookiejar
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime
from html.parser import HTMLParser

FSP_SEARCH = ("https://fsp-app.companiesoffice.govt.nz/orp-master/service/create.html"
              "?targetAppCode=orp-master&service=registerItemSearch")
SOCIETY_SEARCH = ("https://app.businessregisters.govt.nz/sber-master/service/create.html"
                  "?service=registerItemSearch&dpl_SourceAppCode=sber-incorporatedSocieties&dpl_Advanced=Y")
HOSTS = frozenset({"fsp-app.companiesoffice.govt.nz", "app.businessregisters.govt.nz"})
PAGE_SIZE = 50
PAGE_SIZE_OPTION = "2"  # the site's own code for 50 rows
PAUSE_SECONDS = 1.0
VOID = {"input", "br", "img", "hr", "meta", "link", "area", "col", "base", "embed", "source", "wbr"}
TITLE = re.compile(r"^(?P<name>.+?) \((?P<number>(?:FSP)?\d+)\)(?: \(NZBN: ?(?P<nzbn>\d{13})\))?(?: \[(?P<kind>[^\]]+)\])?(?: (?P<status>.+))?$")


class Unavailable(Exception):
    """The register answered with its own error page."""


# ---- a small HTML tree --------------------------------------------------------------------


class Node:
    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent, self.children = tag, attrs, parent, []
        self.classes = (attrs.get("class") or "").split()

    def walk(self):
        yield self
        for child in self.children:
            if isinstance(child, Node):
                yield from child.walk()

    def text(self) -> str:
        if self.tag in {"script", "style"} or "appOffScreenText" in self.classes:
            return ""
        return " ".join(" ".join(c if isinstance(c, str) else c.text() for c in self.children).split())

    def find(self, name):
        """Nodes with this class, or this tag when written like <a>."""
        want_tag = name[1:-1] if name.startswith("<") else None
        return [n for n in self.walk() if (n.tag == want_tag if want_tag else name in n.classes)]

    def first(self, name):
        return next(iter(self.find(name)), None)

    def under(self, part: str) -> bool:
        node = self
        while node:
            if any(c.endswith(part) for c in node.classes):
                return True
            node = node.parent
        return False


class Tree(HTMLParser):
    def __init__(self, html: str):
        super().__init__(convert_charrefs=True)
        self.root = self.node = Node("root", {}, None)
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: v or "" for k, v in attrs}, self.node)
        self.node.children.append(node)
        if tag not in VOID:
            self.node = node

    def handle_startendtag(self, tag, attrs):
        self.node.children.append(Node(tag, {k: v or "" for k, v in attrs}, self.node))

    def handle_endtag(self, tag):
        node = self.node
        while node.parent and node.tag != tag:
            node = node.parent
        if node.parent:
            self.node = node.parent

    def handle_data(self, data):
        self.node.children.append(data)


def tree(html: str) -> Node:
    return Tree(html).root


# ---- one visit ----------------------------------------------------------------------------


class SameHosts(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlparse(newurl).hostname not in HOSTS:
            raise Unavailable("the register redirected to an unexpected site")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Visit:
    def __init__(self, client, search_url: str, pause: float = PAUSE_SECONDS):
        self.client, self.pause, self.requests = client, pause, 0
        # nzfetch has no cookie support, but its direct request uses urllib's installed opener.
        urllib.request.install_opener(urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()), SameHosts()))
        self.page = self.load(search_url)
        self.fields = self.form(self.page)

    def load(self, url, data=None, fragment=False) -> str:
        if urllib.parse.urlparse(url).hostname not in HOSTS or not url.startswith("https://"):
            raise ValueError("the register's form points to an unexpected address")
        if self.requests:
            time.sleep(self.pause)
        self.requests += 1
        extra = {}
        if data is not None:
            extra["data"] = urllib.parse.urlencode(data).encode()
            extra["headers"] = {"Content-Type": "application/x-www-form-urlencoded",
                                **({"X-Requested-With": "XMLHttpRequest"} if fragment else {})}
        body, _, _ = self.client.fetch_bytes(url, timeout=30, **extra)
        html = body.decode("utf-8", "replace")
        if "unexpected system error" in html:
            raise Unavailable("the register reported a system error")
        return html

    def form(self, html: str) -> dict:
        """Remember where the page posts to, and return its current field values."""
        form = next((n for n in tree(html).find("<form>") if n.attrs.get("id") == "viewInstanceForm"), None)
        key = re.search(r"viewInstanceKey:'([^']+)'", html)
        if form is None or not form.attrs.get("action") or not key:
            raise ValueError("the register's form has changed")
        self.action, self.key = form.attrs["action"], key[1]
        fields = {n.attrs["name"]: n.attrs.get("value", "") for n in form.find("<input>") if n.attrs.get("name")}
        for select in form.find("<select>"):
            if select.attrs.get("name"):
                chosen = next((o for o in select.find("<option>") if "selected" in o.attrs), None)
                fields[select.attrs["name"]] = chosen.attrs.get("value", "") if chosen else ""
        return fields

    def update(self, node: str, name: str, value: str, box: str) -> str:
        """Press a control that redraws part of the page."""
        return self.load(self.action, {
            **self.fields, "_CBASYNCUPDATE_": "true", "_CBHTMLFRAGID_": str(int(time.time() * 1000)),
            "_CBHTMLFRAGNODEID_": box, "_CBHTMLFRAG_": "true", "_CBNODE_": node, "_CBVALUE_": value,
            "_CBNAME_": name, "_VIKEY_": self.key}, fragment=True)

    def search(self, query: str, page: int = 1, status: str = "") -> dict:
        self.fields["QueryString"] = query
        if status:
            if "Status" not in self.fields:
                raise ValueError("the register no longer offers a status filter")
            self.fields["Status"] = status
        button = next((n for n in tree(self.page).find("appSearchButton")), None)
        node = re.sub(r"^node", "", button.attrs.get("id", "")) if button else ""
        box = re.search(rf"catHtmlFragmentCallback\('{node}'.*?containerNodeId:'(W\d+)'", self.page) if node else None
        if not box:
            raise ValueError("the register's search button has changed")
        found = results(self.update(node, "buttonPush", "", box[1]))
        if found["total"] > len(found["rows"]):
            found = results(self.update(found["pager"], "pageSizeChange", PAGE_SIZE_OPTION, found["box"]))
            if page > 1 and (page - 1) * PAGE_SIZE < found["total"]:
                found = results(self.update(found["pager"], "selectPage", str(page), found["box"]))
        if found["total"] and found["first"] != (page - 1) * PAGE_SIZE + 1:
            if (page - 1) * PAGE_SIZE >= found["total"]:
                raise LookupError(f"page {page} is past the end: {found['total']} results, {PAGE_SIZE} a page")
            raise ValueError("the register returned a different page from the one asked for")
        return found

    def open(self, row: dict) -> Node:
        """Open a search result; it lands on the General Details tab."""
        html = self.load(self.action, {**self.fields, "_CBNODE_": row["_node"], "_CBNAME_": "invokeMenuCb", "_CBVALUE_": ""})
        self.record = html
        self.form(html)
        return self.check(html, row["number"])

    def tab(self, label: str, number: str) -> Node:
        for link in tree(self.record).find("<a>"):
            if link.text() == label:
                match = re.search(r"\('(W\d+)','tabSelect',(\d+)", link.attrs.get("onclick", ""))
                if match:
                    return self.check(self.load(self.action, {
                        "_CBNODE_": match[1], "_CBNAME_": "tabSelect", "_CBVALUE_": match[2], "_VIKEY_": self.key}), number)
        raise ValueError(f"the record has no {label!r} tab")

    @staticmethod
    def check(html: str, number: str) -> Node:
        page = tree(html)
        if heading(page)["number"] != number:
            raise ValueError("the register opened a different record")
        return page


# ---- reading pages ------------------------------------------------------------------------


def iso(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%d-%b-%Y").date().isoformat()
    except ValueError:
        raise ValueError(f"unexpected date on the register: {value!r}") from None


def locality(address: str | None) -> str | None:
    """Town and postcode only. Society and sole-trader addresses are often someone's home."""
    parts = [p.strip() for p in (address or "").split(",") if p.strip()]
    if parts and parts[-1].casefold() == "new zealand":
        parts.pop()
        if len(parts) > 1 and re.fullmatch(r"\d{4}", parts[-1]):
            return None if re.search(r"\d", parts[-2]) else f"{parts[-2]} {parts[-1]}"
        return None
    return f"outside New Zealand ({parts[-1]})" if len(parts) > 1 and not re.search(r"\d", parts[-1]) else None


def results(html: str) -> dict:
    page = tree(html)
    text = page.text()
    if re.search(r"No search results found", text, re.I):
        return {"rows": [], "total": 0, "first": 0}
    banner = re.search(r"Displaying ([\d,]+)-([\d,]+) of ([\d,]+) results", text)
    if not banner:
        raise ValueError("the register's result count has changed")
    first, last, total = (int(n.replace(",", "")) for n in banner.groups())
    rows = [result(node) for node in page.find("registerItemSearch-results-page-line")]
    if len(rows) != last - first + 1:
        raise ValueError(f"the register says it shows {last - first + 1} results but {len(rows)} could be read")
    pager = re.search(r"\('(W\d+)','pageSizeChange'.*?containerNodeId:'(W\d+)'", html, re.S)
    if not pager and total > len(rows):
        raise ValueError("the register's page controls have changed")
    return {"rows": rows, "total": total, "first": first,
            **({"pager": pager[1], "box": pager[2]} if pager else {})}


def result(node: Node) -> dict:
    link = next((n for n in node.find("appItemSearchResult") if n.tag == "a"), None)
    title = TITLE.match(link.text()) if link else None
    if not title:
        raise ValueError("a search result has no readable name and number")
    values = {}
    for item in node.find("appMinimalAttr"):
        value = item.first("appMinimalValue")
        key = next((c for c in item.classes if c != "appMinimalAttr"), "")
        if value and value.text():
            values.setdefault(key, []).append(value.text())
    address = node.first("ItemAddress")
    value = address.first("appAttrValue") if address else None
    return {"name": title["name"], "number": title["number"], "nzbn": title["nzbn"], "values": values,
            "previous_names": [n.first("appMinimalValue").text() for n in node.find("Name")
                               if n.under("previousNamesBox") and n.first("appMinimalValue")],
            "town": locality(value.text() if value else None),
            "_node": re.sub(r"^node", "", link.attrs.get("id", ""))}


def heading(page: Node) -> dict:
    node = page.first("companyContextBox")
    match = TITLE.match(node.text()) if node else None
    if not match:
        raise ValueError("the record heading has changed")
    return match.groupdict()


def attributes(node: Node) -> dict:
    """{published field name: [values]} for the labelled fields inside a node."""
    output = {}
    for item in node.find("appAttribute"):
        name = item.classes[item.classes.index("appAttribute") + 1]
        value = item.first("appAttrValue")
        text = value.text() if value else ""
        if not text and "appAttrHyperlink" in item.classes:
            label = item.first("appLabelText")
            text = item.text().removeprefix(label.text() if label else "").strip()
        if text:
            output.setdefault(name, []).append(text)
    return output


def one(values: dict, name: str) -> str | None:
    return (values.get(name) or [None])[0]


def records(page: Node, kind: str):
    """Repeating blocks whose class ends with this record type."""
    return page.find(f"appRecord{kind}")


def fsp_services(page: Node) -> tuple[list[dict], list[dict]]:
    services = []
    for block in [*records(page, "ServiceInformationBasic"), *records(page, "ServiceInformationLicensee")]:
        name = block.first("serviceGroupName")
        if not name or not name.text():
            raise ValueError("a financial service has no name")
        values = attributes(block)
        authority = next((one(attributes(a), "Name") for a in records(block, "LicensingAuthorities")), None)
        services.append({
            "service": name.text(), "detail": one(values, "AdditionalInfo"),
            "current": not block.under("-financialServicePrevious"),
            "start_date": iso(one(values, "StartDate")),
            "end_date": iso(one(values, "EndDate") or one(values, "CancelledDate")),
            "status": one(values, "Status"), "licence_classes": one(values, "LicenseCategory"),
            "licensed_from": iso(one(values, "AuthorisationDate")),
            "licence_expiry": iso(one(values, "AuthorisationExpiryDate")), "licensing_authority": authority})
    schemes = [{"name": one(v, "DRSName"), "website": one(v, "DRSProviderWebsite"), "member_number": one(v, "DRSNumber"),
                "from": iso(one(v, "DRSEffectiveDate"))}
               for v in (attributes(b) for b in records(page, "DisputeResolutionServices")) if one(v, "DRSName")]
    return services, schemes


def society_history(page: Node) -> tuple[list[dict], list[dict]]:
    names = [{"name": one(v, "Name"), "from": iso(one(v, "StartDate")), "to": iso(one(v, "EndDate"))}
             for v in (attributes(b) for b in records(page, "EntityNames")) if one(v, "EndDate")]
    statuses = [{"status": one(v, "EntityStatus"), "from": iso(one(v, "StartDate")), "to": iso(one(v, "EndDate"))}
                for v in (attributes(b) for b in records(page, "EntityStatusHistory")) if one(v, "EntityStatus")]
    return names, statuses


def officers(page: Node) -> list[dict]:
    """Current officers as the public tab lists them: role, name and start date. No contact details."""
    found = [{"name": one(v, "individualName") or one(v, "entityName"), "role": one(v, "RoleSubType"),
              "from": iso(one(v, "AppointedDate"))}
             for v in (attributes(b) for b in page.find("appRecord")
                       if b.under("-roleRecord") and any("activeOfficers" in c for c in b.classes)) if v]
    if any(not officer["name"] or not officer["role"] for officer in found):
        raise ValueError("an officer has no name or role")
    return found
