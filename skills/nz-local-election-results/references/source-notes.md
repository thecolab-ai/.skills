# Source notes

- Primary owner: Greater Wellington Regional Council and Palmerston North City Council
- Primary source: https://www.gw.govt.nz/your-council/elections/
- Declared outbound hosts: www.gw.govt.nz,www.pncc.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30

Read on 2026-12-30.

## Files

- Greater Wellington 2025 and 2022, and Palmerston North 2021: declarations from the councils' election provider. The front pages list each contest, status, final quota, informal and blank votes. Later pages give every count.
- Greater Wellington 2022 leaves Wairarapa out of the declaration because one person stood. The council's past-results page has it, so it is read from there.
- Greater Wellington 2026: the page has a table of names and status. It links to a declaration with votes, but that file returned HTTP 404. The page says the result is final.
- Palmerston North 2022 has two unopposed Te Pūao Māori ward seats. The council’s previous results page confirms two candidates for two seats. The 2022 returns list names them. No votes were cast for this ward.
- Palmerston North 2025 and 2022 publish a summary file with one table for each contested election. The quota column moved between the years, so columns are read from the headings. The three 2025 count reports supply first-count votes; the ward report has 77 pages, so this election takes about 10 seconds.

`scripts/pdf_text.py` is a copy of the repository's standard-library PDF reader from `acvm-register-nz`.

## Checks made on every answer

- The number elected equals the number of vacancies.
- Where the total is published, first-count votes plus informal and blank votes equal the voting documents.
- The first quota equals first-count votes divided by one more than the vacancies.
- The file says it is final.

A failure is reported as a changed source, not as a result. The 2025 and 2022 Greater Wellington statuses were also compared with the tables on the council's pages. All agreed; one surname is spelt Kelynack in the declaration and Kellynack on the page.

## Returns pages

Greater Wellington gives a publication date for each return. Palmerston North lists returns under year headings, without dates. One 2019 image link is repeated before its labelled copy. It belongs only to that candidate. Additional pages within the same entry appear in `more_files`.

## Terms and robots

Both sites: CC BY 4.0 by default. Greater Wellington's robots.txt disallows `/admin`. Palmerston North's disallows candidate profile paths, which this skill never requests; its results and returns pages and files are allowed.
