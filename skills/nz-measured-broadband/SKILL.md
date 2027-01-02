---
name: nz-measured-broadband
description: "Real home broadband speeds measured in New Zealand, not advertised ones: average download, upload and latency by plan type (Fibre 100, Fibre 500, Fibre Max, Starlink or other LEO satellite, 4G fixed wireless, VDSL), all day and at busy evening times, by provider for Fibre 500 and Fibre Max (Spark, One NZ, 2degrees, Mercury, Sky), and lag on Zoom, Teams and Google Meet. From the Commerce Commission's quarterly Measuring Broadband New Zealand reports. Use for 'how fast is Starlink really', 'is Fibre 500 slower at night', 'which provider has the lowest latency'. Not a speed test, not your address, plan prices or outages."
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
  thecolab.source_url: "https://www.comcom.govt.nz/regulated-industries/telecommunications/monitoring-the-telecommunications-market/monitoring-new-zealands-broadband/reports-from-measuring-broadband-new-zealand/"
  thecolab.allowed_domains: "www.comcom.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ measured broadband

What broadband plans really deliver in New Zealand homes. Volunteers have a test box on their router; the Commerce
Commission publishes the averages four times a year. No key. Standard library only.

```bash
python3 skills/nz-measured-broadband/scripts/cli.py plans
python3 skills/nz-measured-broadband/scripts/cli.py plans --plan Starlink --time peak --json
python3 skills/nz-measured-broadband/scripts/cli.py plans --plan "Fibre 500" --report 27
python3 skills/nz-measured-broadband/scripts/cli.py providers --plan "Fibre Max"
python3 skills/nz-measured-broadband/scripts/cli.py providers --provider "One NZ" --json
python3 skills/nz-measured-broadband/scripts/cli.py video --service Zoom
python3 skills/nz-measured-broadband/scripts/cli.py reports
```

The newest report is used unless `--report` gives a number. Reports 19 (April 2024) and later can be read.

## Reading the answer

- `download_mbps` and `upload_mbps`: average megabits per second. `latency_ms`: average delay in milliseconds, lower is better.
- `time`: `peak` is 7pm to 11pm Monday to Friday; `all day` is every hour.
- `homes_tested` is the number of test boxes behind the average. Under 30 is rough, and the answer warns. Do not rank
  providers on a gap of a few Mbps.
- `LEO Satellite` is Starlink, the only low-orbit satellite service in the tests. The plan names follow Starlink's own.
- `area`: `Fibre Areas` have fibre in the street, `Non-Fibre Areas` do not, and `All Areas` has both.
- `WISP Fixed Wireless` and `5G Fixed Wireless` have a number of homes but no overall speed. The report says too few
  boxes were on each plan. Its pages have results for one provider only.
- `providers` covers the fibre plans and brands with enough boxes. A brand that is missing was not measured well enough.
  `2degrees & Slingshot` were tested together: do not split them.
- `latest_data` is the last day of testing. Tests run for about a month, two to three months before publication.

## Comparing reports

Plans change between reports: Fibre 500 was Fibre 300 before mid-2025, and Starlink's tiers have been renamed. The
way tests are assigned changes too. Report 29 (October 2026) says its new Starlink figures reflect a better check of
the sample, not a change in the network. Report 24 (June 2025) measured latency in another way.

## Limits

- Fixed-line, fixed wireless and satellite only. No mobile phone tests, no results by town or address, no prices.
- Charts, streaming, gaming and web page results are in the PDF only: open `source_url`.
- Check whether an address can get fibre with `comcom-connectivity-map`; wholesale fibre faults are in
  `nz-fibre-performance`.
- The programme's [code of conduct](https://www.comcom.govt.nz/assets/pdf_file/0026/334871/Measuring-Broadband-NZ-Code-of-Conduct-October-2023.pdf)
  asks users not to misrepresent the data or use it in misleading advertising.
- [CC BY 4.0](https://www.comcom.govt.nz/using-our-website/copyright/) excludes identified third-party material. Credit the Commerce Commission and give the report's number.

Exit codes: 2 unknown plan, provider or report, 4 blocked, 5 source down, 6 report changed.
See [references/source-notes.md](references/source-notes.md). Check with
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
