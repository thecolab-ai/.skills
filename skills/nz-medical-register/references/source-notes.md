# Source notes

- Primary owner: Medical Council of New Zealand
- Primary source: https://www.mcnz.org.nz/registration/registers-of-doctors-and-physician-associates/
- Data licence: No open reuse licence identified
- Declared outbound hosts: www.mcnz.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The site accepts a GET with the keyword parameter. Search cards give profession, location, speciality and practising status, with a certificate expiry where shown. The register update label applies to the whole page. The site gives calendar dates without times.
The status menu lists Practising, Not Practising, Inactive and Suspended. Preserve the card wording, including the lower-case p in Not practising. An Inactive listing can display a future certificate expiry.

The page following the first 20 results can include the original cards again. The skill limits itself to the first response and checks the total and load-more control. It leaves suppressed fields alone and makes no follow-up requests.

The populated fixture has a synthetic name, search term, link and practitioner fields. No live practitioner data is bundled.

The trimmed `empty.html` fixture comes from the [public Qzzqxz search](https://www.mcnz.org.nz/registration/registers-of-doctors-and-physician-associates/?keyword=Qzzqxz) on 27 December 2026 NZ time. The input and message repeat the query while the summary and pager are blank.

Robots.txt disallows automated access to individual doctor profiles, which the CLI only links to.

A confirmed empty search succeeds (exit 0) with an empty results list. Registration status remains unknown.
