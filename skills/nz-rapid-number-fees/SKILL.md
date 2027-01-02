---
name: nz-rapid-number-fees
description: "Read New Zealand rural RAPID address number and plate fees in Mackenzie, Far North and Marlborough. Includes published plate supply conditions and replacement charges. No address allocation, quotes or applications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury,marlborough,northland"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Mackenzie, Far North and Marlborough district councils"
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
  thecolab.source_url: "https://www.mackenzie.govt.nz/council/fees-and-charges"
  thecolab.allowed_domains: "www.mackenzie.govt.nz,www.fndc.govt.nz,www.marlborough.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Rural RAPID number fees

Read fees for rural addressing and number plates. Run from this directory.
All three councils accept `--json`. A quoted district or full council name
also works, including `"Far North"` or `FNDC`. Avoid ambiguous initials like
`MDC`.

```bash
python3 scripts/cli.py mackenzie
python3 scripts/cli.py far-north --json
python3 scripts/cli.py marlborough --json
```

- Mackenzie lists a combined number application and plate, plus a
  separate new plate price. Keep these separate. `latest_data` is the
  July–June fee year.
- Far North lists a new number administration charge. Include the date
  the council stopped supplying plates and the stated payment methods
  and timing when listed. `latest_data` is the page update.
  The effective date of the charge and GST treatment are unknown.
- Marlborough lists new and replacement plates. Keep the condition for
  the free shared entrance range plate with that row. Fee period and
  page date unknown. This site refuses some cloud servers with HTTP 405.
  Run from a home connection if blocked.

Quote each `charge` with its `fee_nzd` and the council's `conditions`.
Include the publisher and copyright, source URL, NZD, published date
or year where available (Pacific/Auckland), and UTC retrieval time.
Report `returned` out of `total` rows, naming and counting `skipped`
if `partial`. Missing charges are unknown. One unpaged source per call.
No address calculations, allocations, applications or total cost estimates.

## Reuse

[Mackenzie](https://www.mackenzie.govt.nz/pages/terms-of-use)
and [Marlborough](https://www.marlborough.govt.nz/terms-and-conditions-of-use)
allow personal non-commercial use with source and copyright acknowledged.
Reproduce accurately, avoid derogatory or misleading use and respect
third-party rights. Marlborough also allows necessary reproduction to
perform a task associated with the site.

[Far North terms](https://www.fndc.govt.nz/Council/Performance-and-transparency/terms-and-conditions)
prohibit misuse, unauthorised uploads and changes. Council copyright.
No open licence or express commercial reuse permission found.

See [source notes](references/source-notes.md).

Marlborough’s robots.txt asks general crawlers to wait at least seven seconds between requests.
