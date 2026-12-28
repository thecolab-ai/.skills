# Source notes

- Primary owner: Australia and New Zealand Organ Donation Registry (ANZOD)
- Primary source: https://anzorrg.org.au/reports?registry=anzod&type=monthly+report
- Data licence: © ANZORRG. Acknowledgement and interpretation disclaimer required.
- Declared outbound hosts: anzorrg.org.au, assets.anzorrg.org.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Read the newest card on the first page of the monthly ANZOD index.
Verify descending month order there. Older index pages are outside scope.
Check the issue page, PDF filename, production and receipt dates and
report cover against one another. Each lookup uses three public GETs.
Require a completed calendar month and warn when it ended over 75 days ago in Australia/Adelaide.

The report's notes and method on printed pages 2–3 define the population
and attribution by state. Parse the first totals tables on printed pages
6, 9 and 12 by title. The parser supports this pdfTeX text layout only.
It joins closely spaced digit fragments and reads the bold total from the
same line. Validate month headings, row order and January-to-date sums.
With `--by-organ`, verify the section, printed pages 13–15 and organ
headings. Later tables cover donation following circulatory death only.
Check each complete breakdown against the separately published organ total.
An unreadable state series becomes unknown. Cross-check each complete
table against its national row. Inconsistent national totals or changed
layout give exit 6. Other exits are 2 for input, 3 for missing zone data,
4 for blocking or rate limits and 5 for network errors.

See the [November 2026 issue](https://anzorrg.org.au/reports/anzod-monthly-report-on-deceased-organ-donation-australia-november-2026).
No individual data or restricted counts are bundled. The fixture retains
link and operator structure with synthetic values. Run scripts/test_contract.py
offline and scripts/smoke_test.py for a live report. scripts/provenance.py
attaches the registry, URL and timestamps.

The register and asset hosts block GPTBot, Google-Extended and PerplexityBot or other named bots in robots.txt. Do not use the report for AI training.
