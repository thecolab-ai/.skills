---
name: nz-ue-literacy
description: "Check New Zealand University Entrance (UE) literacy reading and writing flags, credits and internal or external assessment by standard number or subject on NZQA’s public list. No credit calculator or eligibility decision."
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
  thecolab.source_url: "https://www2.nzqa.govt.nz/ncea/understanding-secondary-quals/university-entrance/literacy-for-ue/"
  thecolab.allowed_domains: "www2.nzqa.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# University Entrance literacy standards

Look up [NZQA's UE literacy list](https://www2.nzqa.govt.nz/ncea/understanding-secondary-quals/university-entrance/literacy-for-ue/).
Use the five-digit number without an AS prefix, or search a subject
reference or title by substring, ignoring case and macrons.

```sh
python3 skills/nz-ue-literacy/scripts/cli.py --standard 91482 --json
python3 skills/nz-ue-literacy/scripts/cli.py --standard 90826
python3 skills/nz-ue-literacy/scripts/cli.py --query 'Art History' --json
```

- Report the full reference and title, including any version and year
  restriction. IN means internal and EX external. Report the listed
  credits once. Reading and writing flags are separate. Y means the
  standard contributes, N means it does not. NZQA allows splitting
  credits where both flags are Y. Do not double-count them or assess a
  learner's eligibility.
- With no filters, return all listed entries including the special
  Scholarship row for achievement in 2023. Null means unspecified.
  An absent number gives no evidence about literacy credit.
- Include the worksheet's start date, list update date, UTC retrieval
  time, sheet row and both source links. These dates concern the list.
  Check individual standard status separately.

Credit NZQA. Its [copyright notice](https://www2.nzqa.govt.nz/about-this-site/copyright/)
provides general CC BY 4.0 terms with exceptions for standards and other
restricted material. Use as citation or reference only. Other uses of
restricted material require permission. See [source notes](references/source-notes.md).
