# Island Direct public tables

- Authentication: none
- Last verified: 2026-12-27
- Timetable: https://islanddirect.co.nz/timetable/
- Prices: https://islanddirect.co.nz/fares/
- Conditions: https://islanddirect.co.nz/terms-of-service/

One GET per lookup, without pagination. The CLI reads the two departure
tables or all three fare tables. It does not open the booking system,
follow sales links or download the PDF. The linked Summer 2026/27 PDF
agreed on sampled first and last departures, including Waiheke’s 12:15 AM
at the end of the Thursday/Friday and Saturday columns. The Auckland Tuesday/Wednesday column
has two empty cells aligned with Monday 4:15 PM and 6:15 PM. The PDF has
dashes in both positions. Skip these with a warning. Neither table
specifies the exact dates of operation. Past seasons carry a warning. Future seasons fail validation. Recheck day headings and row counts at rollover.
After validating table structure, report malformed departures for the selected
column only. Identify skipped fares by section, row and ticket when readable.
If there are skipped fares and no verified match, exit 6.

The terms give NZD and GST inclusion. Fare page conditions are a summary,
including a cancellation window. The full terms include restrictions for
HOP tickets and passes. Do not make a refund determination.

Invalid options or no matching fares on a populated page exit 2, access refusals or limits 4,
network errors 5, unverifiable tables or a season change 6. Fixtures use
trimmed table markup with substituted example times, prices and rule text.

Island Direct’s robots.txt includes a site-wide crawl exclusion and blocks named agents including GPTBot. Its content signal permits reference use and excludes AI training.

Empty tables or a column without verifiable departures exit 6. Service remains unknown.
