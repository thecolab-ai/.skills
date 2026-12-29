# Source notes

- Primary owner: Far North District Council
- Primary source: https://www.fndc.govt.nz/Services/Water/Water-outage-updates
- Data licence: © Far North District Council. Reuse permission unknown.
- Declared outbound hosts: www.fndc.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read one HTML page. Each outage heading introduces a separate list. Keep the date, time and location together in the council's sentence. The map can be hidden even when the resolved list has entries.

Accept an empty planned or unplanned list only alongside the corresponding published empty message. A blank resolved list has no verified empty message. Reject resolved-only lookups in that case. Keep confirmed current entries on the combined view with a partial warning and fail a combined search with no verified match. Reject missing sections, unexpected links or access failures. Skip individual malformed notices with their section, position and a text excerpt. Treat a wholly unreadable selection as unverified. The page edit field is independent of the dates in the list. The [terms](https://www.fndc.govt.nz/Council/Performance-and-transparency/terms-and-conditions) do not grant an open licence.

The fixture uses the page's heading and list structure with substitute streets and timestamps. The live check saw resolved notices and explicit empty statements for both other categories. Populated planned and unplanned examples were tested offline only.
