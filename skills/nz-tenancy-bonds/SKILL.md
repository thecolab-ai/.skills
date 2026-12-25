---
name: nz-tenancy-bonds
description: "Read New Zealand Tenancy Services guidance on rental bonds. Look up general and pet bond limits, what they cover, paying or lodging a bond and changes after rent increases or decreases. No bond records, market rent statistics, applications or legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "property"
  thecolab.source_owner: "Tenancy Services (Ministry of Business, Innovation and Employment)"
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
  thecolab.source_url: "https://www.tenancy.govt.nz/rent-bond-and-bills/bond/"
  thecolab.allowed_domains: "www.tenancy.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ tenancy bond rules

Read one topic from [Tenancy Services](https://www.tenancy.govt.nz/rent-bond-and-bills/bond/).

| Topic | What the guidance covers |
| --- | --- |
| general | Maximum general bond, claims, guarantees and payment |
| pet | Consent, timing, exceptions, maximum bond and damage |
| paying | How tenants pay, receipts and inspection |
| lodging | Responsibility, exceptions, timeframes and lodgement |
| changes | Adjustments after a rent change, including examples |

```bash
python3 skills/nz-tenancy-bonds/scripts/cli.py pet --json
python3 skills/nz-tenancy-bonds/scripts/cli.py general --json
```

Omit `--json` for text. The command waits five seconds between the topic and
the [disclaimer](https://www.tenancy.govt.nz/about-tenancy-services/disclaimer/).
Leave five seconds between calls for the [site crawl delay](https://www.tenancy.govt.nz/robots.txt).

Each result is a section in reading order. Keep the conditions and exceptions
with the rule. Dollar amounts are NZD. Do not treat example amounts as general
limits. Report the source page, NZ update date and UTC retrieval time. The
guidance does not establish current law or determine anyone’s liability.
No calculations, records, transactions or access to Bond Hub. For market
rent statistics use `rental-bond-nz`.

[Tenancy Services copyright](https://www.tenancy.govt.nz/about-tenancy-services/copyright/)
allows personal or non-commercial reproduction with clear website credit and
applicable disclaimers. Include `meta.general_disclaimer` when reproducing
the text. Do not sell the material or use it inappropriately or misleadingly.
Images and trademarks require written permission. Third-party material is
excluded. See [source notes](references/source-notes.md).
