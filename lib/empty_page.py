"""Proof a source must give before a skill may say it lists nothing (stdlib only).

The whole document is read into a tree the way a browser would build it. The results area is
chosen from that tree, and "empty" is accepted only on positive evidence: the source's own notice
or zero count, displayed in that area, for the search that was asked, with no further page.
Whatever cannot be confirmed raises ``ValueError``, which callers report as a changed source
(exit 6). An honest error is fine. A false "no results" is not.

    import empty_page
    empty_page.check(page, region="main div.results", notice="No results found.", fields={"q": args.name})
    empty_page.whole_list(page)                # for populated pages read as the whole list
    data = empty_page.no_error(json_reply)     # for JSON: refuses an error sent beside the data

External stylesheets are not fetched, so ``region`` must name the element the source displays its
answer in. Hiding by embedded styles, attributes, scripts and the usual class names is detected.
"""

from __future__ import annotations

import html
import re
import urllib.parse
from collections import Counter
from html.parser import HTMLParser

VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
# End tags HTML lets a page leave out. An unclosed row or cell is still refused, see TABLE_PARENT.
OPTIONAL = frozenset("p li dt dd option optgroup rt rp colgroup caption html head body".split())
RAW = ("script", "style", "textarea", "title", "iframe", "noembed", "noframes", "noscript", "xmp")
UNSEEN = frozenset("script style template noscript head title noembed noframes".split())
# Never shown as plain page text: choices, typed text, and fallbacks for media that loaded.
NOT_TEXT = UNSEEN | frozenset("select datalist textarea iframe object video audio canvas svg math".split())
IN_HEAD = frozenset("base basefont bgsound link meta noframes noscript script style template title".split())
TABLE_PARENT = {"tbody": ("table",), "thead": ("table",), "tfoot": ("table",), "caption": ("table",),
                "colgroup": ("table",), "tr": ("tbody", "thead", "tfoot", "table"), "td": ("tr",), "th": ("tr",)}
TABLE_ONLY = frozenset("table tbody thead tfoot tr".split())
SCOPE = frozenset("html table td th caption button template object marquee applet".split())
CLOSES_P = frozenset(
    "address article aside blockquote center details dialog dir div dl fieldset figcaption figure footer form h1 h2 h3 "
    "h4 h5 h6 header hgroup hr main menu nav ol p pre search section summary table ul".split())
BLOCK = CLOSES_P | frozenset("body br button caption dd dt html label legend li option select tbody td tfoot th thead tr".split())
ONE_ONLY = frozenset("a button form".split())  # may not hold another of the same kind

HIDDEN_CLASSES = frozenset("hidden hide d-none is-hidden visually-hidden".split())
# "hidden", "is-hidden", "notice--hidden". Not "hidden-xs" or "md:hidden", which show at other sizes.
HIDING_CLASS = re.compile(r"(?!(?:.*[-_])?(?:overflow|scrollbar|label|title|caption|menu|nav|sidebar|arrow|focus|outline|border)[-_])(?:[\w-]*[-_])?(?:hidden|hide|invisible|collapsed?|offscreen|closed|cloak)")
SHOWN_WIDE = re.compile(r"(?:sm|md|lg|\d?xl):(?:block|flex|grid|table|contents|inline\S*)")
HIDING_TOKENS = frozenset("sr-only screen-reader-text screen-reader-only element-invisible d-none display-none none".split())
SCRIPTED = frozenset("x-show x-if x-cloak v-show v-if v-else v-else-if v-cloak ng-show ng-hide ng-if ng-cloak popover "
                     "data-ng-show data-ng-hide data-ng-if data-ng-cloak data-bind wire:loading hx-indicator".split())
HIDING_STYLE = re.compile(
    r"(?:^|;)(?:display:none|visibility:(?:hidden|collapse)|content-visibility:hidden|opacity:(?:0*\.?0*%?|0*\.0\d*|[0-9]%)(?=;|!|$)|filter:[^;]*opacity\(0"
    r"|(?:display|visibility|opacity|height|max-height|clip-path|transform|scale):[^;]*(?:var|attr|env)\("
    r"|(?:max-)?(?:height|width):0(?:[a-z%]+)?(?=;|!|$)|font-size:0(?:[a-z%]+)?(?=;|!|$)|(?:left|right|top|bottom|"
    r"text-indent|margin-left|margin-top|margin):-?\d{4,}|(?:left|right|top|bottom|text-indent|margin-left|margin-top|margin):-\d{3,}|clip:rect\((?:[01](?:px)?[, ]?){4}\)|clip-path:(?:inset\((?:50|100)%|"
    r"circle\(0)|(?:transform:[^;]*)?scale(?:[xy3]d?)?(?:\(|:)0*\.?0*(?=[,);!]|$)|transform:[^;]*translate[^;]*-?\d{4,}|font:0|clip-path:polygon\(0[a-z%]*(?:[, ]0[a-z%]*)*\)|color:(?:transparent|#[0-9a-f]{3}0(?=;|!|$)|#[0-9a-f]{6}00(?=;|!|$)|(?:rgb|hsl)a?\([^;)]*[,/]0*\.?0*%?\))|mix-blend-mode:[^;]*;?display:none)")
LOADING_CLASSES = frozenset("loading is-loading busy is-busy pending is-pending skeleton is-skeleton loading-skeleton".split())

