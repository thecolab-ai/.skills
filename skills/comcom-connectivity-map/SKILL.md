---
name: comcom-connectivity-map
description: "New Zealand broadband and mobile numbers from the Commerce Commission: how many homes use fibre, copper, fixed wireless or satellite (Starlink-type) broadband, 3G/4G/5G coverage share, mobile subscribers and data use by year since 2006. Also the Telecommunications Connectivity Map: coverage date, named telecoms providers, monitoring report links and caveats for rural broadband research. National totals only; it does not check an address, compare plans or test speeds."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Commerce Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.comcom.govt.nz"
  thecolab.allowed_domains: "comcom.emtel.co.nz,www.comcom.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ComCom Connectivity Map

## Goal

Return the Commerce Commission's national broadband and mobile numbers, and inspect
its public Telecommunications Connectivity Map sources, with a standard-library,
keyless CLI. The skill reports what can be fetched
directly, what is only available as a linked PDF/workbook, and when a source is
blocked rather than dead.

## Use This When

- A user asks about rural broadband coverage, fixed wireless coverage, or
  provider-supplied connectivity-map data in New Zealand.
- A For Good workflow needs repeatable source metadata for ComCom
  Telecommunications Connectivity Map research.
- A user asks how many people use fibre, copper, fixed wireless or satellite
  broadband, how that has changed, or how far 5G reaches.
- You need the annual telecommunications monitoring report years and source
  URLs.
- You need the names of the telecoms companies that report to ComCom.
- You need to distinguish public coverage-map evidence from practical
  availability or orderability at a specific address.

## Do Not Use This For

- General ComCom case/news/report search; use `nz-comcom`.
- Broadband performance testing; use ComCom Measuring Broadband New Zealand
  sources through a more specific workflow.
- Address-level service checks, private provider APIs, orderability decisions,
  login portals, or attempts to bypass CAPTCHA/request-auth blocks.
- PDF text/table extraction. The CLI links annual report PDFs but does not parse
  their tables.

## Workflow

1. Run `scripts/cli.py list-years --json` to discover annual monitoring report
   years and source URLs.
2. Run `coverage-summary --year YYYY --json` for map metadata, the current
   coverage-date statement, methodology caveats, and the matching annual report
   link when available.
3. Run `providers --year YYYY --json` to fetch the public provider-list workbook
   metadata and preview rows.
4. Run `layer-metadata --year YYYY --json` to report public GIS/map layer URLs
   directly discoverable from the ComCom page, or a `not_discovered` state when
   the page only exposes the embedded map.
5. Run `series --topic satellite --json` for yearly national numbers. Topics:
   `broadband` (default), `fibre`, `copper`, `wireless`, `satellite`, `cable`,
   `mobile`, `3g`, `4g`, `5g`, `data`. Use `--search TEXT` or `--code A-S14` for
   any other series in the workbook, and `--from 2020` to start at the year ending June 2020 (2019/20).
6. If JSON returns `blocked_by_upstream`, report that as bot/Incapsula-style
   blocking. If it returns `dead_link`, treat that separately as a broken source.

## CLI

```bash
python3 skills/comcom-connectivity-map/scripts/cli.py list-years --json
python3 skills/comcom-connectivity-map/scripts/cli.py coverage-summary --year 2025 --json
python3 skills/comcom-connectivity-map/scripts/cli.py providers --year 2025 --limit 25 --json
python3 skills/comcom-connectivity-map/scripts/cli.py layer-metadata --year 2025 --json
python3 skills/comcom-connectivity-map/scripts/cli.py series --topic satellite --from 2020 --json
python3 skills/comcom-connectivity-map/scripts/cli.py series --search eSIM
```

## Output Notes

- `fetch_method` is `direct_http` when the public ComCom page or workbook was
  fetched without a browser or API key.
- `coverage_date` comes from ComCom's page text, not from private provider
  systems.
- `provider_list` is ComCom's workbook link. On 22 December 2026 the page still
  linked a file that ComCom's server no longer had. `providers` then returns
  `status: partial` with the companies named as respondents in ComCom's annual
  questionnaire (`provider_source: questionnaire_respondents`). That is a
  different list: a name missing from it is not proof the company is off the map.
- `series` years end 30 June and counts are as at 30 June. A null `value` always
  has a `missing_reason`, either the source's own word (`Confidential`) or not
  published. Definitions change between years, so pass on `notes`.
- `complete` is false when a series has a gap between its figures (or, with `--from`, before its first one), no figure for the workbook's latest year, or none at all in the years asked
  for. `warnings` names each one with the source's reason, and `latest_data` is the last year that has a figure.
- Coverage, speed and data-cap shares are 0 to 1, not percentages. Always read `unit`: the workbook has no unit
  column, so it comes from the name, definition and number format, and says `not stated` when they don't tell.
  `unit_note` appears when the definition and the number format disagree.
- Licence: CC BY 4.0 unless ComCom says otherwise on an item
  (<https://www.comcom.govt.nz/using-our-website/copyright/>). Attribute to the
  Commerce Commission.
- `layer-metadata` only reports URLs visible from public page HTML. If none are
  present, it returns `status: not_discovered` rather than guessing.
- Source details and caveats are in `references/source-notes.md`.

## Resources

- CLI entrypoint: `scripts/cli.py`
- Smoke test: `scripts/smoke_test.py`
- Source notes: `references/source-notes.md`
