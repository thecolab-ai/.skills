---
name: au-accc-undertakings
description: "Search Australian ACCC Section 87B court enforceable undertakings and variations by keyword. Read published dates, end dates, industry, section and attachment links. No infringement payments, current compliance or legal conclusions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Australian Competition and Consumer Commission"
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
  thecolab.source_url: "https://www.accc.gov.au/public-registers/undertakings-registers/section-87b-undertakings-register"
  thecolab.allowed_domains: "www.accc.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACCC Section 87B undertakings

Browse the [Australian register](https://www.accc.gov.au/public-registers/undertakings-registers/section-87b-undertakings-register)
or search its full text. Pass a returned `entry_url` to `--entry` for the
register reference, sections, industries, end date and document links where
published. The CLI leaves the documents on the source site.

```bash
python3 skills/au-accc-undertakings/scripts/cli.py --json
python3 skills/au-accc-undertakings/scripts/cli.py --query variation --page 2 --json
python3 skills/au-accc-undertakings/scripts/cli.py --query Petstock
python3 skills/au-accc-undertakings/scripts/cli.py --entry https://www.accc.gov.au/public-registers/undertakings-registers/section-87b-undertakings-register/petstock-pty-limited-and-woolworths-group-limited --json
```

- A hit may mention a third party. Keep variations and originals separate.
  Cite the entry title, URL and published dates. Never infer liability,
  enforceability, compliance or the absence of an undertaking.
- `total` counts entries. Follow `next_page` from page 1 until null for all
  matches. A search with no hits exits 6, because the ACCC page does not show
  which register it searched. Pages can move between requests. A detail request covers one entry.
- Dates are calendar dates with no zone given. Retrieval is UTC.
  `latest_data` is the latest known undertaking date on this page, omitted
  if all are unknown. `unknown_dates` counts missing undertaking dates.
  Other nulls also mean unknown. There is no overall currency timestamp.

For faceted searches, robots.txt disallows automated access to this path; check that your use is allowed.
See [source notes](references/source-notes.md).

Based on ACCC data © Commonwealth of Australia. The CLI filters entries and
reformats dates. [ACCC copyright](https://www.accc.gov.au/about-us/using-our-website/disclaimer-and-copyright)
applies CC BY 4.0 except the Coat of Arms, logos, third-party material and
express exceptions. Credit the ACCC, mark modifications and avoid implying
endorsement. ACCC asks users to confirm currency and accuracy before publication.

Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` for live
checks. `scripts/provenance.py` formats results.
