---
name: nsw-campgrounds
description: "New South Wales, Australia national park campgrounds. Search NSW National Parks campground URL names and read a campground overview and accommodation details table for listed campsite count, camping types, facilities and notes. No booking, availability, real-time access or closure checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "NSW National Parks and Wildlife Service"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.nationalparks.nsw.gov.au/sitemap.xml"
  thecolab.allowed_domains: "www.nationalparks.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW national park campgrounds

Search the [NPWS sitemap](https://www.nationalparks.nsw.gov.au/sitemap.xml)
from this directory. Use a name fragment with spaces or hyphens, ignoring
case. Choose an exact URL slug from the results for details.

```bash
python3 scripts/cli.py search "Pebbly Beach"
python3 scripts/cli.py details main-campground --json
```

Search returns every matching campground URL with total directory size.
Only URL names are searched. A park name may be missing from the URL.
Keep separate matches distinct. Details returns the park, campground
and every field in its Accommodation Details table when present.
If the page lacks the table or park subtitle, `meta.partial` is true and
`meta.notice` explains the gap. An empty `accommodation` object means
there are no verified table fields. Read `overview` and, on pages without
a table, `description` when available. They can identify a park, describe
access or state facilities. A missing park subtitle is returned as `null`.
Keep group capacity in people separate from the number of campsites.
Preserve qualifications, units, exceptions and notes. Omitted fields are unknown.

Dates are UTC sitemap modifications and retrieval times. The date of the
last on-site check is unknown. Entries over 365 days old are flagged.
Check their details with the park. Counts are listed sites, never vacancies. No booking,
availability, live conditions or closure checks. Use nsw-park-alerts for notices.

Search accepts macrons, curly apostrophes, dashes and `&` for `and`.
Use the returned slug unchanged for details. Totals count verified URLs.
If `meta.partial` is true, include `meta.notice` with any skipped records.
An inconclusive miss in a damaged directory exits 6.

## Terms

[Site terms](https://www.nationalparks.nsw.gov.au/terms-of-use) limit
use to personal, non-commercial purposes. © State of New South Wales
(DCCEEW). The [copyright statement](https://www.nationalparks.nsw.gov.au/copyright-disclaimer)
licenses department content under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
with exceptions including trademarks and third-party material. Keep the
credit and identify extracts as filtered and reformatted. See
[source notes](references/source-notes.md).

A section landing page alone cannot confirm a working directory. Search and details exit 6 if no individual entries are present. Unknown slugs in a verified, complete section exit 2.
