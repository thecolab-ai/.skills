---
name: nz-doc-nightly-fees
description: "Look up New Zealand DOC nightly hut and campsite fees by category and age, including camping at huts, powered sites and tent sites. General rates only. No individual site prices, annual passes, Great Walk rates, availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Department of Conservation (NZ)"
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
  thecolab.source_url: "https://www.doc.govt.nz/parks-and-recreation/places-to-stay/stay-at-a-campsite/facilities-and-fees/"
  thecolab.allowed_domains: "www.doc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# DOC nightly fee guides

Use the [campsite categories](https://www.doc.govt.nz/parks-and-recreation/places-to-stay/stay-at-a-campsite/facilities-and-fees/)
or [hut categories](https://www.doc.govt.nz/parks-and-recreation/places-to-stay/stay-in-a-hut/hut-categories/)
guide for general overnight charges. Run from this skill directory.

```bash
python3 scripts/cli.py campsite
python3 scripts/cli.py hut --json
```

- Report the NZD amounts per night with their age bands, price ranges, category
  notes and page conditions. Keep the campsite charge for booking or occupying
  without intending to stay separate from ordinary nightly prices.
- Distinguish sleeping in a hut from camping beside it. Serviced alpine huts
  have individual prices. Powered and unpowered sites have separate entries.
  A variable or missing rate is unknown. A fee listing cannot establish
  permission to camp, availability or the price of an individual stay.
- Keep the source link, [sitemap](https://www.doc.govt.nz/sitemap.xml) page edit,
  UTC retrieval time, warnings, skipped and missing categories. Effective dates
  are unknown. Dates are local to Pacific/Auckland.
- For annual passes see `nz-doc-passes`. For specific Great Walk rates see
  `nz-great-walks-prices`. For place details and alerts see `doc-nz`.

Credit the Department of Conservation (NZ) and identify adaptations. Crown
copyright. [DOC reuse terms](https://www.doc.govt.nz/footer-links/copyright/)
allow commercial reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
with exceptions including third-party content, separate licences, emblems and design.

See [source notes](references/source-notes.md) and `scripts/provenance.py`.
Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.