FAILURE = re.compile(
    r"\berror\s*:|\bunavailable\b|\bunable to\b(?! (?:attend|travel))"
    r"|\b(?:critical|fatal|unexpected|unknown|internal|runtime|syntax) error\b|\bbad gateway\b|\brate limit|\blimit (?:reached|exceeded)\b"
    r"|\b(?:has|have|is|are|was|were) (?:currently |temporarily )?(?:been )?(?:blocked|disabled|suspended|down|broken|turned off|switched off)\b"
    r"|\b(?:minimum|must (?:be|contain|have)|at least)\b[^.!?]{0,30}\b(?:characters?|letters?)\b|\b(?:search )?(?:term|query|keyword)s? (?:is |are )?too (?:short|long|broad)\b"
    r"|\b(?:results?|list) (?:is |are )?(?:limited|restricted|capped|truncated)\b|\btoo many (?:results|matches|records)\b"
    r"|\b(?:only|just) (?:the )?first \d"
    r"|\b(?:could ?n[o']t|could not|cannot|can ?not|can't|did ?n[o']t|did not|was ?n[o']t|not|failed to|failure to|fails to"
    r"|error|problems?|trouble|issues?)\b[^.!?]{0,40}"
    r"\b(?:load|loading|loaded|retriev\w*|fetch\w*|display\w*|connect\w*|process\w*|complet\w*|run|execut\w*|query|search)\b"
    r"|\b(?:loading|load|search|server|database|service|system|application|connection|request|query|data|network|gateway) "
    r"(?:has |have |is |was )?(?:error|failed|failure|timed out|timeout|interrupted|cancelled|aborted)\b"
    r"|\btry(?:ing)? (?:(?:your|the|this) \w+ )?again\b|\btechnical (?:difficult|issue|problem|error|fault)|\berror (?:has )?occurred\b"
    r"|\bsomething (?:went|has gone) wrong\b|\b(?:under|for|scheduled) maintenance\b|\btemporarily (?:closed|offline|down)\b"
    r"|\bnot responding\b|\bout of service\b|\b(?:currently|temporarily|is|are) offline\b|\btimed out\b"
    r"|\b(?:results?|list|data|listing|page) (?:is|are|may be) (?:incomplete|partial|out of date|missing)\b"
    r"|\bpartial (?:results?|data|list)\b|\btoo many requests\b|\baccess denied\b|\binternal server error\b"
    r"|\bsession (?:has )?(?:expired|timed out)\b|\bnot (?:currently )?available (?:at this time|at the moment|right now)\b"
    r"|\b(?:being|to be) (?:upgraded|repaired|migrated|rebuilt)\b|\b(?:http |server )?error (?:code )?[45]\d\d\b|\bhttp [45]\d\d\b"
    r"|\bsomething (?:broke|is broken)\b|\b(?:reload|refresh) (?:the|this) page\b|\bno connection to\b"
    r"|\bjavascript (?:is|must be) (?:required|enabled|disabled)\b|\b(?:enable|turn on|requires?) javascript\b"
    r"|\bonly (?:the )?first \d[\d,]* \w+ (?:were|was|are|have been) (?:searched|loaded|shown|checked|read)\b"
    r"|\b(?:log|sign) ?in to (?:see|view|search|access) (?:the |these |all |more )?(?:results?|records?|list\w*|register)\b",
    re.I,
)
PENDING = re.compile(
    r"\bplease wait\b|\bone moment\b|\bjust a (?:moment|second|sec)\b|\bhang on\b|\bhold on\b"
    r"|\b(?:search|request|query|update|refresh|import) (?:is )?in progress\b"
    r"|\b(?:is|are|still|being|currently|now) (?:still |being |currently |now )?(?:loading|searching|fetching|updating|"
    r"refreshing|processing|retrieving|gathering|rebuilding|re-?indexing|loaded|updated now)\b"
    r"|\bbeing (?:loaded|updated|refreshed|processed|retrieved|fetched|prepared|rebuilt|indexed)\b"
    r"|\b(?:not (?:yet|finished|done)|yet to|has(?:n't| not)|have(?:n't| not)) (?:finished |been |fully |yet )*(?:load\w*|search\w*|complet\w*|finish\w*)"
    r"|^\W*(?:loading|searching|fetching|refreshing|updating|processing|retrieving|getting|finding|checking|preparing)\b"
    r"(?:[^.!?]{0,60}(?:\.{2,}|\u2026|(?: ?\.){2,})|(?: (?:the|our|all|more|search|latest|live))*(?: (?:results?|data|list|listings?|page|content|"
    r"records?|products?|items?|events?|matches|table|schedule))?\W*$)"
    r"|\b(?:will|should) (?:appear|load|be (?:shown|displayed|loaded|ready)) (?:here |below )?(?:shortly|soon|in a|once|when|momentarily)",
    re.I,
)
# On a page that does list things, only words about the list itself count, in a line of their own.
_LISTED = (r"(?:(?:the|these|this|all|any|more|some|other|further|remaining|your|our|latest|search) )*(?:\w+ ){0,2}(?:results?|records?|entries|items?|"
           r"listings?|list|products?|events?|properties|data|details|schedules?|timetables?|flights?|vessels?|content|page|pages|table|prices|information|rows?|"
           r"facilities|clinics|sites|shows|sessions|locations|stores|branches|courses|rates|fees|fares|notices|cards)")
PART_FAILED = re.compile(
    r"\b(?:(?:could ?n[o']t|could not|cannot|can ?not|can't|unable to|failed to|error|problem|trouble)(?: \w+)? (?:load|loading|retriev\w+|fetch\w*|display\w*|get|getting)"
    rf" {_LISTED}\b|{_LISTED} (?:(?:could ?n[o']t|could not|cannot|can ?not|can't|did ?n[o']t|did not|failed to)(?: be)? (?:load|loaded|retrieved|fetched|displayed)"
    r"|(?:is|are) (?:currently |temporarily )?(?:(?<!item is )(?<!items are )(?<!product is )(?<!products are )(?<!product is currently )(?<!item is currently )(?<!products are currently )(?<!items are currently )(?<!product is temporarily )(?<!item is temporarily )(?<!products are temporarily )(?<!items are temporarily )unavailable|incomplete|still loading)|(?:has|have) (?:not|failed to) load(?:ed)?)\b"
    r"|\b(?:loading|load|search|server|database) (?:error|failed|failure)\b|\bstill loading\b|\bfailed to load\b|\b(?:an )?error occurred\b"
    r"|\bsomething went wrong\b|\bcritical error\b|\b(?:only|just) (?:the )?first \d[\d,]* (?:\w+ )?(?:results?|records?|entries|matches|rows|items|listings?)\b"
    r"|\b(?:results?|list) (?:is |are )?(?:limited to|capped at|truncated)\b)|^\W*(?:service|results?|list|listings?|search|page|content) (?:is )?(?:currently |temporarily )?unavailable\b", re.I)
COUNTED = re.compile(
    r"(?:^|[^\w.$-])(?!0+\b)(\d[\d,]*)\s+(?:\w+\s+)?(?:results?|records?|entries|entry|match(?:es)?|items?|listings?|products?)"
    r"(?:\s+(?:were |was )?(?:found|listed|returned|shown|available|match\w*))?\W*$|\bof\s+(?!0+\b)\d[\d,]*\s*(?:$|results?|records?|entries|items?|matches|products?|listings?)",
    re.I,
)
RESULTS = re.compile(r"(?:^|[^\w.$-])(?!0+\b)\d[\d,]*\s+(?:\w+\s+)?(?:results?|matches|matching \w+)(?:\s+(?:were |was )?(?:found|listed|returned|shown))?\W*$"
                     r"|^\W*found:?\s+(?!0+\b)\d[\d,]*\b|\bof\s+(?!0+\b)\d[\d,]*\s+(?:results?|matches|records?)\b", re.I)
_MANY = r"(?!0+\b)\d[\d,]*\+?"
# A count that is not nought, beside a notice that nothing was found.
CONTRARY = re.compile(
    rf"(?:^|[^\w.$/-]){_MANY}\s+(?:[a-z]+\s+){{0,2}}(?:results?|matches)\b(?! per\b)|(?:^|[^\w.$/-]){_MANY}\s+(?:[a-z]+\s+){{1,3}}(?:found|matched|returned)\b"
    rf"|\b(?:results?|matches|found|total(?: \w+)?)\s*:\s*{_MANY}(?:\s|$)|\b(?:showing|displaying|viewing)\b[^.]*\bof\s+{_MANY}", re.I)
# "Showing 1-12 of 40 results": more are listed than the page displays.
RANGE = re.compile(r"\b(?:showing|displaying|viewing|displayed|shown|results?|items?|products?|records?|entries)\b\W*(?:(?:results?|items?|products?|records?|entries|page)\s+)?"
                   r"(?:\d[\d,]*\s*(?:-|\u2013|\u2014|to|through)\s*)?(\d[\d,]*)\s+(?:results?\s+|items?\s+|products?\s+)?(?:out )?of\s+(?:about |over )?(\d[\d,]*)\b"
                   r"|^\W*(?:\d[\d,]*\s*(?:-|\u2013|to)\s*)?(\d[\d,]*)\s+of\s+(\d[\d,]*)\s+(?:results?|items?|products?|records?|entries|listings?|matches)\b", re.I)
