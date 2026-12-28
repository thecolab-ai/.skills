# Source notes

- Primary owner: National Disability Insurance Agency
- Primary source: https://dataresearch.ndis.gov.au/datasets/provider-datasets
- Data licence: CC BY 4.0 with exceptions. Commercial linking requires written permission.
- Declared outbound hosts: dataresearch.ndis.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Read the Active providers section, its current date and a single linked CSV.
The adjacent data rules document defines registered providers, payment
scope and distinct counts. Use the actual CSV categories even where they
differ from examples in the rules. Some categories explicitly mark missing
state or disability. Preserve them as published.

Check every record against the requested quarter end (calendar date).
Use positive integer counts. Skip malformed records, repeated copies and
both sides of conflicting duplicates. Require a national total and covering
ALL rows. Allow gaps explained by rejected records and warn on partial data. Check that the detail under each ALL row can
account for its count in every dimension. Overlap can hide individual
omissions. This test never replaces a published count. Check the listed size with 10% tolerance for rounding.
There is no independent row count. A missing row is never evidence of zero.
Warn on latest quarter ends older than 183 days by Sydney date as a local
freshness guard. Explicit archived selections remain available while linked.

Exit 2 for invalid inputs or missing combinations in a populated file, 4 for refusal, 5 for network
failures and 6 for unverifiable data. The fixture trims the September
2026 index and CSV to one group and its covering rows. Offline tests
use synthetic detail to exercise coverage in all dimensions. © National
Disability Insurance Scheme Agency 2013, CC BY 4.0. See SKILL.md for terms.
