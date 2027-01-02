---
name: nsw-ses-local-plans
description: "New South Wales, Australia SES local plans and guides by council area. Find links to local flood emergency sub plans, flood guides and tsunami evacuation maps as listed. No live warnings, evacuation directions or property risk assessment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "NSW State Emergency Service"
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
  thecolab.source_url: "https://www.ses.nsw.gov.au/local-information"
  thecolab.allowed_domains: "www.ses.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW SES local plans and guides

Read Local plans and guides, river catchments and Local Flood Insights links on one
[SES local information page](https://www.ses.nsw.gov.au/local-information).
This is a document directory. Never infer current warnings, evacuation
directions, a property's flood risk or whether a plan is in force.

```bash
python3 scripts/cli.py Lismore
python3 scripts/cli.py "City of Parramatta" --json
```

- Supply the council area or a unique URL fragment. Prefer an exact name.
  Spaces and dashes match, and joined names such as MidCoast work for a
  full URL name. A trailing Council or LGA is optional. Unknown and ambiguous
  fragments fail. This does not resolve a street address or suburb to an LGA.
- Keep the title, link, council area, source URL and attribution together.
  A regional plan may appear on several council pages. The link count is
  for valid PDFs in that one section. Report any skipped records by name
  and count from `meta.skipped` and `meta.skipped_count`. Coverage is partial.
  Unknown or missing documents
  cannot establish that no plan exists.
- Keep `meta.river_catchments` and `meta.flood_insights` separate from
  the plan results. These are page labels and map links where available.
  They do not establish which catchment or plan applies to a property.
- Report the [sitemap](https://www.ses.nsw.gov.au/sitemap.xml)
  modification timestamp with the original offset (observed +10 or +11),
  and retrieval time in UTC. The documents themselves are not opened.
  Their dates, contents and availability are unknown. See
  [source notes](references/source-notes.md).

© State of New South Wales (NSW State Emergency Service) 2023.
The [copyright notice and disclaimer](https://www.ses.nsw.gov.au/privacy-copyright-disclaimer)
state CC BY 4.0 with exceptions and also limit display and copying to
unaltered material. Retain all notices. Retransmission, distribution and
commercial use require NSW SES permission. Follow the
[terms of use](https://www.ses.nsw.gov.au/about-us/terms-of-use)
and any third-party terms on linked resources.
