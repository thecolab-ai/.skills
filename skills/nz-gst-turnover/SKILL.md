---
name: nz-gst-turnover
description: "How many New Zealand businesses file GST returns in each turnover band, and how much net GST each band pays Inland Revenue, for each year ended March since 2001. Use for questions such as how many GST filers turn over $1 to $60,000 or more than $100 million, how much GST Inland Revenue collects, or how many filers there are. National only. Not for one business's GST number or registration, working out GST on a price, GST on imports taken by Customs, or an industry or region."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Inland Revenue"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.ird.govt.nz/about-us/tax-statistics/revenue-refunds/net-inland-revenue-gst-statistics/net-inland-revenue-gst-statistics-datasets"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ GST filers by turnover

Yearly numbers of GST filers and net GST by turnover band, from Inland Revenue's
GST statistics workbook. Python standard library only; no key.

```bash
python3 skills/nz-gst-turnover/scripts/cli.py filers --json
python3 skills/nz-gst-turnover/scripts/cli.py filers --band "1 to 60000" --from 2016 --json
python3 skills/nz-gst-turnover/scripts/cli.py gst --json
python3 skills/nz-gst-turnover/scripts/cli.py gst --band total --from 2001 --json
```

- `filers` gives the number of GST filers; `gst` gives net GST in millions of
  dollars (`NZD million`).
- `--band` takes a band by its limits (`"1 to 60000"`, `"over 100000000"`), or
  `zero` or `total`. Leave it out for every band. An unknown band is an error that
  lists them; the bands are fixed and cannot be split.
- A year is the year ended 31 March: 2026 is April 2025 to March 2026. Default is
  the latest; use `--year`, or `--from` and `--to`.

## Read the figures correctly

- **Turnover is gross sales including GST**, added up from the year's returns. It
  is not profit.
- **Negative net GST is real.** The band was paid back more than it paid, as
  filers with no sales or low sales often are. Do not drop the minus sign.
- Net GST here is Inland Revenue's only. GST that Customs takes on imports is not
  in it, so it is not all the GST in the country.
- Filers are not the same as businesses: they are those registered and filing.
- The GST rate rose from 12.5 to 15 percent on 1 October 2010.
- Bands are not adjusted for inflation, so filers move up over time.
- Inland Revenue revises recent years with each release; `meta.notes` says which of
  the years in the answer were revised.

## Answers

JSON is `{meta, results}`. `meta` has the page and file address, the date the
file was last changed (`released`), the end date of the data, the retrieval time
(UTC), the licence and `warnings`. `file_confirmed: false` with a warning means
the page could not be read and the known file was used. `partial: true` with
`skipped` means odd cells were left out. A year that is not published is an error
(exit 2).

Each run makes two requests.

Credit Inland Revenue in writing (CC BY 4.0). Follow its
[attribution guidance for original and adapted statistics](https://www.ird.govt.nz/about-us/tax-statistics/licensing).
See
[references/source-notes.md](references/source-notes.md) for the source and its
limits. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py`.
