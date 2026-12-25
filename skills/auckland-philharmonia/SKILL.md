---
name: auckland-philharmonia
description: "Find Auckland Philharmonia concerts in New Zealand by title, venue, series or month, including neighbourhood and family performances. Returns individual listed dates, start times and concert links. Excludes ticket availability, prices and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "culture"
  thecolab.source_owner: "Auckland Philharmonia"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://aucklandphil.nz/experience-akl-phil/whats-on/"
  thecolab.allowed_domains: "aucklandphil.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Philharmonia

Look up a listed performance, including its series, Auckland venue, local start and concert page. Search by part of a title, series or venue. Matching ignores case and macrons. Use `--month YYYY-MM` for a New Zealand calendar month.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py "Sweet Strings" --month 2027-03
python3 scripts/cli.py "Brahms" --json
```

- One result per performance in [What's On](https://aucklandphil.nz/experience-akl-phil/whats-on/). Different venues and repeat dates have their own cards. `start` assumes Pacific/Auckland time with the applicable daylight saving offset. `retrieved_at` is UTC. The page has no update date.
- Check the concert link for changes. A listing says nothing about remaining tickets or cancellations. This covers the main concert calendar only. Excludes the separate Join In calendar and past concert archive.
- JSON includes the number matched, total listed, pages with results and warnings. Exit 2 means invalid input or no match in a calendar that lists performances. A blocked request exits 4, network failure 5, and an unverifiable date, page or layout 6. So does a calendar with no performances, because the site prints no notice and a failed page would look the same.
- `paging_complete` is false, with a warning, when the last page was full (20 performances) and a blank page followed. Later performances may be missing, so a search without a match then exits 6.
- Auckland Philharmonia reserves all rights. Its [terms](https://aucklandphil.nz/terms-conditions/) concern attendance and ticketing. No open reuse licence found. Return factual information with attribution and concert links. No booking or account access.

See [source notes](references/source-notes.md) for parsing and paging checks.

Auckland Philharmonia robots.txt excludes /search/ and asks for at least 10 seconds between requests, including separate runs.
