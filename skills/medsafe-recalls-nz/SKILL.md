---
name: medsafe-recalls-nz
description: "Check Medsafe's official recall database for New Zealand medicines and medical devices by brand, active ingredient, device name, batch or product code. Ingredient searches also check that ingredient's brand names. Reports the source and is not medical advice. Not for food or general consumer products, approval status, or Medsafe safety communications."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Medsafe"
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
  thecolab.source_url: "https://www.medsafe.govt.nz/hot/Recalls/RecallSearch.asp"
  thecolab.allowed_domains: "www.medsafe.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Medsafe Recalls NZ

Search Medsafe's Online Recalls Database (medicine and medical-device recalls since 1 July 2012) with a read-only
Python CLI. **This reports what Medsafe publishes. It is not medical advice.** Do not tell anyone to start, stop or
change a medicine because of a result. Send them to their pharmacist, doctor or Healthline (0800 611 116).

## Commands

```bash
# list latest medicine and device recalls
python3 scripts/cli.py latest --json
# medicine recalls by brand or active ingredient
python3 scripts/cli.py medicine "olanzapine" --json
# medical-device recalls by name
python3 scripts/cli.py device "NextPhase" --json
# medicines and devices together
python3 scripts/cli.py search "perindopril" --json
# read one recall by its Medsafe ID
python3 scripts/cli.py recall 33362 --json
```

Add `--limit N` (1–100, default 20). `--max-seconds N` (5–900, default 40) stops opening more notices after that long.
Without `--json` the CLI prints readable text.

## How a medicine is matched

Medsafe lists recalls by brand name only, so a plain search for an ingredient misses them. `medicine` and `search`:

1. search recall names for the words given;
2. look the words up in Medsafe's product search as an ingredient and as a brand, including former brand names;
3. compare each whole brand name with every medicine recall in the database.

Each result has `matched_on`, which says why it is there and which brand and ingredient linked it.
If nothing matches, the CLI also reads the newest recall notices for batch numbers, product codes and issue text.

## Read the coverage before you answer

`query.coverage` says what was checked:

- `ingredient_lookup.brands_checked`: the brand names compared. Tell the user which were checked.
- `ingredient_lookup.status`: `found`, `no_products` (Medsafe has no such medicine name), `failed`, `skipped` or `not_applicable`.
- `not_returned`: matches beyond `--limit`. `similar_names_not_matched`: recalls that share only a brand's first word.
- `complete`: true only when the lookup worked and every match was returned. Always false for an empty result.
- `newest_recall_listed`: date of the newest recall in the list that was compared.

**No match does not mean no recall exists.** Unapproved medicines supplied under section 29 are often missing from the
product search, spelling varies, and recalls before July 2012 are not in the database. Say so, and link the official search.

## Interpretation

- Keep the exact batch, lot, strength, model and software-version scope of the notice.
- The recall action can be a product alert or a correction instead of a return. Quote it as published.
- Medsafe safety communications are not covered: https://www.medsafe.govt.nz/safety/alerts.asp
- Approval status and official leaflets: `medsafe-medicines-nz`. Funding: `pharmac-schedule-nz`.

## Reuse terms

Crown copyright. Medsafe allows reuse for personal, academic or clinical use if its website is acknowledged as the
source. **Commercial use needs Medsafe's written permission** (https://www.medsafe.govt.nz/other/siteinfo.asp).

## Resources

- `scripts/cli.py` — canonical command entrypoint
- `scripts/test_contract.py` — contract audit and offline regression tests
- `scripts/smoke_test.py` — parser fixtures and bounded live probes
- `tests/fixtures/` — trimmed recall list, recall detail and product search pages
- `references/source-notes.md` — how the two searches behave, and source limits
