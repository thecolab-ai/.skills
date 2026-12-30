# Source notes

- Primary owner: Tertiary Education Commission
- Primary source: https://tahatu.govt.nz/work/explore-career-ideas
- Data licence: TEC material CC BY 4.0 with exclusions
- Declared outbound hosts: tahatu.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Use one public HTML page per command. Read the page's embedded JSON, with
no sign-in or separate API. The category directory can repeat a subcategory
under several headings. Deduplicate identical codes and verify against links.
Conflicting slugs for a single category code fail verification even when one entry is damaged.
A category includes the entries behind Show all. Compare the count on the
page or the visible profile links to the full array. No separate page fetch.

Only Yearly midLowerBound and midUpperBound correspond to category cards.
The default frequency for the individual profile can differ. The embedded
remunerations array supplies separate Hourly and Weekly middle bounds.
Never convert between periods. Use only a single valid pair per frequency. The page template's
publishDate is a New Zealand calendar date and is not the pay data's vintage.
No estimate update cadence confirmed. Blank, reversed or missing ranges are
unknown. Exit 2 covers invalid arguments or no matching title on a populated, complete
page, 4 blocked, 5 unavailable and 6 unverifiable content, including zero
verified matches on a partial page. Run scripts/test_contract.py offline and
scripts/smoke_test.py for a live category check.

Fixture adapted from the [Electrical category](https://tahatu.govt.nz/work/explore-career-ideas/106-electrical).
Tertiary Education Commission via Tahatū Career Navigator, CC BY 4.0.
TheColab selected fields and reduced the count. TEC has not approved,
endorsed or tested these modifications and is not accountable for errors.

The site returned HTTP 404 for robots.txt, so no crawler rules were published there.
