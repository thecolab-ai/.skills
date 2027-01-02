---
name: au-open-banking-status
description: "Check Australian Open Banking (CDR data sharing) status and scheduled outage notices from ANZ, CommBank, NAB and Westpac. Does not cover general mobile banking, ATMs, cards or payment failures."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "ANZ, CommBank, NAB and Westpac"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://api.anz/cds-au/v1/discovery/status"
  thecolab.allowed_domains: "api.anz, api.commbank.com.au, openbank.api.nab.com.au, digital-api.westpac.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian Open Banking service notices

Use `scripts/cli.py` for one bank's published Consumer Data Right (CDR)
API status or scheduled maintenance list. Use a bank code, CBA or a
quoted full name such as "National Australia Bank". Only use this for Open Banking.
General banking apps, transfers, card services and the cause of an
individual connection problem are outside scope.

```bash
python3 skills/au-open-banking-status/scripts/cli.py anz --json
python3 skills/au-open-banking-status/scripts/cli.py nab --outages --json
python3 skills/au-open-banking-status/scripts/cli.py westpac --outages --json
python3 skills/au-open-banking-status/scripts/cli.py commbank --outages --json
```

- Report the bank's status, explanation and updateTime together. OK,
  PARTIAL_FAILURE, UNAVAILABLE and SCHEDULED_OUTAGE are bank reports.
  A failed lookup means unknown. Updates can be infrequent. Keep any
  warning if a timestamp is future or over 24 hours old.
- `--outages` requests a separate schedule. Return all readable entries
  with start, duration, isPartial and any explanation. Missing or null isPartial defaults to false. PT2H means two
  hours. PT30M means 30 minutes. Timestamps retain their offsets. Z means UTC.
  Past start times can remain listed. No entries means coverage unknown.
  If partial, quote the skipped count and notice positions from the warning.
  Never infer current service from the schedule.
- Output is JSON, compact with `--json`. Keep the source URL and UTC
  retrieval time. Some cloud requests fail. Try a home connection.
  Read [source notes](references/source-notes.md) for limitations.
  Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` for live checks.

## Source and reuse

The [CDR public API guide](https://www.cdr.gov.au/for-providers/how-find-data-holders-product-data-request-service)
describes unauthenticated public access. [CommBank](https://docs.commbank.com.au/open-banking/status-and-outages/get-status/)
documents the status and outage APIs. The other bank sources are
[ANZ](https://www.anz.com.au/support/open-banking-data-sharing/),
[NAB](https://openbank.api.nab.com.au/cds-au/v1/discovery/status) and
[Westpac](https://www.westpac.com.au/about-westpac/innovation/open-banking/product-api/).
Credit the reporting bank. No general reuse or commercial republication
licence verified. [NAB developer terms](https://www.nab.com.au/about-us/using-this-site/developer-terms-and-conditions)
cover its separate developer portal.

The Commonwealth Bank, NAB and Westpac API hosts returned HTTP 403 for robots.txt, so their crawler rules are unknown.
