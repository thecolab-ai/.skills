---
name: nsw-building-orders
description: "Look up Building Commission NSW residential building work orders in Australia by site, suburb, builder or developer text and order type. Returns register titles, summaries, publication dates and original notices. No compliance decisions or historical clearance."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Building Commission NSW"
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
  thecolab.source_url: "https://www.nsw.gov.au/departments-and-agencies/building-commission/register-of-building-work-orders"
  thecolab.allowed_domains: "www.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW residential building work orders

Search the [Building Commission NSW register](https://www.nsw.gov.au/departments-and-agencies/building-commission/register-of-building-work-orders)
from this directory. Omit filters for the full listing.

```bash
python3 scripts/cli.py --search Edgecliff
python3 scripts/cli.py --type prohibition --search Lidcombe --json
python3 scripts/cli.py --search "SP 93231" --json
```

Search covers titles, summaries and indexed notice text. It ignores case, accents,
apostrophes, dash style and address commas. It also matches “3 & 4” with “3 and 4”,
and “Lot 23/DP 839174” with “Lot 23 DP839174”. Plan searches are substring matches.
A party, address or lot mentioned only inside an attachment will not
match. Keep repeated titles and separate units distinct. Filter by
`--type` using one of these exact categories.

| Option | Register category |
| --- | --- |
| building-rectification | Building work rectification orders |
| rectification | Rectification orders |
| prohibition | Prohibition orders |
| stop-work | Stop work orders |

Report the full title, summary, category, NSW publication date and link
for each match. Include the register URL, UTC retrieval time, total,
returned count and any named omissions or unknown fields. The register
gives no overall update date. Read `notice_text` for context such as replacement
orders and court decisions. A text match can be a reference to another party or
site, so quote its context. Publication dates
are calendar dates, separate from dates of effect and later file updates.
Check the linked notice and its documents for current terms. No finding
about present compliance, licence status, liability or historical orders.
An absent match cannot establish that a site is clear.

Exit 2 means invalid input or no match in a populated list, 3 missing time zone, 4 blocked, 5 network failure and
6 unverified data or no verified match in a partial result. See
[source notes](references/source-notes.md).

© State of New South Wales. For current information go to www.nsw.gov.au.
[Copyright](https://www.nsw.gov.au/nsw-government/about-website/copyright)
licenses NSW website material under CC BY 4.0 with exceptions for marks,
third-party material and separately restricted works. Retain associated
notices. The CLI selects and filters fields and formats publication dates.

A verified empty listing exits 0. No orders listed. Compliance is unknown.
