---
name: qld-invasive-plants
description: "Find Queensland, Australia invasive plant and weed profiles by common or scientific name across the prohibited, restricted and other Business Queensland directories. Shows profile links and directory updates. No identification, control advice or current legal status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Business Queensland"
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
  thecolab.source_url: "https://www.business.qld.gov.au/industries/farms-fishing-forestry/agriculture/biosecurity/plants/invasive"
  thecolab.allowed_domains: "www.business.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland invasive plant profiles

From this folder, search for a case-insensitive fragment of the common
name or scientific label, including synonyms printed on a profile card.

```bash
python3 scripts/cli.py hyacinth
python3 scripts/cli.py "Eragrostis curvula" --json
```

Searches the prohibited, restricted and other invasive plant directories
on [Business Queensland](https://www.business.qld.gov.au/industries/farms-fishing-forestry/agriculture/biosecurity/plants/invasive) in sequence.
Preserve the complete scientific label. One card can cover several taxa.

- State that the directory heading is only where the profile appears.
  Queensland flags changes to the Regulation. Include the two official
  schedule links returned with the directory metadata. Do not infer legal
  status, permitted activities or absence from a directory search.
- Cite each match's directory, date and profile. Dates are page updates
  (Queensland calendar dates, AEST). JSON `meta.latest_data` is the newest
  page date. Retrieval time is UTC. Report any stale or partial warning
  and skipped profiles. `total` counts all cards, `returned` counts matches.
- Exit 2 means invalid input or no match in fully read directories, 4 blocked, 5 unavailable and 6
  incomplete or changed data. See [source notes](references/source-notes.md).

© The State of Queensland 2026. Directory text filtered and reformatted
under [CC BY 4.0 unless otherwise stated](https://www.qld.gov.au/legal/copyright).
Exclusions include government logos, trademarks and third-party material.
