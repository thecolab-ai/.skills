# Brisbane community hall inventory

- Authentication: none
- Last verified: 2026-12-23
- [Council dataset metadata](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/community-halls)

latest_data reports last-updated-custom and update_due reports
update-due-custom. These dates differ from coverage and review dates.
The CLI rejects future updates and warns about updates over 366 days old.
It requires the metadata count, total_count and returned records to
agree within one 100-record page. Filtering happens locally.

Two selected records from the 22 October 2026 update are in the fixture.
Centenary includes standing capacity inside the seating field. A missing
separate standing field is unknown. See SKILL.md for attribution.

Exit 2 covers no matches and invalid options, 4 blocked or rate limited,
5 a network outage and 6 changed or incomplete data.

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.
