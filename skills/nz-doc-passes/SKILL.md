---
name: nz-doc-passes
description: "Look up New Zealand DOC Campsite Pass and Backcountry Hut Pass prices by age, validity, booking rules, membership proof, extra fees and published exclusions by region or season. No availability, booking or individual eligibility decisions."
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
  thecolab.source_url: "https://www.doc.govt.nz/parks-and-recreation/places-to-stay/stay-at-a-campsite/booking-and-paying/campsite-pass/"
  thecolab.allowed_domains: "www.doc.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# DOC annual passes

Run from this skill directory. Either command accepts `--json`.

```bash
python3 scripts/cli.py campsite
python3 scripts/cli.py hut --json
python3 scripts/cli.py campsite --find Totaranui --json
python3 scripts/cli.py hut --find "D’Urville"
```

- Report the printed age bands, NZD amounts, validity and conditions together. Keep the restrictions on cancellation with the refund wording. Keep the powered-site and booking fees under “For bookable campsites”. The non-bookable section has separate self-registration conditions. The hut pass concerns non-bookable huts.
- Optional `--find` highlights a substring of a region or individual list item in `exclusions.matches`. Matching ignores case, accents, quote marks and dash variants. Keep the full sections for context even when a name matches.
- Quote DOC's membership proof wording and `discounts_url` when relevant. The link is supplied without checking individual organisations.
- Use the whole `exclusions` record. Keep the section, region, general exclusions, date windows and qualifications with each name. `listed_entries` counts verified list items, including repeated places and blanket rules. Report any empty regional list and the count and names of skipped prices, conditions or exclusions from `meta.warning`. A missing name leaves coverage unknown. No occupancy, live closure checks, personal discounts or individual site charges.
- Cite both page URLs with their `latest_data` and UTC `retrieved_at` values. DOC's [sitemap](https://www.doc.govt.nz/sitemap.xml) supplies page edit timestamps with offsets. Price effective dates are unknown. Dates in rules use Pacific/Auckland.
- Credit the Department of Conservation (NZ) and identify extracts or adaptations. Crown copyright. [DOC reuse terms](https://www.doc.govt.nz/footer-links/copyright/) permit reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with exceptions including third-party content, separate licences, emblems and design.

See [source notes](references/source-notes.md) for pages and checks. JSON uses `scripts/provenance.py`. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live pass.

DOC robots.txt excludes /api/ and /search-results/ from crawling. This lookup avoids both paths.
