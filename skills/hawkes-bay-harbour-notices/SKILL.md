---
name: hawkes-bay-harbour-notices
description: "Find New Zealand Hawke’s Bay Harbourmaster public notices, news and direction PDFs by title or news excerpt, including Clive River events and Napier harbour works. Returns original links and publication dates where shown. Excludes live restrictions, navigation advice and the events calendar."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "hawkes-bay"
  thecolab.category: "transport"
  thecolab.source_owner: "Hawke’s Bay Regional Council"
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
  thecolab.source_url: "https://www.hbrc.govt.nz/services/harbourmaster/harbourmaster-directions/"
  thecolab.allowed_domains: "www.hbrc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hawke’s Bay harbour notices

Use the [Harbourmaster’s index](https://www.hbrc.govt.nz/services/harbourmaster/harbourmaster-directions/)
to find public notices, news articles and direction PDFs. Link to the original
document for details.

```bash
python3 scripts/cli.py --title "Clive River"
python3 scripts/cli.py --title "Nelson Wharf" --json
python3 scripts/cli.py --search Mokotuararo --json
```

Omit both filters for the whole index. Use `--title` for headlines alone
or `--search` to include news summaries. Both ignore case, macrons, quotes
and dash variants. The index excerpts can be truncated. Preserve any ellipsis.
The lookup does not search the article text, PDF contents, event calendar,
other council pages or Rocket Lab launch notices.

- Give the headline, kind, URL and publication date together. Directions
  have no publication date in this list. Keep the printed reference number.
  A date in a headline or document number is not a verified effective date.
- This is a notice index, including older items. It cannot confirm present
  restrictions, safe passage, event timing or cancellations. A missing
  headline does not imply a waterway is open.
- JSON via `scripts/provenance.py` reports the latest matched publication
  date when known (Pacific/Auckland), UTC retrieval time, source URL and
  returned and total counts. Report any partial warning and
  skipped entries (`skipped`, `skipped_entries`) alongside verified matches.
  Counts cover readable entries.
  Two blank sections, inconsistent counts or no match in a partial index
  give an error.

© Hawke’s Bay Regional Council. The council’s
[terms and copyright](https://www.hbrc.govt.nz/our-council/about-this-site/copyright-and-privacy/)
allow browser viewing and personal printing. Reuse is limited to personal,
informational and non-commercial purposes with source and copyright
acknowledgement. Other use requires prior written permission. See
[source notes](references/source-notes.md).
