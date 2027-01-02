---
name: qld-association-fees
description: "Check Queensland, Australia Fair Trading fees for incorporated associations, co-operatives and limited partnerships. Includes annual returns, late charges, register searches and document copies. No calculations, filing or legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "government"
  thecolab.source_owner: "Queensland Office of Fair Trading"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.qld.gov.au/community/fair-trading/associations-charities-and-non-for-profits/fair-trading-fees"
  thecolab.allowed_domains: "www.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland Fair Trading fees

Check the [Office of Fair Trading schedule](https://www.qld.gov.au/community/fair-trading/associations-charities-and-non-for-profits/fair-trading-fees)
for associations, co-operatives and limited partnerships from the repository root.

```bash
python3 skills/qld-association-fees/scripts/cli.py associations
python3 skills/qld-association-fees/scripts/cli.py cooperatives --json
python3 skills/qld-association-fees/scripts/cli.py partnerships --json
```

Give the group, activity and all its fee lines with their original conditions.
Amounts are AUD. Keep per-rule caps, per-page rates and certificate fees
distinct. Two co-operative approvals link to another schedule. A null
`fee_lines` means the amount is unknown. The linked document is not fetched.

The co-operative late fees distinguish under and over 28 days. Exactly
28 days is unspecified. Do not select a fee, add up a bill or infer filing
deadlines. Report skipped activities for partial data. Totals count activity
headings across all three sections, including linked schedules.

Cite the URL, page update (`latest_data`), indexation date (`effective_from`)
and UTC retrieval time. Source dates use Queensland AEST (UTC+10). See
[source notes](references/source-notes.md).

© The State of Queensland 2026. [Copyright terms](https://www.qld.gov.au/legal/copyright)
specify [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless
otherwise noted. Retain the copyright notice and credit the State of Queensland.
Exceptions include government logos, trademarks and third-party material.
Activities are grouped, selected and whitespace normalised.
