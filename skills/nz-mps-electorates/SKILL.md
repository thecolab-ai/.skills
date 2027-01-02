---
name: nz-mps-electorates
description: "Look up New Zealand MPs as elected at the 2026 General Election: who won an electorate, which party an MP belongs to, list or electorate seat, and all of a party's MPs. Labelled 'as elected', so later resignations and replacements are not shown. Does not give email addresses, committee membership or ministerial portfolios (use nz-ministers), or vote counts (use elections-nz)."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Electoral Commission"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.electionresults.govt.nz/electionresults_2026/successful-candidates.html"
  thecolab.allowed_domains: "www.electionresults.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "gated"
  thecolab.maintainer: "@adam91holt"
---

# NZ MPs and Electorates

Look up the members of the 55th Parliament as elected on 7 November 2026, from the Electoral
Commission's official list of successful candidates. Read-only and keyless.

## Commands

```bash
# every MP as elected
python3 scripts/cli.py list --json
# find an MP by name (either order, macrons optional)
python3 scripts/cli.py mp "Chlöe Swarbrick" --json
# who won an electorate
python3 scripts/cli.py electorate Epsom --json
# a party's MPs
python3 scripts/cli.py party Green --json
```

`--limit N` (1–200, default 200) bounds any command. `total` is the full count and `complete` says
whether all of them are shown. Unknown parties and electorates exit 2.

## Coverage and interpretation

- Say **"as elected"**. Every record has `record_status: "as elected"`. Later resignations,
  by-elections and list replacements are not shown, so do not call this the current membership.
- List MPs have `electorate: "List"`. Names are as published, for example `SWARBRICK, Chlöe`.
- **Unavailable:** email addresses, roles and committee membership. Parliament's member pages are
  behind a bot wall. `mp` returns `official_parliament_emails` and `current_roles` as null.
- The older `committee` and `portfolio` commands exit 7 and say why. For portfolios use
  `nz-ministers`, command `portfolio`.
- The list must hold all 71 electorates or the command fails (exit 6).
- The results site can refuse automated requests, and always refuses some networks outside New
  Zealand. The skill then returns `blocked` (exit 4) with the link, and does not try to get around it.
- Do not infer voting position or ideology from this list.

## Reuse terms

The results site says "Copyright © Electoral Commission New Zealand" and gives no reuse licence, so
treat reuse terms as unconfirmed.

## Resources

- `scripts/cli.py`: commands; `scripts/elected_members.py`: page parser and name matching
- `scripts/test_contract.py`: offline contract and parser tests
- `scripts/smoke_test.py`: fixture check and one live request
- `tests/fixtures/successful-candidates.html`: trimmed real page
- `references/source-notes.md`: source and limits
