---
name: nz-polypharmacy-statistics
description: "How many older New Zealanders are on several medicines at once (polypharmacy): the share of people aged 65 and over dispensed 5 or more, 5 to 7, 8 to 10, or 11 or more long-term medicines, by age group and ethnic group, from the Health Quality & Safety Commission's atlas. Also quotes the atlas findings on the triple whammy combination, antipsychotics, benzodiazepines or zopiclone (sleeping pills) and aged residential care. National figures for the newest year. Does not give district tables, medicine prices or funding, or advice about anyone's medicines."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Health Quality and Safety Commission"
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
  thecolab.source_url: "https://www.hqsc.govt.nz/our-data/atlas-of-healthcare-variation/polypharmacy-in-people-aged-65-and-over/full-atlas/"
  thecolab.allowed_domains: "www.hqsc.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ polypharmacy statistics

Reads the national tables and findings in the
[polypharmacy atlas](https://www.hqsc.govt.nz/our-data/atlas-of-healthcare-variation/polypharmacy-in-people-aged-65-and-over/full-atlas/)
of Te Tāhū Hauora Health Quality & Safety Commission.

```bash
python3 skills/nz-polypharmacy-statistics/scripts/cli.py rates --medicines 5+ --ethnicity all --json
python3 skills/nz-polypharmacy-statistics/scripts/cli.py rates --age 85+ --json
python3 skills/nz-polypharmacy-statistics/scripts/cli.py rates --ethnicity Māori --medicines 11+ --json
python3 skills/nz-polypharmacy-statistics/scripts/cli.py findings --about "triple whammy" --json
```

- `percent` is the share of people in that age and ethnic group. `people`, where given, is the number of people.
- Filters: `--age` 65+, 65-74, 75-84 or 85+. `--ethnicity` All, Māori, Pacific peoples, Asian or European/Other.
  `--medicines` 5+, 5-7, 8-10 or 11+. An empty answer means the tables have no figure for that combination. Check `findings` for examples in the text.
- Say "dispensed", not "taking". The data cannot show whether medicines were taken or were right for the person.
- Do not compare with earlier editions of the atlas: the method changed in December 2026.
- The source misprints one number of people as `64.533` (European/Other, 85+). The answer keeps the percentage, sets
  `people` to null and is marked `partial`. Do not correct it yourself.
- `findings` quotes the page. Check the year and age group in the same section. The aged care comparison uses 2024 data, and the district
  ranges name no districts.
- If `stale` is present, say so. For questions about someone's own medicines, point them to a pharmacist or doctor.

Exit codes: 2 bad question, 4 blocked, 5 site down, 6 page changed.

The Commission [allows free reproduction](https://www.hqsc.govt.nz/about-us/about-this-site/) of its material unless
otherwise stated. Preserve the source, copyright status and disclaimers. Respect authors’ moral rights. Reproduce
accurately and without misleading readers. Do not sell the material or use it to promote or endorse products or services.
The Commission gives no warranty of accuracy. See [source notes](references/source-notes.md).
