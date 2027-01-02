---
name: qld-blue-card
description: "Check Queensland, Australia blue card and exemption card fees, renewals, no-fee conditions, typical processing times, risk assessment and postage time. No individual status checks, eligibility decisions, applications or payments."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Queensland Government, Blue Card Services"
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
  thecolab.source_url: "https://www.qld.gov.au/jobs/blue-card/applications/payment"
  thecolab.allowed_domains: "www.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland blue card fees and processing times

Run from the skill directory with Python 3.10+ and internet access.

```bash
python3 scripts/cli.py fees
python3 scripts/cli.py fees --item disability --json
python3 scripts/cli.py times --json
```

- [Application fees](https://www.qld.gov.au/jobs/blue-card/applications/payment)
  lists fees in AUD. Optionally filter by a case-insensitive substring in the
  application label. Keep the effective date, renewal rule and no-fee conditions
  with the result. A volunteer or student change to paid work has a separate row.
  The disability screening rate refers to an existing clearance and the DWS form.
- [Processing times](https://www.qld.gov.au/jobs/blue-card/applications/progress)
  gives typical approval, delivery, delay, risk assessment and combined screening
  information. Keep each statement with its conditions. Distinguish business days
  from days for delivery. These figures cannot predict an individual decision,
  authorise work or confirm an application’s progress.

Use the source URL, page update (`meta.latest_data`, Queensland local dates,
AEST) and UTC retrieval timestamp. Report notices, returned and total rows.
If `partial`, name the skipped rows or stages. Missing data gives no basis to
assume a free application or a guaranteed processing time.

Both commands support `--json` with `meta` and `results`. Exit 2 means invalid
input or no fee match, 4 blocked or rate limited, 5 fetch failure and 6
unverifiable content. See [source notes](references/source-notes.md).

© The State of Queensland 2026. [Copyright terms](https://www.qld.gov.au/legal/copyright)
specify [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise
stated. Keep the notice and attribute the State of Queensland. Exclusions
include government logos, trademarks and third-party material. Text is
selected, grouped by topic and normalised for whitespace.
