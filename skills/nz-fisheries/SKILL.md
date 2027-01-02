---
name: nz-fisheries
description: "New Zealand commercial fishing figures from MPI: how much snapper, hoki, crayfish, paua or oysters has been caught, what is the catch limit (TACC, quota), how has it changed, how much is set aside for recreational and customary fishers, which quota area is this spot in, and which commercial fishing rules or closures are mapped there? Not for recreational bag or size limits, quota ownership, fish prices, or whether a stock is healthy."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Ministry for Primary Industries"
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
  thecolab.source_url: "https://fs.fish.govt.nz/Page.aspx"
  thecolab.allowed_domains: "fs.fish.govt.nz,geospatial.mpi.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ fisheries

Run `scripts/cli.py`. Add `--json` for full records with sources.

```bash
python3 scripts/cli.py species snapper                         # find the three-letter code
python3 scripts/cli.py catch SNA --year 2025                   # every snapper stock
python3 scripts/cli.py stock SNA1                              # one stock, current year so far
python3 scripts/cli.py history SNA1 --from 2021 --to 2025      # up to 15 years
python3 scripts/cli.py areas --lat -36.6 --lon 175.05 --species SNA   # which stock covers this point
python3 scripts/cli.py rules --lat -36.6 --lon 175.05 --species SCA   # mapped commercial rules here
```

Common codes: SNA snapper, HOK hoki, BCO blue cod, CRA rock lobster (crayfish), PAU paua, SCA scallop, OYU Foveaux Strait oysters.

## Reading the answer

- `--year 2025` is the fishing year that ends in 2025. Most run October to September. Some run April to March or February to January. Always give `fishing_year_ends`. It is null, as is `year_complete`, for a stock with its own fishing year and for a `catch` total that includes one.
- `year_complete: false` means catch so far. Compare complete years only.
- Always give the `unit`. Foveaux Strait oysters are counted, not weighed. Scallops are meat weight.
- A null figure means the site gives none. It is not zero.
- The limit is the one set at the start of the year. Later increases are missing, and unused entitlement carries forward. Catch above the limit does not prove overfishing.
- The source has no stock-health verdict. Do not call a stock healthy, sustainable or overfished from these numbers.

`rules` covers commercial rules only. `--species` sorts, it never hides a rule: MPI's species code can name what a rule exempts, so read `legal_description` and `special_conditions` before saying a rule does not apply. An empty list never means fishing is allowed. For a recreational bag limit, send the user to MPI's fishing rules.

Terms: MPI publishes under CC BY 4.0 unless stated otherwise. The map layers state no reuse licence of their own. See [source notes](references/source-notes.md). Tests: `scripts/test_contract.py` and `scripts/smoke_test.py`.
