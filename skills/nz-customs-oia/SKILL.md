---
name: nz-customs-oia
description: "Search New Zealand Customs Official Information Act (OIA) releases by topic across titles, summaries and linked filenames in a selected archive. Find publication dates and document links for general, media, trade data or JBMS requests. Excludes document contents, travel movement counts and filing requests."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "New Zealand Customs Service"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.customs.govt.nz/information-releases-and-legislation/information-releases/official-information-act-requests"
  thecolab.allowed_domains: "www.customs.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand Customs OIA releases

Run from the skill folder. Select one archive per search.

```bash
python3 scripts/cli.py general --topic 1080 --json
python3 scripts/cli.py general --topic "26–383" --json
python3 scripts/cli.py general --topic response --no-filename --json
python3 scripts/cli.py media --topic "artificial intelligence"
python3 scripts/cli.py trade-data --topic 24-783
```

- `general` includes the COVID-19 category. Use `media`, `trade-data` or
  `jbms` (Joint Border Management System) for the other document indexes.
- Omit `--topic` for recent listings. A topic matches a substring of
  the title, summary or linked `filename`, ignoring case, accents, quotes
  and dash variants. A request number may appear only in the filename
  and can match more than one release. Report all matches separately.
  Use `--no-filename` for title and summary matches only. Common words
  such as “response” in filenames can otherwise fill the first ten hits.
  The JSON field `meta.search_fields` lists the fields searched.
  The CLI never reads or searches the linked documents.
- Cite New Zealand Customs Service, the archive URL, publication date,
  document link and UTC retrieval time. Preserve file sizes as displayed.
  The publication date has no time or zone and may differ from the dates
  covered by the request.
- `meta.total` counts all listed documents in that archive, including
  separate attachments. `matched` is the count before `--limit` (1–500,
  default 10). `returned` counts displayed matches and `truncated` flags a
  shorter selection. The CLI checks the entire index in one response
  (`paging_complete`) or fails. A local filter miss in a populated archive exits 2.
- If `partial`, give `skipped_count` and the skipped names or positions.
  The total includes skips. Matches and `latest_data` cover verified rows
  only. A filter miss with skips exits 6.
- `latest_data` is the newest verified publication date in the selected index.
  State it even for older archives. Customs publishes a selection of
  responses with no guaranteed update interval. An absent entry cannot
  establish whether a request was made or answered.

## Reuse

[Customs copyright](https://www.customs.govt.nz/about-us/about-this-website/copyright)
and [terms of use](https://www.customs.govt.nz/about-us/about-this-website/terms-of-use)
apply. Crown material is generally [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Check exceptions and individual files. Third-party material, logos and
emblems are excluded. Use written credit for adapted listings.

This work includes New Zealand Customs data which is licensed by
[New Zealand Customs Service](https://www.customs.govt.nz/) for re-use under
the [Creative Commons Attribution 4.0 International licence](https://creativecommons.org/licenses/by/4.0/).

See [source notes](references/source-notes.md) for retrieval and fixture details.

A zero total with no archive rows returns an empty list with exit 0. Coverage remains unknown.
