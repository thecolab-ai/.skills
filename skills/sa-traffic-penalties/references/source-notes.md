# Source notes

- Primary owner: Government of South Australia, My Licence
- Primary source: https://mylicence.sa.gov.au/roadrules/offences-and-penalties
- Data licence: CC BY 4.0
- Declared outbound hosts: mylicence.sa.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET, no login or paging. No API identified. The fixture trims the
tables, normalises whitespace and removes surrounding markup from the
Government of South Australia, My Licence page under CC BY 4.0.

Both effective dates must agree with the most recent 1 July in
Australia/Adelaide. This is a conservative freshness check. The site gives
no guaranteed update interval. latest_data is that published effective date.
The Police PDF is an independent spot check only. No live reconciliation.

Check column IDs and row spans, attach the seatbelt and car plate parent
conditions, retain separate levy statements and the truck and bus definition.
total_parsed counts usable offences before local filters. skipped_count counts
reported omissions including missing speed bands and duplicate labels.
No matches with omissions means coverage unknown. An undetectably removed
standalone offence may go unnoticed as no upstream total is published.

Exit 2 indicates invalid input or no match in a fully read summary. No match
with unread rows exits 6. Other exits are 3 missing time zone
data, 4 blocked or rate limited, 5 network failure, 6 changed structure, date or missing context.

My Licence’s robots.txt excludes search, media, scripts and hazard perception test paths from crawling. This lookup reads the summary page.
