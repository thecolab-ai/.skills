---
name: nz-ece-pay-scales
description: "Look up New Zealand ECE Funding Handbook Appendix 4 pay scales for certificated early childhood teachers and managers. Returns dated annual salaries and indicative hourly rates by parity scale and step. No pay calculation, placement or entitlement decision."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "jobs"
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
  thecolab.source_url: "https://www.education.govt.nz/education-professionals/early-learning/funding-and-financials/ece-funding-handbook/appendix-4"
  thecolab.allowed_domains: "www.education.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ECE salary scales in Appendix 4

Look up one published funding scale for education and care or hospital-based
services. Run from this skill folder.

```bash
python3 scripts/cli.py parity
python3 scripts/cli.py full --step 11
python3 scripts/cli.py extended --step K3 --json
```

- Choose `base` (1), `parity` (1–6), `extended` or `full` (1–11 and
  management K2–K4). Omit the step for the whole scale. Extended parity
  groups all three management steps together. Keep the published label.
- Report the scale, role, step, salary-from date, annual NZD minimum for
  a 40-hour week and the Ministry's **indicative** NZD hourly rate together.
  E and M denote entry and maximum qualification group notations. A blank
  notation gives no placement information.
- Cite [Appendix 4](https://www.education.govt.nz/education-professionals/early-learning/funding-and-financials/ece-funding-handbook/appendix-4),
  its publication date and UTC retrieval time. Only the last salary column
  of the scales from November 2023 is returned. These figures may be outdated.
- Do not infer the service's attestation, a teacher's step, take-home pay or
  legal entitlement. The appendix points to chapters 3-B-2 and 9-6 for
  starting step and attestation exceptions. See [source notes](references/source-notes.md).

Credit © Ministry of Education. Identify filtering and reformatting.
The [copyright terms](https://www.education.govt.nz/copyright) specify
[CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) unless
otherwise stated, with exclusions. Non-commercial reuse only under this licence.
