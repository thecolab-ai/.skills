---
name: nz-earthquake-prone-buildings
description: "Search New Zealand’s earthquake-prone buildings register by street address, suburb or town and look up MBIE notice dates, earthquake rating bands, seismic work deadlines and removal information by building ID. Register entries only. Does not assess safety or establish current legal status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Ministry of Business, Innovation and Employment"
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
  thecolab.source_url: "https://epbr.building.govt.nz/"
  thecolab.allowed_domains: "epbr.building.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ earthquake-prone buildings register

Look up what a council has recorded on the [MBIE register](https://epbr.building.govt.nz/). Use the building ID from a search to read a notice. Each command reads one public page.

```bash
python3 skills/nz-earthquake-prone-buildings/scripts/cli.py search --address "Lambton Quay" --json
python3 skills/nz-earthquake-prone-buildings/scripts/cli.py search --city Timaru --json
python3 skills/nz-earthquake-prone-buildings/scripts/cli.py search --suburb "Te Aro" --json
python3 skills/nz-earthquake-prone-buildings/scripts/cli.py notice c2cbc2ac-a278-41d6-9be1-65d8ac1f6171 --json
```

- Use one search field (3–150 characters). The site matches text and hides buildings which may have been remediated. Check the returned primary address, including the town. Several records may share an address.
- Keep the source link, retrieval time and warnings with the answer. A match is a register entry only. No match leaves status unknown. Councils add records progressively.
- **Auckland** — MBIE’s homepage in December 2026 says buildings there are no longer classified as earthquake prone and records are being removed. Do not present an Auckland entry or deadline as current.
- Quote the notice date and rating band as published. Preserve “Not determined”. Give extension, exemption, priority part and removal fields alongside deadlines. Blank fields are unknown. Dates are NZ calendar dates. Search has no data date and the register has no overall update timestamp.
- Never infer safety, legal obligations, completion or overdue work. This lookup omits images, alternative addresses and individual building parts. It does not retrieve the notice document.

Omit `--json` for text. See [source notes](references/source-notes.md) for parsing and error handling. Run `scripts/test_contract.py` with Python for offline checks and `scripts/smoke_test.py` for a bounded live probe.

## Access and reuse

[robots.txt](https://epbr.building.govt.nz/robots.txt) disallows automated access to this path. Check that your use is allowed. The register states Crown copyright and links to [MBIE’s copyright notice](https://www.building.govt.nz/about-building-performance/copyright). That notice covers Crown material on www.building.govt.nz under CC BY 4.0 unless otherwise stated, excluding logos, emblems, trademarks, design and imagery. It does not explicitly extend that licence to the register subdomain. Attribute MBIE and check reuse rights.
