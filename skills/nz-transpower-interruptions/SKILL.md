---
name: nz-transpower-interruptions
description: "Yearly reliability of New Zealand's national grid, as Transpower reports it to the Commerce Commission: planned and unplanned interruptions, unserved energy (MWh), unavailability and momentary outages for each named transmission circuit, transformer, capacitor bank or HVDC pole since 2015, plus national loss-of-supply events, system minutes and causes. Use for 'how many times did the Henderson to Maungatapere line trip last year', 'which transmission circuits had unplanned interruptions', 'what caused grid interruptions'. Years end 30 June and are published about a year later. Not for a power cut now, planned outages ahead, your local lines company, or grid load and generation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Commerce Commission"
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
  thecolab.source_url: "https://www.comcom.govt.nz/regulated-industries/electricity-lines/electricity-transmission/information-disclosed-by-transpower/"
  thecolab.allowed_domains: "www.comcom.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ transmission interruptions

What Transpower told the Commerce Commission about each piece of its interconnected grid, by
year since 2015. No key. Standard library only.

```bash
python3 skills/nz-transpower-interruptions/scripts/cli.py asset HEN-MPE-1
python3 skills/nz-transpower-interruptions/scripts/cli.py asset HEN-MPE --all-years --json
python3 skills/nz-transpower-interruptions/scripts/cli.py list --kind circuit --interrupted
python3 skills/nz-transpower-interruptions/scripts/cli.py list --kind hvdc --year 2024 --json
python3 skills/nz-transpower-interruptions/scripts/cli.py national --all-years
python3 skills/nz-transpower-interruptions/scripts/cli.py causes --events annual
```

Without `--year` or `--all-years`, the newest year is given.

## Reading the answer

- **Years end on 30 June.** 2025 means 1 July 2024 to 30 June 2025. `meta.latest_data` is the end of the newest
  year. The file comes out about a year after that, so tell the user which year the figures cover.
- **Equipment goes by code**, not place name: HEN-MPE-1 is the first Henderson to Maungatapere circuit. A code has the
  three-letter site codes and a number. Part of a code lists every match, in any order. A place name is refused
  with codes that start alike. Confirm with the user which site a code stands for if you are unsure.
- An **interruption** is a loss of supply. **Unavailability** is the share of the year the equipment was out of
  service, which usually cut nobody off. **Outages under 1 minute** are momentary trips.
- `--interrupted` includes interruptions under one minute. Outages alone do not count.
- Equipment unavailability uses the values printed under `%` even though the file labels them `proportion`. Confirm the scale with Transpower before relying on it.
- `unserved_mwh` is energy not delivered. One event can be counted against several circuits: do not add equipment
  together. For the country use `national`.
- `causes` is in system minutes. Its rows include totals, so do not add them up.
- `meta.warnings` marks figures the source gives twice with different values (left blank), and unavailability
  published above 100 percent, which cannot be right. Pass those on.
- Codes can change between years: the Henderson to Maungatapere circuits were HEN-WEL-MTO-MPE1 and 2 in 2015. Search with
  two site codes (`HEN-MPE`) to catch both.
- An empty answer with "Not reported for" means the equipment is in the file in other years only.

## Limits

- Only equipment in Transpower's interconnection schedule: circuits, cables, transformers, shunt equipment and
  the HVDC link. Connection points (the substations that feed one local network) are left out, because the file holds
  conflicting figures for them.
- No dates, times or causes for single events, and no towns affected.
- Not for power cuts now or planned grid outages. For local lines companies use `nz-lines-companies`.
- [CC BY 4.0](https://www.comcom.govt.nz/using-our-website/copyright/) excludes identified third-party material. Credit the Commerce Commission and Transpower.

Exit codes: 2 unknown code or year, 4 blocked, 5 source down, 6 source changed.
See [references/source-notes.md](references/source-notes.md). Check with
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
