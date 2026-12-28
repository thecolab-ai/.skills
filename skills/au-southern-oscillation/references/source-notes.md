# Source notes

- Primary owner: Queensland Government, Long Paddock
- Primary source: https://data.longpaddock.qld.gov.au/SeasonalClimateOutlook/SouthernOscillationIndex/30DaySOIValues/Last30daysSOIindexValues.ribs
- Data licence: CC BY 4.0 unless otherwise noted
- Declared outbound hosts: data.longpaddock.qld.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

The [SOI dashboard](https://www.longpaddock.qld.gov.au/soi/) loads its
dated pressure and index table from the primary source. The separate
LatestSOI file was one day behind on verification. Only the complete
30-row table is used. Expect near-daily updates. Warn when the last usable
reading is over three days old. Reject unreadable boundary dates, future
dates and breaks in the dated sequence.

The [data files page](https://www.longpaddock.qld.gov.au/soi/soi-data-files/)
links [monthly values](https://data.longpaddock.qld.gov.au/SeasonalClimateOutlook/SouthernOscillationIndex/SOIDataFiles/MonthlySOI1887-1989Base.txt).
The default 1887–1989 monthly series starts in June 1991. The separate
[1933–1992 comparison series](https://data.longpaddock.qld.gov.au/SeasonalClimateOutlook/SouthernOscillationIndex/SOIDataFiles/MonthlySOI1933-1992Base.txt)
starts in January 1999. Check continuity for each file and warn if its last usable reading is
more than two calendar months before the current Queensland month (AEST,
UTC+10). No source is paged.

Keep valid measurements, count invalid rows in `meta.skipped_count` and
list their date slots in `meta.skipped`. Unreadable interior labels can
be located by position in a continuous series. Never assign a value to an
unverified date. File totals and latest date include skipped measurements.
No usable reading for a published period is a source error.

Fixtures are the rolling table on 23 December 2026 and the first seven
monthly rows with whitespace trimmed. © The State of Queensland 2026,
Long Paddock, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
unless otherwise stated in the [copyright terms](https://www.qld.gov.au/legal/copyright).

A header without historical readings is an incomplete monthly file and exits 6.
