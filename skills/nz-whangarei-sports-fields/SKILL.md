---
name: nz-whangarei-sports-fields
description: "Check whether Whangarei (Whangārei) District Council has a sports field open or closed: the council's \"Is The Game On?\" list, by ground or field name, with closed for weather, closed for maintenance, pending inspection and open. Use for \"is the footy field at Onerahi, Kensington, Tikipunga, Otaika, Kamo or Ruakaka closed?\" and winter ground closures in Whangārei, Northland. Does not cover cancelled games, draws, indoor courts, private clubs, or fields in Kaipara, the Far North or other districts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "sport"
  thecolab.source_owner: "Whangarei District Council"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://services1.arcgis.com/RfTgcgHraFPg7Fq4/arcgis/rest/services/Is_the_Game_On_view/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com,www.wdc.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Whangārei sports field closures

`scripts/cli.py` reads the field list behind Whangarei District Council's
[Is The Game On?](https://www.wdc.govt.nz/Community/Facilities/Parks-and-recreation/Is-The-Game-On)
map: about 97 winter sports fields at 23 grounds.

```bash
python3 scripts/cli.py fields --name "Onerahi football"
python3 scripts/cli.py fields --state closed --json
python3 scripts/cli.py grounds
```

- `fields` lists fields. `--name` matches every word against the ground and field names, ignoring
  case and macrons. `--state` takes `open`, `closed` (every closed reason), `maintenance`, `weather`,
  `pending` or `non-council`.
- `grounds` lists every ground name with its field counts. Use it when a name finds nothing.
- Fields named only by number ("Onerahi 1") have no code stated. Football fields say "Football".

## Answering

- **Always give `last_updated` with the answer.** The council says it updates the list daily from noon
  Monday to Thursday, and by 3 pm on Friday for the weekend. It is a winter sports list, so
  it can sit unchanged for weeks in summer. When a warning says the list is old, say the source does
  not show today's condition and link the council page.
- `field_state` is the council's own label. "Closed - Maintenance" is a closed field.
- An open field does not mean a game is on, and a closed one does not say which games moved. Those
  come from the club or code.
- No match means the council's list has no such name. It does not mean the field is open.
- `partial: true` means some records could not be read. Say so.

The council's [website terms](https://www.wdc.govt.nz/Council/About-the-website/Disclaimer-and-copyright)
allow personal, informational and non-commercial use only. The map is general information, without
warranty. Read [source notes](references/source-notes.md) before changing the parser. Tests:
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
