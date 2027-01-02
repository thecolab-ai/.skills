---
name: nz-local-road-closures
description: "Check which local council roads are listed as closed, closed to trucks, residents-only or due for a planned closure in Tararua, Gisborne (Tairāwhiti) and Waitaki districts. Use for: is this rural road closed, which roads near here are shut, are heavy vehicles restricted, when is it expected to reopen. Covers those three councils only. For state highways use nz-road-closures or nzta-highway-info. Never use it to say a road is open or safe."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury,otago,manawatu-whanganui,gisborne"
  thecolab.category: "transport"
  thecolab.source_owner: "Tararua, Gisborne and Waitaki district councils"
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
  thecolab.source_url: "https://www.arcgis.com/"
  thecolab.allowed_domains: "www.arcgis.com,services-ap1.arcgis.com,services7.arcgis.com,services6.arcgis.com"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ local road closures

`scripts/cli.py` reads the public road lists of three councils and returns what
each council says, with its own dates.

```bash
python3 scripts/cli.py closures --json
python3 scripts/cli.py closures --road "Tahuokaretu Road" --json
python3 scripts/cli.py closures --council gisborne --status heavy --json
python3 scripts/cli.py closures --near 178.05,-38.50 --radius 10000 --json
python3 scripts/cli.py sources --json
```

`--near` takes longitude then latitude. `--radius` is metres, 5000 by default.

## Rules for answering

1. **Never say a road is open.** An empty result means no matching entry in the
   lists checked. Name those councils (`meta.coverage`) and say a closure may not be listed yet.
2. **Say what was not checked.** Every other council is not covered. If
   `meta.partial` is true, a council could not be read or its feed has stopped.
3. **State highways** (SH2, SH35 and so on) are not here. Use `nz-road-closures` or `nzta-highway-info`.
4. **Give the dates.** `latest_data` is when the council's feed last synced;
   `council_updated_on` is when the council last changed that entry. `old_entry` marks
   entries untouched for over 180 days, or undated. They may be out of date.
5. **Quote `description`.** `other_notes` (Tararua) is a second text that may be from an earlier stage. If it
   contradicts the status, go by `council_status` and `description`, and never report it as the current restriction. The description often narrows the status, such as "dry weather only"
   or a holiday reopening. `--road` finds roads with a word starting with that text, so "Main" also finds "Mains Road". `road_named_in` says where the name was found: `road` is an exact match, `longer_road_name` means
   the listed name only starts with or contains it ("Murphy Street Extension" for "Murphy Street") and may be a different road, so check `road`, and `description` means
   the entry is filed under another road and mentions this one, so read which part is closed. `other_notes` means only a separate note, which may be older, mentions it, so do not say this road is closed. For travel in bad weather, send the person to the council.

## Categories

| `category` | Council wording |
|---|---|
| `closed` | Road Closed; Waitaki "Unplanned" |
| `heavy` | Closed to Heavy Traffic |
| `restricted` | Residents Only; 4x4 Access / Residents Only |
| `planned` | Waitaki "Planned": may be in the future or lifted on some days |
| `caution` | Waitaki "Caution" |
| `unknown` | A status this tool has not seen; read `council_status` |

`council_status` keeps the council's own words. Gisborne's descriptions stop at 93
characters (`description_cut_short`). Tararua's text has lost some punctuation, shown as `�`.
Times are New Zealand time.

## Licences

| Council | Terms as stated |
|---|---|
| Tararua | CC BY, version not stated |
| Gisborne | CC BY 4.0, no warranty of accuracy |
| Waitaki | **CC BY-SA 4.0**: share adapted data under the same licence |

Credit the council. See `references/source-notes.md` for the layers and the councils
left out. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