# What may stand beside the notice in its own area: advice on searching again.
ADVICE = re.compile(
    r"\W*(?:(?:please |you (?:can|could|may) )?(?:try|adjust(?:ing)?|broaden(?:ing)?|widen(?:ing)?|check|clear|remove|reset|change|use (?:fewer|different|other|less))\b[^\d]{0,90}"
    r"\b(?:filters?|search|searching|spelling|keywords?|terms?|words?|selections?|criteria|all)\b[^\d]{0,30}|(?:clear|reset|remove) (?:all|filters?)|home|back|(?:showing |found )?0 (?:[a-z]+ )?(?:results?|items?|products?|records?|matches|entries)(?: found)?)\W*", re.I)

ANSWERED = re.compile(
    r"\b(?:results?|match(?:es|ed|ing)?|found|search(?:ed)?(?: results?)?|searching)\s+for\b:?\s*(.+)$"
    r"|\b(?:your search|you searched)(?: for)?:?\s*[-\u2013]?\s*[\"'\u201c\u2018](.+?)[\"'\u201d\u2019]", re.I)

NEXT_CLASS = re.compile(r"(?:(?!prev)[a-z0-9]+[-_]+)*next(?:[-_]*(?:page|link|posts?|postslink|btn|button|item))*", re.I)
NEXT_WORDS = re.compile(
    r"\W*(?:go to (?:the )?)?(?:next(?: (?:page|\d+|results?|entries|set))*|older(?: (?:posts?|entries|items))?"
    r"|(?:load|show|view|see) (?:\d+ )?more|(?:load|show) (?:\d+ )?more (?!info|detail|options|about|filters|like|from|on\b)[a-z]+(?: [a-z]+)?|(?:(?:load|show|view|see) )?(?:\d+ )?more (?:results|items|entries|products|listings|records))\W*", re.I)
LOAD_MORE = re.compile(r"(?:load|show)[-_]?more(?:[-_]?(?:btn|button|link|results|products|items))*", re.I)
PAGER = re.compile(r"(?:^|[-_ ])(?<!share[-_])(?:pag(?:er|ers|inat\w*|ing|es|e-?numbers?|e-?nav\w*|e-?links?|e-?items?))(?:$|[-_ ])", re.I)
PAGED = re.compile(r"(?:^|[?&/;])(?:[a-z_]*page|paged|pg|page[-_]?(?:no|num|number|index)|start|offset|skip|cursor|after)(?:=|/|-)(\d+|(?<=cursor=)\S+|(?<=after=)\S+)", re.I)
ONWARD = re.compile(r"\W*[\u203a\u00bb>\u2192\u27e9\u226b\u25b6\u25ba]+\W*|\W*(?:last|end)(?: page)?\W*", re.I)
BACK = re.compile(r"\bprev|\bfirst\b|\bback\b|\bstart\b|\bnewer\b|[\u2039\u00ab\u2190\u27e8\u226a\u25c0<]", re.I)
SLIDES = re.compile(r"carousel|slider|slides?how|(?:^|[-_ ])slides?(?:$|[-_ ])|slick|swiper|flickity|splide|glide|owl-|lightbox|"
                    r"datepicker|(?:^|[-_ ])gallery", re.I)
TARGETS = ("href", "data-href", "data-url", "data-next", "data-next-url", "data-next-page", "data-page", "data-page-number",
           "data-link", "data-src", "formaction", "onclick", "hx-get", "data-hx-get", "wire:click", "@click", "x-on:click", "ng-click", "data-ajax-url")


def _words(text: str) -> str:
    text = re.sub("[\u2018\u2019\u02bc]", "'", html.unescape(text))
    return " ".join(re.sub("[\u200b\u200c\u200d\u200e\u200f\u2060\ufeff\u00ad]", "", text).split())


def same(text: str) -> str:
    """For comparing a query with its echo: case, quotes and spacing do not matter."""
    return re.sub("[\"'\u201c\u201d]", "", _words(text)).casefold()


class Node:
    """One element. ``children`` holds elements and the text between them."""

    __slots__ = ("tag", "attrs", "parent", "children")

    def __init__(self, tag: str, attrs: dict[str, str], parent: "Node | None"):
        self.tag, self.attrs, self.parent, self.children = tag, attrs, parent, []

    def get(self, name: str) -> str:
        return self.attrs.get(name, "")

    def classes(self) -> list[str]:
        return self.get("class").split()

    def up(self):
        node = self
        while node is not None:
            yield node
            node = node.parent

    def walk(self):
        """Every element at or below this one, in page order."""
        stack = [self]
        while stack:
            node = stack.pop()
            yield node
            stack.extend(child for child in reversed(node.children) if isinstance(child, Node))

    def inside(self, *tags: str) -> bool:
        return any(node.tag in tags for node in self.up())


def _name(node: Node) -> str:
    ident = node.get("id").strip()
    return f"<{node.tag}{'#' + ident if ident else ''}>" if node.parent is not None else "the page"


