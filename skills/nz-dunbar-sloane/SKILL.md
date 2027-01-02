---
name: nz-dunbar-sloane
description: "Search Dunbar Sloane auction catalogues in New Zealand for lot numbers, descriptions, NZD estimates, realised amounts plus premium and separately labelled closed bids. Lists recent sale IDs. No live bid prices, valuations or bidding."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Dunbar Sloane"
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
  thecolab.source_url: "https://auctions.dunbarsloane.co.nz/previous-auctions"
  thecolab.allowed_domains: "auctions.dunbarsloane.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Dunbar Sloane auction catalogues

Use Python 3.10+ and network access from the skill folder.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --contains Maori
python3 scripts/cli.py --sale 1953 --contains Māori --page 1 --json
python3 scripts/cli.py --sale 1979 --query topaz
python3 scripts/cli.py --sale 1974 --query hornby --page 2 --json
```

1. Find a sale ID on [Previous Auctions](https://auctions.dunbarsloane.co.nz/previous-auctions).
   The list can include a current sale. It does not establish that bidding ended.
2. Use `--sale` with that ID. Omit `--query` to browse the catalogue or
   supply search text for the auction house's own filter. This sends
   punctuation as entered, even a single dash. Its results can
   vary with macrons and punctuation.
   Use `--contains` on its own for sale titles or with `--sale` for printed
   lot descriptions. This local substring filter ignores case, macrons,
   quotes and dash style. It reads one unfiltered page at a time.
   Follow `next_page` with the same sale and filter until null, even on a
   local miss (exit 2). Report skipped cards on exit 6. Source totals
   count entries before local filtering.
3. Quote the sale title and dates in New Zealand time, page and page count,
   lot number including zeros and suffixes, description, URL and UTC retrieval
   time. Report skipped IDs and partial coverage. See [source notes](references/source-notes.md).
4. Report amounts in NZD with their original labels. Estimates can change.
   **Realised** amounts show premium separately as an extra charge.
   **Closed** is a bid display. Keep the reserve wording with it. Never
   infer a sale, an all-in price or an unsold lot from a bid or a blank.
   Starting and current bids are omitted. Preserve the printed closing
   label including its zone as written. Do not infer the year or UTC
   offset. A Live Auction badge describes the format, not current status.

© Dunbar Sloane. The [terms and conditions](https://www.dunbarsloane.co.nz/faqs)
describe estimates as approximate and subject to revision. The catalogue
footer states that transactions use New Zealand dollars. No open reuse
licence found.

A confirmed empty search succeeds with a note about coverage. Missing or conflicting results exit 6.
