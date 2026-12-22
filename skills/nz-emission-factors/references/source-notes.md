# Source notes

- Primary owner: Ministry for the Environment
- Primary source: https://measuringemissionsguide.environment.govt.nz/files_download.html
- Declared outbound hosts: measuringemissionsguide.environment.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-22

- **Source:** Measuring Emissions Catalogue, Ministry for the Environment, https://measuringemissionsguide.environment.govt.nz.
- **File:** the "Emission factors CSV (long)" on the guide's files page, https://measuringemissionsguide.environment.govt.nz/files_download.html. That page gives the version and date: 2026.2, published 29 May 2026. The skill reads the page each day, so a new version is picked up and named. The file has 3,252 rows, one for each gas, making about 900 factors in 9 categories.
- **Updates:** about once a year, with corrections between editions.
- **Robots:** the host returns HTTP 403 for robots.txt, so it states no rules.

## Terms

The guide has no licence text of its own. Its "Copyright" link goes to the ministry's copyright statement (https://environment.govt.nz/about-this-site/copyright/), which says: "Unless indicated otherwise for specific items or collections of content (either below or within specific items or collections), this copyright material is licensed for re-use under the Creative Commons Attribution 4.0 International licence."

- The live copyright page blocks scripts. It was read from a public archive copy of 25 September 2026.
- The statement speaks of "the www.environment.govt.nz website". The guide is on a sister address that links to it as its copyright terms. Nothing on the guide says otherwise.
- Third-party material is excepted. The guide says international air travel and several freight factors come from UK government conversion factors.

## What the guide says about its factors

- "The information in this guide is not appropriate for use in an emissions trading scheme."
- They "are not appropriate for a full life-cycle assessment or product carbon foot printing".
- "Implied emission factors are provided per head of livestock type per year", and "actual livestock emissions for an individual farm will differ".
- Totals use 100-year warming potentials from the IPCC's Fifth Assessment Report.

## Parser checks

Where a factor gives all three main gases, they must add up to its total within 1%. A factor with no total, a repeated row, a new gas or a changed column is an error. Biogenic carbon dioxide is shown separately. "Unknown" uncertainty is returned as null.
