---
name: nsw-walking-tracks
description: "New South Wales, Australia national park walking tracks. Find a walk by URL name and read its distance, return or one-way wording, suggested time, grade, steps, slope, signs, path quality, accessibility and seasonal notes from NPWS. No live conditions, closure checks, navigation or recommendations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "NSW National Parks and Wildlife Service"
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
  thecolab.source_url: "https://www.nationalparks.nsw.gov.au/sitemap.xml"
  thecolab.allowed_domains: "www.nationalparks.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW national park walking tracks

From this directory search [the NPWS sitemap](https://www.nationalparks.nsw.gov.au/sitemap.xml)
by URL name fragment, ignoring case. Use spaces or hyphens. Request an exact
slug from the matches for one walk.

```bash
python3 scripts/cli.py search "Coast Track"
python3 scripts/cli.py details the-coast-track --json
```

Search returns all matching track URLs and the total URL count. Park names
may be absent from URL names. Details checks distance, suggested time and
grade against the visitor information page and returns both links. Keep
one-way, return or loop wording, original units, all conditions and notes.
Read `accessibility_notes` from the visitor page alongside the grade
and terrain fields. Quote limitations for each section separately.
The grading describes the published track. No live conditions, navigation,
suitability assessments or closure checks. Use nsw-park-alerts for notices.

Give the sitemap modification date and retrieval time in UTC. The grading
has no separate survey date. Current conditions and missing fields are
unknown. Search flags entries over 365 days old. Details preserves the
date and warns in `meta.notice` that these details may be outdated.
Missing terrain fields appear as `null` with `meta.partial` set to true.
Details fails if distance, time or grade is missing or differs between pages.

Search accepts macrons, curly apostrophes, dashes and `&` for `and`.
Use the returned slug unchanged for details. Totals count verified URLs.
If `meta.partial` is true, include `meta.notice` with any skipped records.
An inconclusive miss in a damaged directory exits 6.

## Terms

[Site terms](https://www.nationalparks.nsw.gov.au/terms-of-use) limit
use to personal, non-commercial purposes. © State of New South Wales
(DCCEEW). The [copyright statement](https://www.nationalparks.nsw.gov.au/copyright-disclaimer)
licenses department content under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
with exceptions including trademarks and third-party material. Keep the
credit and identify extracts as filtered and reformatted. See
[source notes](references/source-notes.md).

A section landing page alone cannot confirm a working directory. Search and details exit 6 if no individual entries are present. Unknown slugs in a verified, complete section exit 2.
