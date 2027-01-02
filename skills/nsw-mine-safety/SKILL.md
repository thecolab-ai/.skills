---
name: nsw-mine-safety
description: "Look up New South Wales, Australia mine safety alerts, safety bulletins and incident summaries in the Resources Regulator library by publication year or title. Shows listed dates, document status and PDF links. No live incident feed, PDF contents or safety advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "NSW Resources Regulator"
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
  thecolab.source_url: "https://www.resources.nsw.gov.au/regulator-library"
  thecolab.allowed_domains: "www.resources.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW mine safety documents

Use Python 3 and the [NSW Resources Regulator library](https://www.resources.nsw.gov.au/regulator-library).

```bash
python3 skills/nsw-mine-safety/scripts/cli.py --year 2026 --search "haul truck"
python3 skills/nsw-mine-safety/scripts/cli.py --type bulletin --year 2026 --json
python3 skills/nsw-mine-safety/scripts/cli.py --type incident --year 2026 --search "4 December" --json
```

- Choose `--type alert` (default), `bulletin` or `incident` for incident summaries. Default year is the current year in Australia/Sydney (AEST or AEDT). The directory offers individual recent years and older groups. Only individual years are supported.
- Search a case-insensitive title substring or a number printed in the title. For example, `SA2606` matches `SA26-06`. Give the publication date, full title, document status, PDF URL, listing URL and UTC retrieval time. The optional `pdf_size` is the size printed beside the link. Distinguish the publication date from any event date or reporting period in a title.
- Include the returned count, listing total before title filtering, pages and any skipped or partial records. A missing status is unknown. The library indexes published documents. Coverage of current incidents and the content of each PDF are unknown. See [source notes](references/source-notes.md).

© State of New South Wales. For current information go to [www.nsw.gov.au](https://www.nsw.gov.au).
The library links to the [state copyright notice](https://www.nsw.gov.au/copyright) specifying
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with exclusions including third-party content, logos and trademarks. Check individual document notices. Listing metadata selected and reformatted, sample shortened.
