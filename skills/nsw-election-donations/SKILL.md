---
name: nsw-election-donations
description: "Check New South Wales, Australia 2027 state election pre-election donations by donor district or Interstate. Returns NSW Electoral Commission amounts, counts and published map averages. No individual donors, recipients or party totals."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "government"
  thecolab.source_owner: "NSW Electoral Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://elections.nsw.gov.au/electoral-funding"
  thecolab.allowed_domains: "elections.nsw.gov.au,creativecommons.org"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW pre-election donations by donor location

On [NSW Electoral Commission electoral funding](https://elections.nsw.gov.au/electoral-funding),
follow Disclosures, View disclosures, NSW State election donations and the
2027 heatmap. Read one district, the separate Interstate table row or all
locations with `--all`. Use the latter to compare districts in one reload.

```bash
python3 skills/nsw-election-donations/scripts/cli.py Sydney
python3 skills/nsw-election-donations/scripts/cli.py Interstate --json
python3 skills/nsw-election-donations/scripts/cli.py Clarence --json
python3 skills/nsw-election-donations/scripts/cli.py --all --json
```

Report AUD, number of donations and any published average. The district
refers to donor location. No recipient or individual donor is identified.
The map can exclude unmapped donations. Interstate has no map average.
A district absent from the table can still have an explicit zero on the
map. Never turn a missing district or null average into zero.

Use the dashboard reload stamp (zone unspecified) and UTC retrieval time.
The published period runs from 1 October 2026 to 13 March 2027, NSW dates.
These are disclosures available at reload, subject to later reporting.
Quote any warnings and skipped records. The CLI flags reloads older than
seven days as historical. Table totals are for all reported table rows.
The location count includes readable map-only rows and Interstate.

© State of New South Wales through the NSW Electoral Commission.
[Copyright and linking conditions](https://elections.nsw.gov.au/copyright)
require this notice, a [CC BY 4.0 link](https://creativecommons.org/licenses/by/4.0/)
and identification of changes. Results select and reformat aggregate data.
Exceptions include personal information, marks, images, source code and
third-party content. Link to the homepage or a high-level page in a new
window. Avoid implying endorsement. The site robots policy allows general
access, disallows named crawlers and signals search=yes, ai-train=no and
use=reference. Check that your use is allowed.
See [source notes](references/source-notes.md).
