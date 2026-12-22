# Source notes

- Primary owner: Ministry of Justice
- Page: https://www.justice.govt.nz/courts/decisions/
- Licence: Creative Commons Attribution 4.0 International, https://www.justice.govt.nz/about-this-site/copyright/
- Declared outbound hosts: www.justice.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-22, from a New Zealand address

## Request

`GET /courts/decisions/?Filter_Jurisdiction=ID&Keywords=WORDS&Year=YYYY&start=N`

- 25 results a page. `start` is the row offset. At most 4 pages are read per command.
- Leave out empty parameters. `Filter_Jurisdiction=` with a year returns "no results" when there are matches.
- With no `Filter_Jurisdiction` the search covers every body, including the Tenancy Tribunal. An unknown ID gives "no results" rather than an error, so IDs are fixed in the CLI.
- All keywords must match. The site searches titles and summaries, and sometimes matches words that are in neither.
- Each result is in the HTML twice; the second copy is inside a comment.
- An empty result says "Sorry, there are no results to display". A page with neither that nor a total is treated as a changed layout.
- Results do not say which body they belong to, so an all-bodies search reads it from the citation. A few decisions are filed under the wrong body.
- Most bodies are listed newest first, but not all. Lists of up to 100 are read whole and sorted by date.
- robots.txt disallows `/assets/` (where the PDFs are) and `/*/jdo`. Neither is requested.

## Coverage on 22 December 2026

The site's menu lists 28 bodies. The Tenancy Tribunal is left out, which leaves 27.

| Body | Decisions | Body | Decisions |
|---|---:|---|---:|
| employment-court | 4,141 | land-valuation | 233 |
| disputes | 3,590 | environment-court | 102 |
| maori-land-court | 2,222 | acc-appeal-authority | 94 |
| legal-complaints | 1,454 | secondhand-licensing | 67 |
| acc-district-court | 1,286 | canterbury-earthquakes | 51 |
| real-estate-agents | 976 | legal-aid-review | 44 |
| immigration-advisers | 880 | student-allowance | 24 |
| lawyers | 597 | coroners | 23 |
| human-rights | 588 | copyright | 23 |
| private-security | 587 | customs | 16 |
| social-security | 464 | secondhand-dealers | 3 |
| maori-appellate-court | 426 | waitangi | 2 |
| weathertight-homes | 419 | taxation, victims-claims | 0 |

Stale lists: the newest copyright decision seen was from February 2015. The Waitangi Tribunal's reports are on its own site.
The Employment Relations Authority is on another site whose robots.txt disallows its search and decisions, so it is not covered.
