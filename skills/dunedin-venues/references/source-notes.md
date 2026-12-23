# Dunedin Venues

- Primary owner: Dunedin Venues Management Limited
- Primary source: https://dunedinvenues.co.nz/events
- Data licence: [Terms of use](https://dunedinvenues.co.nz/terms-of-use) prohibit public and commercial use
- Declared outbound hosts: dunedinvenues.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET returns the rendered cards and embedded Next.js page data.
Decode JSON strings without executing scripts. Cross-check event slugs
against the distinct card links. Return only listing fields, without
descriptions, artwork or ticket links. A location can group multiple
auditoriums. Preserve published time strings and date precision.

A missing or stale calendar, mismatched cards, new pagination, separate
featured listing or changed date schema gives exit 6. Blocks and rate
limits exit 4, network failures exit 5. JSON errors have empty results.
The fixture reproduces the page structure with synthetic event data.
