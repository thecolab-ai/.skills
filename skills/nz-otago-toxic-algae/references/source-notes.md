# Source notes

- Primary owner: Otago Regional Council
- Primary source: https://www.orc.govt.nz/environment/water-care/toxic-algae-warnings
- Data licence: © Otago Regional Council. Personal, informational and not-for-profit use, with a prominent copyright acknowledgement
- Declared outbound hosts: www.orc.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Page

One page, no paging. When checked on 30 December 2026 it held four warnings, the newest dated 27 December 2026,
and eight known hotspots.

- Current warnings sit between the jump targets `current-toxic-algae-warnings` and
  `known-cyanobacteria-hotspots-in-otago`. The table has two columns, `Toxic algae location in Otago` and
  `Date issued/updated`. Its headings are ordinary cells and it can hold blank rows.
- `page_updated` comes from the page's own `dateModified`, shown in New Zealand time.

## Behaviour

- An answer with no warnings is given only when the section itself says there are none. A missing table without
  such a statement is an error.
- A warning with an unusable date is still returned, with the published text. A row with a date but no
  place, or one that is crossed out, is skipped, named and counted.
- `latest_data` is the newest warning date, or the page date when there are no dated warnings.
- The council does not say how often it updates the page. It began its 2026-27 summer checks on 1 December 2026.
- robots.txt allows the page.
