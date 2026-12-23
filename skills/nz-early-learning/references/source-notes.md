# Directory source

- Authentication: none
- Last verified: 2026-12-23
The Ministry's [directory builder](https://www.educationcounts.govt.nz/directories/early-childhood-services)
and [field definitions](https://www.educationcounts.govt.nz/directories/early-childhood-services-directory-api)
describe the nightly release. Fetch the [resource metadata](https://catalogue.data.govt.nz/api/3/action/resource_show?id=a9d65b07-8483-4b05-bdfd-d2abe4f38827)
and its complete CSV. The file name encodes the NZ local release time used
for `latest_data`. Reject future dates and files more than two NZ calendar
days old to allow for refresh delays. Check the advertised byte count,
required columns, row widths and unique service numbers before local filtering.

Use All_Children and Under_2s for licensed capacity. Age and roll columns are
annual census observations and are excluded, as are contact details. The
fixture is a selection of rows and columns from the Ministry of Education's
23 December 2026 CSV, CC BY 4.0.
