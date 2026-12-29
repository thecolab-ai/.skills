# Source notes

- Primary owner: Australian Office of Financial Management
- Primary source: https://www.aofm.gov.au/data-hub
- Data licence: © Commonwealth of Australia, CC BY 4.0 with exceptions https://www.aofm.gov.au/copyright
- Declared outbound hosts: www.aofm.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Use the Treasury Bonds, Treasury Indexed Bonds or Treasury Notes issuance
link under Transactional Data. The file path date is unrelated to the
latest auction. Read Transactions rows 1–3 for the instrument, headings and
units. The Notes worksheet describes the dollar unit and coverage of the
workbook. Exclude the third-party secondary market mid rate from output
and fixture values. Trim ISIN padding. Retain the original label alongside
the lookup number for Green Bond/TB and the spaced TB 1456. Excel numeric
noise is removed at 15 significant digits. No paging.

Check the final page and workbook against the selected links. Use the date
held even when another cell in that row is unreadable. If all lines for
the latest known date fail verification, do not report an earlier auction
as latest. A missing number in a partial workbook remains unverified.

The fixtures select AOFM Data Hub links and transaction cells, including
the three separate 49/26 maturities. Offline tests reconstruct shared and
inline string worksheets. Exit 2 means invalid input or no published
match, 3 missing time zone, 4 blocked or limited, 5 network failure and
6 invalid page or workbook. Treat any error as unknown.

AOFM robots.txt excludes /search/ and /index.php/search/, which this command avoids.
