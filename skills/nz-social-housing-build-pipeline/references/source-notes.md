# Source notes

- Owner: Ministry for Cities, Environment, Regions and Transport (the housing website still uses the hud.govt.nz address)
- Source: one PDF page a month, the "Budget 2024 and 2025 housing delivery dashboard", for example https://www.hud.govt.nz/documents/budget-2024-and-2025-funded-housing-delivery-dashboard-for-november-2026
- Data licence: CC BY 4.0, https://www.mcert.govt.nz/copyright/, except third-party material
- Outbound host: www.hud.govt.nz, which had no robots.txt (HTTP 404)
- Authentication: none
- Update cadence: monthly, during the following month (the October 2026 page was last changed on 23 November)
- Last verified: 2026-12-30, on all 15 dashboards from August 2025 to November 2026

## Finding a dashboard

Every edition so far has had the same address apart from the month, so the CLI tries that first. If the month isn't there it reads the website's sitemap (https://www.hud.govt.nz/sitemap.xml and its parts), which takes about 30 seconds. There is no December 2025 edition. Nothing is cached.

## Reading the PDF

- `scripts/pdf_text.py` gives each word and its place on the page. `scripts/dashboard.py` finds each `SH` label, the Approved, Delivered and Expected headings above it and the region name above those.
- A number must sit under its heading. A region that can't be read is named in `meta.skipped`; more than two of them, and the CLI stops.
- Each region also has a Māori housing row and a total row. The CLI adds the two rows and compares them with the total, and adds all regions and compares them with the dashboard's own national figure. A difference becomes a warning; the published figures aren't changed.

## Definitions from the dashboard

- **Approved**: funding has been committed and authority to proceed to contracting granted. Includes homes in planning and under construction, not finished homes.
- **Delivered**: built or acquired and available for tenanting.
- **Expected**: delivered, approved, under evaluation or proposed. Can change as projects are reviewed.
- **Budget 2024 social housing**: $140 million for 1,500 new social homes over 2025/26 and 2026/27, run by community housing providers.
- **Budget 2025 social housing Auckland**: at least 550 new social homes in Auckland, for tenanting by November 2026.
- **Māori housing**: $426 million approved since December 2023 for about 1,000 homes: papakāinga, affordable rentals and owner-occupied homes. Its data is usually a month older.

## Traps

- To June 2026, a star on a Māori housing approved figure means "number of homes contracted". Those rows carry a `note`.
- The January 2026 edition says "as of 31 January 2025". The CLI repeats the source's date and warns.
- The totals for Bay of Plenty don't add up in the February and October 2026 editions.
- August 2025 has other region groups and one mislabelled row, so the CLI refuses it and gives the link.
