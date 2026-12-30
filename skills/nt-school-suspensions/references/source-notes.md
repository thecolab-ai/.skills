# Source notes

- Primary owner: Northern Territory Department of Education and Training
- Primary source: https://data.nt.gov.au/dataset/school-suspension-semester-1-2026-by-region
- Data licence: 2025 Creative Commons Attribution, 2026 semester 1 unspecified
- Declared outbound hosts: data.nt.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read the selected portal page and the named workbook on each request. The 2025 full-year and second-semester spreadsheets share a page. Check the dataset licence, update date, sheet name, period, column labels and government school coverage. The department reports each semester. No assumption about newer releases.

Read region labels in column B, average enrolments in C, students suspended in D and the proportion in E where published. Convert the published fraction to percent without deriving it from the counts. The separate territory row follows its own headings. The earlier semester 1 2025 worksheet ends with notes instead. The department’s [Regional Suspension Summary, page 1](https://data.nt.gov.au/dataset/6aa5274f-68e3-4ca6-a605-1b749a4a3354/resource/eb0a711a-f858-4323-8325-3b8fe3e1eb3d/download/regional-suspension-summary-semester-1-v.1.pdf) publishes the NT total, percentages and 14 July 2025 figures date in a graphic. The CLI checks the linked PDF against the SHA-256 digest of the transcribed edition on every semester 1 2025 lookup. A changed PDF requires a fresh transcription check. Regional counts must agree with the workbook. Conflicting rows are withheld and named. Synthetic values in the trimmed fixture distinguish territory and regional counts.

The data.nt.gov.au robots.txt excludes /api/ and asks for ten seconds between requests to the portal.
