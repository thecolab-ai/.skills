"""Project source HTML onto markup that can substantiate a visible result."""

import re
from html import unescape
from html.parser import HTMLParser


VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
STRIKE = re.compile(r"(?:^|;)\s*text-decoration(?:-line)?\s*:[^;}]*\bline-through\b", re.I)
HIDE = re.compile(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse))\b", re.I)
ATTRIBUTE = re.compile(r"\[\s*([\w:-]+)(?:\s*([~|^$*]?=)\s*(?:\"([^\"]*)\"|'([^']*)'|([^\]\s]+)))?\s*\]")
TOKEN = re.compile(r"[.#][\w-]+|\[[^\]]+\]|[\w-]+|\*")


def compound_matches(selector, node):
    tag, attrs, _, _ = node
    tokens = TOKEN.findall(selector)
    if not tokens or "".join(tokens) != selector:
        return False
    for token in tokens:
        if token.startswith("."):
            if token[1:] not in (attrs.get("class") or "").split():
                return False
        elif token.startswith("#"):
            if attrs.get("id") != token[1:]:
                return False
        elif token.startswith("["):
            match = ATTRIBUTE.fullmatch(token)
            if not match:
                return False
            name, op, *values = match.groups()
            if name.lower() not in attrs:
                return False
            if op:
                actual = attrs[name.lower()] or ""
                value = next(value for value in values if value is not None)
                if not {"=": actual == value, "~=": value in actual.split(),
                        "|=": actual == value or actual.startswith(value + "-"),
                        "^=": actual.startswith(value), "$=": actual.endswith(value),
                        "*=": value in actual}[op]:
                    return False
        elif token != "*" and token.lower() != tag:
            return False
    return True


def selector_matches(parts, stack):
    index = len(stack) - 1
    if index < 0 or not compound_matches(parts[-1], stack[index]):
        return False
    pos = len(parts) - 2
    while pos >= 0:
        index -= 1
        if parts[pos] == ">":
            pos -= 1
            if pos < 0 or index < 0 or not compound_matches(parts[pos], stack[index]):
                return False
        else:
            while index >= 0 and not compound_matches(parts[pos], stack[index]):
                index -= 1
            if index < 0:
                return False
        pos -= 1
    return True


