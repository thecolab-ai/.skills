# Childhood immunisation quarterly data

- Source: https://www.healthnz.govt.nz/about-us/health-data/data-sets-and-collections/immunisation-data-and-statistics/immunisation-coverage
- Authentication: none
- Last verified: 2026-12-23

One GET for the index and one for the first quarterly XLSX on
static.info.content.health.nz. Check its dates against the three-month
heading. The quarter end is latest_data. The workbook has its own
extraction date. The Ethnicity sheet carries counts and published
fractions for the national total, four regions and 20 districts.
No paging. Parse cached values only. Keep primary and secondary
suppression. No subgroup totals are reconstructed.

Fixture rows from [the September 2026 workbook](https://static.info.content.health.nz/docs/about-us/health-data/Immunisation/Quarterly_childhood_immunisation-coverage-Q1-2026-27.xlsx),
trimmed to two age bands and three areas, shared strings expanded.
© Health NZ or Crown, CC BY 4.0 with exclusions.

If a count or rate is missing or invalid, that group and milestone has null measures and null suppression status. Warnings name affected groups across the workbook and `meta.partial` is true.

Health NZ’s robots.txt disallows automated access to the report index. Check permission before use.
