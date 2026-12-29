# Source notes

- Primary owner: Australian Government Department of Education
- Primary source: https://www.education.gov.au/international-education-data-and-research/international-student-monthly-summary-and-data-tables
- Data licence: CC BY 4.0 for covered material
- Declared outbound hosts: www.education.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

The Department publishes year-to-date PRISMS snapshots. Take headcount
and national course counts from Key points. Read the page date from
dcterms.date and the observation month from both YTD statements. Use
Canberra dates (Australia/Sydney). Warn after 90 days from month end and
reject if the page date predates the end of the period.

Follow only the matching Latest data link. For `--annual`, use December of
the summary year if the summary covers December, otherwise the previous
December. Require a matching link and pivot. The first filter starts on
row 1 or 2. Read the displayed sector pivot with all non-month filters cleared.
At verification the August 2026 pivot covered 2019–2026 and the December
2025 pivot covered 2019–2025. `latest_data` is the chosen series end.
The age warning always refers to the latest monthly summary. The workbook contains a large
cache that this lookup never decompresses. The shared fetch limit is
32 MiB on the wire. Larger workbooks fail while the summary remains
separately accessible. Neither source has pagination. Robots rules did
not disallow these paths at verification.

Check both year axes, national amounts against the summary for matching
periods and sector sums against printed totals where complete. With partial
coverage, the remaining enrolments must cover the remaining commencements.
If the pivot total is damaged, use the matching monthly summary to check
the sectors without supplying a replacement pivot row. Count damaged
rows once each in `skipped_count` and list absent names in `missing_sectors`.
The fixtures keep selected HTML and the pivot values and referenced string
indices from August 2026 and December 2025. Scripts
rebuild only the XML needed for these checks. © Commonwealth of Australia.

Run scripts/test_contract.py offline and scripts/smoke_test.py for a
live HTML check. Exit 2 means invalid input, 3 missing time zone data,
4 blocked or rate limited, 5 fetch failure and 6 unverified data.
