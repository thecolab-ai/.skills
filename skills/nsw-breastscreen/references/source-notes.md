# Source notes

- Primary owner: Cancer Institute NSW
- Primary source: https://www.breastscreen.nsw.gov.au/api/search/locations
- Data licence: © State of New South Wales (Cancer Institute NSW). Personal, clinical, educational or research use only.
- Declared outbound hosts: www.breastscreen.nsw.gov.au (data), www.cancer.nsw.gov.au (copyright link only)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The [location finder](https://www.breastscreen.nsw.gov.au/screening-location/)
declares the GET endpoint above. Fetch the page for enabled service notices,
then the default unfiltered response. Require page number and size zero
and verify the full hit count against totalMatching. Duplicate towns can
represent different services. Unique detail URLs distinguish them. Withhold
all rows sharing a URL because their details may conflict.

Schedule rows hold day, printed hours and qualifying notes. Text after
the table can contain visit dates. Treat these as undated listings with
unknown update cadence. No freshness claim or timezone conversion.
Keep the published accessibility flag separate from confirmed access.
Individual location pages were cross-checked for Dungog, Nowra and
Broken Hill. Optional detail requests check the canonical URL and title
before reading accessibility, transport and parking panels. Overseas requests can return HTTP 403.

The [copyright notice](https://www.cancer.nsw.gov.au/what-we-do/get-in-touch/copyright)
distinguishes marked Creative Commons material from unmarked content.
Use the latter restrictions here. The fixture models the response with
invented site data and dates to avoid redistributing restricted records.

BreastScreen NSW robots.txt allows the directory and API, while the
separate Cancer Institute copyright site blocks named crawlers including
GPTBot and asks for five seconds between requests.

The default directory returned 246 hits. An empty directory is unverified even if the total is zero and exits 6.
