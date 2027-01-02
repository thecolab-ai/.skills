---
name: nz-licensed-insurers
description: "Search the Reserve Bank of New Zealand register of licensed insurers by legal name for licence dates, financial strength ratings by agency, provisional status notes and exemption markers. Excludes trading names, policy checks and advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Reserve Bank of New Zealand"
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
  thecolab.source_url: "https://www.rbnz.govt.nz/regulation-and-supervision/cross-sector-oversight/registers-of-entities-we-regulate/register-of-licensed-insurers"
  thecolab.allowed_domains: "www.rbnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand licensed insurers

Read the [RBNZ register](https://www.rbnz.govt.nz/regulation-and-supervision/cross-sector-oversight/registers-of-entities-we-regulate/register-of-licensed-insurers)
for the licence effective date, financial strength ratings by agency,
exemption markers and any provisional licence footnote.

```bash
python3 skills/nz-licensed-insurers/scripts/cli.py --name "Southern Cross"
python3 skills/nz-licensed-insurers/scripts/cli.py --name ACS --json
python3 skills/nz-licensed-insurers/scripts/cli.py --json
```

Search a case-insensitive fragment of the **legal name**. The search
also matches NZ/New Zealand, Ltd/Limited and names typed without brackets.
Quote the registered spelling of each match. Trading names
and brands are outside the register. A missing match leaves licensing
unknown. Do not equate similarly named companies or infer an underwriting
relationship. No cover, solvency or product assessment.

- Include the URL, register update (`meta.latest_data`), UTC retrieval time
  and `meta.note`. Licence and update dates use Pacific/Auckland. RBNZ
  cannot guarantee that disclosed ratings are up to date. No individual
  rating dates are shown.
- Report each rating with its agency and keep any licence note. Preserve
  “Not required” and exemption markers as printed. A dash in text or null
  in JSON denotes a blank cell. Never infer a negative from a blank.
- The one-page `total` includes unreadable entries before filtering.
  `returned` counts readable matches. If `partial` is true, report
  `skipped_count` and `skipped_names` for the whole register.
  See [source notes](references/source-notes.md).

Credit © Reserve Bank of New Zealand as source and copyright owner.
[Terms of use](https://www.rbnz.govt.nz/about-our-site/terms-of-use)
require accurate, non-misleading reuse. Third-party material needs
separate permission. Keep all automated RBNZ access within 120 requests
per hour and observe any lower limits. The CLI uses the required agent
format. RBNZ robots.txt disallows all paths for named AI agents including Claude-User, ChatGPT-User, Google-Agent and Perplexity-User and training crawlers including GPTBot and ClaudeBot, and sets `Content-Signal: search=yes,ai-train=no,use=reference` for `User-agent: *`.
Check that your use is allowed.
