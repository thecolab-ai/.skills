# Source notes

- Primary owner: Ministry of Education
- Primary source: https://www.educationcounts.govt.nz/statistics/international-students-in-new-zealand
- Data licence: Crown copyright, CC BY 4.0 with exclusions
- Declared outbound hosts: www.educationcounts.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Read the public listing and follow its single full-year XLSX link. The Region
sheet covers 2016–2025 as checked in December 2026. Verify the link against
its label, the sheet's year range, the requested year in each group and the
page modification date. Warn about releases over 640 days past year end to
allow for the following year's publication lag. This is a local freshness
guard. No release deadline is assumed.

The sheet has a block of years per provider. Label cells can span several
rows. Check the labels across the block before assigning any count. Return
one record per requested provider and region, including published totals.
There is no paging. Total counts the selected cells before skips. Blank or
unreadable counts are unknown. The source's Otago 2016 subsidiary and
overall counts conflict with its rounding note. Preserve published values
with a warning. Never infer suppressed counts or sum the columns.

The separate Citizenship sheet covers 2015–2025. Verify the year columns,
sector blocks and their closing all-students rows. Country selection varies
by sector and is based on 2023 counts. Keep both of the Ministry’s labels
for China under one query. The reduced citizenship fixture retains the
year headers and nine sector blocks. Both fixtures are from the same release.

Invalid filters exit 2, blocked requests 4, transport failures 5 and
unverifiable releases or empty results 6.

The regional fixture keeps the release link, date and 2024–2025 observations.
It compresses the year range and row numbers, retaining the group labels
and note boundary in a minimal XML workbook. Ministry of Education,
Crown copyright, [CC BY 4.0 with exclusions](https://www.educationcounts.govt.nz/site-info/privacy).
