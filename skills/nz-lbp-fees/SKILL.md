---
name: nz-lbp-fees
description: "Look up NZ Licensed Building Practitioner application and assessment fees by class, including standard and streamlined rates, multiple areas of practice and combined Carpentry and Site AoP 1. No eligibility decisions, renewals or fee calculation."
license: MIT
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Ministry of Business, Innovation and Employment"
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
  thecolab.source_url: "https://www.lbp.govt.nz/become-an-lbp/application-cost/"
  thecolab.allowed_domains: "www.lbp.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Licensed Building Practitioner application costs

Read [MBIE's published fees](https://www.lbp.govt.nz/become-an-lbp/application-cost/)
from this directory with Python 3.10+ and internet access. This site
refuses some cloud servers. Run it from a home connection if blocked.

```bash
python3 scripts/cli.py --class Roofing
python3 scripts/cli.py --class Carpentry --json
```

Omit `--class` for the whole table. A case-insensitive substring matches
the published licensing class, including the combined listing. Keep the
separate application fee, assessment columns and conditions in the answer.
AoP means area of practice. Carpentry itself has no AoPs. The standard
one-AoP column also holds its rate. Do not infer eligibility or add fees.
The combined rate has its own timing and pathway conditions. Interviews
can cost extra. Renewal and annual licence fees are outside this page.

Cite the URL, © Crown copyright, MBIE, the page modification date
(effective date unknown), UTC retrieval time, NZD and GST basis.
Give matched and total counts, skipped rows, warnings and unknown cells.
A null rate means unknown. Keep “not applicable” distinct from zero.
No match exits 2 or 6 if skipped rows make it uncertain.

[MBIE's copyright and disclaimer](https://www.lbp.govt.nz/about-us/copyright/)
allow copying and redistribution free of charge with acknowledgement of
source and copyright status. Linked and third-party material have separate
terms. See [source notes](references/source-notes.md).
