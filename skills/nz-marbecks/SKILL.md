---
name: nz-marbecks
description: "Find recent and upcoming New Zealand music releases at Marbecks Records by artist or title. Read CD and vinyl format, release or due date, NZD price and listed stock, pre-order or supplier ETA. Excludes older catalogue and live pickup availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Marbecks"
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
  thecolab.source_url: "https://www.marbecks.co.nz/cd/nz/new/"
  thecolab.allowed_domains: "www.marbecks.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Marbecks NZ music releases

Run from the skill folder. No login required.

```sh
python3 scripts/cli.py new --search "At Stebbings"
python3 scripts/cli.py upcoming --json
```

Choose the [new releases](https://www.marbecks.co.nz/cd/nz/new/) or
[upcoming releases](https://www.marbecks.co.nz/cd/nz/upcoming/) in the
store's New Zealand section. The optional search matches part of a title,
artist, composer, performer or format, ignoring case. Combine whole words
across fields, for example `--search "Jordan Rakei LP"`. All words must
match the same edition. Omit the search for all releases in the selected list.

Quote the listing URL, NZD price, availability text, release or due date
and UTC retrieval time. Dates are NZ calendar dates (Pacific/Auckland).
The store gives no stock timestamp. An ETA or pre-order does not confirm
stock or delivery. Release dates may change. No branch or checkout checks.
The program verifies all pages before filtering, up to 10 pages. Report
any partial list with the skipped count and item identifiers. A partial
list without a verified match exits 6. Exit 2 means invalid input or no match on a complete populated list, 4
blocked access, 5 a network error and 6 an unverifiable listing.

## Terms

Marbecks retains copyright. Its [help page](https://www.marbecks.co.nz/info/)
states that prices are NZD, include GST and can change without notice.
No open licence or commercial reuse grant found. Check permission before
reuse. MIT covers the code. See [source notes](references/source-notes.md).

An explicit notice that no New Zealand titles are due exits 0 for upcoming releases. A blank table exits 6.
