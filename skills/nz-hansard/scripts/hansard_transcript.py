"""Parse the sitting-day transcript served by the Hansard JSON feed.

The feed returns one HTML string per sitting. Headings and speakers are marked
with ``Hps*`` classes, so attribution follows Parliament's own tags and never
guesses a speaker from the look of the text.
"""
from __future__ import annotations

import re
import unicodedata
from html.parser import HTMLParser

SITE = "https://hansard.parliament.nz"
HEADINGS = {"HpsProceedingHeading": "section", "HpsSubjectHeading": "title", "HpsSubproceedingHeading": "subheading"}
SPEAKER_TAGS = {"HpsBy", "HpsByToc"}
SPEECH_TAGS = {"HpsNormal", "HpsItem", "HpsItemSL1", "HpsItemSL2", "HpsContinued"}
STATUS = {"Final": "official", "Corrected": "corrected", "Draft": "provisional"}

# Record-keeping lines that share the preceding speaker's tag. They end that
# speaker's turn so they are not quoted as the member's words.
_PROCEDURE = re.compile(
    r"^(?:Motion|Bills?|Amendments?|New (?:Part|clause)|Parts?|Clauses?|Schedules?|Title|Leave)\b.{0,200}"
    r"(?:agreed to|read a \w+ time|referred to .+|granted|refused)\.?$"
    r"|^(?:Debate|Sitting) (?:interrupted|adjourned|suspended|resumed)\b"
    r"|laid on the Table of the House\.?$"
    r"|^(?:A|The) (?:party|personal) vote was called\b"
    r"|^The (?:House adjourned|result (?:corrected|was))\b"
)
_DATE_HEADING = re.compile(r"^(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day, \d{1,2} [A-Z][a-z]+ \d{4}\b")


