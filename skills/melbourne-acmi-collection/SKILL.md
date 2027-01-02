---
name: melbourne-acmi-collection
description: "Search the ACMI Melbourne collection in Australia by title or work ID for film, video game and other catalogue records, creator credits and production dates. Excludes event listings, screenings, streaming access and rights clearance."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "ACMI"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://api.acmi.net.au/"
  thecolab.allowed_domains: "api.acmi.net.au,www.acmi.net.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACMI collection in Melbourne

ACMI advises Aboriginal and Torres Strait Islander people that records
may include names of people who have died. Preserve this warning.

Search titles in [ACMI's public collection API](https://api.acmi.net.au/).
Use the numeric `id` to check an individual work or group. Preserve the
separate `acmi_id` as printed, including letters and leading zeros.

```bash
python3 scripts/cli.py --title Melbourne
python3 scripts/cli.py --title Melbourne --page 2 --json
python3 scripts/cli.py --id 108732 --json
```

All commands support `--json`. A title search returns one ranked page of
up to ten works or groups. A multiword search can match individual words.
The default search straightens apostrophes and hyphens and keeps Latin
accents and macrons. Only after a verified zero on page one does it retry
without those marks. Use `--literal` to send just the supplied spelling.
If individual words crowd out a title such as “Māori today”, try
`--folded` to search directly for “Maori today”. The two rankings can
differ. Check the actual query in the source URL and the original titles
before citing. Pages start at 1 and the CLI stops at 1000.
Include the page, total, returned count, partial flag and any skipped or
missing records. `next_page` is null at the end or the CLI page limit.
Only a single page covering all matches has `paging_complete` true.
Rankings can change between requests.

Quote the catalogue link, title, type and credits. Use `credits` for
names and roles, in primary then other order. Report `credits_incomplete`
when individual credits were unreadable. Otherwise a blank list means
no individual credits were supplied. Group records may
represent multiple works. Preserve all production date fields and notes
including estimates and copyright years. A blank date list or null credit
means unknown. The source gives no record update time. Give the API URL
and UTC retrieval time. No schedules, screening status, images, streaming
links or conclusions about reuse of a work.

A zero-count title search exits 0. Exit 2 means invalid input, a missing ID or an out-of-range
page. Exit 4 means blocked, 5 upstream unavailable, 6 unverifiable data.

[ACMI's API licences](https://github.com/ACMILabs/acmi-api#licences)
release collection metadata under [CC0](https://creativecommons.org/publicdomain/zero/1.0/).
Credit ACMI. Media and the underlying works have separate rights. See
[source notes](references/source-notes.md).

The www.acmi.net.au robots.txt requires 10 seconds between requests and excludes /api/ on that host. Collection queries use the separate api.acmi.net.au host.
