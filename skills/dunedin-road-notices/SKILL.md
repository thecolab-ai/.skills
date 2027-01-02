---
name: dunedin-road-notices
description: "Find Dunedin City Council notified road closures in New Zealand by local date, title or location. Read an individual notice for planned street sections, access and times. Includes future and expired listings. No live conditions, unplanned closures or route advice."
license: MIT
compatibility: "Requires Python 3.10+ with network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago"
  thecolab.place: "dunedin"
  thecolab.category: "transport"
  thecolab.source_owner: "Dunedin City Council"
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
  thecolab.source_url: "https://www.dunedin.govt.nz/news-and-events/public-notices/notified-road-closures"
  thecolab.allowed_domains: "www.dunedin.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Dunedin Road Notices

Use `scripts/cli.py` only for bounded public read-only pages. Do not add account,
cart, checkout, booking, or payment flows. Read `references/source-notes.md` and
verify parsers with fixtures before running `scripts/smoke_test.py`.

Return data with the provenance envelope from `scripts/provenance.py`: source
URL, publisher, retrieval time, known data licence and source-stated latest data.
See `references/source-notes.md` for errors and optional spatial output.
From this directory, omit filters for the full [council list](https://www.dunedin.govt.nz/news-and-events/public-notices/notified-road-closures).
The dated examples illustrate the published window at verification.
Replace them with a date or title from the current list as it changes.

```sh
python3 scripts/cli.py --date 2027-01-21 --json
python3 scripts/cli.py --find 'Sim Street' --detail
```

- `--find` matches part of the title or location, ignoring case, macrons,
  quotes and dash styles. It accepts St, Rd, Ave, Dr and Cres after a name. Some
  entries group multiple streets under one general name. Search does
  not look inside individual notices.
- `--date` matches a local calendar day overlapping the outer window.
  The end instant is excluded. A notice without an end matches only its
  start day. For later dates, follow the warning and run `--find` with
  `--detail` without `--date`. Check the printed street sections for the
  requested date. Local times use Pacific/Auckland.
- Report `skipped_count` and `skipped` for a partial index. Counts include
  unreadable entries in `total`. A miss on a partial index exits 6.
- `--detail` requires exactly one match. It checks the linked notice
  against the index before returning text. Preserve exceptions, access
  provisions and times for individual street sections.

Never report a street as closed or open based on the window. Work can
be intermittent. Expired listings remain visible and missing entries do
not establish access. This excludes unplanned disruptions and general
roadworks. Show the index update, separate notice update when available,
UTC retrieval time and source links. See [source notes](references/source-notes.md).

[Dunedin City Council terms](https://www.dunedin.govt.nz/about-this-site)
say information may be used free upon request with source acknowledgement.
Request permission before reuse. Identify council links and do not frame
the pages. Third-party material belongs to its providers. Accuracy is
not warranted.

Dunedin City Council’s robots.txt excludes query strings and internal paths, which this lookup avoids.
