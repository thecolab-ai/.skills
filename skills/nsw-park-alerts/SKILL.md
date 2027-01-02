---
name: nsw-park-alerts
description: "Look up New South Wales, Australia national park alerts by park, campground or attraction. Read listed closures, park fire bans, warnings, notices and effective times. Excludes real-time fire tracking, bookings and access advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "NSW National Parks and Wildlife Service"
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
  thecolab.source_url: "https://www.nationalparks.nsw.gov.au/alerts/alerts-list"
  thecolab.allowed_domains: "www.nationalparks.nsw.gov.au,api-prd.nswparks.cloud"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW park alerts

Personal, non-commercial use only. Run from this skill directory.

```bash
python3 scripts/cli.py --place Kosciuszko --kind Closure --limit 2
python3 scripts/cli.py --place campground --limit 1 --json
```

Search the visible words in the NPWS location field by case-insensitive
substring. Verify the whole place name and scope in each result. A search
for Royal National Park also finds Mount Royal National Park. Notices that
omit a place name or list only a nearby attraction can be missed. This
is a text search, with no geographic inference.

- Optional `--kind` matches a full type such as Closure, Notice, NPWS fire
  ban, Bushfire or Safety warning. Omit both filters to read across NSW.
  Results are newest edits first, limited to 5 by default (1–100).
- Report the match count, any truncation, emergency flag, signage delay and
  the full published location and timing qualifiers. A reference to a park
  may apply to one facility or an exception. Use absolute dates in
  `AlertTimeText` over relative titles. Preserve estimates and review dates.
- Times are shown as published. NSW generally observes AEST/AEDT, with
  regional exceptions. Modification timestamps have no explicit offset.
  Retrieval is UTC. Active and Upcoming are source labels.
- This is an extract. Consult the [full notices](https://www.nationalparks.nsw.gov.au/alerts/alerts-list)
  for maps, details and exceptions. Never infer access or safety from a
  result or absence of matches. This is unsuitable for emergency monitoring.

[Site terms](https://www.nationalparks.nsw.gov.au/terms-of-use) limit use
to personal, non-commercial purposes. © State of New South Wales and
Department of Climate Change, Energy, the Environment and Water.
[Copyright](https://www.nationalparks.nsw.gov.au/copyright-disclaimer)
generally licences department content under CC BY 4.0 with exceptions
including logos and third-party material. Results are filtered extracts.

See [source notes](references/source-notes.md) for dates, checks and tests.
