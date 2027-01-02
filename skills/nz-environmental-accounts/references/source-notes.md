# Source notes

- Primary owner: Stats NZ
- Primary source: https://www.stats.govt.nz/information-releases/environmental-economic-accounts-data-to-2024/
- Data licence: CC BY 4.0
- Declared outbound hosts: www.stats.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

## Release and files

The release page is `/information-releases/environmental-economic-accounts-data-to-<year>/`. Data to March 2024 came out on 5 March 2026 and Stats NZ schedules data to 2025 for March 2027. From March each year the CLI tries the newer address first. If that is not out, it uses the older one and says so in a note.

The page data (`#pageViewData`) lists the files. The CLI takes one CSV per run:

| Account | File name starts | Rows in the 2026 release |
|---|---|---|
| expenditure | `environmental-protection-expenditure-account` | 608 |
| tax | `environmental-tax-account` | 1,292 |
| marine | `marine-economy-account` | 858 |
| energy | `renewable-energy-stock-account` | 900 |

All 3,658 rows were read on 30 December 2026 with none skipped. The totals match the release's key facts: $6.0 billion environmental tax, $3.1 billion protection spending on a consumption basis, $5.2 billion marine GDP and 37,923 marine earners.

## Units and names

Each file has its own label columns, then `units,magnitude,source,data_value,flag`. There is no series reference, so the CLI joins the label columns into one name.

- "Proportion" is a percentage. In the spending file it is the share of that sector's total spending of the same kind. Local wastewater is 1,231 of 10,094, which is 12.2%.
- In the energy file "Number, Percent" is the share of all electricity generation, or of all resource rent.
- "Prices, Number, Average" (Electricity Authority) has no stated unit. The CLI says so and does not supply one.
- Flags are shown as F final, P provisional and R revised. The 2024 tax rows carry no flag.
- Blank values are 2007 opening stocks and 2007 to 2008 marine services and tourism GDP.

## Terms

Stats NZ content is CC BY 4.0 unless stated otherwise. robots.txt asks for `Crawl-delay: 10`, which the CLI keeps. Nothing is cached.
