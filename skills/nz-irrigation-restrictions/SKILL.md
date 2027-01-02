---
name: nz-irrigation-restrictions
description: "Look up what a New Zealand regional council publishes today about irrigation bans, low-flow restrictions and water take cut-offs at a named river or bore control site. Covers Canterbury, Hawke's Bay, Horizons (Manawatū-Whanganui), Greater Wellington and Gisborne: status, band, trigger flow, measured flow, reading time and council contact. Use for questions like 'is there an irrigation ban on the Tukituki', 'what is band 4 on the Ashburton today' or 'what is the cut-off at Waiohine Gorge'. Reports council data only and never says whether someone may irrigate. Does not cover other regions, irrigation scheme limits, section 329 water shortage directions, home hosepipe bans or consent conditions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data. Horizons' flow server only answers from some networks, mainly in New Zealand"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury,hawkes-bay,manawatu-whanganui,wellington,gisborne"
  thecolab.category: "farming"
  thecolab.source_owner: "Environment Canterbury, Greater Wellington, Horizons, Gisborne and Hawke's Bay councils"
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
  thecolab.source_url: "https://data.ecan.govt.nz/data/12/Water/Low%20flow%20restrictions/JSON"
  thecolab.allowed_domains: "data.ecan.govt.nz,gis.ecan.govt.nz,www.ecan.govt.nz,www.gw.govt.nz,hilltop.gw.govt.nz,www.horizons.govt.nz,hilltopserver.horizons.govt.nz,www.gdc.govt.nz,hilltop.gdc.govt.nz,data.napier.govt.nz,www.hbrc.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Irrigation Restrictions

A wrong answer here can cost a farmer a fine. Report what the council publishes,
and pass on every warning. Never turn it into "you can irrigate".

## Workflow

1. Ask for the control site and band named on the consent. The consent decides
   both, and the nearest site can be on a different river.
2. If the user has no consent wording, use `near` or `sites` to suggest names,
   then ask them to check the consent.
3. Run `status`. Leave out `--band` to list every band at the site.
4. Give the user the site, band, status, trigger, reading and its time, source
   link and council phone number. Say that water shortage directions and scheme
   limits were not checked.

## Commands

```bash
python3 skills/nz-irrigation-restrictions/scripts/cli.py status --council canterbury --site 68801 --band 4
python3 skills/nz-irrigation-restrictions/scripts/cli.py status --council hawkes-bay --site "Ngaruroro River at Fernhill" --json
python3 skills/nz-irrigation-restrictions/scripts/cli.py status --council wellington --site "Waiohine River at Gorge" --band surface
python3 skills/nz-irrigation-restrictions/scripts/cli.py status --council horizons --site "Manawatu at Weber Road"
python3 skills/nz-irrigation-restrictions/scripts/cli.py status --council gisborne --site "Te Arai River at Pykes Weir" --band A
python3 skills/nz-irrigation-restrictions/scripts/cli.py near --council canterbury --lat -43.75 --lon 171.75 --limit 5
python3 skills/nz-irrigation-restrictions/scripts/cli.py sites --council horizons --search manawatu
python3 skills/nz-irrigation-restrictions/scripts/cli.py coverage --json
```

`--band` is the band name in Canterbury, the trigger flow in Hawke's Bay, the
take type in Wellington and the block in Gisborne. Horizons has no bands.

## What the status means

| Status | Meaning |
|---|---|
| `not_restricted_at_this_site_and_band` | The council's own status. Other limits may still apply |
| `nearing_restriction_levels` | Horizons only. The council's shading; not a restriction |
| `partly_restricted`, `restricted` | The council's own status |
| `not_declared_by_council` | Wellington and Gisborne. Cut-offs and measured flow are shown side by side. Do not declare a status |
| `unknown` | Data is missing, old, impossible, conflicting or in a new format. `unknown_reasons` says why. Tell the user to call the council |

A failed request exits with a non-zero code and `error.status` of `unknown`.
When a status is `unknown`, `council_published` may still show the last thing the
council said. Quote it only with its date.

## Traps

- Canterbury publishes tomorrow's figure during the afternoon. The skill reports
  today's row and shows tomorrow's separately as `next_day`.
- A Canterbury band with no row for today is listed as `unknown`, never left out.
  The reason gives its newest date. A date months ago suggests a retired band, but
  only the council can confirm that.
- Some Canterbury values are carried forward for weeks from one manual
  measurement. The skill warns when a value has not changed for three days.
- Horizons' page has no date, so its status is only used when the council's
  flow server has a reading of the same flow in its latest hour. Otherwise the answer is
  `unknown`.
- Hawke's Bay sites sampled before yesterday are `unknown`.
- Times are shown with their offset. The flow servers run on standard time.

## Terms

- Hawke's Bay: "personal, informational and non-commercial purposes only".
  Do not use it in a paid product without the council's written permission.
- Horizons: personal and business use is allowed, but not copying or
  republishing "any substantial amount" without written consent. Look up one site.
- Canterbury: data is CC BY 4.0, but the host's `robots.txt` disallows all
  automated access. Fetch only the one site a user asks about. Never loop over
  sites or poll on a schedule.
- Wellington: CC BY 4.0. Gisborne: no reuse licence found.

Tasman, Marlborough and other regions are left out on purpose; `coverage` says why.
Do not fill the gap from a nearby river gauge.

See `references/source-notes.md` for endpoints, freshness rules and licence
links. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py`.
