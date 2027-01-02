---
name: nz-bin-days
description: "Look up which council bins go out and when for a New Zealand address outside Auckland, Wellington City and Christchurch: rubbish, recycling, glass and food scraps days for 26 councils including Hamilton, Dunedin, Rotorua, Napier, Hastings, Palmerston North, Taupō, Queenstown-Lakes, Lower Hutt, Whangārei and Invercargill. Use for bin day, rubbish day, recycling week, kerbside collection, or whether Christmas, New Year or another public holiday moves a collection. Returns the council's own day, dates and holiday notice, and says when a holiday change was not checked. Every matching address is returned when an address is ambiguous. Does not cover Tauranga, Porirua, New Plymouth, private collectors, or transfer station hours."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland,waikato,bay-of-plenty,gisborne,hawkes-bay,manawatu-whanganui,wellington,canterbury,otago,southland"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "New Zealand councils and Toitū Te Whenua LINZ"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/LINZ_NZ_Addresses/FeatureServer/0"
  thecolab.allowed_domains: "api2.hcc.govt.nz,apps.dunedin.govt.nz,cdc.govt.nz,data.napier.govt.nz,gis.cluthadc.govt.nz,gis.rdc.govt.nz,gis.selwyn.govt.nz,gisservices.waimakariri.govt.nz,hamilton.govt.nz,kerbsidecollective.co.nz,services-ap1.arcgis.com,services.arcgis.com,services1.arcgis.com,services3.arcgis.com,services5.arcgis.com,services7.arcgis.com,services9.arcgis.com,swdc.govt.nz,www.cluthadc.govt.nz,www.dunedin.govt.nz,www.gdc.govt.nz,www.goredc.govt.nz,www.hastingsdc.govt.nz,www.huttcity.govt.nz,www.icc.govt.nz,www.kaipara.govt.nz,www.mdc.govt.nz,www.mstn.govt.nz,www.napier.govt.nz,www.pncc.govt.nz,www.qldc.govt.nz,www.rotorualakescouncil.nz,www.selwyn.govt.nz,www.southlanddc.govt.nz,www.tararuadc.govt.nz,www.taupodc.govt.nz,www.tcdc.govt.nz,www.waikatodistrict.govt.nz,www.waimakariri.govt.nz,www.wdc.govt.nz,www.westernbay.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Bin Days

Kerbside collection days for one address, from the council's own data. Covers 26 councils.

## Commands

```bash
python3 skills/nz-bin-days/scripts/cli.py next "9 Richmond Avenue, Taupō" --json
python3 skills/nz-bin-days/scripts/cli.py lookup "10 Great South Road" --json
python3 skills/nz-bin-days/scripts/cli.py next --address-id 774527 --json
python3 skills/nz-bin-days/scripts/cli.py councils --json
```

## Workflow

1. Run `next` with the number, road and town.
2. If `status` is `ambiguous_address` or `near_match`, show the user every address returned and ask which one. Then run `next --address-id`. Never choose for them. If a message says how the number was read ("2 - 1 Green Street" as flat 2 at number 1), confirm that too.
3. Read `holiday_check` before giving a date. Then give the day, the bin and the source link.

## Reading the answer

| `status` | Meaning |
|---|---|
| `address_not_confirmed` | The council's answer could not be shown to be about this address, for example it names another place or number, or its map gives different days along the same road. No day is given. Pass on the message, which has what the council lists, so the person can judge. |
| `ok` | The council lists a collection. If `message` is present, read the holiday notice first. |
| `holiday_not_checked` | A public holiday is near and the source does not say whether it moves the day. Tell the user this and give `council_page`. |
| `out_of_date` | The council gave a date that has passed. Do not use it. |
| `no_collection_listed` | The council says it does not collect here, or its data has nothing at this address. Pass on `message`. |
| `not_covered` | No source for this council. This does not mean there is no collection. |
| `other_skill` | Use `auckland-bin-schedule`, `wellington-bin-schedule` or `christchurch-bin-schedule`. |

- `available: false` on one bin means the council says it does not collect that bin here, even when `status` is `ok`. `council_text` has its words, which may name a drop-off place.
- `basis: published_by_council` is a date the council gave. `next_regular_weekday` is only the next time that weekday comes round.
- `dates_note` replaces the date for a bin the council collects less than weekly without saying which weeks, such as Selwyn's fortnightly recycling, and for councils that give only a numbered week group (Dunedin, Gore, Invercargill, Lower Hutt, Manawatū, Southland, Waimakariri). Give the weekday and what the council says, and never work out a date.
- `holiday_week: true` means a national holiday falls in the same Monday to Sunday week, so the date may move.
- `holiday_check.notice` is the council's own text. **It overrides the dates.** In December 2026 the Waikato District and Western Bay of Plenty services still listed collections on Christmas Day that their notices had moved. Councils differ: some collect a day later, some a day earlier, and some move the whole week.
- Many councils publish "week 1" and "week 2" without saying which calendar week is which. Do not guess which recycling bin goes out. In Masterton, Carterton and South Wairarapa the date is for rubbish only. Palmerston North's text does say, for that week and the next: a recycling date there has the bin in its `council_text`, and no date is given for a week the text does not cover. Its `this_week.council_text` counts weeks from `week_starting`, so when `status` is `last_week` its "next week" is the week we are in: use `dates`. "No Recycle collection" with a `regular_day` is about that week only, not a sign that the council never collects there.
- Dates are New Zealand calendar dates (Pacific/Auckland).

## Limits

- Regional anniversary days, private collectors, business collections and transfer stations are not checked.
- Holiday notices are read for 10 councils (`holiday_notice` in `councils`). Four of those pages and Clutha's map often refuse connections from outside New Zealand.
- Addresses come from LINZ, which misses some addresses councils know.

## Privacy

The address is sent to LINZ's address service, and to the council service for its area. The skill does not save or log addresses, and error messages leave them out.

Sources, licences and known faults: `references/source-notes.md`. Tests: `scripts/test_contract.py` and `scripts/smoke_test.py`.
