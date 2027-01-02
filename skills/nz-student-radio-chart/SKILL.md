---
name: nz-student-radio-chart
description: "Look up New Zealand Student Radio Network Top 10 tracks and station Hit Picks for the published week. Check the chart date and older snapshots. No national sales rankings, historical archive or live airplay."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Student Radio Network"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://s3.ap-southeast-2.amazonaws.com/srn.nz/srn-top10.json"
  thecolab.allowed_domains: "s3.ap-southeast-2.amazonaws.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Student Radio Network Top 10

Read the dated [SRN chart](https://srn.nz/) for New Zealand student radio.
Quote the week ending date and warning with each answer. This is a single
published snapshot and can be several weeks old, especially over holidays.

```sh
python3 skills/nz-student-radio-chart/scripts/cli.py top10 --json
python3 skills/nz-student-radio-chart/scripts/cli.py picks
python3 skills/nz-student-radio-chart/scripts/cli.py picks --query RDU --json
```

- `top10` returns positions 1 through 10. `picks` returns one unranked Hit Pick per station. Read each listing separately.
- Both accept `--json` and `--query`, a case-insensitive substring in the artist, track or, for picks, station. Accents, quote styles and dashes are normalised. Full station names can omit spaces or add them. Artist and track searches accept “and” for “&” between words.
- `total` counts listing slots before filtering, including any omissions. Report `skipped_count` and `skipped` for partial listings. Ranks retain their published numbers. The feed has no pagination.
- `latest_data` is the chart's Sunday ending date. A chart can be submitted before Sunday. `submitted_label` has no stated time zone. `retrieved_at` is UTC and `as_of_nz` is the NZ calendar day. `stale` is true seven or more days after the Sunday. Even a recent chart cannot confirm today's rankings.
- Credit the Student Radio Network and link to its chart. [SRN](https://srn.nz/) displays a copyright symbol. No open licence or commercial reuse terms were identified. No music or audio is included.

See [source notes](references/source-notes.md).

The S3 host returned HTTP 403 for robots.txt, so its crawler rules could not be verified.
