---
name: nz-prevention-quality-indicators
description: "How often people in each New Zealand health district are admitted to hospital for conditions that good early care can prevent: heart failure, asthma, COPD, pneumonia, urinary tract infection, diabetes complications and amputation, high blood pressure, angina, dehydration and perforated appendix. Gives published 12-month rates and counts for 20 districts and the last eight quarters, from the Health Quality & Safety Commission. Use for hospital admission rates by condition and district. Does not cover individual hospitals, waiting times, deaths, all-cause admissions, children's asthma or health advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Health Quality and Safety Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.hqsc.govt.nz/our-data/prevention-quality-indicators/"
  thecolab.allowed_domains: "www.hqsc.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ prevention quality indicators

Reads the
[prevention quality indicators](https://www.hqsc.govt.nz/our-data/prevention-quality-indicators/) of Te Tāhū Hauora
Health Quality & Safety Commission: hospital admission rates by condition and district.

```bash
python3 skills/nz-prevention-quality-indicators/scripts/cli.py indicators --json
python3 skills/nz-prevention-quality-indicators/scripts/cli.py rates --indicator "heart failure" --json
python3 skills/nz-prevention-quality-indicators/scripts/cli.py rates --indicator diabetes --district Waikato --json
python3 skills/nz-prevention-quality-indicators/scripts/cli.py rates --district Lakes --json
python3 skills/nz-prevention-quality-indicators/scripts/cli.py trend --indicator PQI05 --district Canterbury --json
```

- `--indicator` takes a code or words. `diabetes` matches four indicators and `asthma` two. `indicators_matched` lists
  them, so name each one you report.
- Every rate covers 12 months, `period_start` to `period_end`. Quarters overlap: never add or average them.
- Read `per` and `population` with each rate. Most are per 100,000 people aged 15 and over, COPD or asthma is ages 40
  and over, asthma is ages 15 to 39, and perforated appendix is per 1,000 appendicitis admissions.
- `count` and `out_of` are given for the newest period only.
- Rates are crude, not adjusted for age. An older district tends to have higher rates, so do not call one district's
  care better or worse from these figures.
- `rate: null` is a dot in the source. Say there is no figure. Do not say zero.
- Low birth weight (PQI09) looks far too low in this source to be the share of all babies. Pass that caution on.
- Districts are the 20 former district health board areas, by where the patient lives. There is no national row.
- The newest period can be many months old. Give `period_end`. If `stale` is present or `partial` is true, say so and
  name what is in `skipped_records`.

Exit codes: 2 bad question, 4 blocked, 5 site down, 6 page changed.

The Commission [allows free reproduction](https://www.hqsc.govt.nz/about-us/about-this-site/) of its material unless
otherwise stated. Preserve the source, copyright status and disclaimers. Respect authors’ moral rights. Reproduce
accurately and without misleading readers. Do not sell the material or use it to promote or endorse products or services.
The Commission gives no warranty of accuracy. See [source notes](references/source-notes.md).
