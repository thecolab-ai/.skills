---
name: au-biosecurity-outbreaks
description: "Search Australian Outbreak government response notices for animal and plant pests, weeds and diseases by state, territory or name. Includes fire ant and varroa notices, listing update dates and official links. Excludes real-time detections, local restrictions and disease-free findings."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.category: "agriculture"
  thecolab.source_owner: "Department of Agriculture, Fisheries and Forestry"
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
  thecolab.source_url: "https://www.outbreak.gov.au/current-outbreaks"
  thecolab.allowed_domains: "www.outbreak.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian biosecurity response index

Use the [Outbreak response list](https://www.outbreak.gov.au/current-outbreaks)
to locate Australian government notices. From the skill directory, list the
national index or filter by state or territory and title fragment.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --state QLD --search "fire ant"
python3 scripts/cli.py --state NSW --json
```

Use ACT, NSW, NT, QLD, SA, TAS, VIC or WA. Filters combine and ignore case.
Each response appears once and retains all its jurisdiction tags. The title
search includes scientific names where the publisher includes them.
Keep distinct entries separate even if names are similar.

Report the response name, tagged jurisdictions, the listing's own update
date and the direct bulletin link. Older entries can remain listed for
years. Keep the age flag and use the linked bulletin to check for changes.
An index tag does not establish a detection at a particular location. A
missing match is an error and leaves local conditions unknown. This lookup
cannot establish clearance, movement rules or outbreak boundaries.

Credit Department of Agriculture, Fisheries and Forestry, Outbreak.
The [copyright notice](https://www.agriculture.gov.au/about/copyright)
specifies CC BY 4.0 for department content unless otherwise stated.
Exclusions include third-party material and logos.
See [source notes](references/source-notes.md).
