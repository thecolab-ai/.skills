---
name: nz-gas-network-reliability
description: "How reliable and safe New Zealand's piped natural gas networks are, by company, region and year since 2013: planned and unplanned gas supply interruptions, outages affecting more than 5 customers, digging damage, public reports of gas leaks per 1,000 km, how fast crews reached emergencies, and calls answered in 30 seconds. Covers Powerco, Vector, GasNet and Firstgas distribution, plus Firstgas high-pressure transmission. Commerce Commission disclosures. Use for 'how often does the gas go off in Wellington', 'how quickly does Powerco respond to gas emergencies in Taranaki', 'gas leaks in the Hutt Valley'. Not for an outage or leak now, bottled LPG, gas prices or gas supply forecasts."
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
  thecolab.source_url: "https://www.comcom.govt.nz/regulated-industries/gas-pipelines/gas-pipelines-performance-and-data/information-disclosed-by-gas-pipeline-businesses/"
  thecolab.allowed_domains: "www.comcom.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ gas network reliability

What the piped gas networks told the Commerce Commission about interruptions, leaks and emergency
response, by year since 2013. No key. Standard library only.

```bash
python3 skills/nz-gas-network-reliability/scripts/cli.py interruptions
python3 skills/nz-gas-network-reliability/scripts/cli.py interruptions --company Powerco --all-years --json
python3 skills/nz-gas-network-reliability/scripts/cli.py outages --region Manawatu
python3 skills/nz-gas-network-reliability/scripts/cli.py emergencies --region Taranaki --all-years
python3 skills/nz-gas-network-reliability/scripts/cli.py leaks --region "Hutt Valley"
python3 skills/nz-gas-network-reliability/scripts/cli.py service --year 2024
python3 skills/nz-gas-network-reliability/scripts/cli.py transmission --json
```

Without `--year` or `--all-years`, each company's newest year is given.

**Smell gas now? Call 111 from outside. This skill holds yearly figures only.**

## Companies and regions

| Company | Regions it reports | Year ends |
|---|---|---|
| Powerco | Wellington; Hutt Valley and Porirua; Taranaki; Manawatu & Horowhenua; Hawke's Bay | 30 September |
| Vector Distribution | Auckland, as one network | 30 June |
| GasNet | Whanganui, Marton, Bulls, Flockhouse, Waitotara, as one | 30 June |
| First Gas Distribution (Firstgas) | the rest of its North Island networks, as one | 30 September |

Region names changed over the years. If a name is not used in the year asked for, the answer is empty and the
warning lists the names that are.

## Reading the answer

- **Interruptions, outages and emergencies are different counts.** An interruption can be one customer, often planned
  meter or pipe work. An outage event is unplanned and hits more than 5 connections. An emergency needs the
  emergency services, an evacuation or an outage of that size.
- `total` in `interruptions` includes the planned ones. For "how often did it fail" use the unplanned fields.
- Leak rates are per 1,000 km of pipe, not counts. "Public reported" escapes were reported by people and confirmed.
- Some rows label “Number of emergencies” as hours. The skill treats it as a count and uses the separate response time in hours.
- Small numbers move shares a lot: Taranaki's 83 percent within an hour in 2025 is 5 of 6 emergencies.
- A blank is a figure the source does not give or that makes no sense, such as a response time in a year without
  emergencies.
- `transmission` is the high-pressure network. The few events the company lists have hours and its own wording.
- `period_start` and `period_end` are in every JSON row; the source leaves them blank for transmission before 2025.
- The figures come out about a year after the year ends. Say which year they cover.

## Limits

- SAIDI, SAIFI and CAIDI are not returned: the source gives no unit for them and early years do not match later ones.
- Compressor use and half-network splits are left out. The splits repeat what the whole-company rows count.
- Not for outages now, gas prices, or gas supply and storage: for those see `nz-gas-market`.
- [CC BY 4.0](https://www.comcom.govt.nz/using-our-website/copyright/) excludes identified third-party material. Credit the Commerce Commission and the gas company.

Exit codes: 2 unknown company, region or year, 4 blocked, 5 source down, 6 source changed.
See [references/source-notes.md](references/source-notes.md). Check with
`scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
