---
name: nz-early-learning
description: "Find New Zealand early childhood services by name, service number, town or suburb. Look up daycare, kindergarten, playcentre and kōhanga reo addresses, 20 Hours ECE funding and licensed places including under-twos. Does not show vacancies or opening hours."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Ministry of Education"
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
  thecolab.source_url: "https://www.educationcounts.govt.nz/directories/early-childhood-services"
  thecolab.allowed_domains: "www.educationcounts.govt.nz, catalogue.data.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ early learning services

Run from the skill folder. Filters combine and ignore case and macrons.

```bash
python3 scripts/cli.py --city Taupō --type "Te Kōhanga Reo" --twenty-hours yes --limit 2 --json
python3 scripts/cli.py --name Waipahihi --city Taupo
python3 scripts/cli.py --id 40037 --json
```

- Use a partial name or an exact Ministry service number. City, suburb
  (`--suburb`) and type match whole directory fields. Omit type to see local
  labels such as `Education & Care Service`, `Free Kindergarten` or `Playcentre`.
- Read `meta.total` for matches. Follow `meta.next_offset` with `--offset`
  and the same filters and limit (default 20, maximum 100) until `complete`.
  Each call fetches a fresh file. Check that `latest_data` stays the same.
- Licensed places are maximum numbers of children at one time. Under-twos
  are included in the total. These figures cannot establish vacancies, fees
  or whether a particular child can enrol. Null means unknown.
- The 20 Hours ECE flag records funding. Homebased Network addresses refer to
  coordinators. A failed match does not establish absence of services.
- Quote the NZ file date and source. Retrieval time is UTC. See
  [source notes](references/source-notes.md) for field definitions and checks.

The Ministry of Education publishes the [directory](https://catalogue.data.govt.nz/dataset/directory-of-educational-institutions)
under [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/).
Credit the Ministry and identify filtered extracts. The catalogue's
[robots.txt](https://catalogue.data.govt.nz/robots.txt) disallows automated access
to the API path. Check that your use is allowed. Some networks receive a challenge.
