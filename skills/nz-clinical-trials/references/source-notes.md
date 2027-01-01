# Source notes

- Primary owner: ClinicalTrials.gov, U.S. National Library of Medicine
- Primary source: https://clinicaltrials.gov/api/v2/studies
- Data licence: ClinicalTrials.gov terms and conditions. International copyright and third-party rights may apply.
- Declared outbound hosts: clinicaltrials.gov
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23
[ClinicalTrials.gov API v2](https://clinicaltrials.gov/api/oas/v2) provides
the latest study records. Read the registry processing timestamp from
[/version](https://clinicaltrials.gov/api/v2/version), then GET /studies with
the LocationCountry filter for New Zealand and overall status RECRUITING.
The database updates daily. Reject future processing dates and warn when more
than seven UTC calendar days old. The 12-month flag uses
the difference between processing month and verification month. Both
limits are local safeguards.

Request up to 1,000 studies, most recently updated first, without contact
fields. Study type and phases come from the design module, and lead sponsor
from the sponsor and collaborators module. Missing values are null. A continuation token or count mismatch fails the lookup rather
than returning a truncated page. Some studies only recruit overseas.
Filter NZ locations independently by their own status, then group identical
city and facility labels within one study. Preserve other statuses under
each matching label. A generic name can describe more than one facility.
A filter miss in populated data exits 2, or 6 if gaps prevent verification.

The fixture uses the trimmed API layout with substitute study details.
See [access and attribution](../SKILL.md) for reuse restrictions.

ClinicalTrials.gov robots.txt disallows /api/ and requests a one-second delay between requests, including across runs.

A verified empty registry response exits 0 with `results: []`. Unreadable data still exits 6.