class _Builder(HTMLParser):
    """Builds the tree a browser would, noting each place where the markup is damaged."""

    CDATA_CONTENT_ELEMENTS = RAW
    RCDATA_CONTENT_ELEMENTS = ()

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#page", {}, None)
        self.open = [self.root]
        self.faults: list[str] = []
        self.where: list[Node] = []  # the element each fault is in
        self.ended = False
        self.seen_body = False

    # Comments and marked sections end where a browser ends them, whatever the Python version.
    def parse_comment(self, i, report=1):
        text = self.rawdata
        short = re.compile(r"<!---?>").match(text, i)
        end = short or re.compile(r"--!?>").search(text, i + 4)
        return end.end() if end else -1

    def parse_html_declaration(self, i):
        text = self.rawdata
        if text.startswith("<!--", i):
            return self.parse_comment(i)
        end = text.find(">", i)
        return end + 1 if end >= 0 else -1

    @property
    def here(self) -> Node:
        return self.open[-1]

    def fault(self, what: str, node: Node | None = None) -> None:
        node = node or self.here
        self.faults.append(f"{what} in {_name(node)}")
        self.where.append(node)

    def _drop(self, depth: int, why: str) -> None:
        for node in self.open[depth + 1:]:
            if node.tag not in OPTIONAL:
                self.fault(f"{_name(node)} not closed before {why}", node.parent)
        del self.open[depth:]

    def _late(self) -> None:
        """Something to show after </html>. Said once, since a second footer brings many."""
        if self.ended and not any(fault.startswith("content after") for fault in self.faults):
            self.fault("content after the end of the page")

    def _close(self, names: tuple[str, ...], why: str, stops: frozenset[str]) -> None:
        for depth in range(len(self.open) - 1, 0, -1):
            tag = self.open[depth].tag
            if tag in names:
                if tag in TABLE_PARENT and tag not in OPTIONAL:
                    self.fault(f"<{tag}> not closed before {why}", self.open[depth].parent)
                self._drop(depth, why)
                return
            if tag in stops:
                return

    def handle_starttag(self, tag, attrs):
        given: dict[str, str] = {}
        for name, value in attrs:
            given.setdefault(name, value or "")
        why = f"<{tag}>"
        if tag not in ("script", "style", "noscript", "link"):
            self._late()
        if any(node.tag == "head" for node in self.open) and tag not in IN_HEAD and not any(
                node.tag == "template" for node in self.open):
            self._close(("head",), why, frozenset())
        if tag in ("html", "head", "body"):
            earlier = next((n for n in self.root.children if isinstance(n, Node) and n.tag == "html"), None) if tag == "html" else None
            if earlier or (tag == "body" and self.seen_body) or (tag == "head" and self.seen_body):
                self.fault(f"second {why}")
            self.seen_body = self.seen_body or tag == "body"
        if tag in CLOSES_P:
            self._close(("p",), why, SCOPE)
        if tag == "li":
            self._close(("li",), why, SCOPE | {"ul", "ol", "menu"})
        elif tag in ("dt", "dd"):
            self._close(("dt", "dd"), why, SCOPE | {"dl"})
        elif tag in ("option", "optgroup"):
            self._close(("option",), why, SCOPE | {"select", "optgroup", "datalist"})
            if tag == "optgroup":
                self._close(("optgroup",), why, SCOPE | {"select"})
        elif tag in TABLE_PARENT:
            closes = {"td": ("td", "th"), "th": ("td", "th"), "tr": ("td", "th", "tr")}.get(
                tag, ("td", "th", "tr", "tbody", "thead", "tfoot", "caption", "colgroup"))
            for _ in range(4):
                self._close(closes, why, frozenset({"table", "template"}))
            if self.here.tag not in TABLE_PARENT[tag] and self.here.tag != "template":
                self.fault(f"{why} outside its table")
        elif self.here.tag in TABLE_ONLY and tag not in ("script", "style", "template", "form") and not (
                tag == "input" and given.get("type", "").lower() == "hidden") and not (tag == "col" and self.here.tag == "table"):
            self.fault(f"{why} between table cells")
        if tag in ONE_ONLY and any(node.tag == tag for node in self.open) and not any(n.tag == "template" for n in self.open):
            self.fault(f"{why} inside another {why}")
        if tag == "plaintext" or tag == "frameset":
            self.fault(f"unreadable {why}")
        node = Node(tag, given, self.here)
        self.here.children.append(node)
        if tag not in VOID:
            self.open.append(node)

    def handle_startendtag(self, tag, attrs):
        # "<div/>" only closes itself inside a drawing. Anywhere else it is an opening tag.
        drawing = tag in ("svg", "math") or any(node.tag in ("svg", "math") for node in self.open)
        self.handle_starttag(tag, attrs)
        if tag in VOID:
            return
        if drawing:
            self.open.pop()
        else:
            self.fault(f"<{tag}/> does not close itself", self.here if tag not in VOID and self.here.tag != tag else self.here.parent)
            if tag in RAW:
                self.set_cdata_mode(tag)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if tag == "html":
            self.ended = True
        for depth in range(len(self.open) - 1, 0, -1):
            if self.open[depth].tag == tag:
                self._drop(depth, f"</{tag}>")
                return
        if tag not in OPTIONAL:
            self.fault(f"</{tag}> not opened")

    def handle_data(self, data):
        here = self.here
        if here.tag in ("textarea", "title"):
            data = html.unescape(data)
        if data.strip():
            if here.tag not in ("script", "style", "noscript"):
                self._late()
            if here.tag == "head":
                self._close(("head",), "text", frozenset())
                here = self.here
            if here.tag in TABLE_ONLY:
                self.fault("text between table cells")
        here.children.append(data)


def _plain_css(css: str) -> str:
    """Without comments, and with letters that were written as escapes read as letters."""
    def letter(found: re.Match) -> str:
        code = int(found[1], 16)
        char = chr(code) if 0 < code < 0x110000 else "?"
        return char if char.isalnum() or char in "-_" else "\\" + char

    css = re.sub(r"/\*.*?(?:\*/|$)", "", css, flags=re.S)
    return re.sub(r"\\([g-zG-Z])", r"\1", re.sub(r"\\([0-9a-fA-F]{1,6})[ \t\n]?", letter, css))


def _style(text: str) -> str:
    """Declarations without spaces, as HIDING_STYLE reads them."""
    return re.sub(r"\s+(?=[^\d.])|(?<=[:;,(])\s+", "", _plain_css(text).lower())


def _selectors(css: str) -> list[tuple[str, str]]:
    """(selector, declarations) for every rule in an embedded stylesheet that is not for print only."""
    css = _plain_css(css)
    if re.search(r"@import\s+(?:url\()?\s*[\"']?data:", css, re.I):
        raise ValueError("Unreadable embedded stylesheet")
    css = re.sub(r"\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'", lambda m: re.sub(r"[{};]", " ", m[0]), css)
    rules: list[tuple[str, str]] = []
    stack: list[list[str]] = [["", ""]]  # selector, text so far
    for part in re.split(r"([{}])", css):
        if part == "{":
            head = stack[-1][1].rsplit(";", 1)
            stack[-1][1] = head[0] + ";" if len(head) > 1 else ""
            name, outer = head[-1].strip(), stack[-1][0]
            if name.startswith("@"):
                name = "@print" if re.match(r"@media\s+(?:only\s+)?print\s*$", name) or re.match(
                    r"@(?:-\w+-)?(?:keyframes|font-face|page|property|counter-style)", name) or outer == "@print" else outer
            elif outer == "@print":
                name = "@print"
            elif outer:
                name = ",".join(inner.replace("&", one) if "&" in inner else f"{one} {inner}"
                                for one in outer.split(",") for inner in name.split(","))
            stack.append([name, ""])
        elif part == "}":
            if len(stack) > 1:
                selector, body = stack.pop()
                if selector and selector != "@print":
                    rules.append((selector, body))
        else:
            stack[-1][1] += part
    return rules + [(name, body) for name, body in stack[1:] if name and name != "@print"]


_SIMPLE = re.compile(r"""\s*([>+~\s])\s*|([a-z][\w-]*|\*)|\#((?:\\.|[\w-])+)|\.((?:\\.|[\w-]|[^\x00-\x7f])+)
                     |\[\s*([\w:-]+)\s*(?:([~|^$*]?=)\s*("[^"]*"|'[^']*'|[^\]\s]+)\s*([is]?)\s*)?\]|(::?[\w-]+(?:\((?:[^()]|\([^()]*\))*\))?)""", re.I | re.X)


def _compile(selector: str) -> list[tuple[str, list[tuple]]]:
    """[(combinator before it, simple parts)] from left to right. Pseudo-classes are kept as such."""
    steps: list[tuple[str, list[tuple]]] = [(" ", [])]
    at, selector = 0, selector.strip()
    while at < len(selector):
        found = _SIMPLE.match(selector, at)
        if not found or found.end() == at:
            raise ValueError(f"Unreadable selector: {selector[:80]}")
        at = found.end()
        joint, tag, ident, token, attr, operator, value, flag, pseudo = found.groups()
        if joint:
            if steps[-1][1]:
                steps.append((joint.strip() or " ", []))
            elif joint.strip():
                steps[-1] = (joint.strip(), [])
        elif tag:
            steps[-1][1].append(("tag", tag.lower()))
        elif ident:
            steps[-1][1].append(("=", "id", ident.replace("\\", "")))
        elif token:
            steps[-1][1].append(("~=", "class", token.replace("\\", "")))
        elif attr:
            steps[-1][1].append((operator or "has", attr.lower(), (value or "").strip("\"'"), flag))
        else:
            steps[-1][1].append(("pseudo", pseudo))
    return steps


