---
name: au-citizenship-processing-times
description: "Look up Australian citizenship processing time percentiles for conferral, descent or evidence, including approval to ceremony and application to ceremony. Returns national Home Affairs figures only. Excludes local council queues, visas, individual estimates and eligibility advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Australian Government Department of Home Affairs"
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
  thecolab.source_url: "https://immi.homeaffairs.gov.au/citizenship/citizenship-processing-times/citizenship-processing-times"
  thecolab.allowed_domains: "immi.homeaffairs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian citizenship processing times

Read national figures from the Department of Home Affairs. Run from the
repository root with Python 3.10+ and no key.

```bash
python3 skills/au-citizenship-processing-times/scripts/cli.py times
python3 skills/au-citizenship-processing-times/scripts/cli.py times --type conferral --json
python3 skills/au-citizenship-processing-times/scripts/cli.py times --type descent --json
python3 skills/au-citizenship-processing-times/scripts/cli.py times --type evidence --json
```

Return the application type, period measured, percentile and original unit
together. `p25`, `p50`, `p75` and `p90` are the Department's percentile
durations in days or months. For conferral, distinguish application to
decision, approval to ceremony and the separately published application to
ceremony figure. Never add percentiles. Descent and evidence cover application
to decision only.

A decision may be an approval, refusal, withdrawal or invalid application.
These are national guides. They cannot establish an individual's completion
date or local ceremony queue. Do not request personal details.

`--json` returns `meta` and `results` via `scripts/provenance.py`.
`latest_data` is the page update time with no time zone supplied. The
processing table gives no explicit reporting month. Retrieval is UTC.
One request covers the complete table. Exit 2 means invalid input, 4 blocked,
5 unavailable and 6 changed or stale data.

See [source notes](references/source-notes.md) for checks. Run
`scripts/test_contract.py` offline and `scripts/smoke_test.py` live.

Attribute the **Australian Government Department of Home Affairs**.
[Copyright and disclaimer](https://www.homeaffairs.gov.au/access-and-accountability/using-our-website/copyright-and-disclaimer)
applies [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/)
except for the Commonwealth Coat of Arms, department logo, third-party and
specifically excluded material. The fixture trims the page and the CLI
reformats selected table fields. See also the
[conditions of use](https://immi.homeaffairs.gov.au/Pages/Conditions-of-use.aspx).
