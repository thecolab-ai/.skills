---
name: nz-real-estate-licences
description: "Search New Zealand’s REA public register for real estate agents, salespeople and agencies. Look up licence status by name or get licence class and expiry by number. Excludes contact details and disciplinary history."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Real Estate Authority"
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
  thecolab.source_url: "https://publicregister.rea.govt.nz/"
  thecolab.allowed_domains: "publicregister.rea.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand real estate licences

Read the [Real Estate Authority public register](https://publicregister.rea.govt.nz/) from the repository root.

```bash
python3 skills/nz-real-estate-licences/scripts/cli.py --business Bayleys --json
python3 skills/nz-real-estate-licences/scripts/cli.py --number 10017764
python3 skills/nz-real-estate-licences/scripts/cli.py --individual brook --page 2 --json
```

- Use one name fragment or licence number per request. Names use REA's search, which may match a trading name. Keep the listed status verbatim with the business, locality and record link. A name match alone cannot confirm identity.
- Each name search reads one page per spelling, up to 25 rows each. REA matches macrons but distinguishes punctuation. The CLI keeps the supplied fragment after trimming surrounding double quotes, and checks straight and curly apostrophes and internal hyphens or spaces. A leading or trailing dash stays literal. There are up to four spelling combinations plus the original if different. Include the apostrophe where known.
- Report the page and each source count in `meta.searches` when present. `total` sums counts for spellings with that page, including overlaps. `returned` counts distinct record links on the requested page. Multiple workplaces may appear. When `paging_complete` is false, use `--page` to see another page.
- Check `partial`, `skipped_count` and `skipped` for incomplete results. A skipped row leaves that entry unresolved. Conflicting entries for the same record link exit 6. A number lookup also stops if a damaged row could refer to a different licence.
- Use the licence number for the type, class, date first entered, current period and expiry as displayed (day/month/year). Company entries also show trading names, franchise group and type of work when listed. The CLI checks the linked details against the search result. Missing values are unknown. Never infer eligibility, disciplinary history or an absence of registration.
- REA gives page generation times without a stated zone. Publication and register update dates are unknown. Quote retrieval time in UTC and link the official entry. See [source notes](references/source-notes.md).

[REA terms](https://www.rea.govt.nz/terms-of-use-and-privacy-statement/) allow free reproduction for personal or in-house use only unless otherwise stated. Obtain permission for other uses, including commercial republication. REA requires attribution to its website and the date of publication. Confirm that date with REA before reproducing material.

A confirmed empty first page exits 0 with `results: []`. Inconsistent results exit 6.
