# Source notes

- Primary owner: Queensland Government, Communities, Housing and Digital Economy
- Primary source: https://www.data.qld.gov.au/dataset/concessions-finder
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: www.data.qld.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The [catalogue](https://www.data.qld.gov.au/api/3/action/package_show?id=concessions-finder)
lists a single CSV with irregular updates. Verify resource identity,
licence, checksum and column order. Read UTF-8 or Windows-1252.
Use the CSV modification date (no zone stated) as `latest_data`.
Flag files older than 90 days. Treat the June 2026 file as historical
because its energy rebate amounts differ from the programme page.

Each service ID is distinct, even for shared titles. Some rows contain
only the funding agency and an ID. Report those separately from damaged
records. Keep the original application text, which includes Markdown
links. The CLI does not follow them. The fixture converts six rows of the
Queensland Government's 29 June 2026 file to JSON under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.

A file with a header and no rows exits 6, even if its checksum matches. It does not
say that there are no concessions.
No match in a populated file exits 2, or 6 if skipped rows
could match.
The portal redirects each download to its file store under the same resource ID and
file name. Any other destination exits 6.
