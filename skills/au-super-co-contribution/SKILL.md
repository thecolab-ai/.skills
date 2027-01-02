---
name: au-super-co-contribution
description: "Look up Australian government super co-contribution income thresholds and maximum entitlement by financial year in ATO table 25. No personal eligibility decisions, calculations, employer super guarantee or LISTO."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Taxation Office"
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
  thecolab.source_url: "https://www.ato.gov.au/tax-rates-and-codes/key-superannuation-rates-and-thresholds/government-contributions"
  thecolab.allowed_domains: "www.ato.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Government super co-contribution thresholds

Read [ATO Government contributions, table 25](https://www.ato.gov.au/tax-rates-and-codes/key-superannuation-rates-and-thresholds/government-contributions)
with Python 3.10+ and Sydney time zone data. From the repository root run

```bash
python3 skills/au-super-co-contribution/scripts/cli.py 2026-27
python3 skills/au-super-co-contribution/scripts/cli.py 2011-12 --json
```

- Supply one Australian financial year (July to June) as `YYYY-YY`.
  The table starts at 2003-04. The first and last published years and
  number of source years appear in the metadata. No pagination.
- Report the year, maximum entitlement and both income thresholds in AUD.
  Include the ATO URL, page update date (`latest_data`) and UTC retrieval
  time. The page can list a coming financial year before it starts.
- These figures alone cannot establish entitlement. Other conditions apply.
  No personal calculation, low income super tax offset or employer rates.
- Invalid or unavailable years exit 2, missing time zone 3, blocked requests
  or rate limits 4, network failures 5 and changed or stale tables 6.

© Australian Taxation Office for the Commonwealth of Australia. The
[page copyright notice](https://www.ato.gov.au/tax-rates-and-codes/key-superannuation-rates-and-thresholds/government-contributions)
allows copying, adaptation, modification, transmission and distribution
without suggesting endorsement by the ATO or Commonwealth.
See [source notes](references/source-notes.md).
