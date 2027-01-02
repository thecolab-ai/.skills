---
name: au-nz-netball-rankings
description: "Look up World Netball rankings for Australia, New Zealand and other ranked teams, including matches played, weighted matches, points, ratings and match cutoff. Personal extracts with credit only. No fixtures or projections."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz,au"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "World Netball"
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
  thecolab.source_url: "https://netball.sport/events-and-results/world-rankings-hub/current-world-rankings/"
  thecolab.allowed_domains: "netball.sport"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# World Netball rankings

Use the [current world rankings](https://netball.sport/events-and-results/world-rankings-hub/current-world-rankings/)
for senior international teams. The default compares Australia and New Zealand.
Use the team's exact table name, ignoring case and repeated spaces, to select one team.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --team "New Zealand" --json
python3 scripts/cli.py --team Australia
```

Include the source URL, World Netball credit, match cutoff and retrieval time
(both UTC). Keep the published rank even if two teams have the same displayed
rating. World Netball rounds ratings to whole numbers. Report matches played,
weighted matches and points separately. The table excludes unranked teams.
No match does not imply a zero rating.

Give the returned and total row counts. If partial, mention any missing
teams and skipped row numbers. The lookup warns about match cutoffs over
120 days old. Later matches may be absent. See [source notes](references/source-notes.md).

© World Netball. The [terms of use](https://netball.sport/terms-of-use/)
allow personal extracts, require acknowledgement, prohibit modification of
downloaded copies and require a licence for commercial use. Keep the published
values intact. The code licence covers code only.
