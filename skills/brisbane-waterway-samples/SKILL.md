---
name: brisbane-waterway-samples
description: "Read recent Brisbane River and Moreton Bay enterococci samples from Brisbane City Council, Queensland, Australia. Returns dated CFU per 100 mL results and not-tested markers for monitored sites. No swimming advice, current safety or forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Brisbane City Council"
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
  thecolab.source_url: "https://data.brisbane.qld.gov.au/explore/dataset/waterway-health-recreational-enterococci-monitoring-results/"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane recreational water samples

Read recent [Brisbane City Council monitoring results](https://data.brisbane.qld.gov.au/explore/dataset/waterway-health-recreational-enterococci-monitoring-results/).
Run from this skill folder.

```bash
python3 scripts/cli.py --site Sandgate
python3 scripts/cli.py --site 'Oxley Creek' --rounds 3 --json
```

- Omit `--site` for all 11 monitored locations or use the exact site
  name ignoring case. Select the most recent 1–6 reporting dates with
  `--rounds`. The default is two. A round can include untested sites.
- Give location, reporting date (Brisbane AEST, UTC+10), source URL
  and UTC retrieval time. Numeric results are intestinal enterococci
  in colony forming units per 100 mL. Preserve NT as **not tested** with
  a null measurement. Never substitute zero or carry an earlier value forward.
- These are historical samples. Conditions can change daily. The council
  describes guidelines for a distribution of measurements. Never use a
  single result to make a safety judgement, classify a site, predict
  current conditions or give swimming advice.
- Report all matches in the requested rounds. The archive count includes
  older dates and sites. No archive paging is offered.

Credit Brisbane City Council under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Results are selected and reformatted. See `references/source-notes.md`.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.
