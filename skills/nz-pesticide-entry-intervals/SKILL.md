---
name: nz-pesticide-entry-intervals
description: "Look up New Zealand restricted entry intervals (REIs, also called re-entry periods) that WorkSafe has set for a pesticide: how long workers without protective gear must stay out of a sprayed orchard, crop, paddock or greenhouse. Search by HSR approval number, product name, active ingredient (mancozeb, diazinon, chlorpyrifos) or crop. Gives the published interval for each crop, with the decision documents. Does not cover harvest or grazing withholding periods, spray rates, product registration, or what is on an individual label, and does not work out a date to go back in."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "WorkSafe New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.worksafe.govt.nz/topic-and-industry/hazardous-substances/regulations/restricted-entry-intervals-for-pesticides/"
  thecolab.allowed_domains: "www.worksafe.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Pesticide restricted entry intervals

Run from the skill folder. Python 3.10+ standard library, no key. Add `--json` for machine-readable output.

```bash
python3 scripts/cli.py find HSR000180 --json
python3 scripts/cli.py find mancozeb --crop grapes --json
python3 scripts/cli.py find "luna sensation"
python3 scripts/cli.py find --crop avocado --limit 0
python3 scripts/cli.py list --limit 0 --json
```

The CLI finds the present full list on WorkSafe's
[REI page](https://www.worksafe.govt.nz/topic-and-industry/hazardous-substances/regulations/restricted-entry-intervals-for-pesticides/)
and reads the PDF live.

- Words match the HSR number, substance name or active ingredient. All must match.
- `--crop` sorts approvals by how they treat the crop. `named`: a line names it, perhaps as an exception. `general`: a line has no
  crop, or says "other crops", so it can cover the crop. `not named`: neither. Without a product, `not named` ones are only counted.
- `--limit` defaults to 10. Use `--limit 0` for all. Check `meta.truncated`.

## Reading the answer

- **Many entries have a description, not a brand**, such as "Water soluble powder containing 750–970 g/kg acephate". One approval
  covers several products. If a brand name finds nothing, ask for the HSR number on the label or safety data sheet. Do not say that
  the product has no interval.
- Quote `as_published`. Give every line that could apply, such as "Grapes 87 days" beside "All other crops, except: Grapes 93 days".
- WorkSafe groups crops ("Stonefruit", "Citrus", "Vegetable brassicas"). For `not named`, read all the lines before answering.
- **Two lines have no unit** ("Stonefruit and tamarillos 13", "Cabbages and tomatoes 17"). `interval` is null. Do not add "days".
  Send the user to the decision document or the label.
- "Until dry" and "4 hours after ventilation started" are complete answers. Do not turn them into another number.
- An interval applies when the product is used as its label says, on crops the label names. Do not work out an entry date.
- `list_edition` is the month printed on the list. `meta.decisions_not_in_list` names newer decisions that the list lacks.

Dates are New Zealand calendar dates. `retrieved_at` is UTC and `retrieved_at_nz` is New Zealand time.
Errors use exit codes 2 (input), 4 (blocked), 5 (unavailable) and 6 (source changed).

Terms: [WorkSafe copyright](https://www.worksafe.govt.nz/about-us/about-this-site/copyright/) allows free, accurate reproduction
with the source and copyright acknowledged. Credit WorkSafe New Zealand.

See [source notes](references/source-notes.md). Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py`.
