---
name: brisbane-bin-items
description: "Look up Brisbane City Council household waste and recycling options in Queensland, Australia by item. Returns bin colours, drop-off or special handling labels, restrictions and source links. No collection dates, personal advice or address lookup."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "environment-and-weather"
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
  thecolab.source_url: "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/what-goes-in-my-bin"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane household disposal options

Read Brisbane City Council's [What goes in my bin](https://data.brisbane.qld.gov.au/explore/dataset/what-goes-in-my-bin/)
dataset. Run with Python 3.10+ from the skill folder. No key required.

```bash
python3 scripts/cli.py --item "Aluminium cans"
python3 scripts/cli.py --item batteries --json
python3 scripts/cli.py --json
```

Search uses a case-insensitive substring of the published item name. Use a
short fragment such as `batter` to see related entries. Omit the filter for
the whole export. An unmatched name is an error. If `meta.partial` is true, report the skipped
count, item IDs and names from `meta.skipped`, even for a filtered search.
An incomplete export with no verifiable match returns exit 6.

- Return the full matching item names, options, council explanations, notes and
  links together. Preserve qualifications about size, condition and exclusions.
  A resource recovery centre's yellow line and a household yellow bin are
  different labels. Keep alternatives in source order without ranking them.
- Check related entries for restrictions. For example, the general solar
  batteries entry and notes excluding large solar batteries differ in scope.
  Report discrepancies. Do not infer acceptance for a particular item or site.
- Cite Brisbane City Council, the dataset URL, modification timestamp
  (`meta.latest_data`), UTC retrieval time, total and returned counts. A null
  note or link means the field was blank. Linked pages are not checked.

Brisbane City Council publishes the dataset under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit council, link the source and licence and identify changes. The CLI
pairs each option with its definition. See [source notes](references/source-notes.md).

The council's [robots.txt](https://data.brisbane.qld.gov.au/robots.txt)
disallows automated access to both API paths this skill reads. The rule for
`User-agent: *` is `Disallow: /api/`. Check that your use is allowed.
