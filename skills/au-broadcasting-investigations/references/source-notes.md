# Source notes

- Primary owner: Australian Communications and Media Authority
- Primary source: https://www.acma.gov.au/investigations-tv-broadcasters
- Data licence: CC BY 4.0 with exceptions.
- Declared outbound hosts: www.acma.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

The TV and radio investigation pages link unpaged CSV downloads at
/data/investigations-tv-broadcasting/csv and
/data/investigations-radio-broadcasting/csv. Read the first and last
listing pages for the medium. Check the export count using page size,
zero-based last page number and final page length. Compare publication
dates at both ends. The landing page modification time can predate
listed reports. No aggregate release timestamp or cadence is assumed.

Records can repeat a programme, broadcaster and date or share a link.
Keep their separate findings. Use DD/MM/YYYY dates and Sydney time for
the future-date check. No report attachments are downloaded.

The fixture selects four ACMA TV export records including two with
missing issue text. Attribution and licensing as in SKILL.md.
scripts/test_contract.py runs offline. scripts/smoke_test.py also
checks a live year. scripts/provenance.py supplies response envelopes.

For a linked report without BI numbers in the findings, check the listing
page containing that row, reusing boundary pages when possible. Match
the subject, broadcaster and publication date at the same position before
reading the file titles. The titles can list multiple references shared
by several investigations. An empty reference list means no BI number
was identified. A missing, malformed or unavailable title leaves the CSV
record intact and marks reference coverage partial. A BI search with no
verified match then returns an error instead of confirming absence.
