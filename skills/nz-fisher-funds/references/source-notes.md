# Source notes

- Primary owner: Fisher Funds Management Limited
- Primary source: https://fisherfunds.co.nz/funds-and-performance
- Data licence: © Fisher Funds Management Limited, personal use subject to digital platform terms
- Declared outbound hosts: fisherfunds.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One HTML document supplies seven unpaged tables. Verify product headings,
panel IDs, counts, column names, cell labels and tax and annualisation notes.
Updates to the fund lineup require review. The verified table includes a
dash prefixed with two NUL bytes for one missing return. The trimmed HTML
fixture replaces product and fund names, dates and values with examples.

Totals cover the full page before filters and include unverified rows.
Malformed rows are listed by product, fund name or row number and reason.
Repeated names among otherwise valid rows in one table fail the lookup.
The Premium Service distribution note applies to the row marked `+**`.
A search with no verifiable match in partial tables exits 6. Scheme notes
supply separate start dates, former names and the Capital Protected Fund
declared rate where identified. Warn if the NZ report date is
more than 62 days old as a local monthly freshness check. The exact update
schedule is unknown. Invalid filters exit 2, access refusals 4, network
errors 5 and changed data 6.

Fisher Funds’ robots.txt excludes /search/, outside the performance page used here.
