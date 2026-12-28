# Source notes

- Primary owner: ACT Government
- Primary source: https://www.act.gov.au/education-and-training/early-childhood-and-preschool/free-three-year-old-preschool/partner-providers-for-free-3-year-old-preschool
- Data licence: Creative Commons Attribution 4.0 with exclusions
- Declared outbound hosts: www.act.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read a single public HTML page. No pagination or provider requests.
Verify the update timestamp against the displayed date and Canberra's
UTC offset using Australia/Sydney. Reject future dates and warn for ages over
365 days as a local freshness check. No update interval is promised.

Each region has one list except Central Canberra with South and North
sublists. Keep each occurrence, including the same name and URL across
two sections. Omit tracking parameters. Reject unsupported link formats
or withdrawn items individually, reporting their section and position.

[ACT Government copyright](https://www.act.gov.au/copyright) permits reuse
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless
otherwise specified, with attribution, licence link and changes identified.
Third-party material is excluded unless separately licensed. No endorsement
is implied. The fixture retains a subset of the 11 December 2026 listings
and headings with navigation and unrelated markup omitted.
© Australian Capital Territory.

ACT robots.txt asks for at least 20 seconds between requests to www.act.gov.au, including separate runs.

Report empty region lists from `meta.empty_regions` alongside partial results.
If all selected regions publish intact empty lists, the command exits 0.
A miss that could be explained by a skipped listing exits 6. A verified filter miss exits 2.
