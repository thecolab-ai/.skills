---
name: au-penguin-books
description: "Look up a book by ISBN-13 at Penguin Books Australia. Compare publication dates and format labels of related print, ebook and audio editions. Read the selected edition’s imprint, RRP and page count when listed. No retailer stock or pricing."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Penguin Books Australia"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.penguin.com.au/books"
  thecolab.allowed_domains: "www.penguin.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Penguin Books Australia editions

Use a 13-digit ISBN from a [Penguin Australia book](https://www.penguin.com.au/books).
Spaces, typographic dashes and quotation marks are accepted. The publisher can open a different edition
first. The CLI follows one explicit edition link if needed and checks the
selected ISBN against the details and structured data.

```bash
python3 skills/au-penguin-books/scripts/cli.py 9780141036144
python3 skills/au-penguin-books/scripts/cli.py 9781761623363 --json
python3 skills/au-penguin-books/scripts/cli.py 9781761623370 --json
```

- Report the selected ISBN, title, credited authors, format, Australian
  publication date and edition URL. Dates can be historical or planned.
  `meta.latest_data` is the selected publication date. There is no stated
  page update time. Cite UTC `retrieved_at` separately.
- Subtitle, narrator, imprint, page count and AUD recommended retail price apply only to that
  ISBN. Null means unknown. No stock or current bookseller prices.
- `other_editions` gives the publisher's related ISBNs, format labels,
  dates and links on this page. This list may omit older or overseas
  editions. Report listed and returned counts, any partial issues and
  skipped entries by ISBN or card position. A null listed count means the structured list is
  missing or unreadable. No pagination. Invalid or unlisted ISBNs exit 2.

Under the [website terms](https://www.penguin.com.au/terms-and-conditions),
extracts are for personal reference. Keep copies unmodified and acknowledge
Penguin Books Australia and identified contributors. Commercial use needs a
licence. MIT covers the code. See [source notes](references/source-notes.md).
