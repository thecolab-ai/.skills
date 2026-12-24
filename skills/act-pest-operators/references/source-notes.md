# Source notes

- Primary source: https://www.data.act.gov.au/d/gg97-ghvs
- Authentication: none
- Last verified: 2026-12-23

[ACT Government metadata](https://www.data.act.gov.au/api/views/gg97-ghvs)
lists the licence and distinguishes environmental authorisation from the
licence number field. Only four public columns and the update timestamp
are requested. A separate Socrata count and maximum timestamp verify the
bounded download. User search terms stay local. The fixture replaces
business names and numbers in three real rows.

Invalid filters, or no match in a populated list, exit 2. A verified empty
list exits 0 with no results and a note that authorisation is unknown.
Access limits exit 4, network failures 5
and unverifiable data 6. A duplicate number withholds both entries. A
damaged record is identified by its one-based position in source order.
No match on a partial list leaves the result unknown.

The ACT data portal’s robots.txt asks for one second between requests.
