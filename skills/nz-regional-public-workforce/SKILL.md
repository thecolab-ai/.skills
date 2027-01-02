---
name: nz-regional-public-workforce
description: "Look up how many public servants work in each New Zealand region, and how many people work there in health, education, local government, state-owned enterprises, other government bodies and the private sector, each year from 2000. Use for \"how many public servants are in Wellington\", \"how many health workers in Otago\", \"council staff in Waikato\", \"is the Public Service moving out of Wellington\" or \"public versus private jobs in Northland\". Public Service Commission counts. Not staff by department, salaries, job vacancies, a single council's or hospital's staff, or unemployment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Public Service Commission Te Kawa Mataaho"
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
  thecolab.source_url: "https://www.publicservice.govt.nz/data/workforce-data/public-sector-composition/regional-workforce"
  thecolab.allowed_domains: "www.publicservice.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ regional public workforce

How many people work for government, by region: Public Service departments, health, education, local government and other
bodies, with the private sector beside them. Every year from 2000.

## Commands

```bash
python3 skills/nz-regional-public-workforce/scripts/cli.py region Wellington
python3 skills/nz-regional-public-workforce/scripts/cli.py region "Hawke's Bay" --year 2020 --json
python3 skills/nz-regional-public-workforce/scripts/cli.py sector health --json
python3 skills/nz-regional-public-workforce/scripts/cli.py history --region Otago --sector "local government"
python3 skills/nz-regional-public-workforce/scripts/cli.py fte --json
```

| Command | Answers |
|---|---|
| `region NAME` | employees in each sector in one region, or "New Zealand" |
| `sector NAME` | employees in one sector, region by region, with the national figure last |
| `history` | every year for one region and sector (default Public Service, New Zealand) |
| `fte` | Public Service full-time equivalents at 30 June by region; `--region` for every year |

`--year` takes 2000 on (default latest). Unknown regions, sectors and years are errors that list the choices. All commands
take `--json`.

## Answering

- **"Public servants" means the Public Service: departments only.** Nurses, teachers, council staff, police and the
  defence force are not in it. Say which group a number covers.
- **Do not mix the two measures.** Wellington in 2026 is 26,840 employees but 26,316.5 full-time equivalents.
- Headcounts carry a year only. Full-time equivalents are at 30 June.
- Most sectors are rounded, so regions may not add up to the national figure.
- Regions are regional council areas. Wellington includes the Hutt Valley, Porirua, Kapiti and Wairarapa, and head offices.
- The files give no reasons for changes. Do not offer any.
- For one department's staff or pay use `nz-public-service-workforce`.

## Terms

[CC BY 4.0](https://www.publicservice.govt.nz/terms-and-conditions-copyright). Credit the Public Service Commission Te Kawa
Mataaho.

## Resources

- `scripts/cli.py`, `scripts/psc.py`, `scripts/skillbase.py`, `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md`: files and checks
