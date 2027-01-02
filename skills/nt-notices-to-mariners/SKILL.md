---
name: nt-notices-to-mariners
description: "Find published Northern Territory notices to mariners for the Port of Darwin and NT coastal waters by title, number or notice type. Returns the listed type, publication date and PDF link. No navigation guidance, live status or PDF contents."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "transport"
  thecolab.source_owner: "Northern Territory Government"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://nt.gov.au/marine/marine-safety/directions-and-notices/notice-to-mariners"
  thecolab.allowed_domains: "nt.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NT notices to mariners

Read the two tables on the [NT Government notice index](https://nt.gov.au/marine/marine-safety/directions-and-notices/notice-to-mariners).
Use for publication lookup. **Current validity, cancellations and navigational
conditions are unknown.** Always give the original PDF link. A listing or a
miss cannot establish safe passage. No PDF text or navigation advice is returned.

```bash
python3 scripts/cli.py --section local --find "Port Depths"
python3 scripts/cli.py --section coastal --find "Adelaide River" --json
python3 scripts/cli.py --section coastal --type permanent --json
python3 scripts/cli.py --json
```

Choose `local` for the Port of Darwin or `coastal` for NT coastal notices.
Omit the section for both. Combine `--type` (temporary, permanent or preliminary)
with `--find` as needed. A one-to-three-digit number matches the complete
notice serial across years. Use e.g. `--find 2026-25` to specify the year.
Leading zeroes on the serial are optional. For the original substring
search on partial numbers, use `--contains 25` instead of `--find 25`.
This includes years such as 2025 and numbers within titles. Other searches match title
substrings ignoring case, accents, punctuation and spaces. Preserve the listed title,
type, publication date and link. Dates use the NT calendar (ACST, UTC+09:30).
They do not indicate start or expiry. The number can refer to an earlier year.

JSON returns `meta` with source, UTC retrieval time, newest publication date
across both tables (`latest_data`), section counts, total and matched rows.
Dates and counts cover verified notices only. Include the warning naming
any entries skipped for unverified details or duplicate links. The `results` follow source order. The browser paginates locally. All rows
are in the HTML. Errors include exit 2 for invalid filters or no match in a complete populated section, 4
blocked or throttled, 5 network failure and 6 changed or incomplete indexes,
including searches with no verified match when notices were skipped.
Some cloud requests are refused. Try a home connection if blocked.
See [source notes](references/source-notes.md).

[NT Government copyright conditions](https://nt.gov.au/page/copyright-disclaimer-and-privacy)
restrict reproduction and reuse to permitted fair dealing (private study,
research, criticism or review), express Creative Commons licensing or permission.
No general commercial reuse licence was identified.

The CLI fetches only the index. Some PDF links fall under `/_media/`,
reported as disallowed for crawlers in [robots.txt](https://nt.gov.au/robots.txt).
Check permission before accessing them.
