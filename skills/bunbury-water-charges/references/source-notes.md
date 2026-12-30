# Source notes

- Primary owner: Bunbury Water Corporation (Aqwest)
- Primary source: https://aqwest.com.au/your-water/fees-and-charges
- Data licence: Copyright Aqwest, see https://aqwest.com.au/terms-of-use
- Declared outbound hosts: aqwest.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET of the public fee page. Read the rendered article, excluding
script copies, through the heading for new water service connections.
Only the first three GST-free tables are in scope. The financial year in
the heading supplies latest_data. Check against the current July to June
period in AWST. There is no separate publication timestamp or record count.
Totals describe rows present in those tables. Flag gaps in the whole-kilolitre
residential bands from zero to the open-ended tier. Withhold reversed
and overlapping bands. Other omitted source rows, such as a removed
meter size, cannot be detected from the page alone.

The site uses initial opacity and translation for reveal animations.
Reject explicit hidden and struck markup. A broken or duplicate fee is
unknown and counted in skipped. Preserve valid rows. Unknown choices
exit 2, access refusals 4, network failures 5 and stale or changed
tables 6. The fixture uses trimmed structure with made-up amounts,
thresholds and meter sizes to avoid redistributing Aqwest tariffs.
