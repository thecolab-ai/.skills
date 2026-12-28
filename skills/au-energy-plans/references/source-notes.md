# Source notes

- Primary owner: Australian Energy Regulator (AER)
- Primary source: https://cdr.energymadeeasy.gov.au/
- Data licence: CC BY 4.0 for AER material only. Third-party rights reserved.
- Declared outbound hosts: cdr.energymadeeasy.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The [AER](https://www.aer.gov.au/energy-product-reference-data) provides
a current generic plans endpoint. Search uses Get Generic Plans v1 with a fuel
filter, effective=CURRENT, 750 per page, and one request at a time. Pages must agree on totals,
plan IDs must be unique, and explicit postcode inclusions must be available.
Exclusions take precedence. Paging is rebuilt on the fixed host. There is
no cross-page snapshot guarantee if offers change mid-scan. In testing
Red Energy repeated an ID across a 500-row page boundary. Larger pages
avoided that overlap. Origin also repeated an ID across a 750-row boundary.
For cross-page overlaps, discard the entire scan and retry once with
700 per page. Require unchanged totals, valid links and unique IDs.
A second overlap or a same-page duplicate is a coverage error.
`meta.rescanned` is true on recovery and `pages`, `page_size` and
`scanned` refer only to the successful scan.

Detail uses Get Generic Plan Detail v3 and returns the original data object
including geography, nested contracts and rate blocks. In the
[Consumer Data Standards](https://consumerdatastandardsaustralia.github.io/standards/#get-generic-plan-detail),
daily supply amounts are AUD/day and usage unit prices are AUD per measure
unit. Preserve explicit measure units and field-specific tax treatment.
Do not infer missing gas units from electricity conventions or apply a blanket
GST adjustment. Keep the contract or tariff-specific time zone. LOCAL depends
on the supply location and daylight saving. A blank or omitted contract
timeZone is reported as unknown in the notice and null in metadata.
Keep the original contract unchanged. Missing tariff blocks still fail.
Check single-rate and time-of-use unit prices and demand charge amounts
as decimal strings. Time-of-use bands must supply windows with days
and endpoints. Demand charges must supply start and end times. These
structural checks do not establish that the schedule covers every hour.

`latest_data` is the most recent `lastUpdated` among returned plans. Dates
keep the source's offsets. A long-running plan may have an old update.
Search counts expired and upcoming plans separately across all pages.
A plan is current from effectiveFrom up to but excluding effectiveTo,
when present. Detail rejects out-of-period plans. Future update timestamps
and malformed dates invalidate the individual plan. Search counts these
rows in the page total and reports their positions and available IDs.
Detail rejects an invalid plan. Retrieval time is UTC.

Amber returns trailing whitespace in some EME brand codes. Compare
trimmed codes with the requested slug and preserve the original brand
in the result. Name and distributor matching leaves plan IDs unchanged.

Run `python3 scripts/test_contract.py` offline and `python3 scripts/smoke_test.py`
for a live search from this skill directory. The populated fixtures retain the API
response shape and date fields with shortened postcodes and synthetic
retailer identifiers, marketing names and tariff values. The CLI uses
`scripts/provenance.py` for JSON envelopes.

On 2026-12-26 Amber GAS returned the zero-count response in `empty.json`
and Amber ELECTRICITY returned 307 plans. An unknown retailer slug can
also give zero. Verify the requested URI against the final URL and self
link, and check the retailer slug before interpreting an empty list.
