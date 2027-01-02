# Source notes

- Primary owner: Stats NZ
- Primary source: https://www.stats.govt.nz/information-releases/
- Data licence: CC BY 4.0
- Declared outbound hosts: www.stats.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## Where the figures come from

1. The [filtered release list](https://www.stats.govt.nz/information-releases/?categoryFiltersID=139&dateFiltersID=379&filters=International%20travel%2CInformation%20releases) gives the newest 12 releases. Each stats.govt.nz page carries its own JSON in the `data-value` of `#pageViewData`.
2. The release page (`/information-releases/international-travel-<month>-<year>/`) lists its files under `PageBlocks[].BlockDocuments[]`.
3. The file `international-visitor-arrivals-to-new-zealand-<month>-<year>.xlsx` holds the tables. `scripts/statsnz.py` reads it with the standard library.

`--month` goes straight to step 2. Checked back to June 2019.

## Tables

Every sheet titled "Key characteristics of visitors" (Tables 5 and 6, then one pair per country or region) has a "New Zealand port" section. Row order and row count change between releases, so ports are matched by name. The five year columns, the title and the month are checked against the release page. `change` must equal the difference between the last two years, or the row is skipped and named.

Symbols such as `…` (not applicable) become `null`.

## Limits set by Stats NZ

- New Zealand port: "the New Zealand port where a passenger was processed by Customs".
- A port is listed from 500 arrivals in the latest period, or an average of 500 over the last two, with a minimum number of rows shown. In October 2026 Rotorua had a yearly row and no monthly row.
- Since November 2018 the port figures are full counts, not a sample.

## Terms

Stats NZ content is CC BY 4.0 unless stated otherwise. robots.txt asks for `Crawl-delay: 10` and excludes only `/admin` and `/Security`. The CLI waits ten seconds between its requests. Nothing is cached.
