---
name: au-acma-undertakings
description: "Search Australia's ACMA list of accepted enforceable undertakings by business name or Act. Returns Act, listed month, variation wording and publication links. Excludes other enforcement actions and current compliance status."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Australian Communications and Media Authority"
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
  thecolab.source_url: "https://www.acma.gov.au/enforceable-undertakings-accepted"
  thecolab.allowed_domains: "www.acma.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACMA enforceable undertakings

Use Python 3.10+ with network access. Run from the repository root with a case-insensitive substring of the listed
name, an Act heading fragment or both. The CLI fetches the [ACMA list](https://www.acma.gov.au/enforceable-undertakings-accepted)
once and filters locally. It does not open the linked reports.

```bash
python3 skills/au-acma-undertakings/scripts/cli.py "Southern Phone"
python3 skills/au-acma-undertakings/scripts/cli.py SpinTel --json
python3 skills/au-acma-undertakings/scripts/cli.py --act Radiocommunications
python3 skills/au-acma-undertakings/scripts/cli.py Tabcorp --act "interactive gambling" --json
```

Filters combine. Matching ignores case, accents and quotes and treats dashes
as spaces. Names can include extra spaces or omit periods and parentheses.
Report each matching name as listed, Act, listed month (YYYY-MM), note and publication link.
Keep repeated names and variations separate. The month is the one beside the
entry and can differ from the date in the link. Include the list URL, page
update (`latest_data` with ACMA's UTC offset) and UTC retrieval time.

`total` counts matching entries across the single page. If `partial` is true,
report the warning and any skipped entries and qualify the count. Skips
include rows marked hidden or struck out. An empty Act list makes coverage
partial. Matches under other Acts remain available. A list with no readable
entries exits 6. A miss on a complete list or invalid input
exits 2, access blocks 4, connection failures 5 and unverifiable lists 6
(including no match on a partial list). A search
cannot establish current compliance, identity or absence of enforcement.

Australian Communications and Media Authority © Commonwealth of Australia.
[CC BY 4.0](https://www.acma.gov.au/copyright-notice) except the Commonwealth
Coat of Arms, logos, emblems, images, third-party material and trademarked
devices. List and fixture excerpts trimmed and reformatted.
[Source notes and date checks](references/source-notes.md).
