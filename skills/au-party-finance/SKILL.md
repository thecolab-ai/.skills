---
name: au-party-finance
description: "Look up Australian political party and branch annual returns by financial year in the AEC Transparency Register. Reports receipts, payments, debts and discretionary benefits in AUD. Excludes individual donors, election campaign spending and group totals."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Australian Electoral Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://transparency.aec.gov.au/Download"
  thecolab.allowed_domains: "transparency.aec.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian political party annual returns

Use Python 3.10+ and public network access to read the Australian Electoral
Commission's [annual data download](https://transparency.aec.gov.au/Download).

```bash
python3 skills/au-party-finance/scripts/cli.py 2024-25 --name "Australian Greens" --json
python3 skills/au-party-finance/scripts/cli.py 2024-25 --name "Australian Labor Party (ALP)"
python3 skills/au-party-finance/scripts/cli.py 1999-2000 --group "The Greens" --json
```

Choose the financial year starting 1 July and ending 30 June. Either
two or four digits work for the second year. Dashes and a slash are accepted. With no filters, return all
published party rows for that year. Use case-insensitive name text and
an exact, case-insensitive party group as needed. A missing group is null.
`meta.party_groups` lists the published group names for the selected year.
Name and group matching ignore accents and quotes and treat dashes as spaces.

Report each party or branch separately in Australian dollars. Retain the
published name and financial year. Total receipts can include other income.
Do not describe them as donations or payments as campaign spending.
Repeated names can occur in the same year, even with identical amounts.
Keep the CSV row numbers for reference within this download. Do not
combine those records. A printed zero reflects the export only.

The ZIP has no independent filing count or release timestamp. Returns may
be outstanding or amended. Missing filings are unknown. JSON includes the
source, UTC retrieval time, year boundaries, latest year end, file rows,
year total and number returned. The full file is scanned without paging.
If rows are unreadable, report `skipped_count` and `skipped`. Year and duplicate
counts then cover verified rows only. A miss in a partial file exits 6.
Unknown years, filters or absent names in a populated file exit 2, access refusals 4, network
failures 5 and invalid downloads 6. See [source notes](references/source-notes.md).

Credit the Australian Electoral Commission, © Commonwealth of Australia
2017. Its [copyright notice](https://www.aec.gov.au/footer/Copyright.htm)
applies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless
otherwise noted. Exclusions include AEC logos and maps, the Commonwealth
Coat of Arms and third-party material. Identify selection and reformatting,
check third-party rights before reuse and avoid implying endorsement.

A complete archive with only the expected CSV header exits 0. Filing status and year coverage remain unknown. A filter that misses in a populated file still exits 2.
