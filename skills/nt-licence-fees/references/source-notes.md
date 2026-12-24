# Source notes

- Primary owner: Northern Territory Government
- Primary source: https://nt.gov.au/driving/licence/fees/driver-and-rider-licence-fees
- Data licence: Copyright Northern Territory Government. Reuse restricted.
- Declared outbound hosts: nt.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One anonymous GET reads the driver and rider page. The schedule is unpaged.
Keep all seven tables and the separate ignition lock application sentence.
The lock table contains subsidy entries, including a monthly rate. Preserve
the source text above it with limits on low income and remote assistance.

Check the section headings, column labels, row shape and amounts. Reject
incomplete HTML, additional tables, pagination or a generation stamp older
than a day. Read the latter as Darwin time (UTC+09:30 year round).
The dcterms.modified field supplies latest_data, a page date with no
stated time zone. No fee effective date or update cadence was identified.
Fixtures use the observed layout and invented values because reuse is restricted.

Exit 2 indicates bad arguments, 4 blocked or rate limited, 5 network failure
and 6 a changed or unverifiable schedule. JSON errors retain provenance.
