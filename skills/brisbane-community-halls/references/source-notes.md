# Brisbane community hall inventory

- Authentication: none
- Last verified: 2026-12-27
- [Council dataset metadata](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/community-halls)

latest_data reports last-updated-custom and update_due reports
update-due-custom. These dates differ from coverage and review dates.
The CLI rejects future updates and warns about updates over 366 days old.
It requires the metadata count, total_count and returned records to
agree within one 100-record page. Filtering happens locally.

Two selected records from the 22 October 2026 update are in the fixture.
Centenary describes rooms in several columns. The CLI reads explicit
seating capacities in the seating, table and equipment fields. A null
standing field can coexist with standing limits elsewhere in those texts. See SKILL.md for attribution.

Exit 2 covers no matches in a populated directory and invalid options, 4 blocked or rate limited,
5 a network outage and 6 changed or incomplete data.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.

A verified empty listing exits 0. No halls listed. Check availability with council.

When individual rows are invalid, meta.skipped_count and meta.skipped
identify the omissions. Report the warning with partial results.
Counts of matches exclude skipped rows.
If invalid rows leave no usable matches, the command exits 6.
