---
name: nz-taic-inquiries
description: "Search New Zealand TAIC aviation, maritime and rail accident inquiries by keyword, mode, jurisdiction or status. Look up an inquiry number for jurisdiction, incident and publication dates and report links. Includes overseas investigations TAIC assists with. Excludes road crashes, fault findings and legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport Accident Investigation Commission"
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
  thecolab.source_url: "https://taic.org.nz/inquiries-recommendations"
  thecolab.allowed_domains: "taic.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ transport accident inquiries

Use Python 3.10+ from the repository root.

```bash
python3 skills/nz-taic-inquiries/scripts/cli.py search Manahau --json
python3 skills/nz-taic-inquiries/scripts/cli.py search --mode rail --status published --page 2
python3 skills/nz-taic-inquiries/scripts/cli.py search --mode maritime --jurisdiction international
python3 skills/nz-taic-inquiries/scripts/cli.py get MO-2024-205 --json
```

- Search the [TAIC inquiry register](https://taic.org.nz/inquiries-recommendations) with optional keywords, mode (`aviation`, `maritime`, `rail`) status (`published`, `in-progress`) and `--jurisdiction` (`new-zealand`, `international`). The jurisdiction filter follows TAIC’s classification and may differ from the incident location. Full-text matches may lack the keyword in their titles. Check the inquiry number and title.
- Search preserves keyword spelling, including macrons and punctuation. To try plain spelling separately, use `search "Kaikōura" --plain`. This removes accents and quotes and replaces dashes with spaces. Complete inquiry numbers use hyphens. Quote the actual `meta.keyword` and keep totals separate because TAIC can return different results by spelling.
- Each search returns one page in site order. Start at 1 and follow `meta.next_page` until null for all results. The index may change between calls. If `meta.partial` is true, quote `skipped_count` and the affected inquiries in `skipped`. The total includes those cards. An explicit zero count exits 0. A blank filtered section requires an empty JSON array from TAIC's map endpoint for the same query. Give `meta.zero_source_url` when present. A conflict or invalid confirmation exits 6. A verified zero describes this search on the published index.
- A missing inquiry page (HTTP 404) exits 2. Use `get` with an AO, MO or RO number for jurisdiction and links from the report download panel. Include full and interim links separately. If `reports` is empty, quote `report_note`. A publication date does not guarantee a download. PDFs and supporting documents are outside this lookup.
- Quote the displayed status and publication date separately. TAIC can show “In progress” alongside a dated report. A null publication date means “Not yet published”. Dates are calendar dates as displayed, with no time zone conversion. Retrieval is UTC and TAIC gives no register update timestamp. Older dates describe historical events.
- Use the published facts in context. TAIC discusses safety on a no-blame basis. Do not infer liability or treat the list as a census of accidents.

See [source notes](references/source-notes.md) for date, paging and download checks.

## Reuse

[TAIC terms](https://taic.org.nz/terms-and-conditions) require use in context and prohibit use for legal proceedings. Acknowledge reproduced photographs, diagrams, sketches and videos.
[Copyright](https://taic.org.nz/copyright) is held for the Crown. Attribute the Transport Accident Investigation Commission under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise indicated. Logos, emblems, trade marks, design elements and third-party material are excluded. The HTML fixtures are trimmed TAIC excerpts under that licence.

TAIC robots.txt excludes /search/ and /search? paths, while this skill uses the inquiries directory.
