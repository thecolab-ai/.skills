# Source notes

- Primary owner: Ministry of Justice, via Figure.NZ
- Primary source: https://figure.nz/table/uqFp2mNxDIk8sPAs
- Data licence: CC BY 4.0
- Declared outbound hosts: figure.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

- Original publisher: Ministry of Justice, Collections Unit data table, "Published 16
  September 2025". The Ministry's terms
  (https://www.justice.govt.nz/about-this-site/disclaimer-and-terms-of-use/) say "You must not
  carry out any data collection activities (including data mining, data extraction and data
  harvesting)", and its `robots.txt` bars `/assets/`, where the workbooks are. This skill
  therefore never calls that site.
- Read from: Figure.NZ, which serves the workbook at `/table/<id>/download-source-dataset`.
- Current edition: found through `https://figure.nz/search/?query=reparation&types=t`,
  whose page carries the results as JSON. Figure.NZ lists only the current edition.
- `/table/<id>/download` (CSV) is not used: it answers HTTP 503 to more than about
  one request a minute, and it labels the years as ending in December.
- Licence: CC BY 4.0, stated on the table. Terms: https://figure.nz/get-involved/our-terms
  ("In all cases original providers must be cited"). `robots.txt`: `Crawl-Delay: 5`.

## Layout

Sheet "1.Closing outstanding balance": a header row of years (`2015/2016` ...), four rows
for all collections, a gap, and two rows for reparation. Rows are found by name.

The Ministry's definitions:

- Impositions: "All fines, fees and reparation that have been sent to court for collection
  within the time period."
- Receipts: "Total amount of fines, fees and reparation that have been received within the
  time period."
- Under arrangement: "A fine status indicating it is subject to an agreement about how it is
  to be resolved."
- Outstanding: "Any amount of a fine, fee or reparation that is still owed."
- Reparation: "A monetary order or sentence where the defendant is ordered to pay a sum of
  money to the victim for suffering harm, loss, or damage arising from the offence."

The sheet's own example, "As at 30 June 2025, the closing outstanding balance for the
Collections Unit was $561.2 million", fixes both the date and the unit; the skill checks
the newest closing balance against it. "Under arrangement" has no date of its own in the
source; it is a status, so the skill gives it as a balance at 30 June.
