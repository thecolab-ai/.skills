---
name: nz-ece-funding-rates
description: "Look up New Zealand Ministry of Education ECE funding per funded child hour by teacher certification band, service type, parity scale and effective date. Covers Appendix 1 education and care and hospital tables only. No wages, entitlements or payment calculations."
license: MIT
compatibility: "Requires Python 3.10+, IANA time zone data and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Ministry of Education"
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
  thecolab.source_url: "https://www.education.govt.nz/education-professionals/early-learning/funding-and-financials/ece-funding-handbook/appendix-1"
  thecolab.allowed_domains: "www.education.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ECE funding per funded child hour

Read one of the Ministry of Education’s [ECE Funding Handbook Appendix 1](https://www.education.govt.nz/education-professionals/early-learning/funding-and-financials/ece-funding-handbook/appendix-1) tables 1–8 from this directory.

```bash
python3 scripts/cli.py all-day base --band 100
python3 scripts/cli.py sessional parity --effective 2026-07-01 --json
python3 scripts/cli.py all-day full-parity --band 80-99 --effective 2026-01-01
```

Choose `all-day` or `sessional`, then `base`, `parity`, `extended-parity` or `full-parity`. Both service types cover education and care and hospital-based services. Kindergarten, home-based, equity and other tables are outside scope. Use a published certificated teacher band code (`100`, `80-99`, `50-79`, `25-49`, `0-24`). The same ranges can be pasted as percentages, for example `--band "80% to 99%"` or `--band 80–99%`. Omit the band or effective date to see all available values. Dates must match a published start exactly.

Report the full schedule title, band, effective date and funding category. Preserve both GST bases in NZD per funded child hour. Inclusive rates are for comparison only. The Ministry displays rounded GST-exclusive figures for rates before 1 July 2025. Do not infer applicable rates, entitlements, wages or total funding.

Cite the page URL, page update (`latest_data`) and UTC retrieval time. Dates are New Zealand calendar dates. Report returned versus readable rows, skipped bands, unexpected rows and every partial issue. A missing amount is unknown. Historical or future schedules can appear.

Crown copyright © Ministry of Education. [CC BY-NC 4.0 with exclusions](https://www.education.govt.nz/copyright) requires attribution and non-commercial use. Identify extraction and reformatting. Third-party material, logos, emblems, trademarks, design and imagery are excluded. MIT covers the code. See [source notes](references/source-notes.md).
