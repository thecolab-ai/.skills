---
name: nz-game-development-rebate
description: "Look up which New Zealand game studios received the Game Development Sector Rebate (GDSR) each year since 2024, the published dollar band, yearly totals, the 20 percent rebate rules and registration and application dates. Individual payments are only published as bands, two years later. No eligibility checks, rebate calculations or company details."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "NZ On Air"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.nzonair.govt.nz/funding/game-development-sector-rebate-scheme-gdsr/gdsr-recipients/"
  thecolab.allowed_domains: "www.nzonair.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Game Development Sector Rebate (GDSR)

Run from this skill's folder. Python 3 standard library, no key.

```bash
python3 scripts/cli.py recipients --year 2026 --json
python3 scripts/cli.py recipients --studio "Grinding Gear"
python3 scripts/cli.py totals --json
python3 scripts/cli.py scheme --json
```

- `recipients` lists the studios paid each year since 2024, with the dollar band where it is published. Filter with `--year` and `--studio` (start of words in the name).
- `totals` finds NZ On Air's yearly announcements and quotes the sentences that give the amount paid out and the number of studios. It makes about 8 requests.
- `scheme` gives the rebate's published rules, the guidelines link, and registration and application dates in New Zealand time.

## Reading the answer

- `band_nzd` is a range in New Zealand dollars, exactly as published, for example `$2.5m-$3m`. It is null when the amount is not public. NZ On Air publishes bands two years after payment, so newer years have names only.
- Never work out a studio's payment from a total, a band or the $3 million cap.
- Years are rebate rounds. The spending they cover is the year to 31 March before it.
- Studio names change between years, for example "Runaway Play" and "Runaway", or "Geo AR" and "Geo AR Games". Search one word, and do not call a studio new because its name differs.
- The 2024 list has 33 studios while the 2024 announcement says 32 plus a pilot phase. Quote each with its source.
- An empty `--studio` search exits 0 with a note. When `meta.partial` is true, name what is in `meta.skipped`.
- The recipients and scheme pages show no update date. `meta.latest_data` is the newest rebate year on the list, or the newest announcement date for `totals`.
- Exit codes: 2 unknown year, 4 blocked, 5 site down, 6 page changed.

NZ On Air runs the rebate. The Ministry of Business, Innovation and Employment sets the policy. For content funding use `nz-on-air-funding`.

Credit "© NZ On Air" with the source link. Its [terms](https://www.nzonair.govt.nz/copyright-and-terms-use/) allow free, accurate reproduction.

See [source notes](references/source-notes.md) for page details. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (two live answers).
