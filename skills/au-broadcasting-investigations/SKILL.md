---
name: au-broadcasting-investigations
description: "Look up Australian TV and radio investigation findings published by ACMA, by medium and year. Match programme, station or licensee, issue or report reference. Includes published findings and report links where listed. No complaint lodgement or interpretation."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Australian Communications and Media Authority"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.acma.gov.au/investigations-tv-broadcasters"
  thecolab.allowed_domains: "www.acma.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian broadcasting investigations

Run from this directory with Python 3.10+, IANA time zone data and network access.

```sh
python3 scripts/cli.py tv 2026 --search BI-772
python3 scripts/cli.py radio 2026 --json
```

- Choose [TV](https://www.acma.gov.au/investigations-tv-broadcasters) or
  [radio](https://www.acma.gov.au/investigations-radio-broadcasters) and
  the year ACMA published the report. These are Australian calendar dates.
  Broadcast dates and dates of complaint may differ.
- Omit `--search` for the whole year. A phrase matches within one of
  program or subject, station or licensee, issue or findings, ignoring
  case, accents, quotes and dash styles. Standalone “&” and “and” match.
  A report number such as `BI772` also matches `BI-772`.
  Searching "breach" also finds "no breach". Always present the complete
  findings for each match, including mixed outcomes. No classification,
  advice or inference about complaints outside these lists.
- Cite ACMA, the source URL, publication dates and UTC retrieval time.
  Include report links where supplied. A null link or issue means the
  export leaves it blank. A report can cover multiple records.
  `report_references` lists BI numbers from findings or, when absent,
  the listing’s linked file titles. Cite `titles_source_url` when supplied.
  Keep combined report references together across stations.
  Report any `reference_warnings` separately from skipped CSV records.
  These findings are still verified, but their BI numbers are uncertain.
- Report source count, verified year count, matches and skipped positions.
  The newest verified report date across the export supplies `latest_data`.
  Publication is irregular. The lists exclude older archives.
- Exit 2 means invalid input or no match, 3 missing time zone, 4 blocked,
  5 network failure, 6 changed or unverified data including an uncertain
  miss in a partial export.

Australian Communications and Media Authority © Commonwealth of Australia.
Selected and reformatted under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[ACMA copyright notice](https://www.acma.gov.au/copyright-notice) excludes
the Coat of Arms, logos, emblems, images, third-party and trademarked
material. See [source notes](references/source-notes.md).
