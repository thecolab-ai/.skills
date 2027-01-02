---
name: nz-iqa
description: "Look up New Zealand NZQA International Qualification Assessment (IQA) average wait and January 2027 fee announcement for overseas qualifications, including Teaching and Skill Shortage List add-ons. No eligibility decisions or individual application tracking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "New Zealand Qualifications Authority"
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
  thecolab.source_url: "https://www2.nzqa.govt.nz/international/recognise-overseas-qual/apply-iqa/"
  thecolab.allowed_domains: "www2.nzqa.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZQA overseas qualification assessment

Run from the skill folder. Each command reads one public page in full.

```bash
python3 scripts/cli.py wait
python3 scripts/cli.py fees-2027 --json
```

- Report the [average wait](https://www2.nzqa.govt.nz/international/recognise-overseas-qual/apply-iqa/)
  with its exclusions and notices. This undated figure may change and gives
  no individual completion date. Do not convert it to calendar days.
- Use [the January 2027 fee schedule](https://www2.nzqa.govt.nz/about-us/news/iqa-maintenance-fee-changes/)
  only for the announced change. Always state its effective date (New Zealand
  calendar), GST treatment and that later changes are unknown. The publication
  date is in latest_data. Keep each amount with its conditions, including any
  waiver. OSA is a separate service. Do not sum fees or infer eligibility.
- Cite NZQA, the page URL and UTC retrieval time. Exit 2 indicates input error,
  4 blocked or limited access, 5 network failure, 6 changed or incomplete data.

[© New Zealand Qualifications Authority](https://www2.nzqa.govt.nz/about-this-site/copyright/).
NZQA states CC BY 4.0 applies with exceptions, requires written attribution
and says anyone proposing commercial use must apply for permission.
MIT covers code. See [source notes](references/source-notes.md).
