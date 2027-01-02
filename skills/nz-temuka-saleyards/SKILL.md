---
name: nz-temuka-saleyards
description: "Look up New Zealand livestock sale dates and published starting times at Temuka Saleyards in South Canterbury. Filter the All Sales calendar by title, schedule note or date for weekly sales, store cattle, calf sales and ewe fairs. No entries, bidding, results or confirmation a sale will proceed."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "temuka"
  thecolab.category: "farming"
  thecolab.source_owner: "TESSCO South Canterbury Ltd"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.temukasales.co.nz/sales"
  thecolab.allowed_domains: "www.temukasales.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Temuka Saleyards calendar

Read [All Sales](https://www.temukasales.co.nz/sales) for published livestock sale dates and the times shown for different classes of stock.

```bash
python3 scripts/cli.py --title weekly
python3 scripts/cli.py --title "store cattle" --json
python3 scripts/cli.py --title weaner --json
python3 scripts/cli.py --search sheep --json
```

Omit filters for all listings. Use `--title` for a title fragment or `--search`
for a fragment in the title or schedule note. Sheep starts may appear only in
the note. Both ignore case, macrons, quotes and dash styles. Filters combine. Add `--date YYYY-MM-DD` to match a specific day. A missing match leaves other dates, cancellations and unlisted sales unknown.

- Quote the sale date and full schedule note. Preserve separate starts and times to be confirmed. Dates and times are assumed local to Temuka (Pacific/Auckland). A past date is flagged. A listing for today may already have ended.
- Include the source URL, the published `detail_url` when present and UTC retrieval time. Report any unreadable sales named in `meta.skipped` with `meta.skipped_count`. The calendar has no visible update date. Totals cover one All Sales page only. The reader does not open sale detail sheets, verify venues, confirm operation or place bids.
- © TESSCO. Its [disclaimer](https://www.temukasales.co.nz/disclaimer) gives no guarantee of accuracy, completeness or currency. Its [terms of trade](https://www.temukasales.co.nz/terms) concern livestock transactions. No open licence was identified. Check permission for reuse.

See [source notes](references/source-notes.md) for parsing limits.

An empty, missing or unreadable schedule exits 6.
