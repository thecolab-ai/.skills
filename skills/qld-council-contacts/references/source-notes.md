# Queensland Local Government Directory

- Authentication: none
- Last verified: 2026-12-23
- [Search directory](https://www.dlgwv.qld.gov.au/local-government/for-the-community/local-government-directory/search-the-local-government-directory)

The directory page provides all council names and codes in the selector.
The same site's lg-directory-config/get-lga-json returns one matrix
record per code. Only general organisation contacts are included. The
fixture trims the page to two options and the response to public office
fields, © State of Queensland, licence as in SKILL.md.

latest_data is the page's last update in Queensland (AEST, UTC+10 year
round). retrieved_at is UTC. The client treats a page more than 366 days
old as stale. This is a conservative client check, not a publisher schedule.

Exit 2 covers no matches, ambiguous contacts and invalid filters. Exit 4
means blocked or rate limited, 5 a network outage and 6 changed or stale
data, including a changed option count or mismatched contact record.
