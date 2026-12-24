# Source notes

- Primary owner: Invercargill Airport
- Primary source: https://invercargillairport.co.nz/new-parking-charges/
- Data licence: Unknown; verify the source's reuse terms
- Declared outbound hosts: invercargillairport.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the short term charges on https://invercargillairport.co.nz/parking-guidelines/
and the separate casual tariff table linked from the airport parking FAQ.
Two public GETs with no paging, forms, payment, plate or calculator requests.
The fixtures trim the public HTML to the relevant headings and fee blocks.

latest_data is the tariff configuration date. Keep the two page modification
times separate. The airport may change fees at any time. As a freshness
check, reject schedules outside the year beginning on the as-at date and
pages modified over 400 days ago. These are lookup limits.

The tariff omits units for its first three labels. Match the upper bounds
and amounts to the guidelines for minutes. Cross-check all overlapping
bands by label. The weekly amount comes directly from the tariff.
Missing, repeated or conflicting bands are listed under skipped and mark
the answer partial. Total counts source table rows before validation.

Exit 2 means invalid input, 3 missing time zone data, 4 blocked or limited,
5 network error and 6 changed, stale or unverifiable data.
