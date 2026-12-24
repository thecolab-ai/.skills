# Source notes

- Primary owner: Massey University
- Primary source: https://www.massey.ac.nz/study/courses/
- Data licence: Massey University copyright. Non-commercial use only unless otherwise permitted.
- Declared outbound hosts: www.massey.ac.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Resolve the code against the [CMS sitemap](https://www.massey.ac.nz/cms_sitemap.xml)
listed in the site's sitemap index. Read the selected public course page's
course-offerings JSON array. Neither source uses paging. The year belongs
to the offering, which may extend into the next calendar year.

The page component labels start and end as administrative dates. It labels
withdrawal_without_penalty as without financial penalty and
withdrawal_with_penalty as the final withdrawal date. No schedule refresh
interval is stated. The fixture trims this structure and substitutes invented
values. Omit contacts, prices and event details.
