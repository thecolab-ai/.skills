---
name: nsw-spearfishing-closures
description: "Search the New South Wales, Australia spearfishing closure schedule by waterway, bay or boundary text. Retrieve listed restrictions, maps and amending orders. Excludes marine park zones, legal advice and permission checks."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "NSW Department of Primary Industries and Regional Development"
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
  thecolab.source_url: "https://www.dpird.nsw.gov.au/fishing/closures/spearfishing-closures"
  thecolab.allowed_domains: "www.dpird.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW spearfishing closures

Run from the skill folder. The source sometimes refuses cloud servers.
Try a home connection if blocked.

```bash
python3 scripts/cli.py --search "Manning River" --json
python3 scripts/cli.py --search "Crescent Head"
python3 scripts/cli.py --search "Cape Byron Marine Park" --json
```

Search matches part of a heading, boundary or linked document label.
Case, accents, quotes and dashes are normalised. If `matched_in` is
`document label`, state that only the link text matched. Keep the
published section name and boundary even when the map spelling differs.
Omit the filter for the full [DPIRD schedule](https://www.dpird.nsw.gov.au/fishing/closures/spearfishing-closures).
The register is a single page. Count sections, including repeated headings
such as Manning River. Keep each boundary with its own map and order links.
A missing link means no document was listed in that section. The lookup
does not read the PDFs.

Report the general restrictions, statewide Ocean Beaches text, related
links, page metadata year, UTC retrieval time, returned and total counts,
and any skipped sections. Preserve coordinates, exceptions and amendments.
The page references different clauses in its introduction and the Crescent
Head entry. Keep the references as published. Never infer permission, a
specific location’s legal status or the absence of other closures.

See [source notes](references/source-notes.md) for limitations and checks.

© State of New South Wales. For current information go to [www.nsw.gov.au](https://www.nsw.gov.au).
The [copyright policy](https://www.nsw.gov.au/copyright) specifies
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except state symbols,
branding, third-party and separately marked material. Retain related notices.
The schedule and fixture are reformatted extracts.

DPIRD robots.txt allows the fishing pages used here but excludes some research pages and administrative URLs.