class Projection(HTMLParser):
    def __init__(self, source, keep_scripts, markers, prices, selectors=(), retain_hidden=None):
        super().__init__(convert_charrefs=False)
        self.source = source
        self.lines = [0] + [match.end() for match in re.finditer("\n", source)]
        self.keep_scripts = keep_scripts
        self.markers = markers
        self.prices = prices
        self.selectors = selectors
        self.retain_hidden = retain_hidden
        self.stack = []
        self.inert = None
        self.edits = []
        self.styles = []
        self.boundaries = []
        self.inline_scripts = []
        self.feed(source)
        self.close()
        if self.inert is not None:
            start, _, tag = self.inert
            self.edits.append((start, len(source), ""))

    def position(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def handle_starttag(self, tag, attrs):
        self.start(tag, attrs, tag in VOID)

    def handle_startendtag(self, tag, attrs):
        self.start(tag, attrs, tag in VOID or tag == "svg" or any(node[0] == "svg" for node in self.stack))

    def start(self, tag, attrs, void):
        attrs = dict(attrs)
        style = attrs.get("style") or ""
        start = self.position()
        end = start + len(self.get_starttag_text())
        if (self.inert is None and tag == "template" and re.fullmatch(r"B:[0-9a-f]+", attrs.get("id") or "")
                and self.source.startswith("</template>", end)):
            self.boundaries.append(attrs["id"][2:])
        hidden = "hidden" in attrs or HIDE.search(style)
        if hidden and self.retain_hidden:
            hidden = not re.search(self.retain_hidden, self.get_starttag_text(), re.I)
        if self.inert is None and (tag in {"template", "style", "noscript"}
                                  or (tag == "script" and not self.keep_scripts)
                                  or hidden):
            if void:
                self.edits.append((start, end, ""))
            else:
                self.inert = (start, len(self.stack), tag)
        if void:
            return
        struck = self.prices and bool(STRIKE.search(style))
        self.stack.append((tag, attrs, end, struck))
        if self.prices and self.inert is None and not struck and tag not in {"s", "strike", "del"} and any(
                selector_matches(parts, self.stack) for parts in self.selectors):
            self.stack[-1] = (tag, attrs, end, True)

    def handle_endtag(self, tag):
        floor = self.inert[1] if self.inert else 0
        for index in range(len(self.stack) - 1, floor - 1, -1):
            name, attrs, content, _ = self.stack[index]
            if name != tag:
                continue
            if self.inert is not None and index == floor:
                start, _, root = self.inert
                if root == "style":
                    self.styles.append(self.source[content:self.position()])
                end = self.source.find(">", self.position()) + 1
                marker = self.markers.get(root, "")
                self.edits.append((start, end, marker(self.source[content:self.position()]) if callable(marker) else marker))
                self.inert = None
            elif name == "script" and self.inert is None and self.keep_scripts:
                end = self.position()
                data = self.source[content:end]
                self.inline_scripts.append((attrs, data))
                escaped = re.sub(r"<(?=/?[a-zA-Z]|!--)", lambda match: r"\u003c", data)
                if escaped != data:
                    self.edits.append((content, end, escaped))
            del self.stack[index:]
            break

    def handle_comment(self, data):
        if self.inert is None:
            start = self.position()
            end = self.source.find(">", start + 4 + len(data)) + 1
            marker = self.markers.get("comment", "")
            self.edits.append((start, end, marker(data) if callable(marker) else marker))

    def parse_comment(self, start, report=True):
        end = super().parse_comment(start, report)
        if end == -1:
            if self.inert is None:
                self.edits.append((self.position(), len(self.source), ""))
            return len(self.rawdata)
        return end

    def handle_data(self, data):
        if self.prices and self.inert is None and data.strip() and any(
                node[3] for node in self.stack) and not any(node[0] == "script" for node in self.stack):
            start = self.position()
            self.edits.append((start, start + len(data), "<s>" + data + "</s>"))

    def handle_entityref(self, name):
        self.entity(name, "&")

    def handle_charref(self, name):
        self.entity(name, "&#")

    def entity(self, name, prefix):
        start = self.position()
        end = start + len(prefix) + len(name)
        self.handle_data(self.source[start:end + (self.source[end:end + 1] == ";")])

    def result(self):
        start = 0
        parts = []
        for left, right, value in self.edits:
            parts.extend((self.source[start:left], value))
            start = right
        return "".join(parts) + self.source[start:]


def visible_html(source, *, keep_scripts=False, markers=None, prices=False, retain_hidden=None):
    """Remove inert subtrees and mark CSS-struck text; leave active markup unchanged.

    Retain hidden opening tags matched by a source-specific pattern only when
    the caller already validates those containers (e.g. to report a skipped row).
    """
    markers = markers or {}
    projection = Projection(source, keep_scripts, markers, False, retain_hidden=retain_hidden)
    if not prices:
        return projection.result()
    selectors = []
    for css in projection.styles:
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        for selector_list, block in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            if STRIKE.search(block):
                for selector in re.split(r",(?![^\[]*\])", selector_list):
                    parts = re.findall(r"(?:\[[^\]]+\]|[^\s>\[])+|>", selector)
                    if parts:
                        selectors.append(parts)
    return Projection(source, keep_scripts, markers, True, selectors, retain_hidden).result()


def unstruck_prices(markup, *, amount_context=False):
    """Reject struck amounts in a fragment expected to contain only active prices."""
    strikes = re.findall(r"<(s|strike|del)\b[^>]*>(.*?)</\1\s*>", markup, re.I | re.S)
    amounts = [unescape(re.sub(r"<[^>]*>", "", text)) for _, text in strikes]
    if any("$" in amount or (amount_context and re.search(r"\d", amount)) for amount in amounts) or re.search(
            r"\$[^<]*<(?:s|strike|del)\b[^>]*>\s*\d", markup, re.I):
        raise ValueError("Crossed-out price")
    return markup


def page_generated_comment(data):
    """Keep the ACT CMS timestamp, not arbitrary markup in comments."""
    stamps = re.findall(r"(?m)^\s*Page generated:[ \t]*(\d+ \w+ \d{4} \d\d:\d\d:\d\d)[ \t\r]*$", data)
    return "".join(f"<!-- Page generated: {stamp}\n-->" for stamp in stamps)


def streamed_panel(source):
    """Recognise a uniquely committed React streaming boundary without running JS."""
    projection = Projection(source, True, {}, False)
    types = {"", "text/javascript", "application/javascript"}
    for attrs, _ in projection.inline_scripts:
        if re.fullmatch(r"/cdn-cgi/scripts/[0-9a-f]+/cloudflare-static/rocket-loader\.min\.js", attrs.get("src") or ""):
            settings = re.fullmatch(r"([0-9a-f]+)-\|\d+", attrs.get("data-cf-settings") or "")
            if settings:
                types.add(settings[1] + "-text/javascript")
    scripts = [code for attrs, code in projection.inline_scripts if "src" not in attrs and "nomodule" not in attrs
               and (attrs.get("type") or "").lower() in types]
    panels = []
    for boundary in projection.boundaries:
        target = f'<div hidden id="S:{boundary}">'
        instruction = re.escape(f'$RC("B:{boundary}","S:{boundary}")')
        committed = [code for code in scripts if re.fullmatch(instruction + r";?", code.strip())
                     or ("$RC=function(a,b)" in code and re.search(r";" + instruction + r";?\s*$", code))]
        if len(committed) == 1 and source.count(target) == 1:
            panels.append(target)
    return "^" + re.escape(panels[0]) + "$" if len(panels) == 1 else None
