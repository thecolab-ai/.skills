# Source notes

- Primary owner: Department of Foreign Affairs and Trade
- Primary source: https://www.dfat.gov.au/about-us/corporate/freedom-of-information/foi-disclosure-log
- Data licence: Department of Foreign Affairs and Trade website – www.dfat.gov.au, CC BY 4.0 with exclusions
- Declared outbound hosts: www.dfat.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The public log links to annual archives at the same path suffixed by a
hyphen and year. A single GET returns all entries for the selected edition.
Validate the title, older logs section, heading counts and visible dates.
The main log also has one views row per heading. No independent total.
Warn when the main log's newest access is over 60 days old.

The archived markup differs. Split by the reference heading because a
separator is missing in 2023. Read links only in the publication field.
Only use a heading ID present once in the page for a direct entry link.
Count isolated malformed entries by ordinal and reference. An unverified
empty selection exits 6. Keep multi-file release labels and dates together. The 2024 log includes
malformed destinations for LEX11798 and LEX11745. Never construct file
URLs from numbers. Seven entries lacked request text in the 2023 copy.
Some links point readers to the FOI office for assistance.

Trimmed examples preserve missing descriptions, an invalid destination and
a two-date release. Removed layout and editor metadata. Attribution and
[licence exceptions](https://www.dfat.gov.au/about-us/about-this-website/copyright)
apply to samples and results. The [robots file](https://www.dfat.gov.au/robots.txt)
lists other year paths ending in slashes. The CLI uses the linked log pages.

Invalid filters and absent numbers exit 2. Missing zone data exits 3,
blocked or limited access 4, network failure 5 and changed or incomplete
source data 6. A valid subject search with no match warns about scope.

A subject miss exits 0 only on a verified log with complete eligible request text. A wholly unreadable log or an empty selection affected by skipped records or missing text exits 6. Other offsets beyond the matches exit 2.
