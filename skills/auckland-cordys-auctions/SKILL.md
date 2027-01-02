---
name: auckland-cordys-auctions
description: "Find Cordy's Auckland auctions in New Zealand by date, title or text in upcoming sale descriptions. Lists upcoming and previous estate, art, jewellery and collectables sales, auction formats, calendar notes and published sale links. Excludes lot times, viewing hours, prices and bidding."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Cordy's"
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
  thecolab.source_url: "https://www.cordys.co.nz/auctions/upcoming-auctions"
  thecolab.allowed_domains: "www.cordys.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Cordy's auction calendar

Run from the repository root with Python 3.10+ and network access.

```sh
python3 skills/auckland-cordys-auctions/scripts/cli.py
python3 skills/auckland-cordys-auctions/scripts/cli.py --previous --query estate --json
python3 skills/auckland-cordys-auctions/scripts/cli.py --mentions "Crown Lynn" --json
```

- Default to [Upcoming Auctions](https://www.cordys.co.nz/auctions/upcoming-auctions).
  Use `--previous` for the [Previous Auctions page](https://www.cordys.co.nz/auctions/previous-auctions).
  It covers a limited window. Omit the query if titles change.
- Combine `--query` (case-insensitive title fragment) with `--on YYYY-MM-DD`
  to select a New Zealand date anywhere in the displayed range, inclusive.
- Use `--mentions` to search upcoming descriptions, including calendar
  notices. Combine with title and date filters as needed. A mention can
  be boilerplate and gives no assurance of a specific lot. The previous
  calendar lacks descriptions. Include any published `calendar_note`.
- Cite Cordy's, the calendar URL, retrieval time in UTC, sale title, format,
  date label and sale link when published. Dates are local to Auckland.
  A date inside a range can be a holiday or closure day. Viewing hours,
  bidding status, results and individual lot deadlines are unknown.
- State partial coverage and identify skipped entries. Calendar notices
  can appear alongside sales. No match covers verified entries only.

© Cordys, New Zealand. No open reuse licence found. See the
[buyer terms](https://www.cordys.co.nz/assets/buyer-terms-and-conditions-nov-2021.pdf)
and [source notes](references/source-notes.md).

An unmatched filter exits 6 if skipped sales leave the answer uncertain. A miss on a complete calendar exits 2.
