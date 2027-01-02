#!/usr/bin/env python3
"""Read the body of a New Zealand Customs Service web page as headed sections."""
from __future__ import annotations

import re
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urljoin

from runner import NZ, SourceError
import empty_page

BLOCKS = {"p", "li", "h1", "h2", "h3", "h4", "h5", "summary", "td", "th", "dt", "dd"}
SKIP = {"script", "style", "svg", "nav", "aside", "button", "ol.breadcrumb"}
VOID = {"br", "img", "input", "hr", "path", "meta", "link", "source", "wbr"}


class _Reader(HTMLParser):
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.stack, self.hidden = base, [], 0
        self.blocks, self.tiles, self.title, self.updated = [], [], "", ""
        self.main = self.done = False
        self.now, self.link, self.tile = None, None, None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if tag == "main":
            self.main = True
        if not self.main or self.done:
            return
        if tag == "br" and self.now:
            self.now["text"] += "\n"
        if tag in VOID:
            return
        skip = tag in SKIP or "breadcrumb" in classes
        self.stack.append((tag, skip))
        self.hidden += skip
        if self.hidden:
            return
        if tag == "a" and "tile" in classes:
            self.tile = {"url": urljoin(self.base, attrs.get("href") or ""), "title": "", "text": ""}
        if tag == "div":
            self.flush()
        elif tag in BLOCKS:
            self.flush()
            inside = [t for t, _ in self.stack]
            if tag == "p" and "li" in inside:
                tag = "li"
            self.now = {"tag": tag, "text": "", "links": [], "depth": inside.count("ul") + inside.count("ol"),
                        "accordion": "details" in inside}
        elif tag == "a" and attrs.get("href") and self.now:
            self.link = {"url": urljoin(self.base, attrs["href"]), "at": len(self.now["text"])}

    def handle_startendtag(self, tag, attrs):
        if tag == "br":
            self.handle_starttag(tag, attrs)

    def handle_data(self, text):
        if not self.main:
            return
        if self.done or self.hidden:
            return
        if self.tile is not None:
            in_text = any(t == "p" for t, _ in self.stack)
            self.tile["text" if in_text else "title"] += text
        elif self.now is not None:
            self.now["text"] += text
        elif text.strip():
            self.now = {"tag": "p", "text": text, "links": [], "depth": 0,
                        "accordion": any(t == "details" for t, _ in self.stack)}

    def handle_endtag(self, tag):
        if not self.main or self.done or tag in VOID:
            return
        if tag == "a" and not self.hidden:
            if self.tile is not None:
                self.tiles.append({k: " ".join(v.split()) for k, v in self.tile.items()})
                self.tile = None
            elif self.link and self.now:
                name = " ".join(self.now["text"][self.link["at"]:].split())
                if name and self.link["url"].startswith("http"):
                    self.now["links"].append({"text": name, "url": self.link["url"]})
            self.link = None
        if tag in BLOCKS or tag in ("ul", "ol", "div", "details", "section"):
            self.flush()
        while self.stack:
            name, skip = self.stack.pop()
            self.hidden -= skip
            if name == tag:
                break
        if tag == "details":
            self.blocks.append({"tag": "/details"})
        if tag == "main":
            self.done = True

    def flush(self):
        block, self.now, self.link = self.now, None, None
        if not block or self.tile is not None:
            return
        lines = [" ".join(line.split()) for line in block["text"].split("\n")]
        block["text"] = "\n".join(line for line in lines if line)
        if block["text"]:
            self.blocks.append(block)


def page(markup, base):
    """Return title, updated (ISO, New Zealand time), sections and tiles. Damaged or partial pages raise."""
    if markup.count("</main>") != 1 or "</html>" not in markup[-400:]:
        raise SourceError("the Customs page is incomplete or its layout has changed")
    empty_page.whole_list(markup)
    reader = _Reader(base)
    reader.feed(markup)
    reader.close()
    title = next((b["text"] for b in reader.blocks if b["tag"] == "h1"), None)
    if not title:
        raise SourceError("the Customs page has no title")
    stamp = re.search(r"Page updated:\s*(\d{1,2})[.:](\d\d)\s*([ap]m)\s+(\d{1,2} \w+ \d{4})", markup)
    updated = None
    if stamp:
        when = datetime.strptime(f"{stamp[1]}:{stamp[2]} {stamp[3]} {stamp[4]}", "%I:%M %p %d %B %Y")
        updated = when.replace(tzinfo=NZ).isoformat(timespec="minutes")
    sections, group, current = [], None, None

    def start(heading, parent, accordion):
        sections.append({"heading": heading, "under": parent, "accordion": accordion, "lines": [], "links": []})
        return sections[-1]

    for block in reader.blocks:
        tag = block["tag"]
        if tag == "/details":
            current = None
            continue
        if tag == "h1":
            current = start(title, None, False)
            continue
        text = block["text"]
        if tag == "summary":
            current = start(text, group, True)
        elif tag[0] == "h" and tag[1:].isdigit() and not block["accordion"]:
            if tag == "h2":
                group = text
            current = start(text, None if tag == "h2" else group, False)
        else:
            if text.startswith("Page updated:"):
                continue
            if current is None:
                current = start(group or title, None, False)
            mark = "  " * max(0, block["depth"] - 1) + "- " if tag == "li" else "## " if tag[0] == "h" else ""
            current["lines"].append(mark + text.replace("\n", " "))
        current["links"] += block["links"]
    return {"title": title, "updated": updated, "tiles": reader.tiles,
            "sections": [s for s in sections if s["lines"] or s["links"]]}
