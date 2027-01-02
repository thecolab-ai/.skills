---
name: nz-food-recalls
description: "Look up official MPI food recalls in New Zealand by product, brand, allergen, hazard or batch. MPI's website often blocks automated access, so expect to give the user the link to its recall page instead. Reports the source and is not medical advice. Not for medicines or other consumer products."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Ministry for Primary Industries"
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
  thecolab.source_url: "https://www.mpi.govt.nz/food-safety-home/food-recalls-and-complaints/"
  thecolab.allowed_domains: "www.mpi.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "gated"
  thecolab.maintainer: "@adam91holt"
---

# NZ Food Recalls

Use the read-only Python CLI to retrieve and filter records exposed by the official first-party source.
Every command supports `--json`, bounded requests, stable exit codes, source URLs and retrieval timestamps.

## Access is unreliable: have the official link ready

**MPI's website often blocks automated access.** On 22 December 2026 the list opened from one machine and was
refused by a bot check on another, and earlier the same day both were refused. When that happens the CLI exits 4 with
`blocked`. Do not try to get around the check. Tell the user the lookup was blocked, which says nothing about whether a
recall exists, and give them MPI's official list:

https://www.mpi.govt.nz/food-safety-home/food-recalls-and-complaints/recalled-food-products

This skill reports what MPI publishes. It is not medical advice. Anyone who feels unwell after eating a recalled food
should contact their doctor or Healthline (0800 611 116), or call 111 in an emergency.

## Commands

```bash
# list active recall resources
python3 scripts/cli.py active --json
# list latest recall resources
python3 scripts/cli.py latest --json
# search by product, retailer, hazard, batch or date
python3 scripts/cli.py search QUERY --json
# search by allergen
python3 scripts/cli.py allergen NAME --json
# search by brand
python3 scripts/cli.py brand NAME --json
# find an official recall
python3 scripts/cli.py recall ID --json
```

Add `--limit N` (1–100) to bound any command. Human output is the default.

## Coverage and interpretation

- No match does not mean no recall exists. `query.coverage` says how many of the listed notices were read; it is never
  `complete` for an empty result. Give the official link as well.
- Do not infer recall coverage outside the official batch or date range.
- Preserve the exact undeclared allergen name.
- Official consumer and emergency guidance takes precedence.

The CLI parses MPI's server-rendered yearly recalled-food lists. Exact lookup preserves the official Product information, distribution, consumer-action and contact sections so batch/date markings, allergens and advice remain scoped to the notice.

## Resources

- `scripts/cli.py` — canonical command entrypoint
- `scripts/test_contract.py` — deterministic repository contract audit
- `scripts/smoke_test.py` — parser fixture and bounded live probe
- `tests/fixtures/mpi-recalls.html` and `mpi-recall-detail.html` — bounded list/detail fixtures
- `references/source-notes.md` — feasibility, provenance and source limits
