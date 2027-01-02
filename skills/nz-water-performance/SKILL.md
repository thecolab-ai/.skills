---
name: nz-water-performance
description: "How NZ town water and wastewater services performed last year, from the Water Services Authority (Taumata Arowai): unsafe-water and failed-test notices, boil-water advisories, treatment barriers and rule results for a town's drinking water; leaks and household use by network or council; and wastewater plants on expired consents. Use for 'did my town's water fail any safety tests', 'which councils lose the most water to leaks'. Yearly figures, not today's water safety or a live notice; for the register alone use drinking-water-register-nz."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Water Services Authority - Taumata Arowai"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://catalogue.data.govt.nz/organization/the-water-services-authority"
  thecolab.allowed_domains: "catalogue.data.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "gated"
  thecolab.maintainer: "@adam91holt"
---

# NZ water service performance

Yearly results from the Water Services Authority - Taumata Arowai, joined on
supply ID: drinking water safety notices, network leakage and wastewater consents.
No key. Standard library only.

```bash
python3 skills/nz-water-performance/scripts/cli.py supply Queenstown --json
python3 skills/nz-water-performance/scripts/cli.py council "Southland District"
python3 skills/nz-water-performance/scripts/cli.py rank --metric water-loss --by council --limit 10
python3 skills/nz-water-performance/scripts/cli.py rank --metric leakage
python3 skills/nz-water-performance/scripts/cli.py rank --metric advisory-days --json
python3 skills/nz-water-performance/scripts/cli.py wastewater --council Carterton --status expired
```

`rank --metric`: `leakage`, `water-loss`, `consumption`, `advisory-days`,
`unsafe-notices`. Add `--lowest` to turn the order round. `wastewater --status`:
`expired`, `s124`, `active`.

## Reading the answer

- **This is last year's record, not today's water.** Never tell someone their
  water is safe or unsafe now from it. Point them to the council for current
  notices.
- State the period from `meta.latest_data`. The safety report covers a calendar
  year; the network report covers a year to 30 June.
- `unsafe_water_notices` is how often the supplier told the regulator the water
  was or may be unsafe. `lab_*_exceedances` are laboratory results over a limit.
- `rule_results` exists for council and government supplies only, in the
  regulator's words (`All met`, `Almost met`, `Partially met`, `None met`,
  `No reports submitted`).
- `leakage_index` compares real losses with the least loss achievable; higher is
  worse. Councils report these figures themselves. Quote the confidence rating,
  and doubt extreme values: the top entry is rated "Very Uncertain".
- Two networks can share a supply ID, sometimes in different councils. The one with the supply's name or supplier
  gives its figures. If none can be shown to match, the figures are null and `network_note` or `not_available_reason` says why;
  `council` lists the other as its own row, and `supply` puts it in
  `other_networks_with_this_id`. Do not add its safety figures twice.
- A null figure was not reported, or was given twice with different values:
  `not_available_reason` and `meta.warnings` say which. `meta.not_reported` counts networks left out of
  a ranking. A council missing from it is not proof of low leakage.
- In `--by council`, a council that left out a network has `partial_value`, not
  `value`, and is listed after the ranked ones. Never call it the lowest.
- A consent's `plant` is null when the network list does not have that ID for the same council.
  `plant_note` says whose ID it is there. Do not use that name for the consent.
- `s124` consents have run out but still apply while a new one is decided.
- Supplies are often named after a scheme. If a town is not found, use `council`.
  Watercare runs Auckland's network; `council Auckland` lists only small sites.

## Limits

- data.govt.nz blocks many overseas networks. The CLI then exits 4 with no data.
- Supply and supplier names are shown as the Authority publishes them. Rankings
  of safety notices cover council and government networks only.
- Licence: CC BY 4.0 for the drinking water report, CC BY 3.0 NZ for the network
  report, as each data.govt.nz record states. Attribute to the Authority.

Exit codes: 2 unknown name, 4 blocked, 5 source down, 6 source changed. See
[references/source-notes.md](references/source-notes.md). Check with
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
