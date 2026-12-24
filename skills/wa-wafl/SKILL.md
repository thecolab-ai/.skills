---
name: wa-wafl
description: "Look up Western Australia WAFL and WAFLW fixtures, venues, start times and byes in the default round for each competition on the WAFL fixtures page. Includes Colts, Reserves and Rogers Cup where listed. No season archive, live scores or tickets."
license: MIT
metadata:
  thecolab.category: "sport"
  thecolab.source_owner: "West Australian Football League"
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
  thecolab.source_url: "https://wafl.com.au/fixtures-and-results"
  thecolab.allowed_domains: "wafl.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WAFL fixtures and byes

Read the [WAFL fixtures page](https://wafl.com.au/fixtures-and-results) once with Python 3.10+ and network access. Run from this directory.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --competition league
python3 scripts/cli.py --competition waflw --club "Swan Districts" --json
```

- Use the exact club name, case insensitive, on either side. Use competition identifiers from `meta.listed_by_competition`, such as `league` (WAFL), `waflw`, `reserves`, `colts` or `rogers-cup`. For another round or season use the website. A filter may have no match as the page changes.
- Quote the season, selected round, teams, venue and Perth time (AWST, UTC+8), plus source URL and retrieval time. The page can show a past round, different rounds by competition or next season. No update time is given. Some 2027 Round 1 dates and times differ from launch articles. This lookup follows the fixture page. See [source notes](references/source-notes.md).
- A bye names the resting club. Null fields mean unknown or inapplicable. For completed games only, Q4 points are the published fourth-quarter totals. Extra time is outside scope. An incomplete flag does not confirm a future game.
- Counts include byes. A competition with zero displayed rows has unknown coverage. If `meta.partial` is true, report the skipped rows. Never infer that a missing club has a bye.
- No open reuse licence found on the [fixtures page](https://wafl.com.au/fixtures-and-results). The site links a [privacy policy](https://wafl.com.au/privacy-policy). Cite the West Australian Football League. No commercial reuse rights assumed.

The JSON envelope uses `scripts/provenance.py`. Check with `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.
