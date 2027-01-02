---
name: au-accc-infringements
description: "Search Australian ACCC infringement notice entries for company names or keywords, payment dates and links. Read an entry for its notice numbers and cited section. Excludes fines payable, liability decisions and other regulators."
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
  thecolab.source_url: "https://www.accc.gov.au/public-registers/infringement-notices-register"
  thecolab.allowed_domains: "www.accc.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACCC infringement notices

Search the [Australian register](https://www.accc.gov.au/public-registers/infringement-notices-register)
or omit the query to browse. Use a returned `entry` (the last part of the link)
to read the infringement number field and cited section. Where published,
use the separate `name`, `abn` and `acn` fields to identify the listed party.
Keep identifiers as text, including leading zeros.

```bash
python3 skills/au-accc-infringements/scripts/cli.py --query "Venue Smart" --json
python3 skills/au-accc-infringements/scripts/cli.py --entry venue-smart-pty-ltd-1
python3 skills/au-accc-infringements/scripts/cli.py --entry freedom-furniture-australia-pty-limited --json
python3 skills/au-accc-infringements/scripts/cli.py --page 2 --json
```

- Search uses ACCC keywords. A hit can refer to a third party. Cite the entry
  link, exact title, date paid and published numbers together. Payment dates
  differ from issue dates. Never infer liability, the amount or current status.
- Keep distinct links even with identical titles and dates. One entry may
  group multiple numbers. `total` counts entries. Follow `next_page` until
  null for the full search. Pages start at 1 and can shift between requests.
  `partial` means the page omits entries or covers only part of the results.
  Report `skipped_count` and the numbered `skipped` warnings even on the last page.
- Dates are calendar dates with no zone given. `latest_data` is the latest
  payment on the returned page. The index has no overall update date.
  Retrieval is UTC. A miss leaves the matter unknown.

For faceted searches, robots.txt disallows automated access to this path; check that your use is allowed.
See [source notes](references/source-notes.md).

Based on ACCC data © Commonwealth of Australia. The CLI filters entries and
reformats dates. [ACCC copyright](https://www.accc.gov.au/about-us/using-our-website/disclaimer-and-copyright)
applies CC BY 4.0 except the Coat of Arms, logos, third-party material and
express exceptions. Credit the ACCC, mark modifications and avoid implying
endorsement. ACCC asks users to confirm currency and accuracy before publication.

Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` for live
checks. `scripts/provenance.py` formats results.
