---
name: brisbane-eat-safe
description: "Look up Brisbane City Council, Queensland, Australia food business permits and publicly displayed Eat Safe star ratings by trading name, address or suburb. Missing ratings are unknown. Does not assess food safety or provide inspection reports."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Brisbane City Council"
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
  thecolab.source_url: "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/food-safety-permits"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane Eat Safe

Use `scripts/cli.py` from the skill folder. Match a trading name substring,
part of an address or a full suburb. Combine filters to narrow results.
Matching ignores case, accents, quotes and dash styles. % and _ are literal.

```bash
python3 scripts/cli.py --name Woolworths --suburb Toowong
python3 scripts/cli.py --address 'Toowong Village' --suburb Toowong --limit 3
python3 scripts/cli.py --name Subway --suburb 'Brisbane City' --limit 2 --json
```

- Quote the exact business name, address, permit categories and published
  rating together. Names can refer to multiple businesses or mention
  another business. Never transfer a rating between sites.
- The council says businesses with three or more stars can choose to
  display them. A null `published_stars` means unknown. Never infer a score,
  compliance or food safety from a missing rating or search result.
- `meta.latest_data` is the feed processing time in UTC. The council does
  not supply individual audit dates here. Brisbane uses AEST (UTC+10).
- The CLI filters a council export locally and returns one page. Report the returned and total counts. Use
  `--limit` (1–100, default 20) and pass `meta.next_offset` to `--offset`
  until null. Counts can change between calls.

[Food Safety Permits](https://data.brisbane.qld.gov.au/explore/dataset/food-safety-permits/),
Brisbane City Council, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the council and indicate the field selection, grouping of address
lines and numeric star formatting.
robots.txt disallows automated access to this path; check that your use is allowed.

See `references/source-notes.md` for field and error handling. Run
`scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.

A verified empty permit export exits 0 with `results: []`. Unreadable data still exits 6.
