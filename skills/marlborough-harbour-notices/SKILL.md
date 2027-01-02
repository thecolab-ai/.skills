---
name: marlborough-harbour-notices
description: "Search the Marlborough, New Zealand Harbour Notices index by title, location keyword or notice number. Returns posting dates, summaries and links, including separate harbourmaster direction PDFs. Excludes radio warnings, current validity and navigation advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "marlborough"
  thecolab.category: "transport"
  thecolab.source_owner: "Marlborough District Council"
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
  thecolab.source_url: "https://www.marlborough.govt.nz/environment/harbours/harbour-notices"
  thecolab.allowed_domains: "www.marlborough.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Marlborough Harbour Notices

Read the [council index](https://www.marlborough.govt.nz/environment/harbours/harbour-notices) from this skill folder. This site refuses some cloud servers. Run it from a home connection. Leave at least seven seconds between requests.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --search Picton
python3 scripts/cli.py --search 07/2025 --json
```

- Search the title and summary by substring. Case, macrons, quotes and dash styles can vary. Omit the filter for the whole index. Omit `--json` for text.
- For a numbered notice, `7/2025` and `07-2025` match the same identifier. JSON preserves the published `notice_number` where the title or summary labels one, otherwise null.
- Report the index URL, UTC retrieval time, matching links and posting dates in Pacific/Auckland time. The latest posting time covers all readable listings before filtering. Separately linked PDFs have no posting field. Leave any dates in their titles as written.
- Include the returned and total readable counts. Each result is one listing or one PDF link. If `partial` is true, report the warning and any `skipped_count` and `skipped` names. Empty sections or damaged records can limit coverage.
- Extra pages, an unrecognisable index and unsuccessful searches give errors. A failed search cannot establish that no warning exists.
- This is a publication lookup. It excludes contents of linked notices, radio warnings and PDF text. The index includes older items. Validity, expiry, freshness and complete warning coverage are unknown. **Do not use for navigation.**

© Marlborough District Council. The [terms of use](https://www.marlborough.govt.nz/terms-and-conditions-of-use) permit reproduction for website tasks or personal non-commercial use. Acknowledge copyright and reproduce accurately without misleading. Third-party material requires separate permission. See [source notes](references/source-notes.md).
