# Source notes

- Primary owner: Westland District Council
- Primary source: https://www.westlanddc.govt.nz/waste-and-recycling/transfer-stations/
- Data licence: Council copyright. Personal, informational and non-commercial use only unless written permission obtained.
- Declared outbound hosts: www.westlanddc.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One public GET per command. No caching, paging or published refresh
schedule. The hours page uses three groups with shared acceptance notes.
The fees page uses an annual effective period in its introduction.
Parse only Waste management. Reject a date outside the published range,
unrecognised section boundaries, missing footnotes and incomplete rows.
The 2026/27 small and large load labels omit exactly 0.5 cubic metres.
No inference about that boundary or the current statutory levy.

The fixtures trim markup and substitute test addresses, notes, amounts
and dates. Exit 2 means invalid site or command,
4 blocked or limited, 5 unavailable and 6 changed or expired source.
Terms at https://www.westlanddc.govt.nz/copyright-and-disclaimer/.

Facebook robots.txt excludes all crawlers. Do not fetch Facebook links from the council page.
