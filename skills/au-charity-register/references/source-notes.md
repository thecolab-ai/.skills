# Source notes

- Primary owner: Australian Charities and Not-for-profits Commission
- Primary source: https://data.gov.au/data/dataset/acnc-register
- Data licence: Creative Commons Attribution 3.0 Australia
- Declared outbound hosts: data.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [user guide](https://data.gov.au/data/dataset/b050b242-4487-4306-abf5-07ca073e5594/resource/8687e783-a9de-4431-a8fc-d677bc475c03/download/acnc-registered-charities-dataset-user-notes-dec-2024.pdf)
explains alternate identifiers, unpublished records and the default 3 December
2012 registration date for charities with pre-existing concessions. Preserve
published names as supplied. Never reconstruct omitted values.

The CLI checks package metadata for the active, complete CSV resource
`8fb32972-24e9-4c95-885e-7140be51be8a`. `latest_data` is the resource's
last_modified timestamp (zone unspecified). It dates the file, with possible
lag during DataStore refresh. Reject files older than ten calendar days and
dates more than one day ahead of UTC. Retrieval times are UTC. Registration
and establishment dates use ISO calendar dates.

The DataStore query selects organisation fields only, sorts by internal record
ID and uses an exact total. Each request fetches a single page. The trimmed
fixture is from the ACNC dataset above.
