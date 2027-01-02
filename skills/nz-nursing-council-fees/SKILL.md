---
name: nz-nursing-council-fees
description: "Look up Nursing Council of New Zealand fees for annual practising certificates (APC), domestic and overseas registration, examinations, verification and education programmes. No payment, eligibility or total application cost."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Nursing Council of New Zealand"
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
  thecolab.source_url: "https://www.nursingcouncil.org.nz/Public/NCNZ/Registration-section/Fees.aspx"
  thecolab.allowed_domains: "www.nursingcouncil.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Nursing Council of New Zealand fees

From the skill folder, list the full [fee tables](https://www.nursingcouncil.org.nz/Public/NCNZ/Registration-section/Fees.aspx)
or filter by service and section. Both filters are case-insensitive
substrings applied together. APC also matches Annual practising certificates.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --section APC --json
python3 scripts/cli.py --section international --service Trans-Tasman
```

Return the section, full service label (including any levy or registration
inclusion) and fee payable in NZ dollars. Quote `meta.apc_note` with certificate
prices because the Council determines shorter periods. Rows may overlap.
Do not add fees or infer eligibility, GST treatment or a total cost.

Check `meta.partial` and disclose skipped rows. Cite the source URL and UTC
retrieval time. The page links a dated Gazette notice but the tables have
no explicit effective or update date. Current applicability is unknown.
The CLI does not fetch the notice.

© Nursing Council of New Zealand. The [site](https://www.nursingcouncil.org.nz/Public/NCNZ/Registration-section/Fees.aspx)
links a [privacy statement](https://www.nursingcouncil.org.nz/NCNZ/About-section/Privacy-statement.aspx).
No commercial or general data reuse licence was identified.
See [source notes](references/source-notes.md).
