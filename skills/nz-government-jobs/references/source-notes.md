# Public search

- Authentication: none
- Last verified: 2026-12-23

The Public Service Commission's [Find a job](https://jobs.govt.nz/)
page uses a zero-based result offset (`in_pg`) in steps of 20.
The CLI checks the echoed keyword, selected location, count, range,
table structure, unique links and listing dates. It accepts both public
job paths and vacancy counter links. It discards search parameters on
counter links and never accesses applications.

The trimmed fixture uses the site's page controls and table markup with
synthetic vacancy fields and identifiers. The [copyright notice](https://jobs.govt.nz/portal/copyright.html)
excludes advertisements from the general licence.
