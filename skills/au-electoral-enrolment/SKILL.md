---
name: au-electoral-enrolment
description: "Look up Australia’s monthly federal electoral enrolment by division or state and territory. Get the latest or a selected month's AEC gazetted elector counts, state averages and national total. Excludes personal enrolment checks, eligibility rates, boundaries and votes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Australian Electoral Commission"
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
  thecolab.source_url: "https://www.aec.gov.au/Enrolling_to_vote/Enrolment_stats/gazetted/index.htm"
  thecolab.allowed_domains: "www.aec.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Federal electoral enrolment

Run from the repository root. Some cloud servers receive HTTP 404 from
this site. Use a home connection if that happens.

```bash
python3 skills/au-electoral-enrolment/scripts/cli.py --json
python3 skills/au-electoral-enrolment/scripts/cli.py --state NSW --search "Eden Monaro"
python3 skills/au-electoral-enrolment/scripts/cli.py --month 2026-10 --state "Northern Territory" --json
```

Omit `--month` for the latest gazette. Use YYYY-MM for a month linked
from the AEC index or its year archives. Older formats may be unsupported.
Omit both division and state filters to list every federal division.
Use full state and territory names or NSW, VIC, QLD, WA, SA, TAS, ACT and NT. Search matches a
substring of the division name, ignoring case and treating hyphens
as spaces. The JSON state summaries and national total cover the entire
gazette even when division results are filtered.

Report the as-at date, page update date, source URL and UTC retrieval
time. These are counts of enrolled electors. The signed percentage is
the published deviation from average divisional enrolment in that state
or territory. It does not measure turnout or change over time.

Quote the number of matches and readable divisions. Report partial
results with the skipped rows and warnings. Treat missing summaries
as unknown. See [source notes](references/source-notes.md).

[Australian Electoral Commission copyright](https://www.aec.gov.au/footer/Copyright.htm)
specifies © Commonwealth of Australia 2017, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
unless otherwise noted. Exclusions include the Coat of Arms, AEC logos,
maps and third-party material. Attribute the AEC and note the selection
and reformatting of fields. Do not imply endorsement.
