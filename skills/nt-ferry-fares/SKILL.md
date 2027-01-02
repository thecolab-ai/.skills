---
name: nt-ferry-fares
description: "Read Northern Territory ferry fares for Mandorah, Tiwi Islands, Groote Eylandt, Bickerton Island and Numbulwar. Includes listed concessions, multi-trip and frequent traveller prices. No eligibility decisions or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "transport"
  thecolab.source_owner: "Island Connections Northern Territory"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.islandconnections.com.au/darwin/ferry-information/mandorah-ferry-fares/"
  thecolab.allowed_domains: "www.islandconnections.com.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory ferry fares

Run from the skill folder. Each command reads all fare tables on one
Island Connections page. The area also accepts "Tiwi Islands" and
"Groote Eylandt". Matching ignores case, accents, quotes and dash style.

```bash
python3 scripts/cli.py mandorah
python3 scripts/cli.py tiwi --json
python3 scripts/cli.py groote --json
```

- Mandorah includes standard and frequent traveller tickets. Keep
  the operator’s ambiguous multi-trip wording and student footnote.
  Do not silently add a dollar sign to an unsigned amount.
- Tiwi Islands includes concessions, children, family and multi-ticket
  rows. Match each footnote to its marker.
- Groote Eylandt lists one-way fares by route. Keep the Anindilyakwa
  columns separate. Do not infer eligibility or reverse-direction fares.
- If `meta.partial` is true, report `skipped_count` and identify each
  skipped ticket from `skipped`. Its price is unverified.
- Quote the row and column labels, notes for that section, AUD units,
  page URL, page modification and UTC retrieval time. A blank cell is
  null (unknown). Preserve explicit N/A. No effective dates are given.
  No availability, fare calculations, booking or passenger advice.

© Journey Beyond, all rights reserved. The [NT conditions](https://www.islandconnections.com.au/northern-territory-terms-conditions/)
cover travel. No open licence or commercial reuse grant was identified.
The [robots file](https://www.islandconnections.com.au/robots.txt) allows
the general crawler on these pages, disallows named training crawlers
and states `search=yes,ai-train=no,use=reference`. Check permission for
your use. See [source notes](references/source-notes.md).
