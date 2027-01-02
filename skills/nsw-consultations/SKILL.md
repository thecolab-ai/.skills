---
name: nsw-consultations
description: "Find NSW Government Have Your Say public consultations by title, topic or region in Australia, including statewide proposals, agencies, closing dates and official links. Excludes closed archives, unlisted council projects and submission of feedback."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "government"
  thecolab.source_owner: "NSW Government"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.nsw.gov.au/have-your-say"
  thecolab.allowed_domains: "www.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW Have Your Say

The [NSW robots.txt](https://www.nsw.gov.au/robots.txt) disallows query strings (`/*?*`). This lookup posts a fixed read-only search without URL parameters. It applies your filters locally.

Find projects in the [NSW Government consultation finder](https://www.nsw.gov.au/have-your-say)
with index end times that have yet to pass. Listings may include upcoming
projects. Use Python 3.10+ with system time zone data and internet access.

```bash
python3 skills/nsw-consultations/scripts/cli.py find --json
python3 skills/nsw-consultations/scripts/cli.py find --region Sydney --topic Transport
python3 skills/nsw-consultations/scripts/cli.py find "RSL NSW" --json
python3 skills/nsw-consultations/scripts/cli.py find --agency "Heritage NSW" --topic planning
```

Combine title and `--agency` substrings with full `--region` and `--topic` labels.
All filters ignore case, accents, quote style and dash style. See `find --help` for the official choices. Sydney and Western
Sydney are distinct. As in the finder, **every region also includes statewide
projects**. Topics use the index tags, which may differ from keywords.

Report the index's start and end **dates** in Australia/Sydney. Check the
linked project for exact cutoffs, amendments and participation conditions.
The finder and project can disagree about hours, so a project may disappear
from the finder while feedback is still possible. Never infer that feedback
is open or closed from inclusion or absence alone.

JSON uses `scripts/provenance.py`. `meta.total` counts verified listings before
filters. A valid search with zero matches includes a scope warning,
`returned: 0` and the number of listings checked. A miss after skipped rows
or a count mismatch exits 6. No index update date
is supplied. Retrieval is UTC. `results` includes the project dates,
agencies, geographic coverage and official links in closing-date order.
Invalid filters exit 2, missing time zone data 3, blocked requests 4,
network failures 5 and incomplete or unreadable indexes 6. See
[source checks](references/source-notes.md).

[Copyright](https://www.nsw.gov.au/nsw-government/about-website/copyright)
permits commercial reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
with exceptions for insignia, logos, trade marks, third-party material,
separately licensed content and NESA material. Preserve related notices
and credit these reformatted listings as follows.

© State of New South Wales. For current information go to www.nsw.gov.au.

Warnings identify unknown agencies and skipped projects. Check `meta.partial` and `meta.skipped` before reporting coverage.

A verified empty listing exits 0. No consultations listed. Other opportunities remain unknown.
