# Source notes

- Primary owner: Immigration New Zealand
- Primary source: https://figure.nz/table/AbXsa5O2L8PtY53s
- Declared outbound hosts: figure.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## How the current edition is found

Each yearly edition gets a new address at Figure.NZ. The CLI reads the table search
(`https://figure.nz/search/?query=visa&types=t`), whose page carries its results as JSON, and
takes the table with this title and provider and the latest year:

| Table | Title at Figure.NZ (all 2016–2025) |
|---|---|
| `AbXsa5O2L8PtY53s` | Student visa applications by nationality |
| `Nf1vCCxCQRi31kNp` | Student visa applications by decision and visa substream |
| `5KbjuLDYasVXr29e` | Student visa applications by nationality and visa substream |
| `S1Zd9JdW5H1XF6K8` | Work visa applications, by decision and nationality |
| `WfunPSdC9w0jOeKq` | Work visa applications, by decision and visa substream |
| `0skldhncwjEiLuU9` | Work visa applications, by decision, visa substream and nationality |
| `eizPCMQqpM4h6lMr` | Work visa applications, by decision, visa substream and criteria |
| `Cr10C2Ut2VlAJWdS` | Residence visa applications, by decision, and nationality |
| `17TvcVe3y4byMvUB` | Residence visa applications, by decision, application stream, and application substream |
| `Mr5ttCwFkw4kyUdw` | Residence visa applications, by decision, application stream and nationality |

If the search cannot be read, or the title changes, the last edition checked by hand is used
(`slug` in `scripts/cli.py`) and `meta.warnings` says that it may not be the newest.

## Files

Ten tables of 80 to 14,416 rows, 24 KB to 1.5 MB.

- UTF-8 CSV with a byte order mark. Columns are matched by name; a missing one is exit 6.
- `/table/<id>/download` answers HTTP 503 when requests come within a few seconds of each other,
  and 200 some 20 seconds later (seen repeatedly on 30 December 2026).
- Copies are kept in `$XDG_CACHE_HOME/thecolab-nz-tables/figure.nz` (or `~/.cache/...`). A copy is
  used for 24 hours, and up to 30 days with a warning if a new download fails.

## Meaning

- Source: the Migration Data Explorer (`mbienz.shinyapps.io/migration_data_explorer`), datasets S1, W1
  and R1. The editions checked were released in January 2026.
- Every value in the files checked is a multiple of 3 (random rounding for privacy).
- Labels change over the years. "Talent (Accredited Employer)" is the older residence-track visa and
  "Accredited Employer" is the one that opened in 2022. Essential Skills ended when it opened.
- Residence decisions for 2022 and 2023 include the one-off 2021 Resident Visa.
- Nationalities use the names of Figure.NZ or of Immigration New Zealand: UK or United Kingdom, Vietnam or Viet Nam.
