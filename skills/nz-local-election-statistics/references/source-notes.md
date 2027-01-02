# Source notes

- Primary owner: Department of Internal Affairs
- Primary source: https://www.mcert.govt.nz/our-work/local-government/local-elections-and-voting/local-authority-election-statistics/
- Declared outbound hosts: www.mcert.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Pages and files

The index is https://www.mcert.govt.nz/our-work/local-government/local-elections-and-voting/local-authority-election-statistics/.
Each election has its own page under it, and the skill reads the workbook link from that page each time, because
files are replaced under new names.

| Election | Workbook on 2026-12-30 | Sheets used |
|---|---|---|
| 11 Oct 2025 | Local-Authority-Election-Statistics-2025.xlsx | Mayor, TA Wards, TA Summary, Community Boards, Local Boards, Regional Council, Regional Councils Summary |
| 8 Oct 2022 | Local-Authority-Election-Statistics-2022-updated-April-2026.xlsx | the same |
| 12 Oct 2019 | 2019-local-authority-elections-results.xlsx | the same; district health boards and trusts are not read |
| 8 Oct 2016 | 2016-Local-Authority-Elections-Results-b.xlsx | Election Results 2016, Council Totals 2016 |
| 12 Oct 2013 | 2013-Local-Authority-Election-Statistics.xlsx | 2013 Election Stats, Council totals 2013 |

Workbooks are used and not the CSV files, because the 2025 CSV has lost its macrons ("M?ori") and the 2016 and 2013
CSVs have no council totals. All values that both hold for 2019, 2022 and 2025 were compared: they agree apart from rounding.

## Columns

- `electors`: "Total electors (N)", "Electors - Total (N)" or "Electors (N)".
- `electors_in_contested_areas`: "Total electors (Contested wards only)".
- `turnout_percent`: "Overall turnout (%)", shown with one decimal.
- `women_candidates`, `women_elected`: "Female ..." or "Women ..." columns. Many 2022 and 2019 rows leave them blank.
- `sitting_mayor`: words such as Re-elected or Defeated in 2013 to 2019. In 2022 and 2025 the column is a count
  that cannot be read safely, so it is null.
- `voting_system` (FPP or STV) is blank for some mayors in 2022.

## Mistakes in the files

- Misspelt councils (Palmerston North District, South Waiararapa, Matamata-Paiko, Tauranga District) are read as
  the right council. A row with an unknown council is skipped, counted and named.
- 2013: ten "at large" council ward rows hold another council's electors or votes, such as Kaikoura with 18,086
  voters. A row that does not fit the mayoral roll or the council total loses its vote figures.
- Council totals for Hutt City and Tauranga in 2019 and Kāpiti Coast and Tauranga in 2016 exceed comparable
  mayoral figures. The CLI flags these rows and leaves the vote figures blank.
- 2019: the national regional council turnout is printed as 517.2%, and the community board one uses all electors.
- 2013: Kaipara and Canterbury Regional Council had commissioners and no such election.

Terms checked: the licence section of each election page and https://www.mcert.govt.nz/robots.txt (only `/admin` and
`/Security/login` are disallowed). Fixtures are cut-down workbooks with all mayors and a few other rows.
