# ABARES quarterly summary tables

- Authentication: none
- Last verified: 2026-12-23
- Source: https://www.agriculture.gov.au/abares/research-topics/agricultural-outlook/australian-crop-report
- Fixture attribution: Department of Agriculture, Fisheries and Forestry,
  [Australian Crop Report December 2026](https://www.agriculture.gov.au/abares/research-topics/agricultural-outlook/australian-crop-report/december-2026).
  Trimmed index and table extracts under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Follow the single Latest release link, check its quarterly month, year and
path, then fetch the report. The HTML tables are on one page. No workbook,
narrative totals, regional charts or archived reports are included.
The December 2026 report uses separate headings and two national tables.
Earlier 2026 releases have captions and only state tables. Require the full
observed set of crops in each layout before filtering. The CLI normalises
minus signs and thousands separators. Counts cover table rows only.

`meta.latest_data` is the edition month, `page_updated` the report page's own
update time with offset, and `retrieved_at` UTC. Each row keeps its own
crop year, which can differ between summer and winter in one release.
Releases are due in March, June, September and December. Reject future
editions and those over 105 days from the start of the issue month
(a local allowance for quarterly publishing delays, Canberra dates via
Australia/Sydney including daylight saving).

Run `python3 scripts/test_contract.py` offline and `python3 scripts/smoke_test.py`
live. The CLI uses scripts/provenance.py. Errors cover input (2), zone
data (3), blocking (4), network (5), and missing, stale or changed data (6).
