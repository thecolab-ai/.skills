# Source notes

- Primary owner: Canberra Health Services
- Primary source: https://www.canberrahealthservices.act.gov.au/before%2C-during-and-after-your-care/coming-to-the-emergency-department/before-you-arrive/emergency-department-waiting-times
- Data licence: © Australian Capital Territory. CC BY 4.0 with exceptions.
- Declared outbound hosts: www.canberrahealthservices.act.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public page reads an HTML fragment under `/_designs/`. The request
URL is in `scripts/cli.py` and returned as `meta.source_url`. The fragment
contains both the active facility table and the site's JSON data. Only
active ED and WIC facilities are included. One request covers the complete
table. There is no paging. Filters run locally.

Use the queue and duration from the `Wait` entry. The separate treatment
and total times are excluded. The source's explanatory text distinguishes
ED estimates from walk-in averages despite the shared on-screen label.
On 23 December 2026 its active table had two EDs and five walk-in centres.
The fixture is a trimmed extract of that listing, © Australian Capital
Territory, CC BY 4.0. Its values are historical.

The CLI withholds figures outside scheduled hours, for absent readings
or if either field is blank. It also withholds updates older than 15
minutes and rejects timestamps more than one minute ahead. These are local
checks. A maintenance flag, unexpected alert or changed facility roster
fails closed. The 20-second delay is the site's robots.txt crawl delay.

JSON uses `meta` and `results` via `scripts/provenance.py`. Errors have
empty results and an error object. Exit codes are 2 for invalid input or
no match, 3 for missing time zone data, 4 for blocks or rate limits,
5 for upstream failure and 6 for unusable data.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for
a fixture check and a single live request.
