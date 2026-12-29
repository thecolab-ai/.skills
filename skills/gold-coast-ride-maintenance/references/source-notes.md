# Source notes

- Primary owner: Village Roadshow Theme Parks
- Primary source: https://movieworld.com.au/park-info/maintenance-schedule
- Data licence: Copyright Village Roadshow Theme Parks, restricted personal use
- Declared outbound hosts: movieworld.com.au, seaworld.com.au, wetnwild.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read one server-rendered schedule from [Movie World](https://movieworld.com.au/park-info/maintenance-schedule),
[Sea World](https://seaworld.com.au/park-info/maintenance-schedule) or
[Wet’n’Wild](https://wetnwild.com.au/park-info/maintenance-schedule). Use the
selected input, active button and printed day. Ignore scripts and unselected
dates. The initial view lists all attractions without pagination. Reconcile
both totals with individual green ticks and maintenance labels. Preserve any extra maintenance message printed below a notice. When the counts agree but a name or status text is unreadable, flag incomplete details and list skipped attractions. A failed match on an incomplete list exits 6.

Compare the selected day with `meta.queensland_today`. Accept the previous
day as a dated, partial result only while it is still the current UTC date.
Reject other dates and any disagreement between the three date markers.

One result represents one park. A schedule with both counts zero returns an empty list. source_rows counts attractions checked.
attractions_shown counts the included matches or notices, which can be zero
when the whole schedule shows green ticks. No live operating status is inferred.
The fixture is synthetic. The three robots files disallow /api/ and allow the
schedule pages. See SKILL.md for the operator's reuse conditions.
