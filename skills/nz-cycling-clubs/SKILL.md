---
name: nz-cycling-clubs
description: "Find New Zealand cycling clubs in Cycling New Zealand’s 2027 affiliated MTB and RTX directories. Search mountain bike, road, track and cyclocross club listings by region or name and get published club links. No membership, fees or ride schedules."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Cycling New Zealand"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.cyclingnewzealand.nz/clubs-and-licences/"
  thecolab.allowed_domains: "www.cyclingnewzealand.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Cycling New Zealand clubs

Use `scripts/cli.py` for one 2027 directory at a time. Choose
[MTB](https://www.cyclingnewzealand.nz/2027-mtb-clubs/) for mountain biking
or [RTX](https://www.cyclingnewzealand.nz/2027-rtx-clubs/) for road,
track and cyclocross.

```bash
python3 skills/nz-cycling-clubs/scripts/cli.py mtb --region Auckland --json
python3 skills/nz-cycling-clubs/scripts/cli.py rtx --name Whangarei
python3 skills/nz-cycling-clubs/scripts/cli.py rtx --region Nationwide --json
```

- Omit filters to list all cards. Combine name and region substrings to narrow
  results. Search ignores case and macrons. Check the returned heading.
  For example, Canterbury also matches Mid-South Canterbury. Nationwide
  is a separate heading. Some regions are combined in only one directory.
- Quote the club name, discipline, region and edition. `latest_data` is the
  2027 affiliation year. The source gives no update date. Retrieval is UTC.
  The listed count covers one unpaged directory. Missing entries cannot
  establish a club's status. A null club link means none was supplied.
- Cycling New Zealand displays a copyright notice on the linked directories.
  No open licence or commercial reuse grant was found there. Credit the
  source and link to it. Do not assume permission to republish the directory.

See [source notes](references/source-notes.md) for parsing and error handling.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for live
checks. JSON output uses `scripts/provenance.py`.
