---
name: nz-traveller-declaration
description: "Read New Zealand Traveller Declaration (NZTD) submission windows for flights, stopovers, transit, sea and cruise arrivals, plus published change rules. No forms, eligibility checks or deadline calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Ministry of Business, Innovation and Employment (MBIE)"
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
  thecolab.source_url: "https://www.travellerdeclaration.govt.nz/completing-your-declaration/"
  thecolab.allowed_domains: "www.travellerdeclaration.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Traveller Declaration timing

Read one official page at a time. Never request passport details, travel dates, reference numbers or any form data.

```sh
python3 scripts/cli.py air
python3 scripts/cli.py sea --json
python3 scripts/cli.py cruise --json
```

- [Air and general guidance](https://www.travellerdeclaration.govt.nz/completing-your-declaration/) includes the family, multi-flight, stopover, multiple passport, schedule change, transit, emergency and paper declaration paragraphs. Keep the exceptions with the general rule.
- [Sea](https://www.travellerdeclaration.govt.nz/travelling-by-sea/) gives coverage, app limits, submission and changes. The general page above also covers date and vessel changes.
- [Cruise](https://www.travellerdeclaration.govt.nz/cruise/) includes submission timing, offline app use, internet requirements and resubmission after changes. Starting a form and submitting it have distinct timing. Preserve the wording about arrival versus berthing across pages.

JSON gives selected headings and paragraphs, count, source URL, page update date where published, UTC retrieval and scope. Report `skipped_count` and the names in `skipped`. Missing sections may contain exceptions. Name blank sections in `skipped` and report an unknown total. If no guidance section can be verified, the command exits 6. No paging. Times are relative to the events described, without time zone conversion. Current applicability is unknown. No determinations about individual requirements, visas, items, or deadlines.

Under [MBIE's copyright notice](https://www.travellerdeclaration.govt.nz/copyright/) Crown text generally allows reuse including commercial use under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Attribute the Ministry of Business, Innovation and Employment (MBIE), preserve attribution and licence, and identify changes. Logos, emblems, trademarks, designs, imagery and third-party material are excluded. Formatting and section selection adapted here.

See [source notes](references/source-notes.md). JSON uses `scripts/provenance.py`. Check with `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.
