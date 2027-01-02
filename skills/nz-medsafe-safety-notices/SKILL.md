---
name: nz-medsafe-safety-notices
description: "Search recent New Zealand Medsafe safety communications by topic, medicine, device or supplement, including dates, monitoring updates, alert titles and links. Excludes the archive, full recall database and medical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "Medsafe"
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
  thecolab.source_url: "https://www.medsafe.govt.nz/Safety/SafetyCommunications.asp"
  thecolab.allowed_domains: "www.medsafe.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Medsafe recent safety communications

Search the [Medsafe index](https://www.medsafe.govt.nz/Safety/SafetyCommunications.asp)
for New Zealand alerts and monitoring communications. Run from this directory.

    python3 scripts/cli.py --json
    python3 scripts/cli.py --kind monitoring --find Estradot
    python3 scripts/cli.py --kind alert --find device --json
    python3 scripts/cli.py --find "Dexcom G7" --json

Omit filters for the full recent table. Use each filter once. Search
matches a substring in the topic or product type, or all query words
as whole words in any order across those two fields of one entry.
Case, macrons, quotes and dash styles are ignored. The separate
[archive](https://www.medsafe.govt.nz/Safety/AlertsArchive.asp)
and notice bodies are outside this search. Use medsafe-recalls-nz
for recall database searches.

- Give Medsafe credit, communication date, type, product type, exact
  topic and linked notice. Keep separate updates to the same URL.
  Notice pages may have changed since the communication.
- Include the index revision date and age in New Zealand calendar
  days, UTC retrieval time, source URL and returned versus total rows.
  Name any skipped entries and flag partial coverage. A complete dated
  index with no rows only establishes that no recent entries were listed.
- `m2_logo` records whether the index displays the M² symbol on that
  row, even when the title mentions closed monitoring.
  Do not infer safety, causation, active monitoring or recall status
  from titles, symbols or missing matches. No medical advice.

[Site terms](https://www.medsafe.govt.nz/other/siteinfo.asp#copyright)
allow reproduction of this Crown copyright material for personal,
academic or clinical use with acknowledgement of the Medsafe website.
Commercial use requires Medsafe's written permission. MIT covers the
code. See [source notes](references/source-notes.md).
