---
name: ombudsman-nz
description: "Query Ombudsman NZ OIA/LGOIMA complaint statistics, case notes, and inspection publications from ombudsman.parliament.nz."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Office of the Ombudsman"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.ombudsman.parliament.nz/resources"
  thecolab.allowed_domains: "www.ombudsman.parliament.nz"
  thecolab.last_verified: "2026-07-19"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Ombudsman NZ

Query public Office of the Ombudsman OIA/LGOIMA complaint spreadsheets, case notes, OPCAT/inspection reports, and publication metadata from `www.ombudsman.parliament.nz`.

## CLI

```bash
python3 skills/ombudsman-nz/scripts/cli.py complaints [--act OIA|LGOIMA] [--period YYYY-H1|YYYY-H2] [--agency TEXT] [--kind all|received|completed] [--sheet NAME] [--limit N] [--json]
python3 skills/ombudsman-nz/scripts/cli.py case-notes search [--query TEXT] [--category NAME] [--limit N] [--json]
python3 skills/ombudsman-nz/scripts/cli.py case-notes show <slug-or-url> [--json]
python3 skills/ombudsman-nz/scripts/cli.py reports [--query TEXT] [--category NAME] [--limit N] [--json]
python3 skills/ombudsman-nz/scripts/cli.py show <slug-or-url> [--json]
python3 skills/ombudsman-nz/scripts/cli.py resource <slug-or-url> [--json]
```

## Resources

- CLI entrypoint: `scripts/cli.py`
- Contract tests: `scripts/test_contract.py`
- Smoke tests: `scripts/smoke_test.py`
- Source notes and caveats: `references/api-notes.md`
