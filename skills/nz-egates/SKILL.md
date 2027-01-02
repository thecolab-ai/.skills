---
name: nz-egates
description: "Read New Zealand Customs eGate airport and ePassport issuer lists, minimum age, arrival and departure documents, and dated replacement notices. No personal eligibility, entry permission, visa advice or live gate status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "New Zealand Customs Service"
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
  thecolab.source_url: "https://www.customs.govt.nz/travel-to-and-from-new-zealand/travel-by-air/egate"
  thecolab.allowed_domains: "www.customs.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Customs eGates

Read [Customs' eGate page](https://www.customs.govt.nz/travel-to-and-from-new-zealand/travel-by-air/egate)
and its linked [replacement notice](https://www.customs.govt.nz/about-us/news/important-notices/wellington-egates-traveller-advisory).
The notice includes multiple airports.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py
```

Return the issuer name exactly as listed, region, minimum age, ePassport
condition and relevant arrival or departure documents. Include both page
updates (Pacific/Auckland assumed), UTC retrieval, source links, attribution,
warnings and skipped entries. List membership is a published fact only.
No personal eligibility or entry decisions. Never request passport details.
Totals count bullet rows. Text outside those rows can make the list partial.
Only report no match on a complete list. When partial, missing names are unknown.

Include the NZTD print/check information when present. Quote the national
schedule and forthcoming notices in `meta.advisory_context` separately from
individual airport dates. Missing details are unknown.
Preserve each notice's direction and approximate period. The table can include
past work. No live gate availability, queue times or confirmation that work
started or ended on schedule. Other notices and visa requirements are outside scope.

[Customs terms of use](https://www.customs.govt.nz/about-us/about-this-website/terms-of-use)
disclaim accuracy and liability. No endorsement implied. [Copyright](https://www.customs.govt.nz/about-us/about-this-website/copyright)
requires written attribution. This work is based on New Zealand Customs data
licensed by New Zealand Customs Service for re-use under
[Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/).
Text is selected, regrouped and summarised. Third-party material and government
emblems are excluded.

See [source notes](references/source-notes.md) and `scripts/provenance.py`.
Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.