def _is(node: Node, parts: list[tuple]) -> bool:
    for kind, *rest in parts:
        if kind == "pseudo":
            if rest[0].lower() == ":root" and node.tag != "html":
                return False
            continue  # a rule that may apply is taken to apply
        if kind == "tag":
            if rest[0] not in ("*", node.tag):
                return False
            continue
        name, want, *flags = rest
        if name not in node.attrs:
            return False
        have = node.attrs[name]
        if flags and flags[0] in ("i", "I"):
            have, want = have.lower(), want.lower()
        if not {"has": True, "=": have == want, "~=": want in have.split(), "^=": bool(want) and have.startswith(want),
                "$=": bool(want) and have.endswith(want), "*=": bool(want) and want in have,
                "|=": have == want or have.startswith(want + "-")}[kind]:
            return False
    return True


def _matches(node: Node, steps: list[tuple[str, list[tuple]]]) -> bool:
    if not _is(node, steps[-1][1]):
        return False
    if len(steps) == 1:
        return True
    joint, rest = steps[-1][0], steps[:-1]
    if joint == ">":
        return node.parent is not None and _matches(node.parent, rest)
    if joint in "+~":
        siblings = [child for child in node.parent.children if isinstance(child, Node)] if node.parent else []
        before = siblings[:siblings.index(node)] if node in siblings else []
        return any(_matches(one, rest) for one in (before[-1:] if joint == "+" else before))
    return any(_matches(one, rest) for one in node.up() if one is not node)


