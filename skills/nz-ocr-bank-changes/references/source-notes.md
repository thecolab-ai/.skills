# Source notes

- Primary owner: Financial Markets Authority
- Primary source: https://www.fma.govt.nz/library/reports-and-papers/ocr
- Data licence: Copyright Financial Markets Authority, CC BY 4.0 with exclusions
- Declared outbound hosts: www.fma.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Only read the two comparison tables above Historical Data. Each has
eight entities. Treat Southland Building Society and SBS Bank as SBS
and preserve the original entity name. Check all nine columns and each
date against its published elapsed days. Reject future publications,
and publication more than 14 days after announcement. Warn on publications over
100 days old. These bounds are local safeguards.

The fixture trims FMA's December 2026 comparison and customer profiles.
The output normalises whitespace and dates, selects rows and labels banks.
See [FMA copyright](https://www.fma.govt.nz/copyright/). Exit 2 for input,
4 for blocking or throttling, 5 for other network issues and 6 for
unverified comparisons.

FMA robots.txt excludes named crawlers including GPTBot and signals search and reference use, with no AI training.