def slug(value: str) -> str:
    folded = unicodedata.normalize("NFKD", value.replace("—", "-").replace("–", "-")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", folded).strip("-")[:80]


def plain_id(value: object) -> str:
    return re.sub(r"[^0-9a-f]", "", str(value).lower())


class _Paragraphs(HTMLParser):
    """Collect each <p> with its Hps classes, ids and speaker text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.paragraphs: list[dict] = []
        self.current: dict | None = None
        self.spans: list[str] = []
        self.pending_ids: list[str] = []

    def _finish(self) -> None:
        if self.current is not None:
            self.paragraphs.append(self.current)
        self.current, self.spans = None, []

    def handle_starttag(self, tag: str, attrs) -> None:
        values = dict(attrs)
        if tag == "p":
            self._finish()
            self.current = {"classes": set((values.get("class") or "").split()), "ids": self.pending_ids, "before": "", "by": "", "after": "", "speaker_id": None}
            self.pending_ids = []
        elif tag == "div":
            self._finish()
        elif tag == "a" and values.get("data-id"):
            self.pending_ids.append(plain_id(values["data-id"]))
        elif tag == "span" and self.current is not None:
            name = values.get("class") or ""
            self.spans.append(name)
            self.current["classes"].add(name)
            if values.get("id"):
                if name == "HpsNormal":
                    self.current["speaker_id"] = plain_id(values["id"])
                else:
                    self.current["ids"].append(plain_id(values["id"]))
        elif tag == "br":
            self.handle_data(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"p", "div"}:
            self._finish()
        elif tag == "span" and self.spans:
            self.spans.pop()

    def handle_data(self, data: str) -> None:
        if self.current is None:
            return
        if any(name in SPEAKER_TAGS for name in self.spans) and not self.current["after"].strip():
            self.current["by"] += data
        else:
            self.current["after" if self.current["by"].strip() else "before"] += data

    def close(self) -> None:
        super().close()
        self._finish()


def _clean(value: str) -> str:
    return " ".join(value.split())


def _speaker(paragraph: dict) -> dict[str, object]:
    before = re.sub(r"^\d+\.\s*", "", _clean(paragraph["before"]))
    by, after = _clean(paragraph["by"]), _clean(paragraph["after"])
    delegate = re.match(r"^(.+?) on behalf of(?: the)?$", before)
    published = delegate.group(1) if delegate else by
    time = re.search(r"\s*\((\d{1,2}:\d{2})\)\s*:?$", published)
    if time:
        published = published[: time.start()]
    published = published.rstrip(": ")
    behalf = by if delegate else None
    for source in ("published", "after"):
        found = re.match(r"^(.*?)\s*\bon behalf of (?:the )?([^:]+?)(?:: (.*))?$", published if source == "published" else after)
        if found and behalf is None and (source == "published" or (not found.group(1) and found.group(3) is not None)):
            behalf = found.group(2)
            if source == "published":
                published = found.group(1)
            else:
                after = found.group(3)
    match = re.match(r"^(.*?)\s*\(([^()]*)\)$", published)
    addressed = re.match(r"^to (?:the )?([^:]+?):\s*(.*)$", after)
    return {
        "speaker": match.group(1) if match else published, "role_or_party": match.group(2) if match else None,
        "speaker_as_published": published, "time": time.group(1) if time else None,
        "on_behalf_of": behalf, "addressed_to": addressed.group(1) if addressed else None,
        "text": addressed.group(2) if addressed else after.lstrip(": "),
    }


def parse_transcript(html: str, daily: dict[str, object], retrieved_at: str) -> dict[str, object]:
    """Turn one sitting's feed HTML and its daily search record into debates and speaker turns."""
    sitting_date, status = str(daily["sitting_date"]), daily["transcript_status"]
    source_url = f"{SITE}/hansard-transcript/{sitting_date}"
    parser = _Paragraphs(); parser.feed(html); parser.close()
    debates: list[dict[str, object]] = []
    section, section_id = None, None
    current: dict | None = None
    turn: dict | None = None
    speaker_id = None

    def start(title: str, ids: list[str]) -> dict:
        debate = {"id": "", "section": section, "title": title, "subheadings": [], "text": [], "turns": [], "feed_ids": set(ids), "section_id": section_id,
                  "source_url": source_url, "transcript_source_url": source_url, "retrieved_at": retrieved_at, "transcript_status": status}
        debates.append(debate)
        return debate

    for paragraph in parser.paragraphs:
        text = _clean(paragraph["before"] + paragraph["by"] + paragraph["after"])
        if not text:
            continue
        heading = next((kind for name, kind in HEADINGS.items() if name in paragraph["classes"]), None)
        if heading:
            turn = None
            if heading in {"section", "title"} and _DATE_HEADING.match(text):
                section, section_id, current = None, None, None
            elif heading == "section":
                section, section_id, current = text, (paragraph["ids"] or [None])[0], None
            elif heading == "title" or current is None:
                current = start(text, paragraph["ids"])
            else:
                current["subheadings"].append(text)
                current["feed_ids"].update(paragraph["ids"])
            continue
        if current is None:
            if section is None:
                continue  # sitting-day preamble
            current = start(section, [section_id] if section_id else [])
        current["text"].append(text)
        current["feed_ids"].update(paragraph["ids"])
        if paragraph["by"].strip():
            turn = {**_speaker(paragraph), "debate": current}
            current["turns"].append(turn)
            speaker_id = paragraph["speaker_id"]
        elif turn is not None:
            same = paragraph["speaker_id"] is None or paragraph["speaker_id"] == speaker_id
            spoken = same and "HpsDivision" not in paragraph["classes"] and bool(SPEECH_TAGS & paragraph["classes"])
            if spoken and not _PROCEDURE.search(text):
                turn["text"] = f"{turn['text']}\n{text}".strip()
            else:
                turn = None
    if not debates:
        raise ValueError("Hansard transcript contained no headed debate or question items")
    if not any(debate["turns"] for debate in debates):
        raise ValueError("Hansard transcript contained no speaker turns")
    seen: dict[str, int] = {}
    for debate in debates:
        base = f"{sitting_date}-{slug(str(debate['title']))}"
        seen[base] = seen.get(base, 0) + 1
        debate["id"] = base if seen[base] == 1 else f"{base}-{seen[base]}"
        debate["text"] = "\n".join(debate["text"])
        for item in debate["turns"]:
            item.pop("debate")
            item.update(debate_id=debate["id"], debate_title=debate["title"], source_url=source_url, retrieved_at=retrieved_at, transcript_status=status)
    return {
        "id": sitting_date, "title": daily["title"], "sitting_date": sitting_date, "volume": daily["volume"],
        "parliament": daily["parliament"], "debates": debates, "headings": [str(item["title"]) for item in debates],
        "turns": [item for debate in debates for item in debate["turns"]],
        "text": "\n\n".join(str(item["text"]) for item in debates),
        "source_url": source_url, "retrieved_at": retrieved_at, "transcript_status": status,
    }


def public(value):
    """Drop the internal feed-id fields before output."""
    if isinstance(value, dict):
        return {key: public(item) for key, item in value.items() if key not in {"feed_ids", "section_id"}}
    return [public(item) for item in value] if isinstance(value, list) else value


def oral_question_excerpt(record: dict[str, object]) -> list[dict[str, object]]:
    rows = [item for item in record["debates"] if re.search(r"oral questions?|questions? for oral answer", str(item.get("section") or ""), re.I)]
    if not rows:
        raise LookupError(f"the sitting on {record['sitting_date']} has no oral questions section")
    return rows
