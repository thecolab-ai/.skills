# Source notes

- Primary owner: Office of the Queensland Parliamentary Counsel
- Primary source: https://www.legislation.qld.gov.au/
- Data licence: CC BY 4.0 with exceptions
- Declared outbound hosts: www.legislation.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23
The homepage links three Atom feeds for bills, legislation as made and
in-force versions. Each request reads one entire feed. The feeds have
different windows and no total counts or guaranteed update schedule.
A feed over 31 days old gets a freshness warning. An empty feed, missing
date, changed link, repeated version, pagination link or incomplete XML
gives exit 6. Blocks and network outages give 4 and 5.

The date printed in each entry must agree with the entry update date.
The in-force link points to a particular version, sometimes much older.
The government site supplies no dated version segment for first bills or
as-made documents. For those feeds version_date is null.

The fixtures retain selected entries from the three feeds.
© The State of Queensland (Office of the Queensland Parliamentary Counsel).
Based on content from the Queensland Legislation website at 23 December 2026.
For the latest information on Queensland Government legislation please go to
https://www.legislation.qld.gov.au.
