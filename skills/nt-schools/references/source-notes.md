# Source notes

- Primary owner: Northern Territory Department of Education and Training
- Primary source: https://directory.ntschools.net/
- Data licence: CSV licence unconfirmed
- Declared outbound hosts: directory.ntschools.net, education.nt.gov.au (terms link)
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Use the public download linked by the directory application. A single GET
to https://directory.ntschools.net/api/School/GetPublicSchoolListAsCsv returned
272 rows with a UTF-8 BOM. The directory does not specify an update schedule.
The parser checks 16 columns, stage flag vocabulary, all six named regions,
a final newline, at least 250 records and a final 16-column row reaching Z.
These checks detect major truncation. No independent control total is available.

The directory's copyright link returned 404. See the [department's published
terms](https://education.nt.gov.au/about/copyright-and-terms-of-use). The
sample preserves the observed column layout with artificial records and
empty contact and staff fields. No directory record is bundled.

Wrong-width records are identified by line number only. Rows with missing
names, decoding errors, unexpected regions or invalid flags are also
skipped. Counts cover readable entries.

An exact header with a final newline and no records returns a partial empty
listing. Report coverage as unknown. A search that could have missed a skipped
row exits 6.
