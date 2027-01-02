---
name: nz-emergency-hubs
description: "Look up New Zealand Community Emergency Hub listings across the Wellington region and Tauranga by area, suburb, venue or address. Returns published location text, closure notes and links to response plans or hub guides. No live activation, shelter availability, directions or safety advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington,bay-of-plenty"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Wellington Region Emergency Management Office and Tauranga City Council"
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
  thecolab.source_url: "https://www.wremo.nz/get-ready/community-ready/community-emergency-hubs/find-your-hub"
  thecolab.allowed_domains: "www.wremo.nz,www.tauranga.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Community Emergency Hub directory

Read a single area from [WREMO](https://www.wremo.nz/get-ready/community-ready/community-emergency-hubs/find-your-hub)
or [Tauranga City Council](https://www.tauranga.govt.nz/culture-and-community/civil-defence-emergency-management/community-emergency-hubs).
These undated directories do not confirm activation, access, shelter, evacuation
arrangements or current locations. For active alerts use `nz-emergency-alerts`.

Run from this skill directory.

```bash
python3 scripts/cli.py kapiti --find Paraparaumu
python3 scripts/cli.py lower-hutt --find "Days Bay" --json
python3 scripts/cli.py tauranga --find Otumoetai --json
```

- Areas are `wellington` (city), `lower-hutt`, `upper-hutt`, `kapiti`,
  `porirua`, `wairarapa` and `tauranga`. Area labels such as `Kāpiti`,
  `"Lower Hutt"` and `"Wellington City"` also work. Omit `--find` for the whole area.
  It matches part of a heading or location/notice, ignoring case and macrons.
  No matches gives an error. Missing entries cannot establish closure.
- Preserve the full `location_or_notice` text. Some entries give only a venue
  or a closure notice. Never infer an address from a document name.
  Report `shared_document_link` when multiple listings on the same page use
  the same URL. WREMO's `meta.regional_guide_url` is separate from individual plans.
  Links are as listed. The CLI does not open or verify PDFs.
- Cite publisher, copyright and licence, page link and UTC retrieval time.
  State that the source date is unknown. JSON `total` counts listings on that
  area's page including closure notices. `returned` counts matches.
  Report any `skipped_count` and `skipped` names. They count towards the
  total. A filter miss with skipped entries exits 6.

## Terms

[WREMO](https://www.wremo.nz/disclaimer) licenses its copyright material under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise indicated.
Attribute Wellington Region Emergency Management Office and disclose extraction
and formatting. Logos, emblems, trademarks and design elements are excluded.

[Tauranga terms](https://www.tauranga.govt.nz/terms-of-use) restrict use to
personal, informational and non-commercial purposes. Reproduce accurately,
avoid derogatory or misleading use, and credit Tauranga City Council and
copyright. External material retains its own rights. Do not frame, reproduce or
reformat on another site without express written permission. robots.txt
disallows automated access to the linked /Portals/ PDFs. Check that your use is allowed.
See [source notes](references/source-notes.md).
