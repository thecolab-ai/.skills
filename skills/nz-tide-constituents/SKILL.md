---
name: nz-tide-constituents
description: "Look up the tidal harmonic constants (tide constituents) LINZ publishes for 56 New Zealand ports and harbours: amplitude in centimetres and phase for M2, S2, N2, K1, O1 and others, and which years were measured. Use for: harmonic constants for my harbour, M2 amplitude at Auckland, input for a tide model or program. Not tide times, heights, predictions, live sea levels, surf or navigation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "public-data"
  thecolab.source_owner: "Toitū Te Whenua Land Information New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.linz.govt.nz/products-services/data/types-linz-data/sea-level-data/tide-constituents"
  thecolab.allowed_domains: "www.linz.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tide constituents

Reads the ZIP file linked from LINZ's [Tide constituents](https://www.linz.govt.nz/products-services/data/types-linz-data/sea-level-data/tide-constituents) page. It held 56 stations and 1,509 constants on 30 December 2026.

```bash
python3 skills/nz-tide-constituents/scripts/cli.py stations --json
python3 skills/nz-tide-constituents/scripts/cli.py stations "port"
python3 skills/nz-tide-constituents/scripts/cli.py show Auckland --json
python3 skills/nz-tide-constituents/scripts/cli.py show Wellington --constituent M2 --constituent S2 --json
python3 skills/nz-tide-constituents/scripts/cli.py constituent M2 --json
```

`stations` lists names, numbers, positions and the period each analysis covers. `show` gives one station's constants. `constituent` gives one constituent at every station that has it, and names those that do not.

The names are LINZ's and are often a wharf or place, not the town: TOWNBASIN is in Whangārei and FRESHWATERBASIN is in Milford Sound. If a town is not found, use the positions from `stations`. Do not swap in a nearby station without saying so.

## Reading the answer

- `amplitude_cm` is in **centimetres**. Many tide programs expect metres.
- `phase_g_degrees` is LINZ's column G. It goes with clock times in New Zealand standard time (UTC+12) all year, not UTC and not daylight time. See the source notes for how this was checked.
- `Z0` is a mean height, not a tide. The file does not say what level it is measured from.
- Always give `measured_from` and `measured_to`. Some analyses are old: Rangatira Point ends in 2006. `reference_date` is the file's midpoint date.
- Pass on each station's `notes`. LINZ's file has some mistakes, such as a latitude for Nelson that is not in New Zealand.
- `not_published_here` means LINZ gives no value for that station. It does not mean zero.
- `meta.partial` is true when a row or file could not be read. `meta.warnings` names it.

This skill does not predict tides. For tide times and heights use `nz-tides-surf`. For live sea levels use `linz-tide-gauges-nz`.

LINZ sometimes sends an empty reply to cloud servers. The skill then exits 4. Try again later or from a home connection.

## Terms

Contains data from Toitū Te Whenua Land Information New Zealand, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise specified ([copyright](https://www.linz.govt.nz/copyright)). Keep the credit. LINZ says the constituents are "provided for information only with no troubleshooting support". See [source notes](references/source-notes.md).
