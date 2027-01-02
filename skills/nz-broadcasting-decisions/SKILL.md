---
name: nz-broadcasting-decisions
description: "Read New Zealand Broadcasting Standards Authority complaint decisions by archive page, including BSA summaries, dates and links. Look up a listed decision’s broadcaster, programme and standards. No complaint submission or legal advice."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Broadcasting Standards Authority"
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
  thecolab.source_url: "https://www.bsa.govt.nz/decisions/all-decisions/"
  thecolab.allowed_domains: "www.bsa.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Broadcasting Standards Authority decisions

With Python 3.10+ and network access, browse [all decisions](https://www.bsa.govt.nz/decisions/all-decisions/) by page. Use a returned slug to read that ruling's metadata.

```sh
python3 skills/nz-broadcasting-decisions/scripts/cli.py list --json
python3 skills/nz-broadcasting-decisions/scripts/cli.py list --page 2 --json
python3 skills/nz-broadcasting-decisions/scripts/cli.py show peace-movement-aotearoa-and-radio-new-zealand-ltd-2026-025-26-august-2026
```

- `list` returns the BSA's title, date, summary, URL and slug for up to ten decisions. Each response covers a single archive page. Follow `next_page` until null. `pages` counts archive pages, `total` is unknown, and `paging_complete` means the last page was reached. Report any skipped positions and reasons. Out-of-range pages confirmed by archive navigation exit 2. Records can move as new rulings are published.
- `show` returns the number, broadcaster and available channel, programme and standards fields. Keep `standards` separate from `standards_breached`. A missing field is unknown. Use the linked ruling for findings, reasons and orders. An archive summary is separate from the decision.
- Both commands accept `--json`. Dates are NZ calendar dates. `latest_data` is the newest decision date in this response. The page update date is unknown. Retrieval time is UTC.
- Credit the Broadcasting Standards Authority and preserve links. Under its [terms](https://www.bsa.govt.nz/about-this-site/terms-of-use/) CC BY 3.0 NZ applies unless otherwise indicated. Logos, emblems, trade marks and design elements are excluded. Third-party material may require separate permission. The BSA provides general information only.

See [source notes](references/source-notes.md) for parsing and error handling.
