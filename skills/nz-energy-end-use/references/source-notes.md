# Source notes

- Primary owner: Energy Efficiency and Conservation Authority (EECA)
- Primary source: https://www.eeca.govt.nz/insights/data-tools/energy-end-use-database/
- Data licence: "Creative Commons Attribution 4.0 New Zealand License", stated on that page
- Declared outbound hosts: www.eeca.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## How it is read

1. GET the database page. It holds one link to `EEUD-Data-<first year>-<last year>.csv`. The name changes with each release, so it is found, not built.
2. The first release note gives the edition and its date ("Version 1.5", "Released on 18 June 2026"). If the wording changes, both are null and the data still comes back.
3. GET the CSV (about 760 KB, served as `application/octet-stream`). It is UTF-8 with 12 columns. Dates are `DD/MM/YYYY`, and rows are not in date order.

Verified 2026-12-30: 3,702 rows, 2017 to 2024, 41 sector labels (one of them `NULL`), 12 fuels, no repeated keys, none unreadable.

## Traps

- The word `NULL` appears in the label columns and also in the value column. It marks figures EECA leaves out. `0` appears too and is a real zero.
- Several labels end in stray spaces. They are trimmed.
- "Heat Pump (for Heating)" and "Heat Pump (for Cooling)" are separate technologies.
- `anzsic` holds EECA's own code text, such as `F-H, I52-I53, J-S`.
- EECA apportions MBIE's yearly energy balances with its own data on equipment and travel. The [methodology](https://www.eeca.govt.nz/assets/EECA-Resources/Research-papers-guides/EECA-EEUD-Methodology-May-2024.pdf) explains it. Some splits look surprising, such as more electricity in light commercial than in light passenger battery vehicles in 2024. They are returned as published.
- EECA "may hold provisional updated data" that is not in the file.

robots.txt (checked 2026-12-30) allows both addresses. No terms against automated reading were found.