class Page:
    """A parsed document. ``faults`` lists what is wrong with its markup."""

    def __init__(self, markup: str):
        builder = _Builder()
        builder.feed(markup)
        # Text still held back here is a tag or comment that never ended.
        if re.match(r"\s*<[!/?a-z]", builder.rawdata, re.I) or (builder.rawdata.strip() and builder.cdata_elem):
            builder.fault("page ends inside a tag")
        builder.close()
        builder._drop(0, "the end")
        self.root, self.faults, self.where, self.ended = builder.root, builder.faults, builder.where, builder.ended
        self.damaged_text = "\ufffd" in markup or "\0" in markup
        self._hiding: list[list[tuple[str, list[tuple]]]] | None = None
        self._memo: dict[tuple[int, bool], bool] = {}

    # -- what is displayed ---------------------------------------------------------------

    def _rules(self) -> list[list[tuple[str, list[tuple]]]]:
        if self._hiding is None:
            self._hiding, sheets = [], []
            for node in self.root.walk():
                if node.inside("template", "noscript") or node.get("media").strip().lower() == "print":
                    continue
                if node.tag == "style":
                    sheets.append("".join(child for child in node.children if isinstance(child, str)))
                elif node.tag == "link" and "stylesheet" in node.get("rel").lower() and node.get("href").strip().lower().startswith("data:"):
                    sheets.append(urllib.parse.unquote(node.get("href").split(",", 1)[-1]))
                    if ";base64" in node.get("href").lower().split(",")[0]:
                        raise ValueError("Unreadable embedded stylesheet")
            for sheet in sheets:
                for selector, body in _selectors(sheet):
                    if not HIDING_STYLE.search(_style(body)):
                        continue
                    for one in re.split(r",(?![^(\[]*[)\]])", selector):
                        if re.search(r"::?(?:before|after|placeholder|-webkit|-moz|marker|selection|backdrop|file)", one):
                            continue
                        try:
                            self._hiding.append(_compile(one))
                        except ValueError:
                            self._hiding.append([(" ", [("tag", "*")])] if not one.strip() else _loose(one))
        return self._hiding

    def _hides(self, node: Node, certain: bool, *, control: bool = False) -> bool:
        """Whether *node* itself is not displayed. ``certain`` leaves out what only may hide it."""
        tokens = [token.lower() for token in node.classes()]
        if "hidden" in tokens and any(SHOWN_WIDE.fullmatch(token) for token in tokens):
            tokens.remove("hidden")  # hidden on a phone, shown on a wider screen
        style = _style(node.get("style"))
        if (node.tag in UNSEEN or "hidden" in node.attrs or HIDDEN_CLASSES & set(tokens)
                or re.search(r"(?:^|;)(?:display:none|visibility:hidden)", style)
                or (node.tag == "input" and node.get("type").lower() == "hidden")):
            return True
        if certain:
            return False
        if (node.tag in NOT_TEXT and not control) or HIDING_STYLE.search(style) or node.get("aria-hidden").lower() == "true" or SCRIPTED & set(node.attrs):
            return True
        if node.tag == "dialog" and "open" not in node.attrs:
            return True
        if node.parent is not None and node.parent.tag == "details" and "open" not in node.parent.attrs:
            first = next((child for child in node.parent.children if isinstance(child, Node) and child.tag == "summary"), None)
            if node is not first:
                return True
        # On the page itself such a class describes a menu or panel, unless it is the bare word.
        if any(token in HIDING_TOKENS or (HIDING_CLASS.fullmatch(token) and (node.tag not in ("html", "body") or token in
                                          ("hide", "invisible", "cloak"))) for token in tokens):
            return True
        return any(_matches(node, steps) for steps in self._rules())

    def displayed(self, node: Node, certain: bool = False) -> bool:
        """Whether *node* is shown. With ``certain``, doubt counts as shown rather than hidden."""
        key = (id(node), certain)
        if key not in self._memo:
            self._memo[key] = not self._hides(node, certain) and (node.parent is None or self.displayed(node.parent, certain))
        return self._memo[key]

    def lines(self, node: Node | None = None, *, certain: bool = False, skip=None,
              include_hidden: bool = False) -> list[str]:
        """Return text split at block boundaries. Include hidden DOM text when visibility cannot safely be assumed."""
        found, words = [], []

        def cut() -> None:
            line = _words("".join(words))
            words.clear()
            if line:
                found.append(line)

        stack: list = [node or self.root]
        while stack:
            item = stack.pop()
            if item is None:
                cut()
            elif isinstance(item, str):
                words.append(item)
            elif skip and skip(item):
                cut()
            elif (item.tag not in NOT_TEXT if include_hidden else self.displayed(item, certain)):
                block = item.tag in BLOCK
                if block:
                    cut()
                    stack.append(None)
                # Text directly in a closed <details> belongs to no element of its own.
                shut = not (certain or include_hidden) and item.tag == "details" and "open" not in item.attrs
                stack.extend(child for child in reversed(item.children) if not (shut and isinstance(child, str)))
        cut()
        return found

    def find(self, selector: str) -> list[Node]:
        """Elements matching a simple CSS selector, outside templates."""
        steps = _compile(selector)
        return [node for node in self.root.walk() if _matches(node, steps) and not node.inside("template")]

    # -- the search that was answered -----------------------------------------------------

    def field(self, name: str) -> list[tuple[str, bool]]:
        """(current value, displayed and enabled) of every form control called *name*."""
        out = []
        for node in self.root.walk():
            if node.get("name") != name or node.tag not in ("input", "select", "textarea") or node.inside("template"):
                continue
            kind = node.get("type").lower()
            shown = (not self._hides(node, False, control=True) and self.displayed(node.parent)
                     and not self._off(node) and not any("inert" in n.attrs or
                         (n.tag == "fieldset" and "disabled" in n.attrs) for n in node.up()))
            if node.tag == "select":
                options = [one for one in node.walk() if one.tag == "option"]
                chosen = [one for one in options if "selected" in one.attrs]
                chosen = (chosen if "multiple" in node.attrs else chosen[-1:] or options[:1])
                for one in chosen:
                    label = _words("".join(c for c in one.children if isinstance(c, str)))
                    out.append((_words(one.attrs["value"]) if "value" in one.attrs else label, shown))
            elif node.tag == "textarea":
                out.append((_words("".join(c for c in node.children if isinstance(c, str))), shown))
            elif kind in ("checkbox", "radio"):
                if "checked" in node.attrs:
                    out.append((_words(node.attrs.get("value", "on")), shown))
            elif kind not in ("submit", "button", "reset", "image", "file", "password"):
                out.append((_words(node.get("value")), shown))
        return out

    # -- further pages ---------------------------------------------------------------------

    def next_links(self, current: int | None = None, *, strict: bool = False) -> list[str]:
        """Where the page says its list carries on, however the link is built or labelled.

        ``current`` is the page number that was read, when the caller knows it. With ``strict``
        any button that offers more counts, not only one with a target or among page controls.
        """
        found: list[str] = []
        current = self._current_page() if current is None else current
        for node in self.root.walk():
            if node.tag == "noscript":
                found += Page("".join(c for c in node.children if isinstance(c, str))).next_links(current, strict=strict)
            keys = ("data-next-cursor", "data-next-page", "data-next-url", "data-next")
            onward = next((node.get(name).strip() for name in keys if node.get(name).strip()), "")
            if (onward and not node.inside("template") and not self._in_slides(node) and not self._off(node)
                    and (re.search(r"[/?=]|^\d+$", onward) or node.get("data-next-cursor"))):
                found.append(onward)
                continue
            if strict and node.tag == "select" and re.fullmatch(r"(?:.*[-_])?(?:page|paged|pg|page_?(?:no|num|number))", node.get("name"), re.I) and any(
                    one.tag == "option" and re.fullmatch(r"(?:page )?\d+", _words("".join(map(str, one.children))), re.I)
                    and int(re.sub(r"\D", "", "".join(map(str, one.children)))) > current for one in node.walk()):
                found.append("page list")
                continue
            role = node.get("role").lower()
            target = next((node.get(name).strip() for name in TARGETS if node.get(name).strip()), "")
            if not (node.tag in ("a", "area", "link", "button") or role in ("link", "button")
                    or (node.tag == "input" and node.get("type").lower() in ("submit", "button", "image"))
                    or (target and "href" not in node.attrs and any(NEXT_CLASS.fullmatch(t) or LOAD_MORE.fullmatch(t) for t in node.classes()))):
                continue
            if node.inside("template"):
                continue
            if "next" in node.get("rel").lower().split():
                if not (self._in_slides(node) and not PAGED.search(target)):
                    found.append(target or "rel=next")
                continue
            if node.tag == "link" or self._off(node):
                continue
            inert = not target or target.startswith("#") or (target.lower().startswith("javascript:") and re.fullmatch(
                r"javascript:\s*(?:void\(\s*0?\s*\)|;)?\s*;?", target.lower()))
            if node.tag == "a" or node.tag == "area":
                if inert and not any(node.get(n).strip() for n in TARGETS[1:]):
                    continue
                if inert:
                    target = next(node.get(n).strip() for n in TARGETS[1:] if node.get(n).strip())
            if self._in_slides(node) and not PAGED.search(target):
                continue
            text = _words("".join(c for one in node.walk() for c in one.children if isinstance(c, str)
                                  and not one.inside("script", "style", "title")))
            labels = [text, node.get("aria-label"), node.get("title"), node.get("value") if node.tag == "input" else ""]
            labels += [one.get("alt") for one in node.walk() if one.tag == "img"]
            near = [node] + ([node.parent] if node.parent is not None and node.parent.tag in ("li", "span", "div", "td") else [])
            named = any(NEXT_CLASS.fullmatch(t) or LOAD_MORE.fullmatch(t) for one in near for t in one.classes())
            says = any(label and NEXT_WORDS.fullmatch(_words(label)) for label in labels)
            pager = self._in_pager(node)
            # "See more" is as often about an article or a menu as about the next results.
            if says and not named and not pager and not PAGED.search(target) and node.get("href") and all(
                    re.fullmatch(r"\W*(?:show|view|see) more\W*", _words(label), re.I) for label in labels
                    if label and NEXT_WORDS.fullmatch(_words(label))):
                continue
            if node.tag not in ("a", "area") and not target:
                # A button that does not say where it leads may only unfold text or step through a form.
                plain = any(re.fullmatch(r"\W*(?:next|(?:show|view|see) more)\W*", _words(label), re.I) for label in labels if label)
                more = any(LOAD_MORE.fullmatch(one) for one in node.classes())
                if (says or named) and (pager or strict or more or (says and not plain)):
                    found.append(f"button {text or 'next'}"[:80])
                    continue
            elif says or named:
                found.append(target)
                continue
            number = re.fullmatch(r"\W*(?:(?:go to )?page )?(\d{1,6})\W*", text, re.I) or re.fullmatch(
                r"\W*(?:go to )?page (\d{1,6})\W*", _words(node.get("aria-label")), re.I)
            paged = PAGED.search(target)
            if re.search(r"[?&](?:cursor|after)=[^&#\s]+", target, re.I) and "prev" not in node.get("rel").split() and not any(
                    BACK.search(_words(label)) for label in labels if label):
                found.append(target)
                continue
            if number and int(number[1]) > current:
                scripted = strict and re.match(r"javascript:", target, re.I) and re.search(rf"\b{number[1]}\b", target)
                if pager or scripted or (paged and paged[1] == number[1]) or re.search(rf"Page\${number[1]}\b", target):
                    found.append(target or f"page {number[1]}")
                continue
            if number:
                continue
            back = any(label and BACK.search(_words(label)) for label in labels) or any("prev" in t.lower() for one in near for t in one.classes())
            later = bool(paged and paged[1].isdigit() and int(paged[1]) > current)
            if not back and (any(label and ONWARD.fullmatch(_words(label)) for label in labels) and (pager or later) or strict and (
                    later or (pager and "current" not in " ".join(node.classes()) and not node.get("aria-current")))):
                found.append(target)
        for line in self.lines(certain=True):
            for number, total in re.findall(r"\bPage (\d+) of (\d+)\b", line, re.I):
                if int(number) < int(total):
                    found.append(f"Page {number} of {total}")
        return found

    def _current_page(self) -> int:
        """The page number the page controls mark as this one, or 1."""
        plain = []
        for node in self.root.walk():
            if node.tag in ("span", "li", "strong", "b", "em", "td") and self._in_pager(node) and not node.inside("a", "template") and (
                    len(node.children) == 1 and isinstance(node.children[0], str) and re.fullmatch(r"\s*\d{1,6}\s*", node.children[0])):
                plain.append(int(node.children[0]))
            marked = node.get("aria-current").lower() in ("page", "true") or any(
                t.lower() in ("current", "active", "is-active", "selected", "is-current") for t in node.classes())
            if marked and self._in_pager(node) and not node.inside("template"):
                text = _words("".join(c for one in node.walk() for c in one.children if isinstance(c, str)))
                number = re.fullmatch(r"\D*(\d{1,6})\D*", text)
                if number:
                    return int(number[1])
        # The one number among the page controls that is not a link.
        return plain[0] if len(set(plain)) == 1 else 1

    @staticmethod
    def _in_pager(node: Node) -> bool:
        return any(PAGER.search(f'{one.get("class")} {one.get("id")} {one.get("aria-label")}') for one in node.up()
                   if one.tag not in ("html", "body", "#page", "main"))

    @staticmethod
    def _in_slides(node: Node) -> bool:
        return any(SLIDES.search(f'{one.get("class")} {one.get("id")} {one.get("aria-roledescription")}') for one in node.up()
                   if one.tag not in ("html", "body", "#page", "main"))

    @staticmethod
    def _off(node: Node) -> bool:
        def off(one: Node) -> bool:
            return ("disabled" in one.attrs or one.get("aria-disabled").lower() == "true"
                    or any("disabled" in token.lower() for token in one.classes()))
        return off(node) or (node.parent is not None and node.parent.tag in ("li", "span", "td") and off(node.parent))


