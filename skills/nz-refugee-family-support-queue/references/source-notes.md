# Source notes

- Primary owner: Immigration New Zealand, via Figure.NZ
- Primary source: https://figure.nz/table/AlKLBJqU2Y5YHSlJ
- Data licence: CC BY 4.0
- Declared outbound hosts: figure.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

- Original publisher: Immigration New Zealand (INZ), Refugee and Protection
  Statistics Pack. https://www.immigration.govt.nz/about-us/research-and-statistics/statistics
  answers automated requests with a bot challenge, so this skill does not use it.
- Read from: Figure.NZ, which turned INZ's PDF into a workbook and serves it at
  `/table/<id>/download-source-dataset`. The file name says `.xls`; it is `.xlsx`.
  It is the same workbook that `nz-refugee-claims` reads, for other sections of it.
- Current edition: found through `https://figure.nz/search/?query=refugee&types=t`,
  whose page carries the results as JSON. Figure.NZ lists only the current edition.
- Figure.NZ's own tables leave out the undecided cases; only the workbook has them.
- `/table/<id>/download` (CSV) is not used: it answers HTTP 503 to more than about
  one request a minute.
- Licence: CC BY 4.0, stated on the table. Terms: https://figure.nz/get-involved/our-terms
  ("In all cases original providers must be cited"). `robots.txt`: `Crawl-Delay: 5`.

## Layout

One sheet; sections are found by title.

- "Refugee Family Support Category Invitations to Apply Issued" and "... Residence Visas
  Granted": a header row of years for each of Tier One, Tier Two and Total, with a row of
  registrations or applications and a row of persons under each.
- "... Arrivals by Nationality": one header row, then nationalities to a Total row.
- "Undecided Refugee Family Support Category Registrations and Residence Visa Applications":
  two small tables side by side, registrations on the left and residence applications on the
  right, each with Tier One, Tier Two and Total. The pack gives one date for everything:
  "Current to 30 June 2026".
- The pack says: "Nationality statistics are not published where a value is less than five.
  All values less than five are included under Other."
- Tier One plus Tier Two must equal Total in the undecided table; otherwise it is refused.
