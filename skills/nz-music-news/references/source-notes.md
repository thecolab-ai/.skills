# Source notes

- Primary owner: Muzic.NZ
- Primary source: https://www.muzic.nz/news-category/release/
- Data licence: Copyright respective owners. https://www.muzic.nz/terms/
- Declared outbound hosts: www.muzic.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read a single public category page. No site search, article requests or
login. Check the section heading, canonical link, navigation and visible
grid range against unique story links. The HTML head can advertise a
next link even when the grid has reached its final page. Use the grid
page count as the boundary. The last grid end gives the archive total
on that page only. Otherwise total is unknown. Paging is complete only
for a single-page archive.

The publisher gives no refresh interval. The latest_data value from
scripts/provenance.py is the newest publication on this page before
filtering. Flag pages older than 14 days against Pacific/Auckland for
context. Future publication dates fail validation. The fixture trims a
tour page to one headline citation and adjusts the range to match.

An archive page without stories exits 6, because the site prints no notice
and a failed page would look the same. Exit 2 covers invalid filters and
headline filters with no match, 4 blocked or limited access, 5 fetch failures
(including the HTTP 404 for a page past the last) and 6 changed or inconsistent data.
Run scripts/test_contract.py offline and scripts/smoke_test.py for a
live check from the skill folder.

Muzic robots.txt excludes /search/, which this lookup avoids.