def _loose(selector: str) -> list[tuple[str, list[tuple]]]:
    """An unreadable selector is taken to match any element that carries one of its names."""
    names = re.findall(r"[.#]([\w-]+)", selector)
    return [(" ", [("~=", "class", names[-1])])] if names else [(" ", [("tag", "*")])]


def read(markup: str) -> Page:
    return Page(markup)


def links(markup: str) -> list[str]:
    """Where the displayed links lead."""
    page = Page(markup)
    return [node.get("href").strip() for node in page.find("a[href]") if page.displayed(node)]


def visible(markup: str) -> str:
    """The words a reader sees, single-spaced: no scripts, comments, templates or hidden parts."""
    return " ".join(Page(markup).lines())


def loaded(markup: str, *, aside: tuple[str, ...] = ()) -> None:
    """Refuse a populated page that is cut off, or says in a line of its own that part of its list did not load.

    For every page of a longer list. ``whole_list`` includes this and is for the last page.
    """
    page = Page(markup)
    if not page.ended:
        raise ValueError("Incomplete page")
    _loaded(page, aside)


def _loaded(page: Page, aside: tuple[str, ...]) -> None:
    for line in page.lines(certain=True):
        failed = PART_FAILED.search(line) if len(line) < 200 and line not in aside else None
        if failed:
            raise ValueError(f"Part of the page did not load: {failed[0]}")


def next_page(markup: str, *, current: int | None = None, aside: tuple[str, ...] = ()) -> str | None:
    """Where a populated page says its list carries on, however the link is built, quoted or labelled.

    Refuses a page that displays, in a line of its own, that part of the list did not load.
    ``current`` is the page number that was read, when known. ``aside`` holds full lines known to
    be about something else.
    """
    page = Page(markup)
    _loaded(page, aside)
    found = page.next_links(current)
    return found[0] if found else None


def whole_list(markup: str, *, current: int | None = None, aside: tuple[str, ...] = ()) -> None:
    """Refuse a populated page that is cut off or is not all of its list: see ``next_page``."""
    page = Page(markup)
    # Populated lists can isolate and report unreadable rows. Empty answers
    # still require undamaged text throughout the document in _whole.
    if not page.ended or "\0" in markup or any(
            re.search(r"not closed before (?:</(?:html|body|main)>|the end)|page ends inside", fault)
            for fault in page.faults):
        raise ValueError("Incomplete page")
    _loaded(page, aside)
    links = page.next_links(current)
    if links:
        raise ValueError(f"Unread next page: {links[0][:120]}")
    for line in page.lines(certain=True):
        shown = RANGE.search(line) if line not in aside else None
        if shown:
            last, total = (int(number.replace(",", "")) for number in shown.groups() if number)
            if last < total:
                raise ValueError(f"The page shows only part of its list: {line[:80]!r}")


def whole(markup: str, *, damage: tuple[str, ...] = ()) -> None:
    """The document is complete and its markup has no damage other than *damage*."""
    _whole(Page(markup), damage)


def _whole(page: Page, damage: tuple[str, ...] = ()) -> None:
    if not page.ended or page.damaged_text:
        raise ValueError("Incomplete page")
    unknown = Counter(page.faults) - Counter(damage)
    if unknown:
        raise ValueError(f"Malformed page: {next(iter(unknown))}")


def no_failure(markup: str, *, aside: tuple[str, ...] = ()) -> None:
    """Nothing the page may show says that the list did not load, or has not finished loading."""
    _no_failure(Page(markup), aside)


def _no_failure(page: Page, aside: tuple[str, ...] = ()) -> None:
    for line in page.lines(certain=True):
        if line in aside:
            continue
        found = FAILURE.search(line)
        if found:
            raise ValueError(f"The page reports a loading problem: {found[0]}")
        found = PENDING.search(line)
        if found:
            raise ValueError(f"The page has not finished loading: {found[0]}")
    for node in page.root.walk():
        if page.displayed(node, certain=True) and (node.get("aria-busy").lower() == "true" or node.tag == "progress"
                                                   or node.get("role").lower() == "progressbar"):
            raise ValueError("The page has not finished loading")


