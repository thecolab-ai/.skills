#!/usr/bin/env python3
"""Read performance measures and headline figures from a New Zealand Customs annual report PDF."""
from __future__ import annotations

import re
from collections import Counter

from pdf_text import Document, Page, PdfError
from runner import SourceError

ID = re.compile(r"OC\d\.\d\d[a-z]?(?=:? )")
PERIOD = re.compile(r"(?:On \d{1,2} \w+ \d{4}|\w+ – \w+ \d{4}|20\d\d/\d\d)(?=:?(?:\s|$))")
YEAR_BEFORE = ", year before"


def join(lines):
    return " ".join(" ".join(lines).split())


class Report:
    def __init__(self, data, year):
        try:
            self.doc = Document(data)
            self.pages = [Page(self.doc, meta) for meta in self.doc.pages()]
        except (PdfError, RecursionError) as exc:
            raise SourceError(f"the annual report PDF could not be read ({exc})") from None
        self.year, self.period = year, f"{year - 1}/{year % 100:02d}"
        self.before = f"{year - 2}/{(year - 1) % 100:02d}"
        front = join(text for page in self.pages for _, _, text in page.lines())
        years = Counter(re.findall(r"Annual Report (20\d\d)", front)).most_common(1)
        if not years or years[0][0] != str(year) or self.period not in front:
            raise SourceError(f"the PDF does not read as the {year} annual report")
        self.missing = []

    # Output performance measures sit in boxes with a coloured heading. Each has an id, a standard and a results row.
    def measures(self):
        found, boxes = [], 0
        for number, page in enumerate(self.pages, 1):
            for x0, y0, x1, y1 in sorted(set(page.boxes), key=lambda b: (b[0], -b[1])):
                if 200 < x1 - x0 < 260 and 25 < y1 - y0 < 40:
                    title = page.lines(x0 - 1, x1 + 1, y0, y1)
                    if title and title[0][2] == "Output performance measures":
                        boxes += 1
                        found += self.box(page, number, x0, x1 + 16, y0)
        if not boxes:
            raise SourceError("the performance measure boxes were not found in the annual report")
        return found

    def box(self, page, number, x0, x1, top):
        lines = page.lines(x0 - 1, x1, 0, top)
        starts = [i for i, (_, _, text) in enumerate(lines) if ID.match(text)]
        out = []
        for at, start in enumerate(starts):
            stop = starts[at + 1] if at + 1 < len(starts) else len(lines)
            name = ID.match(lines[start][2])[0]
            try:
                out += self.measure(page, number, lines[start:stop], x1)
            except (SourceError, IndexError, ValueError) as exc:
                self.missing.append(f"measure {name} on PDF page {number}: {exc}")
        return out

    def measure(self, page, number, lines, right):
        name, left = ID.match(lines[0][2])[0], lines[0][1]
        heads = [i for i, line in enumerate(lines) if len(PERIOD.findall(line[2])) == 2 and not re.search(r"[a-z]{3,} [a-z]{3,}", line[2])]
        if not heads:
            raise SourceError("no results row")
        out, start, parent = [], 0, ""
        for at, head in enumerate(heads):
            words = [text for _, _, text in lines[start:head] if not re.fullmatch(r"\d{1,2}", text)]
            title = join(words)
            title = re.sub(r"^OC\d\.\d\d[a-z]?:? ", "", title)
            part = re.search(r"(?:^|: )([a-z]\. .*)$", title)
            if len(heads) > 1 and part:
                parent = parent or title[:part.start() + 1].strip()
                title = f"{parent} {part[1]}"
            standard = re.search(r"\(Standard: (.*)\)$", title)
            if not standard:
                raise SourceError("no standard")
            y_head = lines[head][0]
            low = heads[at + 1] if at + 1 < len(heads) else len(lines)
            end, last = head + 1, y_head
            while end < low:
                y, x, text = lines[end]
                label = re.match(r"(Actual|Performance)\b", text)
                if last - y > 22 or (x < left + 30 and not label):
                    break
                end, last = end + 1, y
            values = self.cells(page, left, right, y_head, last)
            if values[1]["period"] != self.period:
                raise SourceError(f"the results row is for {values[1]['period']}")
            notes = []
            for y, x, text in lines[end:low]:
                if abs(x - left) > 2 or last - y > 34 or re.match(r"[a-z]\. ", text):
                    break
                notes.append(text)
                last = y
            start = end + len(notes)
            out.append({"topic": "measures", "id": name, "measure": title[:standard.start()].strip(), "standard": standard[1],
                        "values": values, "note": join(notes) or None, "pdf_page": number})
        return out

    @staticmethod
    def cells(page, left, right, high, low):
        """The two results. Each row is split at its widest gap between the centres of the period headings."""
        glyphs = sorted((g for g in page.glyphs if left - 1 <= g[0] < right and abs(g[1] - high) < 2.5), key=lambda g: g[0])
        text, at = "", []
        for g in glyphs:
            text += g[4]
            at += [(g[0], g[2])] * len(g[4])
        marks = [m for m in re.finditer(r"On\s*\d{1,2}\s*\w+?\s*\d{4}|[A-Z][a-z]+\s*–\s*[A-Z][a-z]+\s*\d{4}|20\d\d/\d\d", text)]
        if len(marks) != 2:
            raise SourceError("the period headings are not where expected")
        centres = [(at[m.start()][0] + at[m.end() - 1][1]) / 2 for m in marks]
        sides = [[], []]
        for y, _, _ in page.lines(left - 1, right, low - 1, high - 3):
            row = sorted((g for g in page.glyphs if left - 1 <= g[0] < right and abs(g[1] - y) < 2.5 and g[4].strip()), key=lambda g: g[0])
            gaps = [(b[0] - a[2], (a[2] + b[0]) / 2) for a, b in zip(row, row[1:]) if centres[0] < (a[2] + b[0]) / 2 < centres[1]]
            split = max(gaps)[1] if gaps else sum(centres) / 2
            for side, (x0, x1) in zip(sides, ((left - 1, split), (split, right))):
                side.append(join(t for _, _, t in page.lines(x0, x1, y - 2.5, y + 2.5)))
        first = " ".join(re.sub(r"\b(?:Actual|Performance)\b ?", "", join(sides[0])).split())
        second = join(sides[1])
        periods = [p.strip() for p in PERIOD.findall(join(t for _, _, t in page.lines(left - 1, right, high - 2, high + 2)))]
        if not first or not second or len(periods) != 2:
            raise SourceError("a result is missing")
        return [{"period": periods[0], "value": first}, {"period": periods[1], "value": second}]

    # Headline figures sit in running text and one small table. Each is found by its own wording.
    def columns(self):
        for number, page in enumerate(self.pages, 1):
            for low, high in ((50, 298), (298, 530), (65, 312), (312, 545)):
                yield number, join(t for _, _, t in page.lines(low, high))

    def figures(self):
        text, now, was = list(self.columns()), re.escape(self.period), re.escape(self.before)
        out = []

        def add(topic, label, pattern, build, status=None):
            hits = {}
            for number, column in text:
                for match in re.finditer(pattern, column):
                    hits.setdefault((number, match.groups()), match)
            if len(hits) != 1:
                self.missing.append(f"{label}: " + ("wording not found" if not hits else "more than one reading"))
                return
            (number, _), match = next(iter(hits.items()))
            for name, new, old in build(*match.groups()):
                values = [{"period": p, "value": v} for p, v in ((self.before, old), (self.period, new)) if v]
                out.append({"topic": topic, "id": None, "measure": name, "standard": None, "values": values,
                            "note": None, "status": status, "quote": match[0], "pdf_page": number})

        n = r"([\d,]+)"
        add("interceptions", "firearms and weapons",
            rf"During {now} we intercepted: {n} restricted firearms {n} firearm parts/ammunition {n} controlled weapons "
            rf"\(compared with {n} restricted firearms, {n} firearm parts or ammunition, and {n} other controlled weapons in {was}\)",
            lambda a, b, c, x, y, z: [("Restricted firearms intercepted", a, x), ("Firearm parts or ammunition intercepted", b, y),
                                      ("Controlled weapons intercepted", c, z)])
        add("interceptions", "intellectual property", rf"In {now}: {n} incidents of stolen intellectual property rights resulted in the interceptions of {n} items",
            lambda a, b: [("Incidents of stolen intellectual property rights", a, None), ("Items intercepted for stolen intellectual property rights", b, None)])
        add("interceptions", "endangered species", rf"{n} incidents breaching the Convention on International Trade in Endangered Species \(CITES\) intercepted {n} items",
            lambda a, b: [("Incidents breaching the CITES endangered species convention", a, None), ("Items intercepted under the CITES endangered species convention", b, None)])
        add("interceptions", "illicit tobacco", rf"During {now}, ((?:more than |nearly |almost |over )?[\d.]+ tonnes) of illicit tobacco was intercepted, a \d+% \w+ on the ([\d.]+ tonnes) intercepted in {was}",
            lambda a, b: [("Illicit tobacco intercepted", a, b)])
        add("interceptions", "undeclared cash", rf"During {now}, we identified ((?:over |nearly |almost |more than )?\$[\d.]+ million) in undeclared cash at the border \(compared with ((?:over |nearly |almost |more than )?\$[\d.]+ million) in {was}\)",
            lambda a, b: [("Undeclared cash identified at the border", a, b)])
        early = "preliminary, may change"
        add("interceptions", "drug harm prevented", rf"We prevented (\$[\d.]+ billion) in potential social harm during {now}",
            lambda a: [("Potential social harm prevented by illicit drug seizures, in New Zealand and overseas", a, None)], early)
        add("trade", "trade transactions", r"processed ([\d.]+ million) import and ([\d.]+ million) export transactions, with ([\d.]+%) cleared within five minutes",
            lambda a, b, c: [("Import transactions processed", a, None), ("Export transactions processed", b, None), ("Import and export transactions cleared within five minutes", c, None)])
        add("trade", "Crown revenue", r"collected (\$[\d.]+ billion) in Crown revenue on behalf of the Government",
            lambda a: [("Total revenue collected on behalf of the Crown", a, None)])
        add("trade", "Crown revenue the year before", rf"The total revenue collected during {now} (?:in|de)creased by [\d.]+% compared with the (\$[\d.]+ billion) collected in {was}",
            lambda a: [(f"Total revenue collected on behalf of the Crown{YEAR_BEFORE}", None, a)])
        # This year's revenue and last year's are printed on different pages.
        now_row, old_row = ([r for r in out if r["measure"] == f"Total revenue collected on behalf of the Crown{end}"] for end in ("", YEAR_BEFORE))
        if now_row and old_row:
            now_row[0]["values"] = old_row[0]["values"] + now_row[0]["values"]
            now_row[0]["note"] = f"The {self.before} figure is on PDF page {old_row[0]['pdf_page']}."
        out = [r for r in out if not r["measure"].endswith(YEAR_BEFORE)]
        return out + self.drugs(text)

    def drugs(self, text):
        head = rf"Other commonly seized illicit drugs {re.escape(self.before)} {re.escape(self.period)} Drug type \((\w+)\) \((\w+)\) "
        cell = r"[\d,.]+ ?(?:kg|items|litres|blotters)"
        hits = {(n, m[0], m[1], m[2], column[m.end():]) for n, column in text for m in re.finditer(head, column)}
        out, name = [], None
        if len(hits) == 1:
            number, _, was, now, rest = hits.pop()
            while match := re.match(rf"(?:([A-Z][A-Za-z]+) )?({cell}) ({cell}) ?", rest):
                name = match[1] or name
                if not name:
                    break
                unit = re.sub(r"[\d,. ]", "", match[3])
                out.append({"topic": "interceptions", "id": None, "measure": f"{name} seized ({unit})", "standard": None,
                            "values": [{"period": self.before, "value": match[2]}, {"period": self.period, "value": match[3]}], "note": None,
                            "status": f"{self.before} {was}, {self.period} {now}", "quote": None, "pdf_page": number})
                rest = rest[match.end():]
        if len(out) < 3:
            self.missing.append("table of other illicit drugs: layout not recognised")
            return []
        return out

    def travellers(self):
        """The five-year table of arriving air travellers."""
        for number, page in enumerate(self.pages, 1):
            lines = page.lines()
            title = next((i for i, line in enumerate(lines) if "Intervention and result rate of arriving air travellers" in line[2]
                          and line[2].startswith("Table")), None)
            if title is None:
                continue
            head = next((line for line in lines[title + 1:title + 6] if len(re.findall(r"20\d\d/\d\d", line[2])) == 5), None)
            if head:
                break
        else:
            self.missing.append("table of arriving air travellers: not found")
            return []
        glyphs = sorted((g for g in page.glyphs if abs(g[1] - head[0]) < 2.5), key=lambda g: g[0])
        edge = next(g[0] for g in glyphs if g[4].strip() and g[0] > 200) - 22
        periods = re.findall(r"20\d\d/\d\d", head[2])
        rows, raised = [], False
        for y, _, text in page.lines(edge, y1=head[0] - 5):
            cells = text.split()
            if text == "*":  # a raised star on its own line belongs to the row below it
                raised = True
                continue
            if len(cells) != 5 or not all(re.fullmatch(r"[\d,.]+%?\*?", c) for c in cells):
                break
            rows.append((y, cells, [], raised or any(c.endswith("*") for c in cells)))
            raised = False
        if not rows:
            self.missing.append("table of arriving air travellers: no rows read")
            return []
        star = next((t.lstrip("* ") for _, _, t in page.lines(60, y1=rows[-1][0]) if re.match(r"\*? ?In 20\d\d/\d\d, Customs", t)), None)
        for y, _, text in page.lines(60, edge, rows[-1][0] - 14, head[0] - 5):
            near = min(rows, key=lambda r: abs(r[0] - y))
            if abs(near[0] - y) < 14 and text != "*":
                near[2].append(text)
        out = []
        for _, cells, words, starred in rows:
            label = join(words)
            name = ID.match(label)
            standard = re.search(r"\(Standard: ([^)]*)\)", label)
            title = re.sub(r"\s*\(Standard: [^)]*\)", "", label[name.end():] if name else label).strip(" :")
            if not title:
                self.missing.append("a row of the arriving air travellers table has no label")
                continue
            out.append({"topic": "travellers", "id": name[0] if name else None, "measure": f"Arriving air travellers: {title}",
                        "standard": standard[1] if standard else None,
                        "values": [{"period": p, "value": c.rstrip("*")} for p, c in zip(periods, cells)],
                        "note": star if starred else None, "pdf_page": number})
        if len(out) < 5 or periods[-1] != self.period:
            self.missing.append("table of arriving air travellers: layout not recognised")
            return []
        return out
