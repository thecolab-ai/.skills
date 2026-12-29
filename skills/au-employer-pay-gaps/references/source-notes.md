# WGEA pay gap appendix

- Source: https://www.wgea.gov.au/publications/employer-gender-pay-gaps-report
- Authentication: none
- Last verified: 2026-12-27
- Attribution: © Commonwealth of Australia, Workplace Gender Equality Agency

Use the publicly released spreadsheet linked on the report page. The
report analysis excludes some late reports and Commonwealth employers
that appear in the appendix. The annual reporting periods are labels,
without time zones. A report more than 15 calendar months behind UTC
triggers a local freshness warning.

The workbook uses annualised full-time equivalent pay. Base salary includes
penalty rates and shift and leave loadings. Total remuneration also
includes components such as superannuation, overtime and bonuses.

The gap columns are G–N for employers and D–K for corporate groups.
The next ten columns give the latest workforce and pay quartile figures.
The parser checks the percent and dollar formats separately. Industry
division and class come from employer columns D and E. Both the listing
and the linked workbook must resolve to the requested URLs.
Check the two reporting years, repeated measure headings and Excel
percentage format before displaying one decimal place. The original
row numbers are in `source_rows`. Matching employer or group details
and gaps for one employer ABN or corporate group name count once, with
extra rows counted in `repeated_rows`. Conflicting details or gaps cause
the rows to be skipped. If only workforce figures disagree, the lookup
withholds those figures and records a warning. The total counts source rows
on both tabs before filtering. The workbook has no pagination.

The [robots file](https://www.wgea.gov.au/robots.txt) did not disallow
these paths at verification. Fixtures select nine public reporting rows
through column N or K in the 2024-25 appendix. The tests reconstruct the
sheet headers, number formats and report link and add synthetic quartile data.

A search with no readable match and skipped workbook rows exits 6. The annual report requires current figures.
