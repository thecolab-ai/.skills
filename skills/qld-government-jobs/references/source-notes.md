# Source notes

- Primary owner: Queensland Government
- Primary source: https://smartjobs.qld.gov.au/
- Data licence: CC BY 4.0 unless otherwise noted, State of Queensland
- Declared outbound hosts: smartjobs.qld.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read a public job permalink by replacing the reference slashes with
hyphens. The fixture trims the [Senior Adviser listing](https://smartjobs.qld.gov.au/jobs/QLD-710816-26)
to selected fields. The [copyright notice](https://www.qld.gov.au/legal/copyright/)
applies to the source material.

Each ad has a JobPosting object and a Job details table. Require matching
reference, title and closing date. Use the structured posting date because
the footer update refers to the website. Do not copy free text, application
links or attachment links. The board may return a search redirect instead
of a listing. Treat it as unknown. Only one ad is fetched. Advertisements
may be changed or removed before their closing date. Replace the smoke
reference with a verified current ad when it expires.

Invalid or missing listings exit 2, missing timezone support 3, blocked
requests 4, network failures 5 and changed or inconsistent content 6.
