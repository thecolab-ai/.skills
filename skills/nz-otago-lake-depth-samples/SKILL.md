---
name: nz-otago-lake-depth-samples
description: "Get Otago Regional Council lab samples taken at different depths in Otago's big lakes: Hayes, Wānaka, Wakatipu, Hāwea and Dunstan. Covers nitrate, ammoniacal nitrogen, dissolved reactive phosphorus and pH in the upper layer, the deep layer or at 10 m, with the latest sample or its history back to about 2016. Use for lake nutrient and water quality questions by depth. No swimming grades, algae warnings, lake levels, temperature, clarity, chlorophyll, trends or other regions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Otago Regional Council"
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
  thecolab.source_url: "https://envdata.orc.govt.nz/AQWebPortal"
  thecolab.allowed_domains: "envdata.orc.govt.nz,www.orc.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Otago lake samples by depth

Lab results from [Otago Regional Council's data portal](https://envdata.orc.govt.nz/AQWebPortal) for five
lakes: Hayes, Wanaka, Wakatipu, Hawea and Dunstan.

## Commands

Run from this directory. Every command accepts `--json`.

```bash
python3 scripts/cli.py sites --lake Wanaka
python3 scripts/cli.py latest --lake Hayes --json
python3 scripts/cli.py latest --site FA816 --measure nitrate --json
python3 scripts/cli.py samples --site EV287 --measure phosphorus --from 2026-01-01 --json
python3 scripts/cli.py samples --lake Wakatipu --layer HYP --measure nitrate --from 2025-07-01 --to 2026-06-30 --json
```

- `sites` lists each sampling site and its layer.
- `latest` gives the newest released sample for each measure at each site.
- `samples` gives every released sample in a period, newest first. The default is the last year and 100 rows.

`EPI` is the upper layer and `HYP` the deep layer. The portal does not publish their depth in metres.
`10m` sites are sampled at 10 metres. Names work with or without macrons.

## Answering

- Give the value, unit, site, layer and sample date together. Never average layers or sites.
- Sampling is about monthly and results are released weeks later, so say how old the sample is.
- Times are NZST (UTC+12) all year, even in summer.
- Pass on the council's warning in `council_statements` that data may be provisional.
- The portal has no "less than" marker. Values that repeat at one floor, such as 0.001 or 0.005 g/m³, may
  mean "too low to measure", so do not present them as exact.
- Do not fill gaps between samples, call a value good or bad, or work out a trend.
- If `partial` is true, name what was skipped. If `truncated` is true, raise `--limit`.
- For toxic algae use `nz-otago-toxic-algae`. For lake grades and trends use `lawa-nz`.

## Terms

© Otago Regional Council. The [terms](https://www.orc.govt.nz/privacy-and-tscs) allow personal, informational
and not-for-profit use, with a prominent acknowledgement of the council's copyright.

See [source notes](references/source-notes.md) for the endpoints and measures.
