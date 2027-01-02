---
name: sa-parliament
description: "Search South Australian Parliament bills and motions by keyword, including introduction date, session, House, bill number and published status. Excludes votes, Hansard text, legal effect and complete early history."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Adelaide time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.category: "government"
  thecolab.source_owner: "Parliament of South Australia"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.parliament.sa.gov.au/en/Legislation/SALT"
  thecolab.allowed_domains: "www.parliament.sa.gov.au,salt.parliament.sa.gov.au,prod-internet-salt-functionapp.azurewebsites.net"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---


# South Australian Legislative Tracking (SALT)

Read Parliament's [public tracker](https://www.parliament.sa.gov.au/en/Legislation/SALT)
without a key. Search by keyword, then follow each SALT link for details.

```bash
python3 skills/sa-parliament/scripts/cli.py search tenancies --limit 3 --json
python3 skills/sa-parliament/scripts/cli.py search "rent control" --kind bill --house LC
python3 skills/sa-parliament/scripts/cli.py search housing --kind motion --limit 2 --json
```

- SALT searches beyond titles. Quote multiple words together. The tracker
  receives them as separate keywords. Narrow results locally by `--house`
  (HA or LC) and `--kind` (bill or motion).
- Give the title, House, session, introduction date, published status
  and record link. Keep entries in different Houses or sessions separate.
  Numbers repeat. A stage in one House cannot establish passage or legal
  effect. Null titles, statuses and dates mean unknown. Identify
  untitled records by link. Motions have no bill number.
- Results sort newest introduction first, undated entries last. Use
  `--limit` (default 10, maximum 100) and zero-based `--offset`.
  `next_offset` continues within returned hits. Data can change between calls.

`--json` returns `meta` and `results` via `scripts/provenance.py`. Quote
total hits, matched and returned counts, scope, warnings and any skipped
rows. An empty SALT response exits 6, because SALT sends no count or message to confirm it. A local selection with no match exits 2, or 6 if skipped rows leave coverage uncertain. SALT supplies
no independent total, so `paging_complete` is null. Parliament warns that
coverage before the third session of the 48th Parliament may be incomplete.
`latest_data` is the latest known introduction among hits. The status has
no update date here. Dates preserve South Australian calendar days
(Australia/Adelaide). Retrieval is UTC.

[Parliament](https://www.parliament.sa.gov.au/en/Legislation/SALT) describes
a live document subject to change without notice. No open licence for SALT
was identified. Attribute Parliament of South Australia and check permission
before redistribution or commercial use. See [source notes](references/source-notes.md).
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.