def check(page: str, *, region: str, notice: str, fields: dict[str, str] | None = None, heading: str | None = None,
          damage: tuple[str, ...] = (), aside: tuple[str, ...] = (), beside: tuple[str, ...] = (), other_list: bool = False) -> None:
    """Refuse *page* unless it displays a finished, empty list for what was asked.

    ``region``   a simple CSS selector for the one element the source shows its answer in. It is
                 chosen from the tree of the whole document.
    ``notice``   a line or sentence the region must display, in full: the source's own notice or zero count.
                 Put the query in it when the source does.
    ``fields``   form controls that must show the search that was made, as {name: current value}.
    ``heading``  a full line the page must display that names what was asked, such as "Results for kea".
    ``damage``   the markup faults the source's own page is known to have, once for each time it has
                 them. Any other is refused, and so is any fault inside the region.
    ``aside``    full lines known to be about something other than the list, such as a phone notice.
    ``beside``   selectors for parts of the region that are not the list, such as a menu. Apart from these,
                 headings, form controls and advice on searching again, only the notice may be displayed there.
    ``other_list``  the notice says that a different list follows, so next pages and counts belong to that one.
    """
    if not notice or not notice.strip():
        raise ValueError("No notice to look for")
    tree = Page(page)
    _whole(tree, damage)
    found = tree.find(region)
    if len(found) != 1:
        raise ValueError(f"Expected one results area, found {len(found)}")
    area = found[0]
    if not tree.displayed(area):
        raise ValueError("The results area is not displayed")
    if any(area in node.up() for node in tree.where):
        raise ValueError("Malformed results area")
    _no_failure(tree, aside)
    if any(LOADING_CLASSES & {token.lower() for token in node.classes()} for node in area.up()):
        raise ValueError("The results area has not finished loading")
    links = [] if other_list else tree.next_links(strict=True)
    if links:
        raise ValueError(f"Unread next page: {links[0][:120]}")
    for node in tree.root.walk():
        if node.tag == "meta" and node.get("http-equiv").lower() == "refresh" and re.search(r"url|^\s*\d\d?\s*(?:;|$)", node.get("content"), re.I):
            raise ValueError("The page is about to move on")
        if node.tag == "template" and "shadowrootmode" in node.attrs and (node.parent in area.up() or area in node.up()):
            raise ValueError("The page is drawn from a template that cannot be read")
        if area in node.up() and node.tag in ("iframe", "embed", "object") and tree.displayed(node.parent):
            raise ValueError("The results area holds another page")
        if area in node.up() and LOADING_CLASSES.intersection(t.lower() for t in node.classes()) and tree.displayed(node):
            raise ValueError("The results area has not finished loading")
        near = area in node.up() or node in area.up()
        for label in (node.get("alt"), node.get("aria-label"), node.get("title")):
            if label and label not in aside and (PENDING.search(_words(label)) or near and FAILURE.search(_words(label))) and tree.displayed(node):
                raise ValueError(f"The page reports a problem: {label[:80]}")
    lines = tree.lines(area)
    wanted = same(notice)
    notice_lines = {same(line) for start in range(len(lines))
                    for end in range(start + 1, min(start + 7, len(lines) + 1))
                    if same(" ".join(lines[start:end])) == wanted for line in lines[start:end]}
    if not notice_lines and not any(same(part) == wanted for line in lines for part in re.split(r"(?<=[.!?])\s+", line)):
        raise ValueError("The page does not visibly say that nothing is listed")
    for line in lines:
        counted = COUNTED.search(line)
        if counted and not other_list and line not in aside:
            raise ValueError(f"The page says nothing is listed and also {line[:80]!r}")
    others = [node for selector in beside for node in tree.find(selector)]
    for line in tree.lines(area, skip=lambda node: node in others or _furniture(node)):
        parts = [same(part) for part in re.split(r"(?<=[.!?])\s+", line)]
        if line not in aside and same(line) not in notice_lines and not all(
                part == wanted or ADVICE.fullmatch(part) for part in parts):
            raise ValueError(f"The results area also shows {line[:80]!r}")
    shown = tree.lines()
    for line in [] if other_list else shown:
        if line in aside:
            continue
        positive_range = any(int(n.replace(",", "")) for match in RANGE.finditer(line)
                             for n in match.groups() if n)
        if positive_range or RESULTS.search(line) or CONTRARY.search(line):
            raise ValueError(f"The page says nothing is listed and also {line[:80]!r}")
    if heading is not None and same(heading) not in map(same, shown):
        raise ValueError("The page answers a different search")
    asked = {same(value) for value in (fields or {}).values() if value}
    if not asked and heading and (echo := ANSWERED.search(heading)):
        asked.add(same(echo[1] or echo[2]))
    for name, value in (fields or {}).items():
        now = tree.field(name)
        if not any(on and same(current) == same(value) for current, on in now) or any(
                current and same(current) != same(value) for current, _ in now):
            raise ValueError("The page answers a different search")
    if asked:
        for line in shown:
            answered = ANSWERED.search(line)
            if answered and same(answered[1] or answered[2]) not in asked:
                raise ValueError("The page answers a different search")


def _furniture(node: Node) -> bool:
    """A control or a heading that is not a link, rather than an entry in a list."""
    if node.tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
        return not any(one.tag == "a" for one in node.walk())
    return node.tag in ("label", "select", "button", "legend", "summary")


def blank(markup: str, *, region: str, damage: tuple[str, ...] = ()) -> None:
    """Refuse *markup* unless it is a finished page whose list area holds nothing at all.

    Only for the page after the last one of a list that was read. A blank space is never proof that
    a list is empty: a list that failed can look the same.
    """
    page = Page(markup)
    _whole(page, damage)
    found = page.find(region)
    if len(found) != 1 or not page.displayed(found[0]) or any(found[0] in node.up() for node in page.where):
        raise ValueError("The list area is missing, hidden or malformed")
    _no_failure(page)
    if page.next_links(strict=True):
        raise ValueError("Unread next page")
    if any(isinstance(child, Node) or child.strip() for child in found[0].children):
        raise ValueError("The list area is not blank")


_ERROR_KEYS = frozenset("error errors errormessage error_message errormsg error_msg errorcode error_code errordescription "
                        "error_description errordetails error_details fault faults exception exceptions failure failures "
                        "faultstring haserror has_error haserrors has_errors iserror is_error".split())
_GOOD_KEYS = frozenset("success ok succeeded successful issuccess is_success complete completed iscomplete is_complete".split())
_BAD_KEYS = frozenset("partial ispartial is_partial partialresults partial_results incomplete incomplete_results incompleteresults "
                      "truncated istruncated is_truncated timedout timed_out timeout terminated_early exceededtransferlimit has_more hasmore has_more_results hasmoreresults".split())
_BAD_STATES = frozenset("error errors failed failure fail partial incomplete pending loading running queued timeout timed_out "
                        "unavailable processing in_progress".split())


def no_error(data, *, ignore: tuple[str, ...] = ()):
    """Return decoded JSON unless it also reports an error, a failure or a partial answer.

    An error is refused wherever it is. A state or a message is only read on the envelope: the
    objects on the way to the records, which are the objects held in a list of more than one.
    ``ignore`` names keys that mean something else at this source.
    """
    def look(value, depth: int, envelope: bool) -> None:
        if isinstance(value, list):
            for item in value:
                if isinstance(item, (dict, list)):
                    look(item, depth + 1, envelope and len(value) == 1)
            return
        if not isinstance(value, dict) or depth > 12:
            return
        for name, item in value.items():
            key = str(name).lower().replace("-", "_").lstrip("_@$")
            if name in ignore:
                continue
            nothing = item is None or item is False or item in ("", [], {}, 0, "0", "none", "None", "null", "false", "False",
                                                                "ok", "OK", "Success", "success", "NoError")
            # A timeout that is a setting, not an event, is a number.
            setting = key == "timeout" and (type(item) in (float, int) or str(item).isdigit())
            if (key in _ERROR_KEYS or (envelope and key in _BAD_KEYS and not setting)) and not nothing:
                raise ValueError(f"The reply reports a problem: {name}: {str(item)[:120]}")
            if envelope and isinstance(item, list) and item and all(isinstance(one, str) for one in item):
                item = " ".join(item)
            if envelope and key in ("status", "statuscode", "status_code", "code", "httpstatus", "http_status") and re.fullmatch(
                    r"[45]\d\d", str(item)) and not isinstance(item, (dict, list)):
                raise ValueError(f"The reply reports a problem: {name}: {item}")
            if key == "shards" and isinstance(item, dict) and (item.get("failed") or item.get("skipped_failed")):
                raise ValueError("The reply reports a problem: a part of the index failed")
            if envelope and isinstance(item, (str, bool, int)):
                word = str(item).strip().lower()
                if (key in _GOOD_KEYS and word in ("false", "0", "no")) or (
                        key in ("status", "state", "result", "outcome") and word in _BAD_STATES) or (
                        key in ("message", "messages", "msg", "detail", "warning", "warnings", "notice") and isinstance(item, str)
                        and (FAILURE.search(item) or PENDING.search(item))):
                    raise ValueError(f"The reply reports a problem: {name}: {word[:120]}")
            look(item, depth + 1, envelope)

    look(data, 0, True)
    return data
