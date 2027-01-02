---
name: au-super-fund-register
description: "Check an Australian APRA super fund's registration, status label, trustee licence and MySuper product identifiers by fund name, ABN or registration number. Excludes SMSFs, payment USIs, fees and investment returns."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Prudential Regulation Authority"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.apra.gov.au/registers/list-superannuation-institutions"
  thecolab.allowed_domains: "www.apra.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian super fund register

Look up a registrable superannuation entity (RSE) in [APRA's register](https://www.apra.gov.au/registers/list-superannuation-institutions). Requires Python 3.10+ and the standard library.

```bash
python3 skills/au-super-fund-register/scripts/cli.py --name AustralianSuper
python3 skills/au-super-fund-register/scripts/cli.py --abn '53 226 460 365' --json
python3 skills/au-super-fund-register/scripts/cli.py --registration R1067088 --json
```

- Use a case-insensitive fund name fragment, fund ABN or exact RSE registration number. Trustee ABNs and licence numbers refer to a different entity. The result includes the trustee, licence class and all matching authorised MySuper product rows.
- Preserve the fund status as printed. A listing may remain during a merger, closure or transfer. Self-managed super funds are outside this register. A missing product or fund leaves its status unknown.
- The Product Unique Identifier is the MySuper field in this workbook. Never use it to infer a Unique Superannuation Identifier for payments. No payment instructions, performance, fees, employer eligibility or advice.
- Return the workbook URL, register date (no zone stated), UTC retrieval time and matched fund count. Follow `next_offset` until null. The default limit is 10 funds and maximum 50. There is no separate product pagination. Exit 2 means invalid input or no match, 4 blocked, 5 unavailable and 6 unverifiable register.

© Australian Prudential Regulation Authority 2024. [APRA's copyright notice](https://www.apra.gov.au/copyright) provides [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except the Commonwealth Coat of Arms, APRA and APRA Connect logos and protected third-party material. Credit APRA and identify the filtered, linked and reformatted data. See [source notes](references/source-notes.md).

APRA robots.txt excludes /search/ and /search? paths, which this command avoids.
