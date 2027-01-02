---
name: nsw-emergency-departments
description: "Check how many patients NSW Health reports waiting after triage at a participating New South Wales emergency department in Australia. Look up one hospital by name. No time estimate, treatment advice or regional totals."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "health"
  thecolab.source_owner: "NSW Health"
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
  thecolab.source_url: "https://www.emergencywait.health.nsw.gov.au/"
  thecolab.allowed_domains: "www.emergencywait.health.nsw.gov.au,rted-web-external.citc.health.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW emergency department waiting counts

Use Python 3.10+ with Australia/Sydney time zone data. Run from this skill directory.

```sh
python3 scripts/cli.py "Westmead Hospital" --json
python3 scripts/cli.py "Royal Prince Alfred"
```

Pass at least three characters of a hospital name. An exact match wins over
other suggestions. Otherwise use a name that identifies a single online
hospital among NSW Health's suggestions. This lookup covers one department.
Use the published address, locality, postcode and phone to identify it when
available. Null fields mean unknown. Report any skipped records in the scope.

Report the number of people assessed by a triage nurse and waiting for
treatment, with the update time (Sydney time including daylight saving),
hospital name and source. Retrieval time is UTC. The count cannot predict
time to treatment or determine where to seek care.

Access can fail from cloud servers or outside Australia. Try an Australian
home connection. An outage notice, stale update or invalid count means the
current count is unknown. Report any stale count only as historical. Never report unknown as zero.

Source: [NSW Health ED waiting times](https://www.emergencywait.health.nsw.gov.au/).
© State of New South Wales (NSW Health). The [copyright notice](https://www.health.nsw.gov.au/Pages/copyright.aspx)
describes CC BY 4.0 with exceptions including logos and third-party material.
It also requests permission for uses beyond personal, in-house or
non-commercial use. Check permission for commercial reuse. The API does
not supply a separate licence.

See [source notes](references/source-notes.md) for count and freshness checks.

The public site returned 404 for robots.txt and the data host refused it with HTTP 403, so API crawler rules are unverified.

A verified empty listing exits 0. No hospital suggestions listed. Waiting counts are unknown.
